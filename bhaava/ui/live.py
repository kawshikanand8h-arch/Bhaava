"""Speech workspace. All network entry points require a deliberate button press."""
import json
import os
import sqlite3
from contextlib import ExitStack, closing
from typing import get_args
from uuid import uuid4

import streamlit as st
from pydantic import ValidationError

from bhaava.core.exceptions import PlanError, InvalidAudio
from bhaava.providers.expressive import EMOTIONS, SOUNDS, Language, Rate, Script, Settings, Speaker, model_id
from bhaava.services.acoustics import AcousticCache
from bhaava.services.audio_storage import read_private
from bhaava.services.directions import Contrast, Performance
from bhaava.services import ledger as accounting
from bhaava.services.ledger import Ledger, fingerprint
from bhaava.services.live import CONTRASTS, EXAMPLES, Study, VALIDATION_SCENE
from bhaava.services.transcripts import ASRLanguage, Review, align
from bhaava.ui.research import chart
from bhaava.ui.verification import display


def listener():
    name, case, code, task, clips = st.session_state.speech_trial
    st.title("Blind Listening")
    st.caption("AI-generated speech · private listening · anonymous response")
    answers, ratings = [], []
    for i, clip in enumerate(clips, 1):
        st.write(f"Clip {i}")
        st.audio(clip["audio"], format="audio/wav")
        if task == "identify":
            answers.append(st.selectbox(f"Emotion {i}", [*EMOTIONS, "Can't tell"], index=None))
        ratings.append(st.select_slider(f"Naturalness {i} · 1 low to 5 high", range(1, 6), value=3))
    if task != "identify":
        answers.append(st.radio("Preferred version", ["Clip 1", "Clip 2", "Can't tell"], index=None))
    confidence = st.select_slider("Confidence · 1 low to 5 high", range(1, 6), value=3)
    if None in answers:
        st.caption("Choose an answer for each question, including Can't tell if unsure.")
    if st.button("Submit once", disabled=None in answers):
        try:
            ledger = Ledger(name)
            with closing(ledger.db):
                Study(ledger).vote(case, code, task, clips, answers, confidence, ratings)
            del st.session_state.speech_trial
            st.session_state.speech_done = True
            st.rerun()
        except (PlanError, sqlite3.Error):
            st.error("Response locked or recordings unavailable.")
    if st.button("End listening"):
        del st.session_state.speech_trial
        st.rerun()


def reset():
    w = st.session_state
    for key in ("pace", "pitch", "loudness", "speech_sample_rate"):
        w["speech_"+key] = getattr(Settings(), key)
    for slot, emotion in zip("AB", CONTRASTS[0]):
        w.update({f"tag{slot}": emotion, f"before{slot}": None, f"after{slot}": None})
        for field in ("pace", "pitch", "loudness"):
            w.pop(f"{slot}_{field}", None)
    w.contrast = CONTRASTS[0]
    w.pop("advice", None)
    w.pop("speech_notes", None)


def load_pair(rows):
    scripts = {row["slot"]: Script.model_validate_json(row["script"]) for row in rows}
    first = next(iter(scripts.values()))
    w = st.session_state
    w.update(speech_text=first.original, speech_code=first.language_code, speech_voice=first.speaker)
    w.update({f"speech_{k}": v for k, v in first.settings.model_dump().items()})
    for slot, script in scripts.items():
        w.update({f"tag{slot}": script.emotion, f"before{slot}": script.before, f"after{slot}": script.after,
                  f"{slot}_pace": script.settings.pace, f"{slot}_pitch": script.settings.pitch,
                  f"{slot}_loudness": script.settings.loudness})
    if len(scripts) == 2:
        a, b = scripts.values()
        w.speech_controlled = (a.before, a.after, a.settings) == (b.before, b.after, b.settings)


def show(cases):
    try:
        mode = st.radio("Speech workspace", ["Custom speech studio", "Controlled beta listening"], horizontal=True)
        if mode == "Controlled beta listening":
            from bhaava.ui import beta_listening
            st.title("Director Studio")
            beta_listening.show()
        else:
            with ExitStack() as stack:
                workspace(cases, stack)
    except PlanError as exc:
        st.error(str(exc))
    except ValidationError:
        st.error("Use plain dialogue, native Malayalam for ml-IN and at most 500 characters including tags.")
    except (OSError, InvalidAudio, sqlite3.Error, ValueError):
        st.error("Check private storage and recording integrity. Reconcile usage before continuing.")


def experiment_settings(stack):
    top = st.columns(3)
    name = top[0].text_input("Experiment code", "study-01", max_chars=40)
    maximum = top[1].number_input("Maximum requests", 0, 20, 0)
    cap = top[2].number_input("Ceiling · paise", 0, 100000, 0)
    if not name.strip():
        raise PlanError("Enter an experiment code.")
    approved = st.checkbox("Authorize live requests and confirm private storage and playback rights",
                           key="approve_"+fingerprint([name, maximum, cap]))
    ledger = Ledger("studio:"+name, maximum=maximum, ceiling=cap*10000, approved=approved)
    stack.callback(ledger.db.close)
    study = Study(ledger)
    history = ledger.history()
    spent = sum(r["cost"] for r in history)
    st.caption(f"{len(history)} requests · ₹{spent/1e6:.6f} reserved · account credit balance unknown")
    hints = []
    if any(r["outcome"] != "ok" for r in history):
        hints.append("Experiment locked. Review history and reconcile usage.")
    if not approved:
        hints.append("Confirm rights and authorize live requests in Experiment settings.")
    if maximum <= len(history) or cap*10000 <= spent:
        hints.append("Set a request limit and spending ceiling with room for the planned calls.")
    if not os.getenv("SARVAM_API_KEY", "").strip():
        hints.append("Set SARVAM_API_KEY in the environment and restart the studio.")
    if ledger.stop_file.exists():
        hints.insert(0, "Emergency stop active. Review usage before manually clearing private/STOP.")
    for hint in hints:
        st.caption(hint)
    if st.button("Emergency stop", disabled=ledger.stop_file.exists() or not history and not approved,
                 help="Available after authorization or a reservation. Blocks future requests across experiments."):
        ledger.stop_file.touch(mode=0o600)
        st.rerun()
    return name, study, history, hints


def workspace(cases, stack):
    w = st.session_state
    st.title("Director Studio")
    st.caption("AI-generated speech · Private experiments auto-save separately from synthetic projects.")
    if notice := w.pop("speech_notice", None):
        st.success(notice)
    if restored := w.pop("speech_restored", None):
        load_pair(restored)
    examples = {**EXAMPLES, **{k: ("en-IN" if k.startswith("EN") else "ml-IN", c.text)
                              for k, c in cases.items()}}

    def pick():
        w.speech_code, w.speech_text = examples[w.speech_example]

    def preset():
        w.tagA, w.tagB = w.contrast
        w.beforeA = w.beforeB = w.afterA = w.afterB = None

    w.setdefault("speech_text", EXAMPLES["English"][1])
    for key in ("pace", "pitch", "loudness", "speech_sample_rate"):
        w.setdefault("speech_"+key, getattr(Settings(), key))
    cols = st.columns(3)
    cols[0].selectbox("Load example", list(examples), key="speech_example", on_change=pick)
    code = cols[1].selectbox("Language", get_args(Language), key="speech_code")
    voice = cols[2].selectbox("Speaker", get_args(Speaker), key="speech_voice")
    text = st.text_area("Original dialogue", key="speech_text", height=80)
    scene = st.text_area("Scene description · for direction only", max_chars=2000, height=80)
    with st.expander("Shared acoustic controls · WAV"):
        cols = st.columns(4)
        settings = Settings(
            pace=cols[0].slider("Pace", .5, 2., step=.05, key="speech_pace"),
            pitch=cols[1].slider("Pitch", -.5, .5, step=.05, key="speech_pitch"),
            loudness=cols[2].slider("Loudness", .1, 2.5, step=.05, key="speech_loudness"),
            speech_sample_rate=cols[3].selectbox("Sample rate", get_args(Rate),
                                                key="speech_speech_sample_rate"))
    cols = st.columns(2)
    cols[0].selectbox("Load contrast", CONTRASTS, format_func=lambda x: " vs ".join(x),
                      key="contrast", on_change=preset)
    w.setdefault("speech_controlled", True)
    controlled = st.checkbox("Controlled comparison · vary emotion only", key="speech_controlled")
    # Render the settings below both previews, but read the gates before any action.
    advice = st.container()
    previews = st.container()
    with st.expander("Experiment settings · request budget & authorization"):
        name, study, history, hints = experiment_settings(stack)
    ledger = study.ledger
    ready = not hints
    price = accounting.tariff()
    tts_ready = bool(price)
    if not tts_ready:
        st.warning("Dry run · Configure verified TTS pricing before generating or regenerating speech.")
    else:
        try:
            model_id()
        except PlanError as exc:
            tts_ready = False
            st.warning(str(exc))
    cols[1].button("Reset controls", on_click=reset)
    common = dict(original=text, language_code=code, speaker=voice, settings=settings)
    base = Script(**common)
    context = fingerprint([text, scene, code, name])
    saved_notes = ledger.stop_file.parent / f"directions-{code}.json"
    if (code, text) in EXAMPLES.values() and saved_notes.is_file():
        advice.text("Saved validation scene: " + VALIDATION_SCENE)
        if advice.button("Review saved 105B directions · offline"):
            try:
                reply = Contrast.model_validate_json(read_private(saved_notes, 16384), strict=True)
                if reply.a.emotion == reply.b.emotion:
                    raise PlanError("Saved directions need distinct emotions.")
            except (OSError, ValueError):
                advice.warning("Saved directions are unavailable or invalid. Continue with manual direction below.")
            else:
                w.advice = (context, reply, set())
    if advice.button("Suggest Directions · 105B", disabled=not (ready and scene.strip()),
                     help="Enter a scene and enable a funded request in Experiment settings."):
        try:
            w.advice = (context, study.suggest(text, scene), set())
            st.rerun()
        except PlanError as exc:
            advice.warning(f"{exc} Continue with manual direction below.")
    if w.get("advice") and w.advice[0] == context:
        for slot, note in zip("AB", (w.advice[1].a, w.advice[1].b)):
            if slot not in w.advice[2]:
                with advice.expander(f"Take {slot} suggestion · {note.intention}"):
                    edit_suggestion(slot, note, context, controlled)
    if w.get("speech_notes", (None, {}))[0] == context:
        for slot, note in w.speech_notes[1].items():
            advice.caption(f"Accepted direction {slot} · {note.intention}: {note.explanation}")
    advice.caption("Intentions such as relief or suspicion are advisory. Only the preview tags are sent. "
                   "Use one short sentence for the strongest effect.")
    pair = []
    for col, slot, default in zip(previews.columns(2), "AB", CONTRASTS[0]):
        with col.container(key="panel_player_"+slot.lower(), border=True):
            st.subheader("Take "+slot)
            w.setdefault("tag"+slot, default)
            tag = st.selectbox("Emotion "+slot, EMOTIONS, key="tag"+slot)
            x, y = st.columns(2)
            before = x.selectbox("Start sound "+slot, [None, *SOUNDS], key="before"+slot)
            after = y.selectbox("End sound "+slot, [None, *SOUNDS], key="after"+slot)
            take_settings = settings
            if not controlled:
                with st.expander("Per-take acoustic controls"):
                    values = {}
                    for field, low, high in (("pace", .5, 2.), ("pitch", -.5, .5), ("loudness", .1, 2.5)):
                        key = f"{slot}_{field}"
                        w.setdefault(key, getattr(settings, field))
                        values[field] = st.slider(f"{field.title()} {slot}", low, high, step=.05, key=key)
                    take_settings = Settings(**values, speech_sample_rate=settings.speech_sample_rate)
            script = Script(**(common | {"settings": take_settings}), emotion=tag, before=before, after=after)
            pair.append(script)
            st.caption("Provider-ready script")
            st.code(script.text, language=None, wrap_lines=True)
            st.caption(f"{len(script.text)} / 500 characters")
    case = code+"-"+fingerprint(base.payload())[:12]
    # Older cases include their original shared control values in the identifier.
    if saved := w.get("speech_case"):
        if saved[:2] == (name, fingerprint(base.payload())):
            case = saved[2]
    st.caption(f"Case {case} · {sum(len(s.text) for s in pair)} characters in a fresh pair")
    valid = True
    try:
        jobs = study.plan(case, pair, controlled=controlled)
        if price:
            costs = [ledger.price("tts", len(s.text)) for _, s, _, _ in jobs]
            st.caption(f"Dry run · {len(jobs)} new requests · ₹{sum(costs)/1e6:.6f} reserved if executed")
            if ready:
                ledger.check(costs)
    except PlanError as exc:
        valid = False
        st.info(str(exc))
    confirmed = st.checkbox("Accept these scripts for synthesis", key="accept_"+fingerprint(
        [name, len(history), *(s.payload() for s in pair)]))
    allowed = bool(ready and tts_ready and confirmed)
    if hints:
        st.caption("Live actions disabled · "+hints[0])
    elif not confirmed:
        st.caption("Review both previews and accept the scripts to enable synthesis.")
    if st.button("Generate Pair", type="primary", disabled=not (allowed and valid), width="stretch"):
        count = study.generate(case, pair, controlled=controlled)
        w.speech_notice = f"{count} fresh · {2-count} cached live recordings"
        st.rerun()
    rows = study.rows(case)
    for col, slot in zip(st.columns(2), "AB"):
        versions = [r for r in rows if r["slot"] == slot]
        if versions:
            with col.container(border=True):
                restored = recordings(study, versions, slot, ready)
                if restored:
                    active = [study.active(track) for s in "AB"
                              if (track := [r for r in rows if r["slot"] == s])]
                    w.speech_restored = active
                    next_base = Script.model_validate_json(active[0]["script"]).model_copy(
                        update={"emotion": "neutral", "before": None, "after": None})
                    w.speech_case = name, fingerprint(next_base.payload()), case
                    st.rerun()
                if st.button("Regenerate "+slot, disabled=not allowed):
                    study.generate(case, pair, slot, controlled)
                    st.rerun()
    with st.expander("Experiment History · private live requests"):
        for row in history:
            st.text(f"{row['started']} UTC · {row['service']} · {row['outcome']} · ₹{row['cost']/1e6:.6f}")
            st.json([json.loads(row["context"]), json.loads(row["details"] or "{}")], expanded=False)
        for r in study.db.execute("SELECT DISTINCT case_id FROM clips WHERE experiment=?", (ledger.name,)):
            saved_rows = study.rows(r[0])
            active = [study.active(track) for s in "AB"
                      if (track := [row for row in saved_rows if row["slot"] == s])]
            if st.button("Reopen "+r[0]):
                w.speech_restored = active
                next_base = Script.model_validate_json(active[0]["script"]).model_copy(
                    update={"emotion": "neutral", "before": None, "after": None})
                w.speech_case = name, fingerprint(next_base.payload()), r[0]
                st.rerun()
    if rows:
        with st.expander("Supervised live-take listening · separate from the archived study"):
            st.caption("For a private operator-led review of this live case. Use the standalone listener app "
                       "for the independent archived comparison.")
            summary = study.summary(case)
            if summary["judgments"] or summary["preference_by_clip"]:
                st.json(summary)
            else:
                st.info("Awaiting independent evaluation.")
            w.setdefault("anonymous", uuid4().hex[:12])
            code = st.text_input("Participant code", key="anonymous")
            st.button("New anonymous code", on_click=lambda: w.update(anonymous=uuid4().hex[:12]))
            task = st.selectbox("Task", ["identify", "A", "B"],
                                format_func=lambda x: "Emotion identification" if x == "identify" else "Revision preference "+x)
            consent = st.checkbox("Listener permission and consent confirmed")
            if st.button("Begin blind round", disabled=not consent, help="Confirm listener permission and consent first."):
                w.speech_trial = (ledger.name, case, code, task, study.blind(case, code, task))
                st.rerun()


def edit_suggestion(slot, note, context, controlled):
    with st.form(f"advice_{context}_{slot}"):
        values = note.model_dump()
        values["emotion"] = st.selectbox("Emotion", EMOTIONS, index=EMOTIONS.index(note.emotion))
        options = (None, *SOUNDS)
        for field in ("before", "after"):
            values[field] = st.selectbox(f"Sound {field} dialogue", options, index=options.index(getattr(note, field)))
        for field, low, high in (("pace", .5, 2.), ("pitch", -.5, .5), ("loudness", .1, 2.5)):
            values[field] = st.number_input(field.title(), low, high, getattr(note, field), step=.05)
        values["explanation"] = st.text_area("Creative reasoning", note.explanation, max_chars=240)
        if controlled:
            st.caption("Acoustic suggestions are advisory in controlled mode. Shared settings remain fixed.")
        col_a, col_b = st.columns(2)
        accept = col_a.form_submit_button("Accept "+slot)
        reject = col_b.form_submit_button("Reject "+slot)
        if accept:
            edited = Performance.model_validate(values)
            st.session_state.update({f"tag{slot}": edited.emotion, f"before{slot}": edited.before,
                                     f"after{slot}": edited.after})
            if not controlled:
                for field in ("pace", "pitch", "loudness"):
                    if (value := getattr(edited, field)) is not None:
                        st.session_state[f"{slot}_{field}"] = value
            notes = st.session_state.get("speech_notes", (None, {}))
            st.session_state.speech_notes = (context, (notes[1] if notes[0] == context else {}) | {slot: edited})
        if reject or accept:
            st.session_state.advice[2].add(slot)


def recordings(study, versions, slot, ready):
    active = study.active(versions)
    n = st.selectbox("Take "+slot, range(1, len(versions)+1), index=versions.index(active),
                     key=f"speech_version_{active['id']}", format_func=lambda i: f"V{i}")
    row = versions[n-1]
    kept = study.db.execute("SELECT id FROM keepers WHERE id=?", (row["id"],)).fetchone()
    st.caption("Saved live · AI-generated WAV" + (" · Preferred" if kept else "") +
               (" · Active" if row["id"] == active["id"] else ""))
    st.audio(row["audio"], format="audio/wav")
    cache = st.session_state.setdefault("live_acoustics", AcousticCache())
    try:
        feature = cache.measure(row["audio"])
        chart(feature, "Waveform", feature.duration, "#E5AD64" if slot == "A" else "#82B7B1")
    except InvalidAudio:
        st.caption("Waveform unavailable for this recording.")
    script = Script.model_validate_json(row["script"])
    st.text(script.text)
    event = next(r for r in study.ledger.history() if r["identity"] == row["identity"])
    details = json.loads(event["details"])
    for warning in details["warnings"]:
        st.warning(warning)
    st.caption(f"{row['latency']} ms · Effective performance unverified · inspect by ear")
    if st.button("Prefer "+slot):
        study.choose(row)
        st.rerun()
    if st.button("Restore "+slot, disabled=row["id"] == active["id"]):
        study.restore(row)
        return True
    if row["parent"] and st.toggle("Compare parent "+slot):
        parent = next(v for v in versions if v["id"] == row["parent"])
        for column, v in zip(st.columns(2), (parent, row)):
            column.caption(f"V{versions.index(v)+1} · Saved live · AI-generated")
            column.audio(v["audio"], format="audio/wav")
            column.text(Script.model_validate_json(v["script"]).text)
            column.json(json.loads(v["measures"]), expanded=False)
    with st.expander("Acoustic measurements "+slot):
        st.caption("Descriptive only. Pitch and energy cannot establish emotion.")
        st.json(json.loads(row["measures"]))
    if row["review"]:
        review = json.loads(row["review"])
        with st.expander("Dialogue fidelity · Saaras"):
            display(align(script.original, review["transcript"]))
            options = list(Review)
            decision = st.selectbox("Human review", options, key=f"review_{row['id']}",
                                    index=options.index(Review(review.get("human_review", Review.PENDING))))
            if st.button("Save review "+slot):
                study.review(row, decision)
                st.rerun()
    else:
        with st.expander("Verify dialogue · Saaras"):
            languages = get_args(ASRLanguage)
            code = st.selectbox("Transcription language", languages, index=languages.index(script.language_code),
                                key=f"asr_language_{row['id']}")
            consent = st.checkbox("Permit Saaras audio transfer "+slot, key=f"asr_{row['id']}_{code}")
            if st.button("Check Words "+slot, disabled=not (ready and consent),
                         help="Permit audio transfer and enable a funded request in Experiment settings."):
                study.verify(row, language_code=code)
                st.rerun()
