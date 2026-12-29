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
        width = draw.textbbox((0, 0), candidate, font=font)[2] - draw.textbbox((0, 0), candidate, font=font)[0]
        if width <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word

    lines.append(current)

    # Guard against any single long token exceeding max_width
    final_lines: list[str] = []
    for line in lines:
        line_w = draw.textbbox((0, 0), line, font=font)[2] - draw.textbbox((0, 0), line, font=font)[0]
        if line_w <= max_width:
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

    # Outer frame & subtle inner card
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

    # Subtle geometric accent grid in the background
    step = max(80, min(width, height) // 10)
    grid_color = palette["panel"]
    for gx in range(inner_left + step, inner_right, step):
        draw.line([(gx, inner_top), (gx, inner_bottom)], fill=grid_color, width=1)
    for gy in range(inner_top + step, inner_bottom, step):
        draw.line([(inner_left, gy), (inner_right, gy)], fill=grid_color, width=1)

    # Top accent bar
    bar_h = max(10, height // 120)
    draw.rectangle(
        [inner_left, inner_top, inner_left + int(content_width * 0.28), inner_top + bar_h],
        fill=palette["highlight"],
    )

    title_font = _load_font(max(26, min(width, height) // 22), bold=True)
    meta_font = _load_font(max(18, min(width, height) // 36), bold=False)
    body_font = _load_font(max(22, min(width, height) // 30), bold=False)
    footer_font = _load_font(max
