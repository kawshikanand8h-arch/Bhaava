"""Public Community Cloud entry point. No providers or private data routes."""
import streamlit as st

from bhaava.services.validation import load_cases
from bhaava.ui import archive, research, studio, theme
from bhaava.ui.session_state import Studio, draft_for

st.set_page_config(page_title="Bhaava · Offline demo", layout="wide")
theme.apply()
st.title("Bhaava · Offline demo")
st.caption("No account or API key needed. All interactive audio is synthetic and session-only.")
page = st.radio("Workspace", ["Demo", "Director Studio", "Revision Comparison", "Research Dashboard"],
                horizontal=True, key="workspace")
cases = load_cases()
if "public_studio" not in st.session_state:
    st.session_state.public_studio = Studio(draft_for(cases["EN01"]))
state = st.session_state.public_studio
if page == "Demo":
    st.header("Same words. Same voice. Can you hear the difference?")
    archive.public_demo()
elif page == "Director Studio":
    studio.show(state, cases, public_only=True)
elif page == "Revision Comparison":
    st.header(page)
    research.section(state, page)
else:
    st.header(page)
    archive.pilot()
    st.caption("Published pilot measurements. Original speech recordings and transcripts are private.")
