from __future__ import annotations

import hashlib
import importlib
import io
import os
import sys
import textwrap
import time
from pathlib import Path
from typing import Any

import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

_DEFAULT_PALETTES: dict[str, dict[str, str]] = {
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

try:
    _gen_mod = importlib.import_module("src.generator")
    _gen_import_error: str | None = None
except Exception as exc:
    _gen_mod = None
    _gen_import_error = f"{type(exc).__name__}: {exc}"

STYLE_PALETTES: dict[str, dict[str, str]] = (
    getattr(_gen_mod, "STYLE_PALETTES", None) or _DEFAULT_PALETTES
)
_gen_with_source = getattr(_gen_mod, "generate_image_with_source", None)
_gen_image = getattr(_gen_mod, "generate_image", None)
_gen_placeholder = getattr(_gen_mod, "generate_placeholder_image", None)


def _fallback_preview(
    prompt: str,
    size: tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
) -> Image.Image:
    width, height = size
    palette = STYLE_PALETTES.get(style, _DEFAULT_PALETTES["Minimal Poster"])
    img = Image.new("RGB", (width, height), palette["bg"])
    draw = ImageDraw.Draw(img)

    pad = max(28, int(min(width, height) * 0.06))
    draw.rectangle(
        [pad, pad, width - pad, height - pad],
        outline=palette["border"],
        width=3,
    )

    font = ImageFont.load_default()
    lines = textwrap.wrap(prompt.strip() or "Preview", width=40)[:6]
    y = pad + 32
    draw.text(
        (pad + 24, y),
        f"FREE CREATIONS - {style}",
        fill=palette["accent"],
        font=font,
    )
    y += 28
    for line in lines:
        draw.text((pad + 24, y), line, fill=palette["text"], font=font)
        y += 22

    seed = hashlib.sha256(
        f"{prompt}|{width}x{height}|{style}".encode("utf-8")
    ).hexdigest()[:8]
    draw.text(
        (pad + 24, height - pad - 28),
        f"Seed #{seed} - Compat preview",
        fill=palette["muted"],
        font=font,
    )
    return img


def generate_image_with_source(
    prompt: str,
    size: tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
    allow_fallback: bool = True,
    use_free_tier: bool = True,
) -> tuple[Image.Image, str, str | None]:
    if callable(_gen_with_source):
        return _gen_with_source(
            prompt=prompt,
            size=size,
            style=style,
            allow_fallback=allow_fallback,
            use_free_tier=use_free_tier,
        )
    if callable(_gen_image):
        img = _gen_image(
            prompt=prompt,
            size=size,
            style=style,
            allow_fallback=allow_fallback,
        )
        return (
            img,
            "Local Preview (legacy)",
            "Push updated src/generator.py with generate_image_with_source and reboot.",
        )
    if callable(_gen_placeholder):
        img = _gen_placeholder(prompt=prompt, size=size, style=style)
        return (
            img,
            "Local Preview (placeholder)",
            "Push updated src/generator.py with generate_image_with_source and reboot.",
        )
    if not allow_fallback:
        raise ImportError(
            _gen_import_error or "src.generator is missing generator functions."
        )
    return (
        _fallback_preview(prompt, size=size, style=style),
        "Local Preview (compat shim)",
        "src/generator.py is missing or out of sync; push the updated file and reboot.",
    )


PRESETS: dict
