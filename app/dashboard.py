import io
from pathlib import Path
import streamlit as st
from PIL import Image, ImageDraw, ImageStat

# Page config
st.set_page_config(
    page_title="Free Creations | AI Image Generator & Analyzer",
    page_icon="🎨",
    layout="wide",
)

# Session state for fair-use credits
if "credits_left" not in st.session_state:
    st.session_state.credits_left = 10  # Demo fair-use cap per session
if "generated_image" not in st.session_state:
    st.session_state.generated_image = None

# Preset dimensions for common student/creator formats
SIZE_PRESETS = {
    "Instagram Post (1080×1080)": (1080, 1080),
    "Instagram Story / WhatsApp Status (1080×1920)": (1080, 1920),
    "Campus Event Poster A4-ratio (1240×1754)": (1240, 1754),
    "YouTube / Slide Thumbnail (1280×720)": (1280, 720),
}


def generate_placeholder_image(prompt: str, size: tuple[int, int]) -> Image.Image:
    """
    Temporary local preview so the UI works before wiring an API key.
    Replace this call with src.generator.generate_image(prompt, size).
    """
    width, height = size
    img = Image.new("RGB", (width, height), color=(28, 37, 54))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, width - 40, height - 40], outline=(100, 181, 246), width=6)
    draw.text((80, height // 2 - 40), "FREE CREATIONS PREVIEW", fill=(255, 255, 255))
    draw.text((80, height // 2 + 10), f"Prompt: {prompt[:60]}...", fill=(180, 210, 250))
    return img


def analyze_image_basic(img: Image.Image) -> dict:
    """
    Lightweight local image quality & layout check.
    Extend or replace with src.analyzer.analyze_image(img) for LLM vision critique.
    """
    width, height = img.size
    ratio = round(width / height, 2) if height else 0
    rgb_img = img.convert("RGB")
    brightness = round(sum(ImageStat.Stat(rgb_img).mean) / 3, 1)

    tips = []
    if width < 800 or height < 800:
        tips.append("Low resolution detected—consider exporting at 1080px+ for crisp printing/posting.")
    if brightness < 60:
        tips.append("Image looks quite dark; increasing brightness or contrast may improve readability.")
    elif brightness > 220:
        tips.append("Image is very bright; dark text or borders will help elements stand out.")
    if not tips:
        tips.append("Resolution and overall brightness look balanced for digital sharing.")

    return {
        "dimensions": f"{width} × {height} px",
        "aspect_ratio": ratio,
        "format": img.format or "Uploaded Image",
        "brightness": f"{brightness} / 255",
        "tips": tips,
    }


def image_to_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


# Sidebar
with st.sidebar:
    st.title("🎨 Free Creations")
    st.caption("AI Image Generator & Analyzer • CSD 3rd Year")
    st.divider()
    st.metric("Session Credits Left", f"{st.session_state.credits_left} / 10")
    st.progress(st.session_state.credits_left / 10)
    st.info("Fair-use demo tier: each generation uses 1 credit. Image analysis is free.")
    if st.button("Reset Demo Credits", use_container_width=True):
        st.session_state.credits_left = 10
        st.rerun()

# Main Header
st.title("Free Creations: AI Image Studio")
