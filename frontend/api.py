import os

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
BASE = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")


def send(method: str, path: str, **kwargs) -> requests.Response:
    auth = st.session_state.get("auth")
    headers = {"Authorization": f"Bearer {auth['access_token']}"} if auth else {}
    try:
        return requests.request(method, BASE + path, headers=headers, timeout=120, **kwargs)
    except requests.RequestException:
        st.error(f"Cannot reach the backend at {BASE}. Is it running?")
        st.stop()


def error_text(response: requests.Response) -> str:
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError):
        return response.text
    if isinstance(detail, list):  # validation errors
        return "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in detail)
    return detail


def log_out():
    # Clear everything so the next user sees nothing from this session
    st.session_state.clear()


def renew_session() -> bool:
    """Access tokens expire after about an hour. Swap in a new one."""
    token = st.session_state.auth["refresh_token"]
    response = send("POST", "/auth/refresh", json={"refresh_token": token})
    if response.ok:
        st.session_state.auth = response.json()
    return response.ok


def call(method: str, path: str, **kwargs):
    """Call the backend as the logged-in user. Stops the page on errors."""
    response = send(method, path, **kwargs)
    if response.status_code == 401:
        if renew_session():
            response = send(method, path, **kwargs)
        else:
            log_out()
            st.rerun()
    if not response.ok:
        st.error(f"Error {response.status_code}: {error_text(response)}")
        st.stop()
    return response.json()


def require_login():
    """Shows the login / sign-up screen until the user is authenticated."""
    if st.session_state.get("auth"):
        return
    st.title("My Personal AI")
    login, signup = st.tabs(["Log in", "Sign up"])
    for tab, path, label in ((login, "/auth/login", "Log in"), (signup, "/auth/signup", "Create account")):
        with tab, st.form(path):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password", help="At least 8 characters")
            if st.form_submit_button(label):
                response = send("POST", path, json={"email": email, "password": password})
                if not response.ok:
                    st.error(error_text(response))
                elif response.json().get("confirm_email"):
                    st.info("Check your email to confirm your account, then log in.")
                else:
                    st.session_state.auth = response.json()
                    st.rerun()
    st.stop()
