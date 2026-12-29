from __future__ import annotations

import io
from pathlib import Path
import sys
import pytest
from PIL import Image

# Ensure repo root is importable when running `pytest` from any directory
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.generator import (
    ImageGenerationError,
    build_styled_prompt,
    generate_image,
    generate_placeholder_image,
)


def test_build_styled_prompt_normalizes_whitespace_and_style() -> None:
    result = build_styled_prompt("  tech fest   poster  ", style="Vibrant Social")
    assert result.startswith("tech fest poster.")
    assert "high-energy colors" in result


def test_generate_placeholder_image_matches_requested_size() -> None:
    img = generate_placeholder_image(
        prompt="Campus workshop banner",
        size=(1080, 1920),
        style="Minimal Poster",
    )
    assert isinstance(img, Image.Image)
    assert img.size == (1080, 1920)
    assert img.mode == "RGB"


def test_generate_image_rejects_empty_prompt() -> None:
    with pytest.raises(ValueError, match="Prompt cannot be empty"):
        generate_image("   ")


def test_generate_image_falls_back_when_env_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)
    monkeypatch.delenv("IMAGE_API_URL", raising=False)

    img = generate_image(
        prompt="NRI University poster",
        size=(1280, 720),
        allow_fallback=True,
    )
    assert img.size == (1280, 720)


def test_generate_image_raises_without_fallback_when_env_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)
    monkeypatch.delenv("IMAGE_API_URL", raising=False)

    with pytest.raises(ImageGenerationError, match="Missing IMAGE_API_KEY"):
        generate_image(prompt="NRI University poster", allow_fallback=False)


def test_generate_image_uses_mocked_api_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMAGE_API_KEY", "test-key")
    monkeypatch.setenv("IMAGE_API_URL", "https://example.invalid/generate")

    buf = io.BytesIO()
    Image.new("RGB", (640, 480), color=(10, 20, 30)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    class DummyResponse:
        status_code = 200
        headers = {"Content-Type": "image/png"}
        content = png_bytes

        def raise_for_status(self) -> None:
            return None

    import requests

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: DummyResponse())

    img = generate_image(prompt="Poster design", size=(640, 480), allow_fallback=False)
    assert img.size == (640, 480)
    assert img.mode == "RGB"
