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
    else:
        raise ImageGenerationError("Image API response did not contain b64_json or url.")

    if img.size != (width, height):
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    return img


def _generate_via_pollinations(
    prompt: str,
    size: tuple[int, int],
    style: str = "Minimal Poster",
) -> Image.Image:
    width, height = size
    full_prompt = f"{prompt}, {style} style, clean composition, high detail"
    encoded = quote(full_prompt, safe="")
    url = f"https://image.pollinations.ai/prompt/{encoded}"

    resp = requests.get(url, timeout=45)
    resp.raise_for_status()

    img = Image.open(io.BytesIO(resp.content)).convert("RGB")
    if img.size != (width, height):
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    return img


def generate_placeholder_image(
    prompt: str,
    size: tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
) -> Image.Image:
    width, height = size
    palette = STYLE_PALETTES.get(style, STYLE_PALETTES["Minimal Poster"])
    img = Image.new("RGB", (width, height), palette["bg"])
    draw = ImageDraw.Draw(img)

    step = max(48, min(width, height) // 10)
    for x in range(0, width, step):
        draw.line([(x, 0), (x, height)], fill=palette["grid"], width=1)
    for y in range(0, height, step):
        draw.line([(0, y), (width, y)], fill=palette["grid"], width=1)

    pad = max(32, int(min(width, height) * 0.06))
    draw.rectangle(
        [pad, pad, width - pad, height - pad],
        outline=palette["border"],
        width=max(3, min(width, height) // 140),
    )

    inner_x = pad + max(24, width // 28)
    inner_y = pad + max(24, height // 28)
    accent_w = max(80, int(width * 0.22))
    accent_h = max(8, height // 90)
    draw.rectangle(
        [inner_x, inner_y, inner_x + accent_w, inner_y + accent_h],
        fill=palette["accent"],
    )

    title_font = _load_font(max(18, width // 42))
    meta_font = _load_font(max(15, width // 52))
    body_font = _load_font(max(22, width // 28))
    footer_font = _load_font(max(14, width // 58))

    cur_y = inner_y + accent_h + max(20, height // 40)
    draw.text(
        (inner_x, cur_y),
        "FREE CREATIONS - LOCAL PREVIEW",
        fill=palette["text"],
        font=title_font,
    )
    cur_y += max(28, height // 28)
    draw.text(
        (inner_x, cur_y),
        f"{width}x{height} - Style: {style}",
        fill=palette["muted"],
        font=meta_font,
    )
    cur_y += max(36, height // 22)

    card_right = width - inner_x
    max_chars = max(18, int((card_right - inner_x) / max(12, width / 56)))
    wrapped = textwrap.wrap(prompt.strip(), width=max_chars) or [prompt.strip()]
    visible_lines = wrapped[:8]

    line_h = max(30, height // 22)
    box_h = max(int(height * 0.34), len(visible_lines) * line_h + 48)
    box_bottom = min(height - pad - 80, cur_y + box_h)

    draw.rounded_rectangle(
        [inner_x, cur_y, card_right, box_bottom],
        radius=18,
        fill=palette["card"],
        outline=palette["border"],
        width=2,
    )

    text_y = cur_y + 28
    for line in visible_lines:
        draw.text((inner_x + 28, text_y), line, fill=palette["text"], font=body_font)
        text_y += line_h

    seed_hex = hashlib.sha256(
        f"{prompt}|{width}x{height}|{style}".encode("utf-8")
    ).hexdigest()[:8]
    footer_text = f"Seed #{seed_hex} - Offline preview (configure API key or retry free tier)"
    draw.text(
        (inner_x, height - pad - max(32, height // 24)),
        footer_text,
        fill=palette["accent"],
        font=footer_font,
    )
    return img


def generate_image_with_source(
    prompt: str,
    size: tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
    allow_fallback: bool = True,
    use_free_tier: bool = True,
) -> tuple[Image.Image, str, str | None]:
    cleaned = prompt.strip()
    if not cleaned:
        raise ValueError("Prompt cannot be empty.")

    width, height = size
    if not (
        isinstance(width, int)
        and isinstance(height, int)
        and width > 0
        and height > 0
    ):
        raise ValueError("Image dimensions must be positive integers.")

    api_url = os.getenv("IMAGE_API_URL", "").strip()
    api_key = os.getenv("IMAGE_API_KEY", "").strip()
    last_error: str | None = None

    if api_url and api_key:
        try:
            img = _generate_via_api(cleaned, (width, height), style=style)
            return img, "External AI API", None
        except Exception as exc:
            last_error = f"External API error: {exc}"
            if not allow_fallback:
                raise ImageGenerationError(f"Image API generation failed: {exc}") from exc

    if use_free_tier and allow_fallback:
        try:
            img = _generate_via_pollinations(cleaned, (width, height), style=style)
            return img, "Free AI (Pollinations)", last_error
        except Exception as exc:
            free_err = f"Free tier error: {exc}"
            last_error = f"{last_error} | {free_err}" if last_error else free_err

    if not allow_fallback:
        raise ImageGenerationError(last_error or "Image API is not configured.")

    return (
        generate_placeholder_image(cleaned, (width, height), style=style),
        "Local Preview",
        last_error,
    )


def generate_image(
    prompt: str,
    size: tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
    allow_fallback: bool = True,
) -> Image.Image:
    """Backward-compatible wrapper used by tests/test_generator.py."""
    img, _, _ = generate_image_with_source(
        prompt=prompt,
        size=size,
        style=style,
        allow_fallback=allow_fallback,
        use_free_tier=False,
    )
    return img
