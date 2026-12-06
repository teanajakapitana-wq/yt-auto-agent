"""Unit tests for yt_agent (no network, browser launch, or Google credentials required)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from yt_agent.agent import (
    find_sidecar_thumbnail,
    is_file_stable,
    load_state,
    main as agent_main,
    process_file,
)
from yt_agent.browser_uploader import extract_video_id, upload_video_browser
from yt_agent.config import AppConfig, load_dotenv
from yt_agent.metadata import clean_filename_title, generate_metadata
from yt_agent.uploader import build_video_body, main as uploader_main, upload_video


class TestConfig(unittest.TestCase):
    def test_load_dotenv_and_app_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                "# comment\n"
                'LLM_MODEL="gpt-4.1-mini"\n'
                "DEFAULT_PRIVACY='unlisted'\n"
                "WATCH_DIR=./custom_videos\n"
                "UPLOAD_BACKEND=browser\n"
                "BROWSER_PROFILE_DIR=./my_profile\n"
                "BROWSER_CHANNEL=msedge\n"
                "BROWSER_HEADLESS=true\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                loaded = load_dotenv(env_file)
                self.assertEqual(loaded["LLM_MODEL"], "gpt-4.1-mini")
                cfg = AppConfig.from_env(env_file)
                self.assertEqual(cfg.llm_model, "gpt-4.1-mini")
                self.assertEqual(cfg.default_privacy, "unlisted")
                self.assertEqual(cfg.watch_dir, "./custom_videos")
                self.assertEqual(cfg.upload_backend, "browser")
                self.assertEqual(cfg.browser_profile_dir, "./my_profile")
                self.assertEqual(cfg.browser_channel, "msedge")
                self.assertTrue(cfg.browser_headless)


class TestMetadata(unittest.TestCase):
    def test_clean_filename_title(self) -> None:
        self.assertEqual(clean_filename_title("my-video_final.mp4"), "My Video Final")
        self.assertEqual(clean_filename_title("___"), "Untitled")
        long_name = "a_" * 80 + ".mp4"
        self.assertLessEqual(len(clean_filename_title(long_name)), 100)

    def test_generate_metadata_fallback_without_key(self) -> None:
        meta = generate_metadata("clip_01-boss_fight.mp4", api_key="")
        self.assertEqual(meta.title, "Clip 01 Boss Fight")
        self.assertEqual(meta.description, "")
        self.assertEqual(meta.tags, [])

    def test_generate_metadata_llm_parses_fenced_json(self) -> None:
        fake_resp = MagicMock()
        fake_resp.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": '```json\n{"title": "Epic Boss Fight", "description": "Watch this.", "tags": ["gaming", "boss"]}\n```'
                    }
                }
            ]
        }
        with patch("yt_agent.metadata.requests") as mock_requests:
            mock_requests.post.return_value = fake_resp
            meta = generate_metadata("clip.mp4", api_key="sk-test")
        self.assertEqual(meta.title, "Epic Boss Fight")
        self.assertEqual(meta.description, "Watch this.")
        self.assertEqual(meta.tags, ["gaming", "boss"])


class TestUploader(unittest.TestCase):
    def test_build_video_body(self) -> None:
        body = build_video_body(
            title="X" * 120,
            description="Desc",
            tags=["a", "b"],
            category="20",
            privacy="private",
            publish_at="2026-12-10T10:00:00Z",
        )
        self.assertEqual(len(body["snippet"]["title"]), 100)
        self.assertEqual(body["status"]["publishAt"], "2026-12-10T10:00:00Z")
        self.assertFalse(body["status"]["selfDeclaredMadeForKids"])

    def test_upload_video_dry_run_and_cli_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "sample.mp4"
            video.write_bytes(b"fake-mp4-bytes")
            res = upload_video(file_path=video, title="Sample", dry_run=True)
            self.assertTrue(res.dry_run)
            self.assertEqual(res.video_id, "DRY_RUN_ID")
            rc = uploader_main([str(video), "--backend", "api", "--title", "Sample", "--dry-run", "--json"])
            self.assertEqual(rc, 0)


class TestBrowserUploader(unittest.TestCase):
    def test_extract_video_id(self) -> None:
        self.assertEqual(extract_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(
            extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s"),
            "dQw4w9WgXcQ",
        )
        self.assertEqual(
            extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ"),
            "dQw4w9WgXcQ",
        )
        self.assertIsNone(extract_video_id("https://studio.youtube.com/channel/UC123"))

    def test_upload_video_browser_dry_run_and_cli_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "browser_sample.mp4"
            video.write_bytes(b"fake-mp4-bytes")
            res = upload_video_browser(file_path=video, title="Browser Sample", dry_run=True)
            self.assertTrue(res.dry_run)
            self.assertEqual(res.video_id, "DRY_RUN_BROWSER_ID")
            rc = uploader_main(
                [str(video), "--backend", "browser", "--title", "Browser Sample", "--dry-run", "--json"]
            )
            self.assertEqual(rc, 0)


class TestAgent(unittest.TestCase):
    def test_stability_and_sidecar_thumbnail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            empty = root / "empty.mp4"
            empty.write_bytes(b"")
            self.assertFalse(is_file_stable(empty, wait_seconds=0))

            vid = root / "clip.mp4"
            vid.write_bytes(b"12345")
            thumb = root / "clip.png"
            thumb.write_bytes(b"png")
            self.assertTrue(is_file_stable(vid, wait_seconds=0))
            self.assertEqual(find_sidecar_thumbnail(vid), thumb)

    def test_process_file_moves_to_done_and_updates_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "videos"
            watch.mkdir()
            vid = watch / "demo_clip.mp4"
            vid.write_bytes(b"video-data")
            state_file = root / "agent_state.json"
            log_file = root / "upload_log.jsonl"
            state = load_state(state_file)
            cfg = AppConfig(
                client_secret_file="client_secret.json",
                token_file="token.json",
                llm_api_key="",
                llm_base_url="https://api.openai.com/v1",
                llm_model="gpt-4o-mini",
                watch_dir=str(watch),
                default_privacy="private",
                default_category="22",
            )
            with patch("yt_agent.agent.upload_video") as mock_upload:
                mock_upload.return_value = MagicMock(
                    video_id="abc123",
                    url="https://www.youtube.com/watch?v=abc123",
                )
                result = process_file(
                    vid,
                    cfg=cfg,
                    privacy="private",
                    category="22",
                    playlist_id=None,
                    state=state,
                    state_file=state_file,
                    log_file=log_file,
                    backend="api",
                    dry_run=False,
                )
            self.assertIsNotNone(result)
            self.assertFalse(vid.exists())
            self.assertTrue((watch / "done" / "demo_clip.mp4").is_file())
            saved = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["done"], ["demo_clip.mp4"])
            self.assertTrue(log_file.is_file())

    def test_agent_cli_once_dry_run_browser(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "videos"
            watch.mkdir()
            (watch / "test_one.mp4").write_bytes(b"abc")
            rc = agent_main(
                [
                    "--backend",
                    "browser",
                    "--watch-dir",
                    str(watch),
                    "--once",
                    "--dry-run",
                    "--stability-wait",
                    "0",
                    "--state-file",
                    str(root / "state.json"),
                    "--log-file",
                    str(root / "log.jsonl"),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue((root / "log.jsonl").is_file())


if __name__ == "__main__":
    unittest.main()
