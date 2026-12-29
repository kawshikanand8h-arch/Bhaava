from statistics import median

import streamlit as st

from bhaava.ui.session_state import Studio
from bhaava.providers.fixture import Fixture
from bhaava.services.exports import session_summary
from bhaava.ui import research


def show(state: Studio):
    st.title("Session Results")
    st.caption("Synthetic workspace only · For live recordings use Director Studio → Experiment History.")
    area = st.selectbox("Evaluation workspace", ["Overview", "Acoustic Analysis", "Dialogue Fidelity",
                        "Listener Evaluation", "Revision Comparison", "Experiment History", "Beta Feedback"],
                        key="research")
    if area != "Overview":
        return research.section(state, area)
    st.caption("This browser session only · Replays and cache hits do not count as generation.")
    duration = f"{median(state.latency):.2f} ms" if state.latency else "N/A"
    revisions = sum(len(h.versions) - 1 for tracks in state.histories.values() for h in tracks.values())
    selected = state.selected.revision.label if state.selected else "None"
    notes = state.notes.source if state.notes else ("Restored offline notes" if state.accepted else "Manual")
    live = state.attempts + state.director.requests + state.transcripts.requests
    st.table([
        {"Measure": name, "Value": str(value)} for name, value in (
            ("Results provider", Fixture.capabilities.provider),
            ("Audio generated", len(state.latency)),
            ("Synthesis cache hits", state.hits),
            ("Median generation latency", duration),
            ("Failed requests", state.failures),
            ("Live API requests", live),
            ("Synthesis / 105B / Saaras requests",
             f"{state.attempts} / {state.director.requests} / {state.transcripts.requests}"),
            ("Actual API expenditure", "N/A"),
            ("Offline fixtures generated", state.fixtures),
            ("Available pairs", len(state.playlist)),
            ("Revisions after V1", revisions),
            ("Selected take · active script", selected),
            ("Direction suggestion source", notes),
            ("Suggestion cache hits", state.director.hits),
            ("Transcription cache hits", state.transcripts.hits),
            ("Speech verification", "Unavailable · test tones"),
            ("Confirmed speech discrepancies", "N/A"),
            ("Isolated text examples checked", len(state.practice)),
        )
    ])
    st.subheader("Listening sessions")
    simulations = [s for s in state.completed if s.simulation]
    genuine = [s for s in state.completed if not s.simulation]
    st.write(f"Completed simulations: {len(simulations)} · Genuine sessions: {len(genuine)}")
    for i, session in enumerate(simulations, 1):
        st.caption(f"{i} · {'Study' if session.study else 'Demonstration'} simulation · "
                   f"{len(session.responses)} rounds")
    if not genuine:
        st.caption("Emotion recognition: N/A. No speech sessions are available.")
    if state.provider == "Offline tones" and Fixture.capabilities.allow_sheet:
        summary = session_summary(generated=len(state.latency), revisions=revisions, hits=state.hits,
                                  failures=state.failures, live=live, caps=Fixture.capabilities)
        st.download_button("Export session summary", summary, "bhaava-session.txt",
                           "text/plain", on_click="ignore")
