"""Participant-only Streamlit entry point. Run separately from the operator studio."""
import sqlite3
from contextlib import closing

import streamlit as st

from bhaava.core.config import safe_bind
from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.services.listener_study import CONSENT, OPTIONS, Judgment, ListenerStudy
from bhaava.services.recordings import Archive, SLOTS, enabled
from bhaava.ui import theme

st.set_page_config(page_title="Bhaava · Listening study", layout="centered")
if not safe_bind(st.get_option("server.address")):
    st.error("Private settings require a loopback server. Restart with --server.address 127.0.0.1.")
    st.stop()
theme.apply()
st.title("Bhaava · Listening study")


def commit_response(code, step):
    """Commit before drawing the next screen; reject stale tabs using the displayed step."""
    state = st.session_state
    try:
        archive = Archive.configured()
        if not archive or not enabled("PRIVATE_LISTENING"):
            raise PlanError("Closed")
        study = ListenerStudy(archive)
        with closing(study.db):
            if step == len(SLOTS):
                if state.consistency is None:
                    state.notice = "Choose a speaker consistency rating."
                    return
                study.finish(code, state.consistency, state.feedback)
            else:
                values = {k: state[f"{k}_{step}"] for k in ("choice", "confidence", "naturalness", "pronunciation")}
                if None in values.values():
                    state.notice = "Select an emotion or Unsure, and complete the three ratings."
                    return
                study.submit(code, step, Judgment(**values))
    except (OSError, InvalidAudio, ValueError, sqlite3.Error):
        state.notice = "Unable to lock the response. Check your progress or ask the operator for help."


def render(study):
    state = st.session_state
    code = state.get("listener_code")
    if not code:
        st.write("Listen to four short AI-generated recordings and tell us what you hear.")
        with st.form("invitation"):
            entered = st.text_input("Invitation code", type="password", max_chars=24)
            if st.form_submit_button("Continue", type="primary"):
                study.session(entered.strip())
                state.listener_code = entered.strip()
                st.rerun()
        return
    row = study.session(code)
    if row["completed"]:
        st.success("Thank you. Your responses are locked.")
        return
    if not row["consent"]:
        st.caption("Use headphones if available. Adjust volume to a comfortable level.")
        consent = st.checkbox(CONSENT)
        if st.button("Start listening", disabled=not consent, type="primary"):
            study.accept(code, consent)
            st.rerun()
        return
    step = study.progress(code)
    if notice := state.pop("notice", None):
        st.info(notice)
    if step == len(SLOTS):
        with st.form("finish"):
            st.selectbox("How consistent did the speaker sound across clips?",
                         range(1, 6), index=None, placeholder="1 low · 5 high", key="consistency")
            st.text_area("Optional feedback · please omit names and identifying details", max_chars=500, key="feedback")
            st.form_submit_button("Finish study", type="primary", on_click=commit_response, args=(code, step))
    else:
        st.progress(step/len(SLOTS), text=f"Recording {step+1} of {len(SLOTS)}")
        st.audio(study.audio(code, step), format="audio/wav")
        with st.form(f"judgment_{step}"):
            st.radio("What emotion do you hear?", OPTIONS, index=None, horizontal=True, key=f"choice_{step}")
            for key in ("confidence", "naturalness", "pronunciation"):
                st.selectbox(key.title(), range(1, 6), index=None, placeholder="1 low · 5 high", key=f"{key}_{step}")
            st.form_submit_button("Lock response and continue", type="primary",
                                  on_click=commit_response, args=(code, step))
    st.caption("You may close this page and resume with the same invitation code.")


try:
    archive = Archive.configured()
    if not archive or not enabled("PRIVATE_LISTENING"):
        st.info("This private study is closed.")
    else:
        study = ListenerStudy(archive)
        with closing(study.db):
            render(study)
except (OSError, InvalidAudio, PlanError, ValueError, sqlite3.Error):
    st.error("Invitation or study recording unavailable. Ask the operator for help.")
