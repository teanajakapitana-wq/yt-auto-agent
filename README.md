# YT Auto Agent

A Python-based YouTube automation toolkit for uploading individual videos or monitoring a folder for new videos. It uses the official **YouTube Data API v3** and can optionally generate video metadata through an OpenAI-compatible chat-completions API.

> Uploads default to **Private**. Review every title, description, thumbnail, audience setting, and visibility option before publishing.

## Features

- **Single-video uploader** with resumable, chunked uploads and retry handling.
- **Folder watcher** that detects supported video files and checks that a file has stopped changing before processing it.
- **Optional AI metadata** for titles, descriptions, and tags, with a filename-based fallback.
- **OAuth 2.0 authentication** using a Google Cloud Desktop application.
- **Optional thumbnails and playlist insertion**.
- **Scheduled publishing** through the YouTube Data API.
- **Dry-run mode** for local workflow checks without uploading.
- **JSON output and JSONL activity logs** for automation and troubleshooting.
- **Unit tests** that run without Google credentials or network access.

## Project structure

```text
yt-auto-agent/
├── .github/
│   └── workflows/
│       └── tests.yml
├── tests/
│   └── test_yt_agent.py
├── yt_agent/
│   ├── __init__.py
│   ├── agent.py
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
- A Google Cloud project with **YouTube Data API v3** enabled
- OAuth 2.0 credentials configured as a **Desktop app**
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

Open `.env` and adjust the settings. Download the OAuth client JSON from Google Cloud Console, place it in the project folder, and name it `client_secret.json` (or set `YOUTUBE_CLIENT_SECRET` to another path).

**Never commit `.env`, OAuth client secrets, or token files.** These files are excluded by `.gitignore`.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `YOUTUBE_CLIENT_SECRET` | `client_secret.json` | Google OAuth Desktop client JSON |
| `YOUTUBE_TOKEN_FILE` | `token.json` | Local OAuth token cache |
| `LLM_API_KEY` | empty | Optional metadata API key |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | `gpt-4o-mini` | Metadata generation model |
| `WATCH_DIR` | `./videos` | Folder monitored by the agent |
| `DEFAULT_PRIVACY` | `private` | Default upload visibility |
| `DEFAULT_CATEGORY` | `22` | YouTube category ID |

If no LLM key is configured, the application derives a basic title from the video filename.

## Usage

### 1. Upload one video

```powershell
python upload.py .\video.mp4 --title "My video" --description "Video description" --tags "tutorial,technology" --privacy private
```

Optional arguments include `--thumbnail`, `--playlist`, `--category`, and `--publish-at`.

### 2. Test without uploading

```powershell
python upload.py .\video.mp4 --title "Test upload" --dry-run --json
```

### 3. Watch a folder once

```powershell
python agent.py --watch-dir .\videos --once --dry-run --stability-wait 0
```

### 4. Run continuously

```powershell
python agent.py --watch-dir .\videos --interval 300
```

The watcher processes supported files in its watch folder. After a real upload, it moves the video into `videos/done/`; failed uploads are moved into `videos/failed/`. Runtime state and logs are written to `agent_state.json` and `upload_log.jsonl`.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs the unit test suite on supported Python versions for pushes and pull requests.

## Important notes

- The first real upload opens Google's OAuth consent flow. Use an account and OAuth configuration you control.
- YouTube API quota limits and Google project settings apply.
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
