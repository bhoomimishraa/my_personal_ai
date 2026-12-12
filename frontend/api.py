import os

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
BASE = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")


def call(method: str, path: str, **kwargs):
    """Call the backend. Shows the error and stops the page if it fails."""
    try:
        response = requests.request(method, BASE + path, timeout=120, **kwargs)
    except requests.RequestException:
        st.error(f"Cannot reach the backend at {BASE}. Is Uvicorn running?")
        st.stop()
    if not response.ok:
        try:
            detail = response.json()["detail"]
        except (ValueError, KeyError):
            detail = response.text
        st.error(f"Error {response.status_code}: {detail}")
        st.stop()
    return response.json()
