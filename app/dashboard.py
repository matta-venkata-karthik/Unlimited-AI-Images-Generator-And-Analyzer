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

# Ensure repository root is importable on Streamlit Community Cloud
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
except Exception:
    _gen_mod = None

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
    draw.rectangle([pad, pad, width - pad, height - pad], outline=palette["border"], width=3)

    font = ImageFont.load_default()
    lines = textwrap.wrap(prompt.strip() or "Preview", width=40)[:6]
    y = pad + 32
    draw.text((pad + 24, y), f"FREE CREATIONS - {style}", fill=palette["accent"], font=font)
    y += 28
    for line in lines:
        draw.text((pad + 24, y), line, fill=palette["text"], font=font)
        y += 22

    seed = hashlib.sha256(f"{prompt}|{width}x{height}|{style}".encode("utf-8")).hexdigest()[:8]
    draw.text(
        (pad + 24, height - pad - 28),
        f"Seed #{seed} - Shim preview",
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
        img = _gen_image(prompt=prompt, size=size, style=style, allow_fallback=allow_fallback)
        return (
            img,
            "Local Preview (legacy)",
            "Push updated src/generator.py for tiered AI generation.",
        )
    if callable(_gen_placeholder):
        img = _gen_placeholder(prompt=prompt, size=size, style=style)
        return (
            img,
            "Local Preview (placeholder)",
            "Push updated src/generator.py for tiered AI generation.",
        )
    if not allow_fallback:
        raise ImportError("src.generator is missing generator functions.")
    return (
        _fallback_preview(prompt, size=size, style=style),
        "Local Preview (shim)",
        "src/generator.py on the deployed branch is out of sync.",
    )


PRESETS: dict[str, tuple[int, int]] = {
    "Instagram Post (1080x1080)": (1080, 1080),
    "YouTube / Slide Thumbnail (1280x720)": (1280, 720),
    "A4 Poster (1240x1754)": (1240, 1754),
    "Story / Reel (1080x1920)": (1080, 1920),
}

STYLES: list[str] = list(STYLE_PALETTES.keys())


def _hydrate_secrets_to_env() -> None:
    """Copy Streamlit secrets into os.environ when present."""
    for key in (
        "IMAGE_API_URL",
        "IMAGE_API_KEY",
        "IMAGE_MODEL",
        "ANALYZER_API_URL",
        "ANALYZER_API_KEY",
        "COOLDOWN_SECONDS",
    ):
        if key not in os.environ:
            try:
                if key in st.secrets:
                    os.environ[key] = str(st.secrets[key])
            except Exception:
                pass


def _image_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _analyze_image_locally(img: Image.Image) -> dict[str, Any]:
    rgb = img.convert("RGB")
    width, height = rgb.size
    ratio = width / max(height, 1)

    if abs(ratio - 1.0) < 0.08:
        orientation = "Square"
    elif ratio > 1.0:
        orientation = "Landscape"
    else:
        orientation = "Portrait"

    gray = ImageOps.grayscale(rgb)
    stat_gray = ImageStat.Stat(gray)
    brightness_pct = round((stat_gray.mean[0] / 255.0) * 100, 1)
    contrast_pct = round((stat_gray.stddev[0] / 128.0) * 100, 1)

    thumb = rgb.resize((64, 64), Image.Resampling.BILINEAR)
    pixels = list(thumb.getdata())
    avg_r = sum(p[0] for p in pixels) // len(pixels)
    avg_g = sum(p[1] for p in pixels) // len(pixels)
    avg_b = sum(p[2] for p in pixels) // len(pixels)
    dominant_hex = f"#{avg_r:02X}{avg_g:02X}{avg_b:02X}"

    tips: list[str] = []
    if min(width, height) < 720:
        tips.append("Resolution is below 720p on the shortest edge; consider upscaling for posters.")
    if brightness_pct < 25:
        tips.append("Image is quite dark; use bright accent text or light badges for readability.")
    elif brightness_pct > 82:
        tips.append("Image is very bright; dark typography will have stronger contrast.")
    if contrast_pct < 25:
        tips.append("Low tonal contrast; add a subtle card backing behind headlines.")
    if not tips:
        tips.append("Balanced resolution, brightness, and contrast for social or campus poster use.")

    closest_preset = min(
        PRESETS.items(),
        key=lambda item: abs((item[1][0] / item[1][1]) - ratio),
    )[0]
