import streamlit as st

from bhaava.core.config import safe_bind
from bhaava.services.validation import load_cases
from bhaava.services.recordings import enabled
from bhaava.ui import archive, listening, research, results, studio, theme
from bhaava.ui.session_state import Studio, draft_for

st.set_page_config(page_title="Bhaava · Voice direction", layout="wide")
if not safe_bind(st.get_option("server.address")):
    st.error("Private settings require a loopback server. Restart with --server.address 127.0.0.1.")
    st.stop()
theme.apply()
if "speech_trial" in st.session_state:
    from bhaava.ui.live import listener
    listener()
    st.stop()
if st.session_state.get("speech_done"):
    st.success("Thank you. Anonymous response locked.")
    if st.button("Return to operator"):
        del st.session_state.speech_done
        st.rerun()
    st.stop()
cases = load_cases()
if "studio" not in st.session_state:
    st.session_state.studio = Studio(draft_for(cases["EN01"]))
state = st.session_state.studio
brand, status = st.columns([2, 1], vertical_alignment="center")
mark = theme.graphic("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
<path d="M5 4V19a10 10 0 1 0 10-10" fill="none" stroke="#E5AD64" stroke-width="4" stroke-linecap="round"/>
<path d="M11 15v6m5-9v12m5-8v4" stroke="#82B7B1" stroke-width="2.4" stroke-linecap="round"/>
</svg>""", "", width="30px", height=32)
brand.html(f'<div class="brand">{mark}Bhaava</div>')
locked = (state.session is not None and not state.session.done) or state.preference is not None
pages = ["Director Studio", "Recording Library", "Revision Comparison", "Blind Listening",
         "Research Dashboard", "Experiment History", "Settings", "Demo", "Session Results"]
if "workspace" not in st.session_state and enabled("OPEN_DEMO"):
    st.session_state.workspace = "Demo"
page = st.radio("Workspace", pages, horizontal=True, label_visibility="collapsed", key="workspace", disabled=locked)
if state.provider != "Offline tones" and page == "Director Studio":
    flag = "Speech · Private"
elif page == "Director Studio" and state.result and len(state.result.cache_hits) == 2:
    flag = "Cached · Synthetic tones"
elif page == "Director Studio" or (page == "Blind Listening" and not enabled("PRIVATE_PLAYBACK")):
    flag = "Offline · Synthetic tones"
else:
    flag = "Local workstation"
status.html(f'<div class="flag">● &nbsp; {flag}</div>')
st.html('<div class="rule"></div>')
if page == "Director Studio":
    studio.show(state, cases)
elif page == "Blind Listening":
    if enabled("PRIVATE_PLAYBACK") and not locked:
        with st.expander("Independent study · operator instructions"):
            st.caption("Use the separate participant-only application and one invitation per consenting listener. "
                       "This workspace below is synthetic practice.")
            if enabled("PRIVATE_LISTENING") and len(archive.recordings()) == 4:
                if st.button("Issue one anonymous invitation"):
                    from contextlib import closing
                    from bhaava.services.listener_study import ListenerStudy
                    try:
                        study = ListenerStudy(archive.Archive.configured())
                        with closing(study.db):
                            st.code(study.invite(), language=None)
                    except archive.UNAVAILABLE:
                        st.error("Invitation unavailable. Check private storage.")
    listening.show(state)
elif page == "Session Results":
    results.show(state)
else:
    try:
        if page == "Recording Library":
            archive.library(state)
        elif page == "Research Dashboard":
            archive.dashboard(state)
        elif page == "Settings":
            archive.settings()
        elif page == "Demo":
            archive.demo(state)
        else:
            st.title(page)
            if page == "Revision Comparison" and enabled("PRIVATE_PLAYBACK") and st.toggle("Saved speech revisions"):
                archive.live_library(state, revisions=True)
            else:
                if page == "Experiment History" and enabled("PRIVATE_PLAYBACK"):
                    archive.live_history()
                research.section(state, page)
    except archive.UNAVAILABLE:
        st.error("Private recording or study data unavailable. Check the local storage configuration.")
