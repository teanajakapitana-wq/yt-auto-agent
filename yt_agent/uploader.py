"""YouTube uploader CLI supporting YouTube Data API v3 and Playwright browser automation."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from yt_agent.config import AppConfig

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
API_SERVICE_NAME = "youtube"
API_VERSION = "v3"
CHUNK_SIZE_BYTES = 8 * 1024 * 1024  # 8 MiB
MAX_RETRIES = 10
RETRIABLE_EXCEPTIONS = (OSError, IOError)
RETRIABLE_STATUS_CODES = {500, 502, 503, 504}


@dataclass(frozen=True)
class UploadResult:
    """Structured result returned after a successful (or dry-run) upload."""

    video_id: str
    url: str
    title: str
    privacy: str
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "url": self.url,
            "title": self.title,
            "privacy": self.privacy,
            "dry_run": self.dry_run,
        }


def get_authenticated_service(client_secret_file: str, token_file: str) -> Any:
    """Build an authenticated YouTube Data API v3 client using OAuth2."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    token_path = Path(token_file)
    if token_path.is_file():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            secret_path = Path(client_secret_file)
            if not secret_path.is_file():
                raise FileNotFoundError(
                    f"OAuth client secret not found: {client_secret_file}. "
                    "Download Desktop OAuth JSON from Google Cloud Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build(API_SERVICE_NAME, API_VERSION, credentials=creds)


def build_video_body(
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    category: str = "22",
    privacy: str = "private",
    publish_at: str | None = None,
) -> dict[str, Any]:
    """Construct the videos.insert request body."""
    body: dict[str, Any] = {
        "snippet": {
            "title": title[:100],
            "description": description or "",
            "tags": tags or [],
            "categoryId": category,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    if publish_at:
        body["status"]["publishAt"] = publish_at
    return body


def upload_video(
    *,
    file_path: str | Path,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    category: str = "22",
    privacy: str = "private",
    publish_at: str | None = None,
    thumbnail_path: str | Path | None = None,
    playlist_id: str | None = None,
    client_secret_file: str = "client_secret.json",
    token_file: str = "token.json",
    dry_run: bool = False,
) -> UploadResult:
    """Upload a video file to YouTube with resumable chunks and exponential backoff."""
    video = Path(file_path)
    if not video.is_file():
        raise FileNotFoundError(f"Video file not found: {video}")

    if dry_run:
        return UploadResult(
            video_id="DRY_RUN_ID",
            url="https://www.youtube.com/watch?v=DRY_RUN_ID",
            title=title[:100],
            privacy=privacy,
            dry_run=True,
        )

    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    youtube = get_authenticated_service(client_secret_file, token_file)
    body = build_video_body(
        title=title,
        description=description,
        tags=tags,
        category=category,
        privacy=privacy,
        publish_at=publish_at,
    )

    media = MediaFileUpload(str(video), chunksize=CHUNK_SIZE_BYTES, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response: dict[str, Any] | None = None
    retry = 0
    while response is None:
        error_msg: str | None = None
        try:
            status, response = request.next_chunk()
            if status:
                print(f"Upload {int(status.progress() * 100)}% ...")
        except HttpError as exc:
            if exc.resp.status in RETRIABLE_STATUS_CODES:
                error_msg = f"HTTP {exc.resp.status}, retrying..."
            else:
                raise
        except RETRIABLE_EXCEPTIONS as exc:
            error_msg = f"Network/IO error ({exc}), retrying..."

        if error_msg:
            print(error_msg)
            retry += 1
            if retry > MAX_RETRIES:
                raise RuntimeError(f"Upload failed after {MAX_RETRIES} retries.")
            sleep_s = random.random() * (2 ** retry)
            print(f"Waiting {sleep_s:.1f}s before retry...")
            time.sleep(sleep_s)

    video_id = response["id"]
    url = f"https://www.youtube.com/watch?v={video_id}"

    if thumbnail_path and Path(thumbnail_path).is_file():
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(thumbnail_path)),
        ).execute()
        print(f"Thumbnail set: {thumbnail_path}")

    if playlist_id:
        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()
        print(f"Added to playlist: {playlist_id}")

    return UploadResult(
        video_id=video_id,
        url=url,
        title=body["snippet"]["title"],
        privacy=privacy,
        dry_run=False,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    cfg = AppConfig.from_env()
    parser = argparse.ArgumentParser(
        description="Upload a video to YouTube via Browser (Playwright) or YouTube Data API v3."
    )
    parser.add_argument("file", nargs="?", help="Path to video file (.mp4, .mov, ...)")
    parser.add_argument("--title", default=None, help="Video title (max 100 chars)")
    parser.add_argument("--description", default="", help="Video description")
    parser.add_argument("--tags", default="", help="Comma-separated tags")
    parser.add_argument(
        "--category",
        default=cfg.default_category,
        help="YouTube category ID (22=People & Blogs, 20=Gaming, 24=Entertainment, 28=Sci & Tech)",
    )
    parser.add_argument(
        "--privacy",
        default=cfg.default_privacy,
        choices=["public", "unlisted", "private"],
        help="Video visibility (default from DEFAULT_PRIVACY or private)",
    )
    parser.add_argument(
        "--publish-at",
        default=None,
        help="Schedule publish time in ISO 8601 UTC (API backend only, e.g. 2026-12-10T10:00:00Z)",
    )
    parser.add_argument("--thumbnail", default=None, help="Path to custom thumbnail image")
    parser.add_argument("--playlist", default=None, help="Target playlist ID (API backend only)")
    parser.add_argument(
        "--backend",
        choices=["api", "browser"],
        default=cfg.upload_backend,
        help="Upload backend: browser (Playwright) or api (YouTube Data API v3)",
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help="Open browser to log in to YouTube Studio (browser backend)",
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
    parser.add_argument("--json", action="store_true", help="Output result as JSON")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs without uploading")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    from yt_agent.browser_uploader import login_youtube_studio, upload_video_browser

    cfg = AppConfig.from_env()
    args = parse_args(argv)

    if args.login:
        login_youtube_studio(profile_dir=args.profile_dir, channel=cfg.browser_channel)
        return 0

    if not args.file or not args.title:
        print("Error: both 'file' and '--title' are required unless using '--login'.", file=sys.stderr)
        return 2

    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []

    try:
        if args.backend == "browser":
            result = upload_video_browser(
                file_path=args.file,
                title=args.title,
                description=args.description,
                tags=tags,
                privacy=args.privacy,
                thumbnail_path=args.thumbnail,
                profile_dir=args.profile_dir,
                channel=cfg.browser_channel,
                headless=args.headless,
                dry_run=args.dry_run,
            )
        else:
            result = upload_video(
                file_path=args.file,
                title=args.title,
                description=args.description,
                tags=tags,
                category=args.category,
                privacy=args.privacy,
                publish_at=args.publish_at,
                thumbnail_path=args.thumbnail,
                playlist_id=args.playlist,
                client_secret_file=cfg.client_secret_file,
                token_file=cfg.token_file,
                dry_run=args.dry_run,
            )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False))
    else:
        prefix = "[DRY RUN] " if result.dry_run else ""
        print(f"\n{prefix}Upload complete!\nVideo ID : {result.video_id}\nURL      : {result.url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
