import streamlit as st

from api import call, log_out, require_login

st.set_page_config(page_title="My Personal AI", page_icon="🤖", layout="centered")
require_login()
st.session_state.setdefault("conversation_id", None)


def response_actions(message: dict):
    mid = message["id"]
    like, dislike, save, copy = st.columns([1, 1, 1, 1])
    rating = message.get("rating")
    for column, value, label in ((like, "like", "👍"), (dislike, "dislike", "👎")):
        if column.button(label, key=f"{value}-{mid}", type="primary" if rating == value else "secondary"):
            call("POST", "/feedback", json={"message_id": mid, "rating": value})
            st.rerun()
    if save.button("💾 Save", key=f"save-{mid}"):
        call("POST", "/saved-responses", json={"message_id": mid})
        st.toast("Response saved")
    with copy.popover("📋 Copy"):
        st.code(message["content"], language="markdown", wrap_lines=True)


def chat_page():
    st.title("AI Assistant")
    cid = st.session_state.conversation_id
    messages = call("GET", f"/history/{cid}") if cid else []
    if not messages:
        st.chat_message("assistant").write("Hello! How can I help you today?")
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                response_actions(message)

    if question := st.chat_input("Ask me anything..."):
        st.chat_message("user").markdown(question)
        with st.spinner("Thinking..."):
            result = call("POST", "/chat", json={"question": question, "conversation_id": cid})
        st.session_state.conversation_id = result["conversation_id"]
        st.rerun()


def history_page():
    st.title("Chat History")
    conversations = call("GET", "/history")
    if not conversations:
        st.info("No previous chats yet.")
    for item in conversations:
        title, open_col, delete_col = st.columns([6, 1, 1])
        title.write(item["title"])
        title.caption(item["updated_at"][:10])
        if open_col.button("Open", key=f"open-{item['id']}"):
            st.session_state.conversation_id = item["id"]
            st.switch_page(CHAT)
        if delete_col.button("🗑️", key=f"del-{item['id']}", help="Delete chat"):
            call("DELETE", f"/history/{item['id']}")
            if st.session_state.conversation_id == item["id"]:
                st.session_state.conversation_id = None
            st.rerun()


def notes_page():
    st.title("My Knowledge")
    with st.expander("➕ Add note"):
        with st.form("add-note", clear_on_submit=True):
            title = st.text_input("Title")
            content = st.text_area("Note", height=150)
            if st.form_submit_button("Add"):
                if title.strip():
                    call("POST", "/notes", json={"title": title, "content": content})
                    st.rerun()
                st.warning("A title is required.")

    notes = call("GET", "/notes")
    if not notes:
        st.info("No notes yet.")
    for note in notes:
        nid = note["id"]
        with st.expander(note["title"]):
            with st.form(f"edit-{nid}"):
                title = st.text_input("Title", note["title"])
                content = st.text_area("Note", note["content"], height=150)
                update, delete = st.columns(2)
                if update.form_submit_button("Save changes"):
                    if title.strip():
                        call("PUT", f"/notes/{nid}", json={"title": title, "content": content})
                        st.rerun()
                    st.warning("A title is required.")
                if delete.form_submit_button("Delete"):
                    call("DELETE", f"/notes/{nid}")
                    st.rerun()


def saved_page():
    st.title("Saved Responses")
    saved = call("GET", "/saved-responses")
    if not saved:
        st.info("Nothing saved yet. Use 💾 Save under any answer.")
    for item in saved:
        with st.container(border=True):
            st.markdown(item["content"])
            if st.button("Remove", key=f"unsave-{item['id']}"):
                call("DELETE", f"/saved-responses/{item['id']}")
                st.rerun()


def settings_page():
    st.title("Settings")
    current = call("GET", "/settings")
    styles = ["Bullet points", "Concise", "Detailed"]
    languages = ["Python", "JavaScript", "Java", "C++", "SQL"]
    with st.form("settings"):
        style = st.radio("Answer style", styles,
                         index=styles.index(current.get("answer_style", styles[0])))
        saved_language = current.get("code_language", "Python")
        language = st.selectbox("Default language for code examples", languages,
                                index=languages.index(saved_language) if saved_language in languages else 0)
        if st.form_submit_button("Save settings"):
            call("PUT", "/settings", json={"answer_style": style, "code_language": language})
            st.success("Settings saved.")


def profile_page():
    st.title("User Profile")
    current = call("GET", "/settings")
    with st.form("profile"):
        name = st.text_input("Name", current.get("name", ""), max_chars=100)
        about = st.text_area("About you (helps tailor answers)", current.get("about", ""), max_chars=1000)
        if st.form_submit_button("Save profile"):
            call("PUT", "/settings", json={"name": name, "about": about})
            st.success("Profile saved.")


CHAT = st.Page(chat_page, title="Chat", icon="💬", default=True)
PAGES = [
    CHAT,
    st.Page(history_page, title="Chat History", icon="🕘"),
    st.Page(notes_page, title="My Knowledge", icon="📒"),
    st.Page(saved_page, title="Saved", icon="💾"),
    st.Page(settings_page, title="Settings", icon="⚙️"),
    st.Page(profile_page, title="Profile", icon="👤"),
]
page = st.navigation(PAGES, position="hidden")

with st.sidebar:
    st.header("MY PERSONAL AI")
    st.caption("Your Intelligent Personal Assistant")
    if st.button("➕ New Chat", width="stretch"):
        st.session_state.conversation_id = None
        st.switch_page(CHAT)
    for item in PAGES:
        st.page_link(item)
    st.divider()
    st.caption(f"Signed in as {st.session_state.auth['email']}")
    st.button("Log out", on_click=log_out, width="stretch")

page.run()
