from __future__ import annotations

import base64
import hashlib
import io
import os
import textwrap
from urllib.parse import quote

import requests
from PIL import Image, ImageDraw, ImageFont

STYLE_PALETTES: dict[str, dict[str, str]] = {
    "Minimal Poster": {
        "bg": "#0F172A",
        "grid": "#1E293B",
        "card": "#131C31",
        "border": "#3B82F6",
        "accent": "#FACC15",
        "text": "#F8FAFC",
        "muted": "#60A5FA",
    },
    "Vibrant Social": {
        "bg": "#181028",
        "grid": "#2D1B4E",
        "card": "#211438",
        "border": "#EC4899",
        "accent": "#38BDF8",
        "text": "#FDF4FF",
        "muted": "#F472B6",
    },
    "Academic Clean": {
        "bg": "#0D1B1E",
        "grid": "#1B3338",
        "card": "#13262A",
        "border": "#14B8A6",
        "accent": "#F59E0B",
        "text": "#F0FDFA",
        "muted": "#5EEAD4",
    },
}


class ImageGenerationError(RuntimeError):
    """Raised when image generation fails and fallback is disabled."""


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "DejaVuSans.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _normalize_openai_size(width: int, height: int) -> str:
    ratio = width / max(height, 1)
    if ratio > 1.2:
        return "1536x1024"
    if ratio < 0.8:
        return "1024x1536"
    return "1024x1024"


def _generate_via_api(
    prompt: str,
    size: tuple[int, int],
    style: str = "Minimal Poster",
) -> Image.Image:
    api_url = os.getenv("IMAGE_API_URL", "").strip()
    api_key = os.getenv("IMAGE_API_KEY", "").strip()
    if not api_url or not api_key:
        raise ImageGenerationError("IMAGE_API_URL or IMAGE_API_KEY is not configured.")

    width, height = size
    model = os.getenv("IMAGE_MODEL", "").strip()
    api_size = (
        _normalize_openai_size(width, height)
        if "api.openai.com" in api_url
        else f"{width}x{height}"
    )

    payload: dict[str, object] = {
        "prompt": f"{prompt} (style: {style})",
        "size": api_size,
        "n": 1,
    }
    if model:
        payload["model"] = model

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(api_url, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    items = data.get("data") or []
    if not items:
        raise ImageGenerationError("Image API returned an empty data list.")

    first = items[0]
    if first.get("b64_json"):
        raw = base64.b64decode(first["b64_json"])
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    elif first.get("url"):
        img_resp = requests.get(first["url"], timeout=45)
        img_resp.raise_for_status()
        img = Image.open(io.BytesIO(img_resp.content)).convert("RGB")
