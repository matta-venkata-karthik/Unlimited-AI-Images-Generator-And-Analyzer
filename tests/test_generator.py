from __future__ import annotations

import pytest
from PIL import Image

from src.generator import (
    ImageGenerationError,
    STYLE_PALETTES,
    generate_image,
    generate_placeholder_image,
)


def test_generate_placeholder_image_dimensions_and_mode() -> None:
    size = (1080, 1080)
    img = generate_placeholder_image(
        prompt="Modern tech fest poster for NRI University",
        size=size,
        style="Minimal Poster",
    )
    assert isinstance(img, Image.Image)
    assert img.size == size
    assert img.mode == "RGB"


@pytest.mark.parametrize("style", list(STYLE_PALETTES.keys()))
def test_generate_placeholder_supports_all_styles(style: str) -> None:
    img = generate_placeholder_image(
        prompt="Sample campus event visual",
        size=(1280, 720),
        style=style,
    )
    assert img.size == (1280, 720)
    assert img.mode == "RGB"


def test_generate_image_empty_prompt_raises() -> None:
    with pytest.raises(ValueError, match="Prompt cannot be empty"):
        generate_image(prompt="   ", size=(1080, 1080))


@pytest.mark.parametrize("bad_size", [(0, 1080), (1080, 0), (-500, 500)])
def test_generate_image_invalid_dimensions_raise(bad_size: tuple[int, int]) -> None:
    with pytest.raises(ValueError, match="positive integers"):
        generate_image(prompt="Valid prompt", size=bad_size)


def test_generate_image_fallback_without_api_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IMAGE_API_URL", raising=False)
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)

    img = generate_image(
        prompt="Tech fest poster, blue and gold",
        size=(1240, 1754),
        style="Minimal Poster",
        allow_fallback=True,
    )
    assert isinstance(img, Image.Image)
    assert img.size == (1240, 1754)


def test_generate_image_raises_without_keys_when_fallback_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("IMAGE_API_URL", raising=False)
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)

    with pytest.raises(ImageGenerationError, match="not configured"):
        generate_image(
            prompt="Tech fest poster",
            size=(1080, 1080),
            allow_fallback=False,
        )


def test_generate_image_falls_back_when_api_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMAGE_API_URL", "https://example.invalid/generate")
    monkeypatch.setenv("IMAGE_API_KEY", "dummy-key")

    def _boom(*args, **kwargs):
        raise RuntimeError("Upstream timeout")

    monkeypatch.setattr("src.generator._generate_via_api", _boom)

    img = generate_image(
        prompt="Poster with API failure",
        size=(1080, 1920),
        style="Vibrant Social",
        allow_fallback=True,
    )
    assert img.size == (1080, 1920)
    assert img.mode == "RGB"
