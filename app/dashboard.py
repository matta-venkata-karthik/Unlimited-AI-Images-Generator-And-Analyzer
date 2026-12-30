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
