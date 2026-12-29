import streamlit as st

from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.services.listening import ListeningSession, Response
from bhaava.services.perception import PreferenceRound
from bhaava.ui.session_state import Studio


def show(state: Studio):
    st.title("Blind Listening")
    st.caption("Interface simulation · Test tones only. Responses are excluded from research results.")
    if state.preference:
        prompt = state.preference.prompt()
        st.subheader(prompt.question)
        for i, (col, clip) in enumerate(zip(st.columns(2), prompt.clips), 1):
            col.write(f"Clip {i}")
            col.audio(clip, format="audio/wav")
        key = f"preference_{state.preference.code}"
        choice = st.radio("Preference", prompt.options, index=None, key=key)

        def finish():
            state.preference.submit(st.session_state[key])
            state.preferences.append(state.preference)
            state.preference = None
        st.button("Record preference", disabled=choice is None, on_click=finish)
        st.button("Cancel round", on_click=setattr, args=(state, "preference", None))
        return
    if not state.playlist:
        st.info("Generate a complete pair in Director Studio first.")
        return
    session = state.session
    if session is None:
        mode = st.radio("Mode", ["Demonstration", "Study"], horizontal=True)
        study = mode == "Study"
        if study:
            st.write(f"{len(state.playlist)} randomized pairs. Answers stay hidden until the end.")
            st.caption("An anonymous code is assigned automatically. Ratings are optional.")
        else:
            st.write("Compare the pair currently on the studio players. Reveal the answer after one choice.")
        st.caption("Responses: " + ("private local files" if state.cache.root else "memory only"))
        if st.button("Start simulation", type="primary"):
            try:
                items = list(state.playlist.values()) if study else [state.demo_pair()]
                state.session = ListeningSession(items, study=study,
                                                 simulation=True, root=state.cache.root)
            except PlanError as exc:
                st.error(str(exc))
            except InvalidAudio:
                st.error("Playback unavailable. Check permissions and generate a valid pair.")
            else:
                st.rerun()
        candidates = [(p, v) for h in state.tracks.values() for v in h.versions
                      for p in h.versions if p.revision_id == v.parent_id and p.digest != v.digest
                      and p.direction.intention == v.direction.intention]
        if candidates:
            st.caption("Separate preference practice · randomized order · memory only")
            pair = st.selectbox("Revision pair", candidates, format_func=lambda x:
                                f"{x[0].label} / V{x[1].number}")
            def start_preference():
                try:
                    state.preference = PreferenceRound(*pair, simulation=True)
                except (PlanError, InvalidAudio):
                    st.error("Preference playback unavailable.")
            st.button("Start preference simulation", on_click=start_preference)
        return
    if session.done:
        st.subheader("Simulation complete")
        for i, (answer, target, choice) in enumerate(session.reveal(), 1):
            st.write(f"{i}. {answer} was {target}. Your response: {choice}.")
            trial = session.trials[i - 1]
            pair = trial.item.pair
            values = [(pair.a, pair.b)[j].metadata.request.direction.value for j in trial.order]
            st.caption(f"Test tones · Clip 1: {values[0]} Hz · Clip 2: {values[1]} Hz")
        if st.button("New session", type="primary"):
            state.session = None
            st.rerun()
        return
    idx = len(session.responses)
    prompt = session.trials[idx].prompt()
    if session.study:
        st.caption(f"Participant {session.code} · Pair {idx + 1} of {len(session.trials)}")
        st.progress(idx / len(session.trials))
    st.subheader(prompt.question)
    for n, (col, clip) in enumerate(zip(st.columns(2), prompt.clips), 1):
        with col.container(key=f"panel_clip{n}"):
            st.write(f"Clip {n}")
            st.audio(clip, format="audio/wav")
    key = f"{session.code}_{idx}"
    with st.form(key, border=False, enter_to_submit=False):
        choice = st.radio("Your choice", prompt.options, index=None, horizontal=True, key=f"choice_{key}")
        ratings = [None, None, None]
        if session.study:
            st.caption("Optional · 1 guessing / artificial — 5 certain / natural. Practice fields only.")
            for i, (col, label) in enumerate(zip(st.columns(3), (
                "Confidence", "Naturalness · Clip 1", "Naturalness · Clip 2"
            ))):
                ratings[i] = col.selectbox(label, range(1, 6), index=None, key=f"r{i}_{key}")
        submit = st.form_submit_button("Submit response", type="primary")
        skip = session.study and st.form_submit_button("Skip")
    if submit or skip:
        try:
            session.submit(idx, Response("Skip" if skip else choice, *ratings))
        except PlanError as exc:
            st.error(str(exc))
        except OSError:
            st.error("Could not save privately. Check storage permissions or end this session.")
        else:
            if session.done:
                state.completed.append(session)
            st.rerun()
    if st.button("End without reveal"):
        state.session = None
        st.rerun()
