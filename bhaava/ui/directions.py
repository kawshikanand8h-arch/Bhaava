from typing import get_args

import streamlit as st

from bhaava.core.exceptions import PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.directions import CreativeDirection, Emotion, Pace, Style, map_direction


def show(state):
    draft = state.draft
    scenes = (draft["context_a"], draft["context_b"])
    state.sync_notes()
    if st.button("Suggest Directions", help="Local examples only. No audio will be generated."):
        try:
            state.notes = state.director.suggest(draft["dialogue"], scenes, Fixture.capabilities)
            state.dismissed.clear()
            state.edit_id += 1
        except PlanError as exc:
            st.error(str(exc))
    if not state.notes and not state.accepted:
        return
    source = state.notes.source if state.notes else "Restored offline notes"
    st.caption(f"{source} · Sarvam 105B offline · Intensity is a creative setting, not confidence.")
    mapping = map_direction(state.notes.a if state.notes else next(iter(state.accepted.values())), Fixture.capabilities)
    st.caption(" ".join(mapping.warnings))
    for slot, column in zip("ab", st.columns(2)):
        with column:
            editor(state, slot)


def editor(state, slot):
    letter = slot.upper()
    if slot in state.dismissed or (not state.notes and slot not in state.accepted):
        st.caption(f"Take {letter} · Manual")
        return
    note = state.accepted.get(slot) or getattr(state.notes, slot)
    prefix = f"note_{slot}_{state.edit_id}"
    field = f"emotion_{slot}"
    with st.container(key=f"panel_note_{slot}"):
        st.write(f"Take {letter} · {'Accepted' if slot in state.accepted else 'Suggestion'}")
        with st.form(prefix, border=False):
            values = {}
            for name, options in (("emotion", get_args(Emotion)), ("secondary_emotion", (None, *get_args(Emotion))),
                                  ("delivery", get_args(Style)), ("pacing", get_args(Pace))):
                values[name] = st.selectbox(name.replace("_", " ").title(), options,
                    index=options.index(getattr(note, name)), key=f"{prefix}_{name}")
            values["intensity"] = st.slider("Intensity", 0., 1., note.intensity, .01, key=prefix+"level")
            for name, label in (("emphasis", "Emphasis"), ("pauses", "Pause after")):
                text = st.text_input(label + " · comma separated", ", ".join(getattr(note, name)),
                                     key=prefix+name)
                values[name] = tuple(w.strip() for w in text.split(",") if w.strip())
            values["reason"] = st.text_area("Creative explanation", note.reason, max_chars=280,
                                            key=prefix+"why", height=80)
            apply = st.form_submit_button(f"Accept {letter}")
        if apply:
            try:
                updated = CreativeDirection(**values)
                updated.check_spans(state.draft["dialogue"])
            except ValueError:
                st.error("Check the explanation and use exact dialogue words for emphasis and pauses.")
            else:
                state.manual.setdefault(slot, state.draft[field])
                state.accepted[slot] = updated
                state.draft[field] = updated.emotion
                st.session_state.sync_draft = True
                st.rerun()
        if st.button(f"Restore manual {letter}" if slot in state.accepted else f"Reject {letter}",
                     disabled=slot in state.accepted and slot not in state.manual):
            if slot in state.accepted:
                del state.accepted[slot]
                state.draft[field] = state.manual.pop(slot)
                st.session_state.sync_draft = True
            state.dismissed.add(slot)
            st.rerun()
