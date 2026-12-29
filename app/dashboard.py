from __future__ import annotations

import os
import sys
from pathlib import Path

import streamlit as st
from PIL import Image

# Ensure repo root is on sys.path for Streamlit Community Cloud imports
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.analyzer import ImageAnalysisError, analyze_image
from src.generator import ImageGenerationError, generate_image
from src.rate_limiter import SessionRateLimiter
from src.utils import compute_prompt_hash, image_to_bytes, sanitize_filename

# Page config
st.set_page_config(
    page_title="Free Creations | AI Image Generator & Analyzer",
    page_icon="🎨",
    layout="wide",
)

# Hydrate Streamlit secrets into os.environ if present (no-op locally if absent)
for key in (
    "IMAGE_API_KEY",
    "IMAGE_API_URL",
    "ANALYZER_API_KEY",
    "ANALYZER_API_URL",
    "MAX_SESSION_CREDITS",
    "COOLDOWN_SECONDS",
    "UNLIMITED_MODE",
):
    if key not in os.environ:
        try:
            if key in st.secrets:
                os.environ[key] = str(st.secrets[key])
        except Exception:
            pass

UNLIMITED_MODE = os.getenv("UNLIMITED_MODE", "true").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
MAX_CREDITS = int(os.getenv("MAX_SESSION_CREDITS", "10"))
COOLDOWN_SECONDS = float(os.getenv("COOLDOWN_SECONDS", "1.0"))

if "unlimited_mode" not in st.session_state:
    st.session_state.unlimited_mode = UNLIMITED_MODE
if "rate_limiter" not in st.session_state:
    st.session_state.rate_limiter = SessionRateLimiter(
        max_credits=MAX_CREDITS,
        cooldown_seconds=COOLDOWN_SECONDS,
    )
if "generated_image" not in st.session_state:
    st.session_state.generated_image = None
if "last_prompt" not in st.session_state:
    st.session_state.last_prompt = "free_creations_output"
if "prompt_cache" not in st.session_state:
    st.session_state.prompt_cache = {}
if "generations_count" not in st.session_state:
    st.session_state.generations_count = 0

SIZE_PRESETS = {
    "Instagram Post (1080×1080)": (1080, 1080),
    "Instagram Story / WhatsApp Status (1080×1920)": (1080, 1920),
    "Campus Event Poster A4-ratio (1240×1754)": (1240, 1754),
    "YouTube / Slide Thumbnail (1280×720)": (1280, 720),
}

limiter: SessionRateLimiter = st.session_state.rate_limiter
status = limiter.status("guest")
has_external_gen_api = bool(
    os.getenv("IMAGE_API_KEY", "").strip() and os.getenv("IMAGE_API_URL", "").strip()
)

# Sidebar
with st.sidebar:
    st.title("🎨 Free Creations")
    st.caption("AI Image Generator & Analyzer • CSD 3rd Year")
    st.divider()

    st.session_state.unlimited_mode = st.toggle(
        "Unlimited Mode",
        value=st.session_state.unlimited_mode,
        help="Removes session credit caps so generation stays unlimited during demos.",
    )

    if st.session_state.unlimited_mode:
        st.metric("Generation Quota", "∞ Unlimited")
        st.caption(f"Images generated this session: {st.session_state.generations_count}")
        backend_label = (
            "External API (subject to provider rate limits)"
            if has_external_gen_api
            else "Local Preview (no quota cap)"
        )
        st.info(f"Unlimited tier active • {backend_label}. Analysis is always free.")
    else:
        st.metric("Session Credits Left", f"{status.remaining} / {status.max_credits}")
        st.progress(status.remaining / status.max_credits)
        st.info("Fair-use demo tier: each new generation uses 1 credit. Image analysis is free.")
        if status.seconds_until_ready > 0:
            st.caption(f"Cooldown: {status.seconds_until_ready:.1f}s remaining")
        if st.button("Reset Demo Credits", use_container_width=True):
            limiter.reset("guest")
            st.rerun()

# Main Header
st.title("Free Creations: AI Image Studio")
st.write(
    "Create unlimited campus posters & social visuals, then check resolution, brightness, "
    "contrast, and layout—all in one place."
)

tab_gen, tab_analyze = st.tabs(["✨ Generate Image", "🔍 Analyze Image"])

# --- TAB 1: GENERATE ---
with tab_gen:
    col1, col2 = st.columns([1, 1], gap="large")

    with col1:
        prompt = st.text_area(
            "Describe your image or poster",
            placeholder="e.g., Modern tech fest poster for NRI University, blue and gold theme, minimal geometric background",
            height=130,
        )
        preset_name = st.selectbox("Choose Format Preset", list(SIZE_PRESETS.keys()))
        style_tag = st.selectbox(
            "Visual Style",
            ["Minimal Poster", "Vibrant Social", "Clean Corporate", "Illustration"],
        )

        button_label = (
            "Generate Image (Unlimited)"
            if st.session_state.unlimited_mode
            else "Generate Image (1 Credit)"
        )
        is_disabled = (not st.session_state.unlimited_mode) and (status.remaining <= 0)

        generate_clicked = st.button(
            button_label,
            type="primary",
            use_container_width=True,
            disabled=is_disabled,
        )

        if generate_clicked:
            cleaned_prompt = prompt.strip()
            if not cleaned_prompt:
                st.warning("Please enter a prompt first.")
            else:
                size = SIZE_PRESETS[preset_name]
                cache_key = compute_prompt_hash(cleaned_prompt, size, style_tag)

                if cache_key in st.session_state.prompt_cache:
                    st.session_state.generated_image = st.session_state.prompt_cache[cache_key]
                    st.session_state.last_prompt = sanitize_filename(cleaned_prompt)
                    st.info("Loaded from session cache.")
                    st.rerun()
                else:
                    can_proceed = True
                    if not st.session_state.unlimited_mode:
                        allowed, reason = limiter.try_consume("guest", cost=1)
                        if not allowed:
                            st.warning(reason)
                            can_proceed = False
                    elif status.seconds_until_ready > 0:
                        st.warning(
                            f"Burst guard: wait {status.seconds_until_ready:.1f}s before another request."
                        )
                        can_proceed = False
                    else:
                        # Record timestamp for burst guard without capping total credits
                        limiter._last_action_ts["guest"] = __import__("time").monotonic()

                    if can_proceed:
                        with st.spinner("Generating your visual..."):
                            try:
                                img = generate_image(
                                    prompt=cleaned_prompt,
                                    size=size,
                                    style=style_tag,
                                    allow_fallback=True,
                                )
                                st.session_state.prompt_cache[cache_key] = img
                                st.session_state.generated_image = img
                                st.session_state.last_prompt = sanitize_filename(cleaned_prompt)
                                st.session_state.generations_count += 1
                                st.rerun()
                            except (ValueError, ImageGenerationError) as exc:
                                if not st.session_state.unlimited_mode:
                                    limiter.refund("guest", amount=1)
                                st.error(str(exc))

    with col2:
        st.subheader("Preview & Export")
        if st.session_state.generated_image is not None:
            img = st.session_state.generated_image
            st.image(img, use_container_width=True)
            st.download_button(
                label="Download PNG",
                data=image_to_bytes(img, "PNG"),
                file_name=f"{st.session_state.last_prompt}.png",
                mime="image/png",
                use_container_width=True,
            )
        else:
            st.info("Your generated image will appear here.")

# --- TAB 2: ANALYZE ---
with tab_analyze:
    uploaded_file = st.file_uploader(
        "Upload an image or poster to analyze",
        type=["png", "jpg", "jpeg", "webp"],
    )
    use_vision = st.checkbox(
        "Include Vision API critique (if configured in Secrets)",
        value=False,
    )

    if uploaded_file is not None:
        a_col1, a_col2 = st.columns([1, 1], gap="large")
        uploaded_img = Image.open(uploaded_file)

        with a_col1:
            st.image(uploaded_img, caption="Uploaded Image", use_container_width=True)

        with a_col2:
            st.subheader("Quality & Layout Report")
            try:
                report = analyze_image(uploaded_img, use_vision_api=use_vision)
            except (ValueError, ImageAnalysisError) as exc:
                st.error(str(exc))
                st.stop()

            m1, m2, m3 = st.columns(3)
            m1.metric("Dimensions", f"{report.width} × {report.height}")
            m2.metric("Aspect Ratio", report.aspect_ratio)
            m3.metric("Orientation", report.orientation)

            m4, m5, m6 = st.columns(3)
            m4.metric("Brightness", f"{report.brightness} / 255")
            m5.metric("Contrast", report.contrast)
            m6.metric("Format", report.format)

            r, g, b = report.dominant_rgb
            st.caption(f"Preset Match: {report.preset_match} • Dominant RGB: ({r}, {g}, {b})")

            st.markdown("**Actionable Feedback**")
            for tip in report.tips:
                st.write(f"- {tip}")

            if report.vision_summary:
                st.markdown("**Vision API Summary**")
                st.write(report.vision_summary)
    else:
        st.info(
            "Upload a PNG, JPG, or WEBP file to inspect its dimensions, aspect ratio, "
            "brightness, contrast, and layout tips."
        )
