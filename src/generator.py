from __future__ import annotations

import base64
import hashlib
import io
import os
import textwrap
from typing import Tuple

import requests
from PIL import Image, ImageDraw, ImageFont

SizeType = Tuple[int, int]

STYLE_PALETTES: dict[str, dict[str, Tuple[int, int, int]]] = {
    "Minimal Poster": {
        "bg": (15, 23, 42),
        "panel": (24, 34, 54),
        "accent": (96, 165, 250),
        "highlight": (250, 204, 21),
        "text": (248, 250, 252),
        "muted": (203, 213, 225),
    },
    "Vibrant Social": {
        "bg": (30, 16, 56),
        "panel": (49, 24, 84),
        "accent": (244, 114, 182),
        "highlight": (56, 189, 248),
        "text": (255, 255, 255),
        "muted": (233, 213, 255),
    },
    "Clean Corporate": {
        "bg": (17, 24, 39),
        "panel": (31, 41, 55),
        "accent": (52, 211, 153),
        "highlight": (147, 197, 253),
        "text": (243, 244, 246),
        "muted": (209, 213, 219),
    },
    "Illustration": {
        "bg": (28, 25, 23),
        "panel": (41, 37, 36),
        "accent": (251, 146, 60),
        "highlight": (253, 224, 71),
        "text": (250, 250, 249),
        "muted": (214, 211, 209),
    },
}


class ImageGenerationError(RuntimeError):
    """Raised when image generation fails and fallback is disabled or unavailable."""


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _text_height(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    bbox = draw.textbbox((0, 0), text, font=font)
    return max(12, bbox[3] - bbox[1])


def _wrap_for_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    words = text.split()
    if not words:
        return []

    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word

    lines.append(current)

    final_lines: list[str] = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            final_lines.append(line)
        else:
            final_lines.extend(textwrap.wrap(line, width=28))
    return final_lines


def generate_placeholder_image(
    prompt: str,
    size: SizeType = (1080, 1080),
    style: str = "Minimal Poster",
) -> Image.Image:
    """Generate a clean, word-wrapped local preview poster when no external API is set."""
    width, height = size
    palette = STYLE_PALETTES.get(style, STYLE_PALETTES["Minimal Poster"])

    img = Image.new("RGB", (width, height), color=palette["bg"])
    draw = ImageDraw.Draw(img)

    margin = max(36, min(width, height) // 18)
    border_w = max(4, min(width, height) // 180)

    draw.rectangle(
        [margin, margin, width - margin, height - margin],
        outline=palette["accent"],
        width=border_w,
    )

    pad = max(28, min(width, height) // 24)
    inner_left = margin + pad
    inner_right = width - margin - pad
    inner_top = margin + pad
    inner_bottom = height - margin - pad
    content_width = max(120, inner_right - inner_left)

    step = max(80, min(width, height) // 10)
    grid_color = palette["panel"]
    for gx in range(inner_left + step, inner_right, step):
        draw.line([(gx, inner_top), (gx, inner_bottom)], fill=grid_color, width=1)
    for gy in range(inner_top + step, inner_bottom, step):
        draw.line([(inner_left, gy), (inner_right, gy)], fill=grid_color, width=1)

    bar_h = max(10, height // 120)
    draw.rectangle(
        [inner_left, inner_top, inner_left + int(content_width * 0.28), inner_top + bar_h],
        fill=palette["highlight"],
    )

    title_font = _load_font(max(26, min(width, height) // 22), bold=True)
    meta_font = _load_font(max(18, min(width, height) // 36), bold=False)
    body_font = _load_font(max(22, min(width, height) // 30), bold=False)
    footer_font = _load_font(max(16, min(width, height) // 44), bold=False)

    y = inner_top + bar_h + max(24, height // 40)
    title_text = "FREE CREATIONS - LOCAL PREVIEW"
    draw.text((inner_left, y), title_text, fill=palette["text"], font=title_font)
    y += _text_height(draw, title_text, title_font) + max(14, height // 90)

    meta_text = f"{width}x{height}  •  Style: {style}"
    draw.text((inner_left, y), meta_text, fill=palette["accent"], font=meta_font)
    y += _text_height(draw, meta_text, meta_font) + max(28, height // 36)

    prompt_lines = _wrap_for_width(draw, prompt.strip(), body_font, content_width - 48)
    line_h = _text_height(draw, "Ag", body_font) + max(10, height // 130)
    max_lines = max(3, (inner_bottom - y - 140) // line_h)
    visible_lines = prompt_lines[:max_lines]
    if len(prompt_lines) > max_lines and visible_lines:
        visible_lines[-1] = visible_lines[-1].rstrip(".") + "..."

    box_h = len(visible_lines) * line_h + 48
    draw.rounded_rectangle(
        [inner_left, y, inner_right, y + box_h],
        radius=max(12, min(width, height) // 60),
        fill=palette["panel"],
        outline=palette["accent"],
        width=2,
    )

    py = y + 24
    for line in visible_lines:
        draw.text((inner_left + 24, py), line, fill=palette["muted"], font=body_font)
        py += line_h

    digest = hashlib.sha256(f"{prompt}|{width}x{height}|{style}".encode("utf-8")).hexdigest()[:8]
    footer_text = f"Seed #{digest}  •  Add IMAGE_API_KEY & IMAGE_API_URL in Secrets for external AI output"
    footer_lines = _wrap_for_width(draw, footer_text, footer_font, content_width)
    fy = inner_bottom - (len(footer_lines) * (_text_height(draw, "Ag", footer_font) + 8))
    for line in footer_lines:
        draw.text((inner_left, fy), line, fill=palette["highlight"], font=footer_font)
        fy += _text_height(draw, "Ag", footer_font) + 8

    return img.convert("RGB")


def _generate_via_api(
    prompt: str,
    size: SizeType,
    style: str,
    api_url: str,
    api_key: str,
    timeout: float = 45.0,
) -> Image.Image:
    width, height = size
    payload = {
        "prompt": f"{prompt} (style: {style})",
        "size": f"{width}x{height}",
        "n": 1,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    response = requests.post(api_url, json=payload, headers=headers, timeout=timeout)
    response.raise_for_status()
    data = response.json()

    items = data.get("data") or []
    if not items:
        raise ImageGenerationError("Image API returned no image items.")

    first = items[0]
    if "b64_json" in first and first["b64_json"]:
        raw = base64.b64decode(first["b64_json"])
        return Image.open(io.BytesIO(raw)).convert("RGB")

    if "url" in first and first["url"]:
        img_resp = requests.get(first["url"], timeout=timeout)
        img_resp.raise_for_status()
        return Image.open(io.BytesIO(img_resp.content)).convert("RGB")

    raise ImageGenerationError("Image API response lacked both 'b64_json' and 'url'.")


def generate_image(
    prompt: str,
    size: SizeType = (1080, 1080),
    style: str = "Minimal Poster",
    allow_fallback: bool = True,
) -> Image.Image:
    """Generate an image via configured API or fall back to the local preview renderer."""
    cleaned = (prompt or "").strip()
    if not cleaned:
        raise ValueError("Prompt cannot be empty.")

    width, height = size
    if width <= 0 or height <= 0:
        raise ValueError("Image dimensions must be positive integers.")

    api_url = os.getenv("IMAGE_API_URL", "").strip()
    api_key = os.getenv("IMAGE_API_KEY", "").strip()

    if api_url and api_key:
        try:
            return _generate_via_api(cleaned, (width, height), style, api_url, api_key)
        except Exception as exc:
            if not allow_fallback:
                raise ImageGenerationError(f"Image API generation failed: {exc}") from exc
            return generate_placeholder_image(cleaned, (width, height), style=style)

    if not allow_fallback:
        raise ImageGenerationError("IMAGE_API_URL and IMAGE_API_KEY are not configured.")

    return generate_placeholder_image(cleaned, (width, height), style=style)
