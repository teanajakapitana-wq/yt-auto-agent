"""Folder-watching auto-upload agent with LLM metadata, state tracking, and JSONL logging."""

from __future__ import annotations

import argparse
import json
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from yt_agent.browser_uploader import upload_video_browser
from yt_agent.config import AppConfig
from yt_agent.metadata import generate_metadata
from yt_agent.uploader import UploadResult, upload_video

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
THUMB_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log_event(log_file: Path, event: dict[str, Any]) -> None:
    """Append a structured event to the JSONL log file using UTF-8."""
    payload = {"ts": _now_iso(), **event}
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
    print(f"[{payload['ts']}] {payload.get('msg', payload)}")


def load_state(state_file: Path) -> dict[str, list[str]]:
    """Load persisted agent state (done/failed filenames)."""
    if state_file.is_file():
        data = json.loads(state_file.read_text(encoding="utf-8"))
        return {
            "done": list(data.get("done", [])),
            "failed": list(data.get("failed", [])),
        }
    return {"done": [], "failed": []}


def save_state(state_file: Path, state: dict[str, list[str]]) -> None:
    """Persist agent state safely using UTF-8."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def is_file_stable(path: Path, wait_seconds: float = 1.0) -> bool:
    """Return True if file size is non-zero and unchanged over wait_seconds."""
    if not path.is_file():
        return False
    size_before = path.stat().st_size
    if size_before == 0:
        return False
    if wait_seconds > 0:
        time.sleep(wait_seconds)
    if not path.is_file():
        return False
    return path.stat().st_size == size_before


def find_sidecar_thumbnail(video_path: Path) -> Path | None:
    """Look for a matching thumbnail image (<stem>.jpg/.png/.webp) next to the video."""
    for ext in THUMB_EXTS:
        candidate = video_path.with_suffix(ext)
        if candidate.is_file():
            return candidate
    return None


def _unique_dest(dest_dir: Path, filename: str) -> Path:
    """Avoid overwriting existing files in done/ or failed/."""
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    ts = int(time.time())
    return dest_dir / f"{stem}_{ts}{suffix}"


def process_file(
    video_path: Path,
    *,
    cfg: AppConfig,
    privacy: str,
    category: str,
    playlist_id: str | None,
    state: dict[str, list[str]],
    state_file: Path,
    log_file: Path,
    backend: str = "browser",
    profile_dir: str | None = None,
    headless: bool = False,
    dry_run: bool = False,
) -> UploadResult | None:
    """Generate metadata, upload one video, and move it to done/ or failed/."""
    done_dir = video_path.parent / "done"
    failed_dir = video_path.parent / "failed"
    done_dir.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)

    thumbnail = find_sidecar_thumbnail(video_path)
    meta = generate_metadata(
        video_path,
        api_key=cfg.llm_api_key,
        base_url=cfg.llm_base_url,
        model=cfg.llm_model,
    )

    log_event(
        log_file,
        {"msg": f"Upload ({backend}): {video_path.name}", "file": str(video_path), "title": meta.title},
    )

    result: UploadResult | None = None
    error_detail: str | None = None
    try:
        if backend == "browser":
            result = upload_video_browser(
                file_path=video_path,
                title=meta.title,
                description=meta.description,
                tags=meta.tags,
                privacy=privacy,
                thumbnail_path=thumbnail,
                profile_dir=profile_dir or cfg.browser_profile_dir,
                channel=cfg.browser_channel,
                headless=headless,
                dry_run=dry_run,
            )
        else:
            result = upload_video(
                file_path=video_path,
                title=meta.title,
                description=meta.description,
                tags=meta.tags,
                category=category,
                privacy=privacy,
                thumbnail_path=thumbnail,
                playlist_id=playlist_id,
                client_secret_file=cfg.client_secret_file,
                token_file=cfg.token_file,
                dry_run=dry_run,
            )
    except Exception as exc:
        error_detail = str(exc)

    dest_dir = done_dir if result is not None else failed_dir
    dest_video = _unique_dest(dest_dir, video_path.name)
    if not dry_run:
        shutil.move(str(video_path), str(dest_video))
        if thumbnail is not None and thumbnail.is_file():
            shutil.move(str(thumbnail), str(_unique_dest(dest_dir, thumbnail.name)))

    key = video_path.name
    if result is not None:
        if key not in state["done"]:
            state["done"].append(key)
        log_event(
            log_file,
            {
                "msg": f"OK: {result.url}" + (" [DRY RUN]" if dry_run else ""),
                "file": str(video_path),
                "video_id": result.video_id,
                "url": result.url,
                "dry_run": dry_run,
            },
        )
    else:
        if key not in state["failed"]:
            state["failed"].append(key)
        log_event(
            log_file,
            {
                "msg": f"FAILED: {video_path.name} ({error_detail})",
                "file": str(video_path),
                "error": error_detail,
            },
        )

    if not dry_run:
        save_state(state_file, state)
    return result


def scan_once(
    *,
    watch_dir: Path,
    cfg: AppConfig,
    privacy: str,
    category: str,
    playlist_id: str | None,
    state: dict[str, list[str]],
    state_file: Path,
    log_file: Path,
    backend: str = "browser",
    profile_dir: str | None = None,
    headless: bool = False,
    stability_wait: float = 1.0,
    dry_run: bool = False,
) -> int:
    """Scan watch_dir once and process every new, stable video file."""
    processed = 0
    for entry in sorted(watch_dir.iterdir()):
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in VIDEO_EXTS:
            continue
        if not is_file_stable(entry, wait_seconds=stability_wait):
            continue
        process_file(
            entry,
            cfg=cfg,
            privacy=privacy,
            category=category,
            playlist_id=playlist_id,
            state=state,
            state_file=state_file,
            log_file=log_file,
            backend=backend,
            profile_dir=profile_dir,
            headless=headless,
            dry_run=dry_run,
        )
        processed += 1
    return processed


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    cfg = AppConfig.from_env()
    parser = argparse.ArgumentParser(
        description="YouTube auto-upload agent: watch a folder and upload new videos."
    )
    parser.add_argument("--watch-dir", default=cfg.watch_dir, help="Folder to watch")
    parser.add_argument("--interval", type=int, default=300, help="Poll interval in seconds")
    parser.add_argument("--once", action="store_true", help="Run a single sweep and exit")
    parser.add_argument(
        "--privacy",
        default=cfg.default_privacy,
        choices=["public", "unlisted", "private"],
        help="Video visibility",
    )
    parser.add_argument("--category", default=cfg.default_category, help="YouTube category ID")
    parser.add_argument("--playlist", default=None, help="Optional playlist ID (API backend)")
    parser.add_argument(
        "--backend",
        choices=["api", "browser"],
        default=cfg.upload_backend,
        help="Upload backend: browser (Playwright) or api (YouTube Data API v3)",
    )
    parser.add_argument(
        "--profile-dir",
        default=cfg.browser_profile_dir,
        help="Persistent browser profile directory (browser backend)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=cfg.browser_headless,
        help="Run browser in headless mode (browser backend)",
    )
    parser.add_argument("--state-file", default="agent_state.json", help="Path to state JSON")
    parser.add_argument("--log-file", default="upload_log.jsonl", help="Path to JSONL log")
    parser.add_argument(
        "--stability-wait",
        type=float,
        default=1.0,
        help="Seconds to verify file size is stable before uploading",
    )
    parser.add_argument("--dry-run", action="store_true", help="Simulate without uploading or moving")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    cfg = AppConfig.from_env()
    args = parse_args(argv)
    watch_dir = Path(args.watch_dir)
    watch_dir.mkdir(parents=True, exist_ok=True)
    state_file = Path(args.state_file)
    log_file = Path(args.log_file)
    state = load_state(state_file)

    log_event(
        log_file,
        {
            "msg": (
                f"Agent started. Watch: {watch_dir}, backend: {args.backend}, "
                f"privacy: {args.privacy}, dry_run: {args.dry_run}"
            )
        },
    )
    while True:
        count = scan_once(
            watch_dir=watch_dir,
            cfg=cfg,
            privacy=args.privacy,
            category=args.category,
            playlist_id=args.playlist,
            state=state,
            state_file=state_file,
            log_file=log_file,
            backend=args.backend,
            profile_dir=args.profile_dir,
            headless=args.headless,
            stability_wait=args.stability_wait,
            dry_run=args.dry_run,
        )
        if count:
            log_event(log_file, {"msg": f"Sweep finished: {count} video(s) processed."})
        if args.once:
            break
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
