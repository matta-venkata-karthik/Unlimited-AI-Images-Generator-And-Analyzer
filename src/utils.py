from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Tuple, Union

from PIL import Image, ImageOps


def compute_prompt_hash(prompt: str, size: Tuple[int, int], style: str) -> str:
    """Return a short deterministic SHA-256 digest for caching/deduplication."""
    payload = f"{prompt.strip().lower()}|{size[0]}x{size[1]}|{style.strip().lower()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def compute_image_hash(img: Image.Image) -> str:
    """Return a short SHA-256 digest of an image's RGB bytes."""
    raw = img.convert("RGB").tobytes()
    return hashlib.sha256(raw).hexdigest()[:16]


def load_image_safe(source: Union[str, Path, io.BytesIO, bytes]) -> Image.Image:
    """Load an image from a path or bytes-like object without leaving handles open."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        with Image.open(path) as im:
            im.load()
            return im.copy()
    if isinstance(source, bytes):
        with Image.open(io.BytesIO(source)) as im:
            im.load()
            return im.copy()
    with Image.open(source) as im:
        im.load()
        return im.copy()


def fit_to_canvas(
    img: Image.Image,
    target_size: Tuple[int, int],
    bg_color: Tuple[int, int, int] = (24, 34, 52),
) -> Image.Image:
    """Pad an image onto `target_size` while preserving its aspect ratio."""
    width, height = target_size
    if width <= 0 or height <= 0:
        raise ValueError("Target size dimensions must be positive.")
    rgb = img.convert("RGB")
    return ImageOps.pad(rgb, (width, height), color=bg_color, centering=(0.5, 0.5))


def image_to_bytes(
    img: Image.Image,
    fmt: str = "PNG",
    quality: int = 90,
) -> bytes:
    """Serialize a PIL Image into encoded bytes for Streamlit downloads or APIs."""
    normalized_fmt = fmt.upper()
    buf = io.BytesIO()
    rgb = img.convert("RGB") if normalized_fmt in {"JPEG", "JPG"} else img
    save_kwargs = {"format": "JPEG" if normalized_fmt == "JPG" else normalized_fmt}
    if save_kwargs["format"] in {"JPEG", "WEBP"}:
        save_kwargs["quality"] = quality
    rgb.save(buf, **save_kwargs)
    return buf.getvalue()


def sanitize_filename(name: str, fallback: str = "free_creations_output") -> str:
    """Create a filesystem-safe stem for exported assets."""
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in name.strip())
    cleaned = cleaned.strip("_")
    return cleaned[:60] if cleaned else fallback
