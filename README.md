# YT Auto Agent

<p align="center">
  <img src="assets/yt-auto-agent-banner.jpg" alt="YT Auto Agent — Dark Tech banner" width="100%">
</p>

<p align="center">
  <img src="assets/yt-auto-agent-logo.jpg" alt="YT Auto Agent logo" width="140">
</p>

A Python-based YouTube automation toolkit for uploading individual videos or monitoring a folder for new videos. It supports **Playwright browser automation (no Google Cloud Console required)** as well as the official **YouTube Data API v3**, and can optionally generate video metadata through an OpenAI-compatible chat-completions API.

> Uploads default to **Private**. Review every title, description, thumbnail, audience setting, and visibility option before publishing.

## Features

- **Dual upload backends**:
  - **Browser mode (`--backend browser`)**: Automates YouTube Studio via Playwright + a persistent Chrome/Edge profile — zero Google Cloud Console setup required.
  - **API mode (`--backend api`)**: Resumable, chunked uploads with exponential backoff retry handling via YouTube Data API v3.
- **Folder watcher** that detects supported video files, checks that a file has stopped changing before processing it, and auto-detects sidecar thumbnails.
- **Optional AI metadata** for titles, descriptions, and tags, with a filename-based fallback.
- **OAuth 2.0 authentication** (API mode) or persistent browser login (`--login`, Browser mode).
- **Optional thumbnails and playlist insertion**.
- **Scheduled publishing** through the YouTube Data API (`--backend api`).
- **Dry-run mode** for local workflow checks without uploading.
- **JSON output and JSONL activity logs** for automation and troubleshooting.
- **Unit tests** that run without Google credentials, browser launches, or network access.

## Project structure

```text
yt-auto-agent/
├── .github/
│   └── workflows/
│       └── tests.yml
├── assets/
│   ├── yt-auto-agent-banner.jpg
│   └── yt-auto-agent-logo.jpg
├── tests/
│   └── test_yt_agent.py
├── yt_agent/
│   ├── __init__.py
│   ├── agent.py
│   ├── browser_uploader.py
│   ├── config.py
│   ├── metadata.py
│   └── uploader.py
├── .env.example
├── .gitignore
├── agent.py
├── upload.py
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.10 or newer
- **For Browser mode (default):** Google Chrome or Microsoft Edge installed locally
- **For API mode (optional):** A Google Cloud project with **YouTube Data API v3** enabled and Desktop app OAuth 2.0 credentials (`client_secret.json`)
- An OpenAI-compatible API key only if AI metadata generation is wanted

## Installation (Windows PowerShell)

```powershell
git clone https://github.com/teanajakapitana-wq/yt-auto-agent.git
cd yt-auto-agent

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

Copy-Item .env.example .env
```

Open `.env` and adjust the settings. For API mode, download the OAuth client JSON from Google Cloud Console, place it in the project folder, and name it `client_secret.json` (or set `YOUTUBE_CLIENT_SECRET` to another path).

**Never commit `.env`, `browser_profile/`, OAuth client secrets, or token files.** These files are excluded by `.gitignore`.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `UPLOAD_BACKEND` | `browser` | Default upload backend (`browser` or `api`) |
| `BROWSER_PROFILE_DIR` | `./browser_profile` | Persistent Playwright profile directory |
| `BROWSER_CHANNEL` | `chrome` | Installed browser channel (`chrome`, `msedge`, or empty) |
| `BROWSER_HEADLESS` | `false` | Run browser headless (`true` or `false`) |
| `YOUTUBE_CLIENT_SECRET` | `client_secret.json` | Google OAuth Desktop client JSON (API mode) |
| `YOUTUBE_TOKEN_FILE` | `token.json` | Local OAuth token cache (API mode) |
| `LLM_API_KEY` | empty | Optional metadata API key |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | `gpt-4o-mini` | Metadata generation model |
| `WATCH_DIR` | `./videos` | Folder monitored by the agent |
| `DEFAULT_PRIVACY` | `private` | Default upload visibility |
| `DEFAULT_CATEGORY` | `22` | YouTube category ID |

If no LLM key is configured, the application derives a basic title from the video filename.

## Usage

### Browser mode (Playwright — no Google Cloud Console)

1. Sign in once to YouTube Studio (opens a visible Chrome window and saves cookies to `./browser_profile`):

```powershell
.\.venv\Scripts\python.exe upload.py --backend browser --login
```

2. Upload one video:

```powershell
.\.venv\Scripts\python.exe upload.py .\video.mp4 --backend browser --title "My video" --privacy private
```

3. Watch a folder once with the agent:

```powershell
.\.venv\Scripts\python.exe agent.py --backend browser --watch-dir .\videos --once --privacy private
```

### API mode (YouTube Data API v3)

```powershell
.\.venv\Scripts\python.exe upload.py .\video.mp4 --backend api --title "My video" --description "Video description" --tags "tutorial,technology" --privacy private
```

Optional API arguments include `--thumbnail`, `--playlist`, `--category`, and `--publish-at`.

### Dry-run and continuous watching

```powershell
.\.venv\Scripts\python.exe upload.py .\video.mp4 --backend browser --title "Test upload" --dry-run --json
.\.venv\Scripts\python.exe agent.py --backend browser --watch-dir .\videos --once --dry-run --stability-wait 0
.\.venv\Scripts\python.exe agent.py --watch-dir .\videos --interval 300
```

The watcher processes supported files in its watch folder. After a real upload, it moves the video into `videos/done/`; failed uploads are moved into `videos/failed/`. Runtime state and logs are written to `agent_state.json` and `upload_log.jsonl`.

## Run tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the unit test suite on supported Python versions for pushes and pull requests.

## Important notes

- Browser mode stores your session locally in `browser_profile/` (gitignored). Do not share or commit this directory.
- In API mode, the first real upload opens Google's OAuth consent flow, and YouTube API quota limits apply.
- Keep uploads private while testing. The `--privacy` option can explicitly set `private`, `unlisted`, or `public`.
- Scheduled publishing requires a valid ISO 8601 UTC timestamp and is subject to YouTube API requirements.
- AI-generated metadata can be inaccurate. Review it before publishing.
- Use this tool only for videos and channels you are authorized to manage. Follow YouTube's Terms of Service, Community Guidelines, copyright rules, and applicable privacy laws.

## Contributing

Bug reports, focused fixes, and tests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

Please do not publish credentials, access tokens, private videos, or personal data in issues. See [SECURITY.md](SECURITY.md).

---

Made for responsible YouTube workflow automation.
