"""Video metadata generation via OpenAI-compatible LLM with filename fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import requests
except ImportError:  # Optional when running without LLM or in minimal test envs
    requests = None  # type: ignore[assignment]


@dataclass(frozen=True)
class VideoMetadata:
    """Normalized YouTube video metadata."""

    title: str
    description: str
    tags: list[str]


def clean_filename_title(path: str | Path) -> str:
    """Derive a readable <=100-char title from a video filename."""
    stem = Path(path).stem
    normalized = stem.replace("_", " ").replace("-", " ").strip()
    words = normalized.split()
    if not words:
        return "Untitled"
    return " ".join(w.capitalize() for w in words)[:100]


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object even if wrapped in markdown fences or extra prose."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response JSON is not an object")
    return parsed


def _normalize_tags(raw_tags: Any) -> list[str]:
    """Coerce list or comma-separated string tags into a clean list of strings."""
    if isinstance(raw_tags, str):
        items = [part.strip() for part in raw_tags.split(",")]
    elif isinstance(raw_tags, list):
        items = [str(part).strip() for part in raw_tags]
    else:
        return []
    return [tag for tag in items if tag][:15]


def generate_metadata_llm(
    video_path: str | Path,
    *,
    api_key: str,
    base_url: str = "https://api.openai.com/v1",
    model: str = "gpt-4o-mini",
    timeout: int = 60,
) -> VideoMetadata | None:
    """Request title, description, and tags from an OpenAI-compatible endpoint."""
    if not api_key or requests is None:
        return None

    filename = Path(video_path).name
    prompt = (
        "You are a YouTube metadata assistant. Generate metadata for this video filename: "
        f'"{filename}". Reply ONLY with valid JSON containing keys: '
        '"title" (max 100 chars, engaging, no misleading clickbait), '
        '"description" (2-3 concise sentences), and '
        '"tags" (array of 5-10 relevant tag strings). '
        "Do not include any text outside the JSON object."
    )
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    try:
        resp = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7,
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        data = _extract_json_object(content)
        title = str(data.get("title") or "").strip()[:100]
        if not title:
            return None
        description = str(data.get("description") or "").strip()
        tags = _normalize_tags(data.get("tags"))
        return VideoMetadata(title=title, description=description, tags=tags)
    except Exception as exc:
        print(f"LLM metadata generation failed ({exc}); falling back to filename.")
        return None


def generate_metadata(
    video_path: str | Path,
    *,
    api_key: str = "",
    base_url: str = "https://api.openai.com/v1",
    model: str = "gpt-4o-mini",
) -> VideoMetadata:
    """Generate metadata via LLM if configured, otherwise from the filename."""
    llm_meta = generate_metadata_llm(
        video_path,
        api_key=api_key,
        base_url=base_url,
        model=model,
    )
    if llm_meta is not None:
        return llm_meta
    return VideoMetadata(
        title=clean_filename_title(video_path),
        description="",
        tags=[],
    )
