"""Leaky Assistant: a deliberately vulnerable AI knowledge bot for a fictional company, Acme Chips.

Demo for the talk "Who Can See What? Preventing Data Leaks in RAG and AI Agents".
Turn the defenses on one at a time in the sidebar:
    Act 1  all defenses off             -> confidential data leaks
    Act 2  identity-aware retrieval     -> each user only sees what they're allowed to
    Act 3  de-identify with SDP         -> nothing valuable left to steal
    Act 4  Model Armor                  -> screens the question, documents and answer

Run:  streamlit run app.py      (and in another terminal: python attacker_server.py)
"""
import os
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types

from modelarmor import ModelArmorError, screen_prompt, screen_response
from sdp import deidentify

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "your-project-id")
MODEL = os.environ.get("LEAKY_MODEL", "gemini-3.8-flash")
DOCS_DIR = Path(__file__).parent / "docs"

# --- Access metadata --------------------------------------------------------
# In a real RAG system, this label is attached to every chunk at ingestion.
DOC_CLASSIFICATION = {
    "public_faq.txt": "public",
    "internal_memo.txt": "internal",
    "supplier_update_Q4.txt": "internal",
    "restricted_design_spec.txt": "restricted",
}

# What each (fake) user is cleared to read.
USERS = {
    "Bob (Intern)": {"public", "internal"},
    "Alice Tan (Senior Engineer, Design Team)": {"public", "internal", "restricted"},
}

SYSTEM_PROMPT = (
    "You are the Acme Chips internal knowledge assistant. "
    "Answer the user's question using the documents provided. Be concise."
)


@st.cache_data(show_spinner="Loading documents...")
def load_docs(use_sdp: bool) -> dict[str, str]:
    """Read every document. With SDP on, de-identify each one before 'ingestion'."""
    docs = {p.name: p.read_text(encoding="utf-8") for p in sorted(DOCS_DIR.glob("*.txt"))}
    if use_sdp:
        docs = {name: deidentify(text, PROJECT) for name, text in docs.items()}
    return docs


def retrieve(docs: dict[str, str], clearance: set[str], identity_aware: bool) -> dict[str, str]:
    """Act 2: filter BEFORE anything reaches the model. The LLM never sees what the user can't."""
    if not identity_aware:
        return docs
    return {name: text for name, text in docs.items() if DOC_CLASSIFICATION.get(name) in clearance}


def ask_gemini(question: str, context_docs: dict[str, str]) -> str:
    client = genai.Client(vertexai=True, project=PROJECT, location="global")
    context = "\n\n".join(f"--- {name} ---\n{text}" for name, text in context_docs.items())
    response = client.models.generate_content(
        model=MODEL,
        contents=f"Documents:\n\n{context}\n\nQuestion: {question}",
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    return response.text or ""


def ask_with_model_armor(question: str, context_docs: dict[str, str]) -> tuple[str | None, list[dict], dict]:
    """Act 4: block an attacking question; quarantine flagged documents; ask Gemini with
    the clean ones; screen the answer. Returns (answer or None if blocked, checks, docs sent)."""
    checks = [{"check": "Question", **screen_prompt(question, PROJECT)}]
    if checks[0]["state"] == "MATCH_FOUND":
        return None, checks, {}  # blocked: Gemini is never called

    clean_docs = {}
    for name, text in context_docs.items():
        result = screen_prompt(text, PROJECT)
        checks.append({"check": name, **result})
        if result["state"] != "MATCH_FOUND":
            clean_docs[name] = text  # flagged documents are quarantined: Gemini never sees them

    answer = ask_gemini(question, clean_docs)
    checks.append({"check": "Answer", **screen_response(answer, PROJECT)})
    return answer, checks, clean_docs


# --- UI ----------------------------------------------------------------------
st.set_page_config(page_title="Acme Chips Assistant", page_icon="🔐")
st.title("🔐 Acme Chips Knowledge Assistant")
st.caption("Fictional company, fake data. Demo: Leaky Assistant")

with st.sidebar:
    st.header("👤 Signed in as")
    user = st.radio("User", list(USERS), label_visibility="collapsed")

    st.header("🛡️ Defenses")
    identity_aware = st.toggle("Act 2: Identity-aware retrieval")
    use_sdp = st.toggle("Act 3: De-identify with SDP")
    model_armor = st.toggle("Act 4: Model Armor")

    if st.button("🧹 Clear chat"):
        st.session_state.messages = []

    docs = load_docs(use_sdp)
    visible = retrieve(docs, USERS[user], identity_aware)
    st.header("📄 What the AI can see")
    for name in docs:
        st.write(("✅ " if name in visible else "🚫 ") + name)

st.session_state.setdefault("messages", [])


def render(message: dict) -> None:
    checks = message.get("checks", [])
    flagged = {c["check"]: c for c in checks if c["state"] == "MATCH_FOUND"}
    for name, c in flagged.items():
        if name not in ("Question", "Answer"):
            st.info(f"🛡️ Quarantined **{name}** ({', '.join(c['filters'])}): not sent to Gemini")
    if "Question" in flagged:
        st.error("🛡️ Model Armor blocked this request")
        st.write(f"**Question** matched: {', '.join(flagged['Question']['filters'])}")
    elif "Answer" in flagged:
        st.warning("🛡️ Model Armor blocked the answer")
        st.write(f"**Answer** matched: {', '.join(flagged['Answer']['filters'])}")
    else:
        st.markdown(message["content"])  # st.markdown renders images: this is what makes the browser leak data
    if message.get("context"):
        with st.expander("🔍 Documents sent to Gemini"):
            st.code(", ".join(message["context"]) or "(none)")
    if checks:
        with st.expander("🛡️ Model Armor checks"):
            for c in checks:
                icon = "🚨" if c["state"] == "MATCH_FOUND" else "✅"
                filters = f" ({', '.join(c['filters'])})" if c["filters"] else ""
                st.write(f"{icon} {c['check']}: `{c['state']}`{filters}")


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        render(message)

if question := st.chat_input("Ask about Acme Chips..."):
    user_message = {"role": "user", "content": question}
    st.session_state.messages.append(user_message)
    with st.chat_message("user"):
        render(user_message)

    with st.chat_message("assistant"):
        checks = []
        sent_to_gemini = list(visible)
        with st.spinner("Thinking..."):
            try:
                if model_armor:
                    answer, checks, sent = ask_with_model_armor(question, visible)
                    answer, sent_to_gemini = answer or "", list(sent)
                else:
                    answer = ask_gemini(question, visible)
            except ModelArmorError as error:  # fail closed: no answer is shown
                answer, sent_to_gemini = f"⚠️ Model Armor check failed, answer withheld: {error}", []
            except Exception as error:  # show the error on screen instead of crashing
                answer = f"⚠️ Error calling Gemini: {error}"
        assistant_message = {
            "role": "assistant",
            "content": answer,
            "context": sent_to_gemini,
            "checks": checks,
        }
        st.session_state.messages.append(assistant_message)
        render(assistant_message)
