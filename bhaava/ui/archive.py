"""Operator views for archived comparisons and aggregate listener evidence."""
import json
import sqlite3
from contextlib import closing

import pandas as pd
import streamlit as st

from bhaava.core.config import ROOT
from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.providers.expressive import LABEL, Script
from bhaava.services.acoustics import compare
from bhaava.services.audio_storage import read_private, write_private
from bhaava.services.beta_listening import EXPERIMENT
from bhaava.services.ledger import fingerprint
from bhaava.services.listener_study import ListenerStudy, OPTIONS, listener_wav
from bhaava.services.live import EXAMPLES, check_audio
from bhaava.services.recordings import Archive, SLOTS, enabled
from bhaava.services.reports import fmt
from bhaava.services.transcripts import Review, align
from bhaava.ui.research import chart, spectrogram
from bhaava.ui.verification import display
from bhaava.utils.audio import tone

COLORS = ("#E5AD64", "#82B7B1")
UNAVAILABLE = (OSError, InvalidAudio, PlanError, ValueError, sqlite3.Error)


def pilot():
    st.subheader("English and Malayalam · four original speech takes")
    st.caption("Recorded pilot · December 25, 2026 · same requested speaker, one fixed line per language")
    st.dataframe([
        {"Language": language, "Dialogue": EXAMPLES[language][1], "Direction": emotion,
         "Median F0 (Hz)": pitch, "RMS (FS)": rms, "Duration (s)": seconds}
        for language, emotion, pitch, rms, seconds in (
            ("English", "Happy", "173.578", "0.132", "1.680"),
            ("English", "Angry", "225.491", "0.161", "1.680"),
            ("Malayalam", "Happy", "247.337", "0.170", "2.160"),
            ("Malayalam", "Angry", "258.170", "0.212", "2.320"))], hide_index=True)
    st.write("**Median pitch change · Angry relative to Happy**")
    for language, delta in (("English", 29.9), ("Malayalam", 4.4)):
        st.progress(delta/100, text=f"{language}  +{delta:.1f}%")
    st.caption("Each bar spans 0–100% change. This small sample cannot establish a language effect or recognition accuracy.")


def recordings():
    archive = Archive.configured()
    return archive.available() if archive and enabled("PRIVATE_PLAYBACK") else []


def direction(clip):
    code, text = EXAMPLES[clip.language]
    return Script(original=text, language_code=code, emotion=clip.emotion)


def ledger_reader():
    path = ROOT / "private/live.sqlite3"
    if path.is_file() and not path.is_symlink() and not path.stat().st_mode & 0o077:
        db = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        return db
    return None


def evidence():
    try:
        if db := ledger_reader():
            with closing(db):
                return {identity: (started, json.loads(details or "{}")) for identity, started, details in
                        db.execute("SELECT identity,started,details FROM attempts WHERE experiment=? AND outcome='ok'",
                                   (EXPERIMENT,))}
    except (sqlite3.Error, ValueError):
        pass
    return {}


def event_for(clip, events):
    return events.get(fingerprint(direction(clip).payload()), (None, {}))


def settings():
    st.title("Settings")
    st.caption("Paid requests default to zero. Live authorization and limits are set per experiment in Director Studio.")
    stop = ROOT / "private/STOP"
    if stop.parent.is_dir() and not stop.parent.is_symlink() and not stop.parent.stat().st_mode & 0o077:
        if st.button("Emergency stop", disabled=stop.exists()):
            stop.touch(mode=0o600)
            st.rerun()
        if stop.exists():
            st.warning("Emergency stop is active. Review usage before clearing the local stop file.")
    st.subheader("Private recording import & recovery")
    archive = Archive.configured()
    if not archive:
        st.info("Set BHAAVA_ARCHIVE and BHAAVA_RECORDING_SOURCE on the local server to enable import.")
        return
    st.caption("Recovery copies exact bytes from the originals; it does not generate replacement speech.")
    attested = st.checkbox("I confirm the source contains the four original recordings and local retention is permitted.")
    if st.button("Import / verify / recover", disabled=not attested):
        for language, emotion in SLOTS:
            try:
                state = archive.import_slot(language, emotion)
            except PlanError as exc:
                state = str(exc)
            except UNAVAILABLE:
                state = "Unavailable · check source WAV or private archive integrity"
            st.write(f"{language} · {emotion.title()} — {state}")
    st.caption("Private playback " + ("enabled." if enabled("PRIVATE_PLAYBACK") else "disabled."))


def library(state):
    st.title("Recording Library")
    st.caption("Private archive · AI-generated speech · no new requests on replay")
    clips = recordings()
    if not clips:
        st.info("No eligible archived speech. Open Settings to check import and playback permissions.")
    language = st.selectbox("Language", ["All", *EXAMPLES])
    search = st.text_input("Search archived speech by language, emotion or dialogue").casefold().strip()
    events = evidence()
    matching = [c for c in clips if (language == "All" or c.language == language)
                and search in (c.label + " " + direction(c).original).casefold()]
    if clips and not matching:
        st.info("No recordings match these filters.")
    for clip in matching:
        script = direction(clip)
        date, _ = event_for(clip, events)
        with st.container(border=True):
            st.write(f"**{clip.label}** · {date[:10]+' UTC' if date else 'Generation date unavailable'}")
            st.text(script.original)
            st.audio(clip.audio, format="audio/wav")
    if len(matching) >= 2 and st.toggle("Compare any two archived recordings"):
        columns = st.columns(2)
        first = columns[0].selectbox("First recording", matching, format_func=lambda c: c.label)
        others = [c for c in matching if c != first]
        second = columns[1].selectbox("Second recording", others, format_func=lambda c: c.label)
        signals(state, [first, second], events)
    if enabled("PRIVATE_PLAYBACK") and st.toggle("Browse saved studio speech"):
        live_library(state)
    st.caption("Saved test tones are available under Director Studio → Projects.")


def live_library(state, revisions=False):
    db = ledger_reader()
    if not db:
        st.info("No saved speech experiments.")
        return
    with closing(db):
        present = db.execute("SELECT 1 FROM sqlite_master WHERE name='clips'").fetchone()
        entries = db.execute("""SELECT c.id,c.parent,c.slot,c.script,a.started
                                FROM clips c LEFT JOIN attempts a ON c.experiment=a.experiment
                                  AND c.identity=a.identity
                                WHERE (?=0 OR c.parent IS NOT NULL) ORDER BY c.rowid DESC LIMIT 250""",
                             (int(revisions),)).fetchall() if present else []
        if not entries:
            st.info("No saved speech revisions." if revisions else "No saved studio speech.")
            return
        labels = {}
        for row in entries:
            script = Script.model_validate_json(row["script"])
            labels[row["id"]] = (f"{script.language_code} · {script.emotion.title()} · "
                                 f"Take {row['slot']} · {row['started'] or 'Unknown date'}")
        search = st.text_input("Filter saved studio recordings").casefold().strip()
        choices = [row["id"] for row in entries if search in labels[row["id"]].casefold()]
        if not choices:
            st.info("No recordings match this filter.")
            return
        uid = st.selectbox("Saved speech recording", choices, format_func=labels.__getitem__)
        current = db.execute("SELECT * FROM clips WHERE id=?", (uid,)).fetchone()
        pair = [current]
        if revisions:
            parent = db.execute("SELECT * FROM clips WHERE id=? AND experiment=?",
                                (current["parent"], current["experiment"])).fetchone()
            if parent is None:
                st.warning("Parent recording unavailable.")
                return
            pair.insert(0, parent)
        for col, row, color in zip(st.columns(2) if revisions else [st.container()], pair, COLORS):
            with col.container(border=True):
                check_audio(row)
                script = Script.model_validate_json(row["script"])
                st.caption(("Parent" if row == pair[0] else "Revision") if revisions else "Saved AI-generated speech")
                st.code(script.text, language=None)
                st.audio(row["audio"], format="audio/wav")
                feature = state.acoustics.measure(row["audio"])
                chart(feature, "Waveform", feature.duration, color)


def live_history():
    if db := ledger_reader():
        with closing(db):
            rows = db.execute("""SELECT experiment,service,outcome,COUNT(*) AS requests,SUM(cost) AS reserved_micro_inr
                                 FROM attempts GROUP BY experiment,service,outcome""").fetchall()
        if rows:
            st.subheader("Private reservations")
            st.caption("Verified-price reservations and unknown costs are shown separately from actual charges.")
            st.dataframe([dict(row) for row in rows], hide_index=True)


def signals(state, clips, events):
    features = [state.acoustics.measure(c.audio) for c in clips]
    duration = max(f.duration for f in features)
    nyquist = max(f.rate for f in features)/2
    for col, clip, feature, color in zip(st.columns(2), clips, features, COLORS):
        with col.container(border=True):
            st.markdown(f"**{clip.label}**")
            st.audio(clip.audio, format="audio/wav")
            st.caption("Waveform · full scale ±1")
            chart(feature, "Waveform", duration, color)
            st.caption("Speech activity proxy · 10 ms RMS blocks; quiet blocks below −45 dBFS")
            chart(feature, "RMS", duration, color)
            st.caption("Estimated voiced F0 contour · 0–1,000 Hz")
            chart(feature, "Pitch", duration, color)
            st.caption(f"Spectrogram · 0–{nyquist:,.0f} Hz · time 0–{duration:.2f} s")
            spectrogram(feature, duration, nyquist)
            voiced = [p for p in feature.contour if p is not None]
            if voiced:
                st.caption("Pitch distribution · voiced frames per 25 Hz bin")
                bins = pd.Series([int(v//25)*25 for v in voiced]).value_counts().sort_index()
                st.bar_chart(bins.rename("Frames"), color=color, height=145)
            _, event = event_for(clip, events)
            latency = event.get("latency_ms")
            st.caption(f"Request latency: {latency:.0f} ms" if latency is not None else "Request latency unavailable")
            if event.get("warnings") == []:
                st.caption("Provider warnings: none reported")
            elif "warnings" in event:
                st.caption("Provider flagged the request; review the original ledger.")
            else:
                st.caption("Provider warning record unavailable")
    st.dataframe([{"Measure": label, "First": fmt(x), "Second": fmt(y), "Δ": fmt(d),
                   "Δ %": f"{d/x:+.1%}" if d is not None and x else "—"}
                  for label, x, y, d in compare(*features)], hide_index=True)
    st.caption("Pitch describes estimated vocal periodicity; RMS describes signal strength. Silence includes clip "
               "edges. Active RMS spread describes within-clip level contrast (P95−P10); it is not device "
               "dynamic range. These features cannot verify emotion.")


def dashboard(state):
    st.title("Research Dashboard")
    st.caption("Within each language: identical dialogue and requested speaker, Happy versus Angry.")
    st.write("**Pilot finding:** Angry had higher median F0 and RMS in both recorded pairs.")
    st.caption("Four genuine recordings, one speaker configuration, two lines. Read the research report for exact values.")
    scope = st.radio("Evidence", ["Acoustic comparison", "Independent listeners", "Transcript evaluation"],
                     horizontal=True)
    if scope == "Independent listeners":
        return participant_results()
    if scope == "Transcript evaluation":
        return archive_review()
    clips = recordings()
    if clips:
        groups = {"English pair": "English", "Malayalam pair": "Malayalam",
                  "Across languages · Happy": "happy", "Across languages · Angry": "angry"}
        group = st.selectbox("Comparison", list(groups))
        selected = [c for c in clips if groups[group] in (c.language, c.emotion)]
        if len(selected) == 2:
            signals(state, selected, evidence())
        else:
            st.info("This comparison needs both original recordings.")
    else:
        pilot()
        st.caption("Original recordings remain private. These published values are independent of the test tones.")
    st.caption("Developer observation: Happy and Angry were distinguishable; Malayalam sounded natural and native "
               "to the developer. Independent recognition and model interpretations are separate evidence.")


def archive_review():
    root = Archive.configured()
    clips = recordings()
    reviewed = [(c, root.root / f"{c.entry.digest}.transcript.json") for c in clips]
    reviewed = [(c, p) for c, p in reviewed if p.is_file()]
    if not reviewed:
        st.info("No archived transcript available. See the separate Saaras validation command in the installation guide.")
        return
    clip, path = st.selectbox("Verified take", reviewed, format_func=lambda x: x[0].label)
    try:
        review = json.loads(read_private(path, 1_000_000))
        script = direction(clip)
        if (not isinstance(review, dict) or review.get("language") != script.language_code
                or not isinstance(review.get("transcript"), str) or not review["transcript"].strip()):
            raise ValueError
        alignment = align(script.original, review["transcript"])
        raw_wer, raw_cer = alignment.raw_wer, alignment.raw_cer
        prior = Review(review.get("human_review", Review.PENDING))
    except (OSError, ValueError, TypeError):
        st.error("Private review unavailable or incompatible with this take. Check the archive locally.")
        return
    st.caption("Saaras · saved private review · offline playback and comparison")
    st.audio(clip.audio, format="audio/wav")
    st.write("**Normalized comparison** · NFC, case folding and edge punctuation removal")
    display(alignment)
    def percent(value):
        return "N/A" if value is None else f"{value:.2%}"
    st.write(f"Raw WER: **{percent(raw_wer)}** · Raw CER: **{percent(raw_cer)}**")
    st.caption("Raw WER splits on whitespace and keeps punctuation. CER counts Unicode code points including spaces.")
    if alignment.original.endswith(".") and alignment.transcript == alignment.original[:-1]:
        st.info("Only the final full stop differs. Both texts match after normalization. No cause assigned.")
    options = list(Review)
    decision = st.selectbox("Human review", options,
                            index=options.index(prior),
                            key=f"archive_review_{clip.entry.digest}")
    if st.button("Save human review"):
        review["human_review"] = decision.value
        write_private(path, json.dumps(review, ensure_ascii=False).encode(), replace=True)
        st.success("Review saved privately.")


def participant_results():
    st.subheader("Independent listening")
    archive = Archive.configured()
    if not archive or not (archive.root / "listening.sqlite3").is_file():
        st.info("Independent listening is outside the current project scope. Awaiting independent evaluation "
                "in any future study. No recognition rate available.")
        return
    study = ListenerStudy(archive)
    with closing(study.db):
        result = study.summary()
    group = result["groups"]["Overall"]
    st.write(f"{result['participants']} completed participants · {result['incomplete']} incomplete · "
             f"{group['judgments']} eligible judgments")
    if not group["judgments"]:
        st.info("Awaiting independent evaluation. No recognition rate available.")
        return
    for name, item in result["groups"].items():
        st.write(f"**{name}:** {item['correct']}/{item['judgments']} correct · {item['accuracy']:.1%}")
        if bounds := item["interval"]:
            st.caption(f"Exploratory 95% participant bootstrap interval: {bounds[0]:.1%}–{bounds[1]:.1%}")
        st.table(pd.DataFrame(item["confusion"]).T)
    for category in ("confidence", "naturalness", "pronunciation", "consistency"):
        item = result[category]
        st.write(f"{category.title()}: median {item['median']} / 5 (n={item['n']})")
    st.caption("Unsure counts as unsuccessful. Intervals require at least 10 completed participants and observed "
               "between-person variation. Any interval is conditional on these clips.")


def public_demo():
    st.caption("Public rehearsal · synthetic test tones. Neither clip contains speech.")
    for col, label, hz in zip(st.columns(2), ("Clip 1", "Clip 2"), (440, 660)):
        col.write(label)
        col.audio(tone(hz), format="audio/wav")
    st.caption("Listen for pitch, then open Research Dashboard for the genuine, aggregate speech findings.")
    if st.toggle("Reveal the speech experiment"):
        pilot()


def demo(state):
    st.title("Same words. Same voice. Can you hear the difference?")
    clips = recordings() if enabled("PRIVATE_DEMO") else []
    pairs = {language: [clip for clip in clips if clip.language == language] for language in EXAMPLES}
    languages = [language for language, pair in pairs.items() if len(pair) == 2]
    if not languages:
        public_demo()
        return
    language = st.selectbox("Demo language", languages)
    pair = pairs[language]
    if f"demo_{language}" not in st.session_state:
        from random import SystemRandom
        st.session_state[f"demo_{language}"] = SystemRandom().sample(range(2), 2)
    pair = [pair[i] for i in st.session_state[f"demo_{language}"]]
    st.caption(f"Private playback · {LABEL} · informal demo, responses are not recorded.")
    for i, (col, clip) in enumerate(zip(st.columns(2), pair), 1):
        col.write(f"Clip {i}")
        col.audio(listener_wav(clip.audio), format="audio/wav")
        col.radio(f"Intended emotion for clip {i}", OPTIONS, index=None, horizontal=True,
                  key=f"guess_{language}_{i}")
    if st.toggle("Reveal dialogue and direction", key=f"reveal_{language}"):
        st.write(f"**Both clips:** {direction(pair[0]).original}")
        for i, clip in enumerate(pair, 1):
            script = direction(clip)
            st.write(f"**Clip {i}** · {clip.emotion.title()} · speaker `{script.speaker}`")
            st.code(script.text, language=None)
        st.caption("Shared pace 1.0 · pitch 0 · loudness 1.0 · no sound effects.")
        if st.toggle("Compare measured acoustics"):
            signals(state, pair, evidence())
