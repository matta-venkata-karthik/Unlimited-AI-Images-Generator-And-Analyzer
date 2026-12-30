from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from src.generator import generate_image_with_source
except ImportError:
    from PIL import Image, ImageDraw

    def generate_image_with_source(
        prompt: str,
        size: tuple[int, int] = (1080, 1080),
        style: str = "Minimal Poster",
        allow_fallback: bool = True,
        use_free_tier: bool = True,
    ) -> tuple[Image.Image, str, str | None]:
        img = Image.new("RGB", size, "#0F172A")
        draw = ImageDraw.Draw(img)
        draw.text((32, 32), f"Preview: {prompt[:60]}", fill="#F8FAFC")
        return (
            img,
            "Local Preview (import fallback)",
            "Push updated src/generator.py with generate_image_with_source and reboot.",
        )
import streamlit as st
from src.generator import generate_image_with_source

st.set_page_config(page_title="Free Creations", layout="wide")
st.title("Free Creations — Live Check")

prompt = st.text_input("Prompt", "generate a cat")
if st.button("Generate"):
    img, src, note = generate_image_with_source(prompt=prompt, size=(1080, 1080))
    st.image(img, width="stretch")
    st.caption(f"Source: {src}")
    if note:
        st.warning(note)
