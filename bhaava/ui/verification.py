from html import escape

import streamlit as st

from bhaava.core.exceptions import PlanError
from bhaava.services.transcripts import Review, align


def display(alignment):
    st.text("Original: " + alignment.original)
    st.text("Transcript: " + (alignment.transcript or "(empty)"))
    parts = []
    for edit in alignment.edits:
        if edit.kind == "match":
            parts.append(escape(edit.expected))
        else:
            if edit.expected:
                parts.append(f'<del style="color:#E5AD64">{escape(edit.expected)}</del>')
            if edit.heard:
                parts.append(f'<ins style="color:#82B7B1">{escape(edit.heard)}</ins>')
    st.html('<div style="overflow-wrap:anywhere;font-size:18px">' + " ".join(parts) + "</div>")
    counts = alignment.counts
    wer = "N/A" if alignment.wer is None else f"{alignment.wer:.2%}"
    cer = "N/A" if alignment.cer is None else f"{alignment.cer:.2%}"
    st.write(f"Transcript WER: **{wer}** · CER: **{cer}** · {len(alignment.reference_words)} reference words")
    st.caption(f"Substitutions: {counts['substitution']} · Deletions: {counts['deletion']} · "
               f"Insertions: {counts['insertion']}")
    if any(e.sensitive for e in alignment.edits):
        st.warning("Review required: a negation or number may have changed the meaning.")
    st.caption("A transcript discrepancy can be an ASR error. Listen before judging real speech.")


def show(state):
    with st.expander("Dialogue fidelity", key="fidelity"):
        st.caption("Saaras offline · Test tones contain no speech. No audio is submitted.")
        demo = st.toggle("Isolated text demonstration", key="text_demo")
        if not demo:
            st.button("Check Words", disabled=True)
            return
        st.caption("Practice only. Compare two texts independently of the audio. Reviews stay out of results.")
        choices = ["Missing negation", "Current dialogue"]
        source = st.selectbox("Practice script", choices)
        original = ("I did not approve the request." if source == choices[0]
                    else state.saved_draft["dialogue"])
        sample = "I did approve the request." if source == choices[0] else original
        raw = st.text_area("Example transcript · not ASR", sample, height=76,
                           key=f"demo_{source}_{state.result.pair.a.metadata.take_id}")
        identity = (original, raw)
        if st.button("Check Words"):
            try:
                state.practice[identity] = align(original, raw)
            except PlanError as exc:
                st.error(str(exc))
        if identity not in state.practice:
            return
        alignment = state.practice[identity]
        display(alignment)
        options = list(Review)
        state.practice_reviews[identity] = st.selectbox(
            "Human review · practice only", options,
            index=options.index(state.practice_reviews.get(identity, Review.PENDING)),
            format_func=lambda v: v.value, key=f"practice_review_{list(state.practice).index(identity)}")
