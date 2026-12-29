from __future__ import annotations

import io
import os
from typing import Tuple

from PIL import Image, ImageDraw, ImageFont


class ImageGenerationError(RuntimeError):
    """Raised when an external image generation backend fails."""


def build_styled_prompt(prompt: str, style: str = "Minimal Poster") -> str:
    """Enrich a user prompt with concise framing for campus/social visuals."""
    cleaned = " ".join(prompt.strip().split())
    style_map = {
        "Minimal Poster": "clean composition, balanced negative space, crisp typography-ready layout",
        "Vibrant Social": "high-energy colors, bold contrast, eye-catching social media graphic",
        "Clean Corporate": "modern editorial layout, refined palette, sharp geometric framing",
        "Illustration": "hand-crafted digital illustration, cohesive shading, expressive detail",
    }
    modifier = style_map.get(style, "clean modern visual")
    return f"{cleaned}. Style: {modifier}."


def generate_placeholder_image(
    prompt: str,
    size: Tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
) -> Image.Image:
    """Local fallback renderer so demos and tests work without external API calls."""
    width, height = size
    img = Image.new("RGB", (width, height), color=(24, 34, 52))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    margin = max(24, min(width, height) // 24)
    draw.rectangle(
        [margin, margin, width - margin, height - margin],
        outline=(96, 165, 250),
        width=4,
    )

    header = "FREE CREATIONS • LOCAL PREVIEW"
    styled = build_styled_prompt(prompt, style)
    wrapped_lines = [
        styled[i : i + 54] for i in range(0, min(len(styled), 216), 54)
    ]

    y = height // 2 - 48
    draw.text((margin + 28, y), header, fill=(255, 255, 255), font=font)
    y += 28
    draw.text((margin + 28, y), f"Size: {width}x{height}", fill=(147, 197, 253), font=font)
    y += 28
    for line in wrapped_lines:
        draw.text((margin + 28, y), line, fill=(226, 232, 240), font=font)
        y += 20

    return img


def generate_image(
    prompt: str,
    size: Tuple[int, int] = (1080, 1080),
    style: str = "Minimal Poster",
    allow_fallback: bool = True,
) -> Image.Image:
    """
    Generate an image from a prompt and target (width, height).

    Uses an external API when `IMAGE_API_KEY` and `IMAGE_API_URL` are set;
    otherwise falls back to `generate_placeholder_image` if `allow_fallback` is True.
    """
    if not prompt or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    api_key = os.getenv("IMAGE_API_KEY", "").strip()
    api_url = os.getenv("IMAGE_API_URL", "").strip()

    if not api_key or not api_url:
        if allow_fallback:
            return generate_placeholder_image(prompt=prompt, size=size, style=style)
        raise ImageGenerationError(
            "Missing IMAGE_API_KEY or IMAGE_API_URL in environment."
        )

    try:
        import requests  # Imported lazily so local-only setups stay light
    except ImportError as exc:
        if allow_fallback:
            return generate_placeholder_image(prompt=prompt, size=size, style=style)
        raise ImageGenerationError("Install `requests` to call external APIs.") from exc

    payload = {
        "prompt": build_styled_prompt(prompt, style),
        "width": size[0],
        "height": size[1],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(api_url, json=payload, headers=headers, timeout=45)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "")
        if "image" in content_type:
            return Image.open(io.BytesIO(response.content)).convert("RGB")
        raise ImageGenerationError(
            f"Expected image response, got Content-Type: {content_type or 'unknown'}"
        )
    except Exception as exc:
        if allow_fallback:
            return generate_placeholder_image(prompt=prompt, size=size, style=style)
        raise ImageGenerationError(f"Image generation request failed: {exc}") from exc
