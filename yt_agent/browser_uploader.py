"""Playwright browser-automation uploader for YouTube Studio (no Cloud Console required)."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from yt_agent.uploader import UploadResult

PRIVACY_RADIO_NAMES = {
    "private": "PRIVATE",
    "unlisted": "UNLISTED",
    "public": "PUBLIC",
}

_VIDEO_ID_RE = re.compile(
    r"(?:youtu\.be/|youtube\.com/watch\?v=|youtube\.com/shorts/)([A-Za-z0-9_-]{11})"
)


def extract_video_id(url: str) -> str | None:
    """Extract an 11-character YouTube video ID from youtu.be, watch, or shorts URLs."""
    if not url:
        return None
    match = _VIDEO_ID_RE.search(url)
    return match.group(1) if match else None


def _launch_context(
    playwright: Any,
    profile_dir: Path,
    channel: str,
    headless: bool,
) -> Any:
    """Launch a persistent Chromium context using the installed browser channel if set."""
    profile_dir.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {
        "user_data_dir": str(profile_dir.resolve()),
        "headless": headless,
        "args": ["--disable-blink-features=AutomationControlled"],
        "ignore_default_args": ["--enable-automation"],
        "viewport": {"width": 1280, "height": 900},
    }
    if channel:
        kwargs["channel"] = channel
    return playwright.chromium.launch_persistent_context(**kwargs)


def login_youtube_studio(
    profile_dir: str | Path = "./browser_profile",
    channel: str = "chrome",
) -> None:
    """Open a visible browser window so the user can sign in to YouTube Studio once."""
    from playwright.sync_api import sync_playwright

    profile = Path(profile_dir)
    with sync_playwright() as p:
        context = _launch_context(p, profile, channel=channel, headless=False)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto("https://studio.youtube.com", wait_until="domcontentloaded")
            print("\nBrowser dibuka ke https://studio.youtube.com")
            print("1. Login ke akun Google / channel YouTube kamu di jendela browser tersebut.")
            print("2. Pastikan dashboard YouTube Studio sudah terbuka penuh.")
            input("3. Tekan ENTER di terminal ini setelah selesai login...")
        finally:
            context.close()
    print(f"Profil browser tersimpan di: {profile.resolve()}")


def _extract_link_from_page(page: Any) -> tuple[str | None, str | None]:
    """Read the generated video URL and ID from the YouTube Studio upload dialog."""
    selectors = [
        'a.ytcp-video-info[href*="youtu.be/"]',
        'a[href*="youtu.be/"]',
        'a[href*="youtube.com/watch?v="]',
        'a[href*="youtube.com/shorts/"]',
    ]
    for selector in selectors:
        locator = page.locator(selector).first
        if locator.count() > 0:
            href = locator.get_attribute("href")
            if href:
                vid = extract_video_id(href)
                if vid:
                    return vid, f"https://www.youtube.com/watch?v={vid}"
    return None, None


def _wait_for_upload_complete(page: Any, timeout_s: int = 600) -> None:
    """Poll YouTube Studio's upload progress indicator until upload finishes."""
    deadline = time.monotonic() + timeout_s
    progress_loc = page.locator("ytcp-video-upload-progress").first
    while time.monotonic() < deadline:
        if progress_loc.count() == 0:
            return
        try:
            text = (progress_loc.inner_text(timeout=2000) or "").lower()
        except Exception:
            time.sleep(1.0)
            continue
        is_uploading = "uploading" in text or "mengupload" in text or ("%" in text and "upload" in text)
        if not is_uploading:
            return
        time.sleep(2.0)
    raise TimeoutError(f"Video upload did not finish within {timeout_s}s.")


def upload_video_browser(
    *,
    file_path: str | Path,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    privacy: str = "private",
    thumbnail_path: str | Path | None = None,
    profile_dir: str | Path = "./browser_profile",
    channel: str = "chrome",
    headless: bool = False,
    dry_run: bool = False,
    upload_timeout_s: int = 600,
) -> UploadResult:
    """Upload a video directly through YouTube Studio UI using Playwright."""
    video = Path(file_path)
    if not video.is_file():
        raise FileNotFoundError(f"Video file not found: {video}")
    if privacy not in PRIVACY_RADIO_NAMES:
        raise ValueError(f"Unsupported privacy value: {privacy}")

    normalized_title = title[:100]
    if dry_run:
        return UploadResult(
            video_id="DRY_RUN_BROWSER_ID",
            url="https://www.youtube.com/watch?v=DRY_RUN_BROWSER_ID",
            title=normalized_title,
            privacy=privacy,
            dry_run=True,
        )

    from playwright.sync_api import sync_playwright

    profile = Path(profile_dir)
    with sync_playwright() as p:
        context = _launch_context(p, profile, channel=channel, headless=headless)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_load_state("networkidle", timeout=30000)
            if "accounts.google.com" in page.url:
                raise RuntimeError(
                    "Not logged in to YouTube Studio. Run login first: "
                    r".\.venv\Scripts\python.exe upload.py --backend browser --login"
                )

            create_btn = page.locator(
                'ytcp-button#create-icon, #create-icon, button[aria-label="Create"], button[aria-label="Buat"]'
            ).first
            create_btn.wait_for(state="visible", timeout=30000)
            create_btn.click()

            upload_item = page.locator("tp-yt-paper-item#text-item-0").first
            upload_item.wait_for(state="visible", timeout=15000)
            upload_item.click()

            file_input = page.locator('input[type="file"][name="Filedata"], input[type="file"]').first
            file_input.set_input_files(str(video.resolve()))

            title_box = page.locator("ytcp-video-title #textbox, #textbox").first
            title_box.wait_for(state="visible", timeout=30000)
            title_box.click()
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            title_box.fill(normalized_title)

            if description:
                desc_box = page.locator("ytcp-video-description #textbox").first
                if desc_box.count() == 0:
                    desc_box = page.locator("#textbox").nth(1)
                desc_box.click()
                desc_box.fill(description)

            if thumbnail_path and Path(thumbnail_path).is_file():
                thumb_input = page.locator(
                    'ytcp-video-thumbnail-editor input[type="file"], input#file-loader'
                ).first
                thumb_input.set_input_files(str(Path(thumbnail_path).resolve()))

            not_kids_radio = page.locator(
                'tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]'
            ).first
            not_kids_radio.wait_for(state="visible", timeout=15000)
            not_kids_radio.click()

            if tags:
                show_more = page.locator("ytcp-button#toggle-button").first
                if show_more.count() > 0:
                    show_more.click()
                    tags_input = page.locator("#tags-container input#text-input, #chip-bar input").first
                    tags_input.wait_for(state="visible", timeout=15000)
                    tags_input.fill(",".join(tags))
                    tags_input.press("Enter")

            video_id, video_url = _extract_link_from_page(page)

            next_btn = page.locator("#next-button").first
            for _ in range(3):
                next_btn.wait_for(state="visible", timeout=15000)
                next_btn.click()
                time.sleep(1.0)

            radio_name = PRIVACY_RADIO_NAMES[privacy]
            privacy_radio = page.locator(f'tp-yt-paper-radio-button[name="{radio_name}"]').first
            privacy_radio.wait_for(state="visible", timeout=15000)
            privacy_radio.click()

            _wait_for_upload_complete(page, timeout_s=upload_timeout_s)

            done_btn = page.locator("#done-button").first
            done_btn.wait_for(state="visible", timeout=15000)
            done_btn.click()
            time.sleep(4.0)

            if not video_id:
                video_id, video_url = _extract_link_from_page(page)

            return UploadResult(
                video_id=video_id or "UNKNOWN_ID",
                url=video_url or "",
                title=normalized_title,
                privacy=privacy,
                dry_run=False,
            )
        except Exception:
            try:
                page.screenshot(path="debug_upload_error.png", full_page=True)
            except Exception:
                pass
            raise
        finally:
            context.close()
