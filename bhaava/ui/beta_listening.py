"""Operator-only preview and playback for the controlled beta comparison."""
import json
from contextlib import closing

import streamlit as st

from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.providers.expressive import credential, model_id
from bhaava.services.acoustics import AcousticCache, compare
from bhaava.services.beta_listening import (EXPERIMENT, MAXIMUM, OBSERVED_CHARACTERS,
                                          OBSERVED_MICRO_INR, ListeningPair)
from bhaava.services.ledger import Ledger, fingerprint, tariff
from bhaava.services.live import EXAMPLES
from bhaava.services.reports import fmt
from bhaava.ui.research import chart

MEASUREMENTS = {"Duration · s", "RMS · FS", "Median F0 · Hz", "Silence · s", "Silence fraction"}


def blocker_for(rate, observed):
    if observed and rate is not None:
        return "Verified TTS pricing is available. Select Verified pricing."
    if not observed and rate is None:
        return "Verified TTS pricing is required before synthesis."
    try:
        credential()
        model_id()
    except PlanError as exc:
        return str(exc)
    return None


def show():
    st.subheader("Controlled beta listening")
    st.caption("Two independently authorized pairs · four TTS attempts total · zero retries · "
               "session-memory audio only. Reservations and sanitized outcomes stay in the private ledger.")
    observed = st.radio("Pricing mode", ["Verified pricing", "Observed cost"], horizontal=True) == "Observed cost"
    rate = tariff()
    ceiling = 0
    if observed:
        st.warning(f"The dashboard reported ₹{OBSERVED_MICRO_INR/1e6:.2f} for one {OBSERVED_CHARACTERS}-character "
                   "beta TTS request. Estimates use that single charge; no official tariff has been verified. "
                   "Actual cost may vary; there is no guaranteed monetary ceiling.")
    else:
        ceiling = st.number_input("Experiment spending ceiling · paise", 0, 100000, 0, key="beta_ceiling")
    ledger = Ledger(EXPERIMENT)
    with closing(ledger.db):
        history = ledger.history()
        st.caption(f"{len(history)} / {MAXIMUM} attempts reserved")
        if any(row["cost"] is None for row in history):
            st.caption("Observed-cost attempts: actual charges are unknown locally. Review dashboard usage.")
        elif history:
            st.caption(f"₹{sum(row['cost'] for row in history)/1e6:.6f} reserved at verified pricing")
        stopped = ledger.stop_file.exists()
        if stopped:
            st.warning("Emergency stop active. Reconcile usage before manually clearing private/STOP.")
        if st.button("Emergency stop", key="beta_stop", disabled=stopped):
            ledger.stop_file.touch(mode=0o600)
            st.rerun()
    blocker = blocker_for(rate, observed)
    if any((row["cost"] is None) != observed for row in history):
        blocker = "The first reservation fixes the pricing mode for this experiment."
    if blocker:
        st.warning("Dry run · " + blocker)
    if notice := st.session_state.pop("beta_listening_error", None):
        st.error(notice)
    memory = st.session_state.setdefault("beta_listening_audio", {})
    if memory and st.button("Discard session audio"):
        memory.clear()
        st.rerun()
    for language in EXAMPLES:
        with st.container(border=True):
            show_pair(language, ceiling, blocker, memory, observed=observed, rate=rate)


def show_pair(language, ceiling, blocker, memory, *, observed, rate):
    st.subheader(language)
    st.write(EXAMPLES[language][1])
    playback = st.checkbox(f"Confirm private playback permission for {language}", key=f"beta_play_{language}")
    acknowledged = observed and st.checkbox(f"I accept that the actual cost for {language} may vary",
                                            key=f"beta_observed_{language}")
    auth_key = fingerprint([language, observed, ceiling, playback, acknowledged, blocker,
                            rate.model_dump(mode="json") if rate else None])
    # Each language has its own approval, tied to the current spending terms.
    approved = st.checkbox(f"Authorize the two {language} TTS requests", key=f"beta_auth_{auth_key}",
                           disabled=not playback or bool(blocker) or not (acknowledged or ceiling),
                           help="Confirm permission to send this line to Sarvam and generate both versions.")
    pair = ListeningPair(language, authorized=approved, playback=playback, ceiling=ceiling*10000,
                         observed=observed, acknowledged=acknowledged)
    with closing(pair.db):
        script = pair.scripts[0]
        settings = script.settings
        st.caption(f"Shared: {script.speaker} · pace {settings.pace} · pitch {settings.pitch} · "
                   f"loudness {settings.loudness} · {settings.speech_sample_rate:,} Hz WAV · no sound effects")
        if observed:
            st.caption(f"Estimated cost for two TTS requests: ₹{pair.estimated_cost()/1e6:.4f}")
        events = pair.events()
        ready = False
        if events:
            st.caption("Pair already attempted. Reservations survive refresh and audio discard.")
        else:
            try:
                if not observed and rate is not None:
                    st.caption(f"Pair reservation: ₹{sum(pair.costs())/1e6:.6f}")
                if approved and playback and not blocker and (acknowledged or ceiling):
                    pair.check_pair()
                    ready = True
            except PlanError as exc:
                st.info(str(exc))
        if st.button(f"Generate {language} pair", type="primary", disabled=not ready):
            try:
                for emotion, clip in pair.generate():
                    memory.setdefault(language, {})[emotion] = clip.audio
            except PlanError as exc:
                st.session_state.beta_listening_error = f"{language}: {exc}"
            st.rerun()
        results(pair, events, memory.get(language, {}) if playback else {})


def results(pair, events, audio):
    features = {}
    cache = st.session_state.setdefault("beta_acoustics", AcousticCache())
    for emotion, wav in audio.items():
        try:
            features[emotion] = cache.measure(wav)
        except InvalidAudio:
            pass
    duration = max((feature.duration for feature in features.values()), default=0)
    for col, script, identity, color in zip(st.columns(2), pair.scripts, pair.identities,
                                            ("#E5AD64", "#82B7B1")):
        emotion = script.emotion
        with col:
            st.markdown(f"**{emotion.title()}**")
            st.code(script.text, language=None, wrap_lines=True)
            if event := events.get(identity):
                details = json.loads(event["details"] or "{}")
                st.caption(f"Attempt: {event['outcome']}")
                if details.get("error"):
                    st.error(details["error"])
                warnings = details.get("warnings")
                if warnings == []:
                    st.caption("Provider warnings: none")
                elif warnings:
                    for warning in warnings:
                        st.warning(warning)
            if emotion in audio:
                st.audio(audio[emotion], format="audio/wav")
                if emotion in features:
                    chart(features[emotion], "Waveform", duration, color)
                    st.caption(f"Waveform · 0–{duration:.3f} s · ±1 full scale")
                else:
                    st.caption("Acoustic analysis unavailable for this WAV.")
            elif event and event["outcome"] == "ok":
                st.caption("Playback requires permission and audio in this session.")
    if len(features) == 2:
        st.table([{"Measure": label, "Happy": fmt(happy), "Angry": fmt(angry), "Angry − Happy": fmt(delta)}
                  for label, happy, angry, delta in compare(features["happy"], features["angry"])
                  if label in MEASUREMENTS])
        st.caption("RMS measures signal energy; F0 is estimated over voiced frames. Silence uses a −45 dBFS "
                   "threshold in 10 ms blocks. These measurements do not establish perceived emotion.")
