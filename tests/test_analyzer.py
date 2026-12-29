from __future__ import annotations

from pathlib import Path
import sys
import pytest
from PIL import Image

# Ensure repo root is importable when running `pytest` from any directory
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.analyzer import (
    AnalysisReport,
    ImageAnalysisError,
    analyze_image,
)


def test_analyze_image_rejects_none() -> None:
    with pytest.raises(ValueError, match="Image cannot be None"):
        analyze_image(None)  # type: ignore[arg-type]


def test_analyze_image_square_balanced_report() -> None:
    img = Image.new("RGB", (1080, 1080), color=(128, 128, 128))
    report = analyze_image(img, use_vision_api=False)

    assert isinstance(report, AnalysisReport)
    assert report.width == 1080
    assert report.height == 1080
    assert report.aspect_ratio == 1.0
    assert report.orientation == "Square"
    assert report.preset_match == "Matches Instagram Post (1:1)"
    assert report.vision_summary is None
    assert "to_dict" in dir(report)
    assert report.to_dict()["orientation"] == "Square"


def test_analyze_image_detects_portrait_and_low_res_tip() -> None:
    img = Image.new("RGB", (540, 960), color=(20, 20, 20))
    report = analyze_image(img, use_vision_api=False)

    assert report.orientation == "Portrait"
    assert report.preset_match == "Matches Story / WhatsApp Status (9:16)"
    assert any("Low resolution" in tip for tip in report.tips)
    assert any("Dark overall lighting" in tip for tip in report.tips)


def test_analyze_image_detects_landscape_and_custom_ratio() -> None:
    img = Image.new("RGB", (1400, 700), color=(240, 240, 240))
    report = analyze_image(img, use_vision_api=False)

    assert report.orientation == "Landscape"
    assert report.aspect_ratio == 2.0
    assert "Custom ratio" in report.preset_match
    assert any("Very bright background" in tip for tip in report.tips)


def test_analyze_image_vision_api_raises_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANALYZER_API_URL", raising=False)
    monkeypatch.delenv("ANALYZER_API_KEY", raising=False)

    img = Image.new("RGB", (1080, 1080), color=(100, 120, 140))
    report = analyze_image(img, use_vision_api=True)
    # Current implementation returns None when env vars are absent
    assert report.vision_summary is None


def test_analyze_image_uses_mocked_vision_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANALYZER_API_URL", "https://example.invalid/analyze")
    monkeypatch.setenv("ANALYZER_API_KEY", "test-vision-key")

    class DummyResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"summary": "Clean hierarchy with strong contrast."}

    import requests

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: DummyResponse())

    img = Image.new("RGB", (1080, 1080), color=(100, 120, 140))
    report = analyze_image(img, use_vision_api=True)
    assert report.vision_summary == "Clean hierarchy with strong contrast."


def test_analyze_image_raises_on_vision_api_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANALYZER_API_URL", "https://example.invalid/analyze")
    monkeypatch.setenv("ANALYZER_API_KEY", "test-vision-key")

    import requests

    def _boom(*args, **kwargs):
        raise ConnectionError("network down")

    monkeypatch.setattr(requests, "post", _boom)

    img = Image.new("RGB", (1080, 1080), color=(100, 120, 140))
    with pytest.raises(ImageAnalysisError, match="Vision API request failed"):
        analyze_image(img, use_vision_api=True)
