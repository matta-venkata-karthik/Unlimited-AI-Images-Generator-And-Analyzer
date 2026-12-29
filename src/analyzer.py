from __future__ import annotations

import io
import os
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageStat


class ImageAnalysisError(RuntimeError):
    """Raised when an external vision analysis backend fails."""


@dataclass
class AnalysisReport:
    width: int
    height: int
    aspect_ratio: float
    orientation: str
    format: str
    mode: str
    brightness: float
    contrast: float
    dominant_rgb: Tuple[int, int, int]
    preset_match: str
    tips: List[str]
    vision_summary: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _classify_preset(width: int, height: int) -> str:
    if height <= 0:
        return "Unknown"
    ratio = width / height
    presets = [
        ("Instagram Post (1:1)", 1.0),
        ("Story / WhatsApp Status (9:16)", 9 / 16),
        ("Campus Poster A4 (~1:1.41)", 1 / 1.414),
        ("Thumbnail / Slide (16:9)", 16 / 9),
    ]
    best_name, best_ratio = min(presets, key=lambda item: abs(ratio - item[1]))
    if abs(ratio - best_ratio) <= 0.12:
        return f"Matches {best_name}"
    return f"Custom ratio ({ratio:.2f}:1)"


def _dominant_rgb(rgb_img: Image.Image) -> Tuple[int, int, int]:
    small = rgb_img.resize((64, 64))
    palette_img = small.convert("P", palette=Image.ADAPTIVE, colors=1)
    palette = palette_img.getpalette() or []
    if len(palette) >= 3:
        return (palette[0], palette[1], palette[2])
    means = ImageStat.Stat(small).mean
    return tuple(int(round(v)) for v in means[:3])


def _build_tips(
    width: int,
    height: int,
    brightness: float,
    contrast: float,
    preset_match: str,
) -> List[str]:
    tips: List[str] = []

    if min(width, height) < 800:
        tips.append(
            "Low resolution (<800px on shortest side): upscale or export at 1080px+ for crisp posters."
        )
    if brightness < 55:
        tips.append(
            "Dark overall lighting: raise brightness or use light/neon typography so text stays readable."
        )
    elif brightness > 225:
        tips.append(
            "Very bright background: add a subtle dark scrim or bold border behind headlines."
        )
    if contrast < 35:
        tips.append(
            "Low contrast: increase separation between foreground subjects and background layers."
        )
    if "Custom ratio" in preset_match:
        tips.append(
            f"Non-standard framing ({preset_match}): crop or pad to a preset before posting."
        )
    if not tips:
        tips.append(
            "Resolution, contrast, and brightness look well balanced for campus and social sharing."
        )
    return tips


def _call_vision_api(img: Image.Image) -> Optional[str]:
    """Optional external vision critique hook when ANALYZER_API_URL & KEY are set."""
    api_url = os.getenv("ANALYZER_API_URL", "").strip()
    api_key = os.getenv("ANALYZER_API_KEY", "").strip()
    if not api_url or not api_key:
        return None

    try:
        import requests
    except ImportError as exc:
        raise ImageAnalysisError("Install `requests` to enable vision API analysis.") from exc

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=85)
    files = {"file": ("image.jpg", buf.getvalue(), "image/jpeg")}
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        response = requests.post(api_url, files=files, headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()
        return data.get("summary") or data.get("analysis") or str(data)
    except Exception as exc:
        raise ImageAnalysisError(f"Vision API request failed: {exc}") from exc


def analyze_image(
    img: Image.Image,
    use_vision_api: bool = False,
) -> AnalysisReport:
    """
    Analyze a PIL Image for dimensions, aspect ratio, exposure, palette, and layout tips.
    Optionally attaches a vision-model summary if `use_vision_api=True` and env vars are set.
    """
    if img is None:
        raise ValueError("Image cannot be None.")

    width, height = img.size
    ratio = round(width / height, 2) if height else 0.0

    if width > height:
        orientation = "Landscape"
    elif height > width:
        orientation = "Portrait"
    else:
        orientation = "Square"

    rgb_img = img.convert("RGB")
    stat = ImageStat.Stat(rgb_img)
    brightness = round(sum(stat.mean) / 3, 1)
    contrast = round(sum(stat.stddev) / 3, 1)
    dominant = _dominant_rgb(rgb_img)
    preset_match = _classify_preset(width, height)
    tips = _build_tips(width, height, brightness, contrast, preset_match)

    vision_summary: Optional[str] = None
    if use_vision_api:
        vision_summary = _call_vision_api(img)

    return AnalysisReport(
        width=width,
        height=height,
        aspect_ratio=ratio,
        orientation=orientation,
        format=img.format or "Uploaded Image",
        mode=img.mode,
        brightness=brightness,
        contrast=contrast,
        dominant_rgb=dominant,
        preset_match=preset_match,
        tips=tips,
        vision_summary=vision_summary,
    )
