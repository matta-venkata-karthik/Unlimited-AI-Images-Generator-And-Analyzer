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

# Ensure repository root is importable before importing from src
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
    _gen_import_error = str(exc)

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
        tips.append(
            "Resolution is below 720p on the shortest edge; consider upscaling for posters."
        )
    if brightness_pct < 25:
        tips.append(
            "Image is quite dark; use bright accent text or light badges for readability."
        )
    elif brightness_pct > 82:
        tips.append(
            "Image is very bright; dark typography will have stronger contrast."
        )
    if contrast_pct < 25:
        tips.append(
            "Low tonal contrast; add a subtle card backing behind headlines."
        )
    if not tips:
        tips.append(
            "Balanced resolution, brightness, and contrast for social or campus poster use."
        )

    closest_preset = min(
        PRESETS.items(),
        key=lambda item: abs((item[1][0] / item[1][1]) - ratio),
    )[0]

    return {
        "dimensions": f"{width}x{height}",
        "aspect_ratio": f"{ratio:.2f}:1",
        "orientation": orientation,
        "closest_preset": closest_preset,
        "brightness_pct": brightness_pct,
        "contrast_pct": contrast_pct,
        "dominant_hex": dominant_hex,
        "tips": tips,
    }


def _init_state() -> None:
    defaults: dict[str, Any] = {
        "generated_image": None,
        "generated_source": "Local Preview",
        "generated_note": None,
        "session_count": 0,
        "last_gen_ts": 0.0,
        "prompt_cache": {},
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def main() -> None:
    st.set_page_config(
        page_title="Free Creations: AI Image Studio",
        page_icon="🎨",
        layout="wide",
    )
    _hydrate_secrets_to_env()
    _init_state()

    has_external_api = bool(
        os.getenv("IMAGE_API_URL", "").strip()
        and os.getenv("IMAGE_API_KEY", "").strip()
    )
    cooldown_sec = float(os.getenv("COOLDOWN_SECONDS", "1.0") or "1.0")

    with st.sidebar:
        st.markdown("## 🎨 Free Creations")
        st.caption("AI Image Generator & Analyzer - CSD 3rd Year")
        st.divider()
        st.caption("Generation Quota")
        st.markdown("# ∞ Unlimited")
        st.write(f"Images generated this session: {st.session_state.session_count}")

        mode_msg = (
            "External API configured (with free/local fallback). Image analysis is free."
            if has_external_api
            else "Free tier + local preview active (no quota cap). Image analysis is free."
        )
        st.info(mode_msg)

        if not callable(_gen_with_source):
            st.warning(
                "Legacy or out-of-sync src/generator.py detected; compat shim active."
            )

        use_free_tier = st.checkbox(
            "Try free no-key AI tier first",
            value=True,
            help="Attempts Pollinations when no API key is set (or if external API fails), then falls back to local preview.",
        )
        allow_fallback = st.checkbox(
            "Allow local preview fallback",
            value=True,
            help="Disable only when debugging API errors directly.",
        )

    st.title("Free Creations: AI Image Studio")
    st.caption(
        "Create unlimited campus posters & social visuals, then check resolution, "
        "brightness, contrast, and layout - all in one place."
    )

    tab_gen, tab_analyze = st.tabs(["✨ Generate Image", "🔍 Analyze Image"])

    with tab_gen:
        col_form, col_preview = st.columns([1.15, 1.0], gap="large")

        with col_form:
            prompt = st.text_area(
                "Describe your image or poster",
                value="generate a cat",
                height=130,
                placeholder="e.g., Minimalist tech fest poster with navy and gold accents",
            )
            preset_label = st.selectbox("Choose Format Preset", list(PRESETS.keys()))
            style_label = st.selectbox("Visual Style", STYLES)

            btn_col, clear_col = st.columns([3, 1])
            with btn_col:
                generate_clicked = st.button(
                    "Generate Image", type="primary", width="stretch"
                )
            with clear_col:
                if st.button("Clear Cache", width="stretch"):
                    st.session_state.prompt_cache.clear()
                    st.session_state.generated_image = None
                    st.session_state.generated_note = None
                    st.rerun()

            if generate_clicked:
                cleaned = prompt.strip()
                if not cleaned:
                    st.error("Please enter a prompt before generating.")
                else:
                    now = time.monotonic()
                    elapsed = now - float(st.session_state.last_gen_ts)
                    if elapsed < cooldown_sec:
                        st.warning(
                            f"Please wait {cooldown_sec - elapsed:.1f}s before the next request."
                        )
                    else:
                        size = PRESETS[preset_label]
                        cache_key = (
                            cleaned,
                            size,
                            style_label,
                            use_free_tier,
                            allow_fallback,
                        )

                        if cache_key in st.session_state.prompt_cache:
                            img, source_label, note = st.session_state.prompt_cache[
                                cache_key
                            ]
                            st.session_state.generated_image = img
                            st.session_state.generated_source = (
                                f"{source_label} (cached)"
                            )
                            st.session_state.generated_note = note
                        else:
                            with st.spinner("Generating image..."):
                                try:
                                    img, source_label, note = generate_image_with_source(
                                        prompt=cleaned,
                                        size=size,
                                        style=style_label,
                                        allow_fallback=allow_fallback,
                                        use_free_tier=use_free_tier,
                                    )
                                    st.session_state.prompt_cache[cache_key] = (
                                        img,
                                        source_label,
                                        note,
                                    )
                                    st.session_state.generated_image = img
                                    st.session_state.generated_source = source_label
                                    st.session_state.generated_note = note
                                    st.session_state.session_count += 1
                                    st.session_state.last_gen_ts = time.monotonic()
                                except Exception as exc:
                                    st.error(f"Generation failed: {exc}")

        with col_preview:
            st.subheader("Preview & Export")
            img_out: Image.Image | None = st.session_state.generated_image
            if img_out is None:
                st.info("Your generated image will appear here.")
            else:
                st.image(img_out, width="stretch")
                st.caption(f"Source: {st.session_state.generated_source}")
                if st.session_state.generated_note:
                    st.warning(st.session_state.generated_note)

                safe_slug = "".join(
                    c if c.isalnum() else "_" for c in prompt.strip().lower()
                ).strip("_")
                filename = f"{safe_slug or 'free_creations'}.png"
                st.download_button(
                    label="Download PNG",
                    data=_image_to_png_bytes(img_out),
                    file_name=filename,
                    mime="image/png",
                    width="stretch",
                )

    with tab_analyze:
        st.subheader("Zero-Cost Local Image Breakdown")
        uploaded = st.file_uploader(
            "Upload an image (PNG, JPG, WEBP)",
            type=["png", "jpg", "jpeg", "webp"],
        )
        target_img: Image.Image | None = None
        if uploaded is not None:
            target_img = Image.open(uploaded)
        elif st.session_state.generated_image is not None:
            if st.checkbox("Analyze latest generated image", value=True):
                target_img = st.session_state.generated_image

        if target_img is None:
            st.info("Upload an image or generate one first to inspect its metrics.")
        else:
            left, right = st.columns([1.0, 1.2], gap="large")
            with left:
                st.image(target_img, width="stretch")
            with right:
                metrics = _analyze_image_locally(target_img)
                m1, m2, m3 = st.columns(3)
                m1.metric("Dimensions", str(metrics["dimensions"]))
                m2.metric("Brightness", f"{metrics['brightness_pct']}%")
                m3.metric("Contrast", f"{metrics['contrast_pct']}%")

                st.write(
                    f"**Orientation:** {metrics['orientation']} ({metrics['aspect_ratio']})"
                )
                st.write(f"**Closest Preset:** {metrics['closest_preset']}")
                st.write(f"**Average Color:** `{metrics['dominant_hex']}`")

                st.markdown("**Layout & Quality Tips**")
                for tip in metrics["tips"]:
                    st.write(f"- {tip}")


if __name__ == "__main__":
    main()
