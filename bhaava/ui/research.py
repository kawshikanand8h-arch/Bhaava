import numpy as np
import streamlit as st

from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.acoustics import compare
from bhaava.services.experiments import ExperimentStore
from bhaava.services.perception import preferences, score
from bhaava.services.projects import recording
from bhaava.services.reports import fmt, language_rows, reports
from bhaava.ui.theme import graphic


def chart(f, kind, duration, color):
    width = 720
    scale = width / duration
    bands = "".join(f'<rect x="{a*scale:.2f}" y="0" width="{(b-a)*scale:.2f}" height="100" fill="#524330"/>'
                    for a, b in f.pauses)
    if kind == "Waveform":
        step = f.duration * scale / len(f.waveform)
        path = "".join(f"M{step*i:.1f} {50-49*lo:.2f}V{50-49*hi:.2f}" for i, (lo, hi) in enumerate(f.waveform))
    else:
        energy = kind == "RMS"
        values = f.energy if energy else f.contour
        path, move = "", True
        for i, v in enumerate(values):
            if v is None:
                move = True
                continue
            t = i*f.block/f.rate if energy else .02+i*f.hop/f.rate
            y = 99-97*v/(1 if energy else 1000)
            path += f"{'M' if move else 'L'}{t*scale:.2f} {y:.2f}" + ("h.1" if move else "")
            move = False
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 100" preserveAspectRatio="none">
    <rect width="720" height="100" fill="#101113"/>{bands}
    <path d="M0 50H720M0 99H720" stroke="#30343B"/>
    <path d="{path}" fill="none" stroke="{color}" stroke-width="2"/></svg>"""
    st.html(graphic(svg, kind, width="100%", height=70))


def spectrogram(f, duration, nyquist):
    # Common coordinates. Maximum pooling retains narrow frequency ridges.
    rows, cols = 128, 480
    db = f.spectrogram
    bins = np.linspace(0, db.shape[1], rows, endpoint=False, dtype=int)
    field = np.maximum.reduceat(db, bins, axis=1)
    frequencies = (np.arange(rows)*nyquist/rows/(f.rate/2)*rows).astype(int)
    times = np.arange(cols)*duration/cols
    indices = np.clip(np.rint((times-.02)*f.rate/f.hop).astype(int), 0, len(db)-1)
    grid = field[indices][:, frequencies.clip(max=rows-1)].T
    grid[frequencies >= rows] = -90
    grid[:, times >= f.duration] = -90
    level = np.clip((grid[::-1]+90)/90, 0, 1)
    rgb = np.stack([np.interp(level, [0, .45, 1], channel) for channel in
                    ((16, 56, 255), (17, 115, 200), (19, 120, 107))], axis=-1)
    st.image(rgb.astype(np.uint8), width="stretch")


def pair_view(state, versions):
    if any(not v.permissions.allow_playback or v.take.metadata.source != "fixture" for v in versions):
        st.warning("Analysis is unavailable for these recordings.")
        return
    features = [state.acoustics.measure(v.take.audio) for v in versions]
    duration = max(f.duration for f in features)
    high = max(f.rate for f in features)/2
    st.caption("Synthetic fixture · decoded PCM · descriptive only. Shaded bands mark internal pauses.")
    for col, v, f, color in zip(st.columns(2), versions, features, ("#E5AD64", "#82B7B1")):
        with col.container(key=f"panel_signal_{v.revision_id}"):
            st.write(f"**{v.label}** · {v.take.metadata.case_id} · {f.rate} Hz sampling")
            st.audio(v.take.audio, format="audio/wav")
            st.caption("Waveform · −1 to +1 full scale")
            chart(f, "Waveform", duration, color)
            st.caption("RMS · 0 to 1 full scale")
            chart(f, "RMS", duration, color)
            if f.voiced:
                st.caption("Pitch · 0 to 1,000 Hz")
                chart(f, "Pitch", duration, color)
            else:
                st.caption("Pitch · N/A")
            st.caption(f"Spectrogram · 0 to {high:,.0f} Hz ↑ · −90 to 0 dBFS")
            spectrogram(f, duration, high)
            st.caption(f"0 s  ─────  Time →  {duration:.3f} s · {f.pause_count} internal pauses")
            st.caption(f"Recording {v.take.metadata.take_id}")
    st.table([{"Measure": label, "First": fmt(x), "Second": fmt(y), "Δ 2−1": fmt(d)}
              for label, x, y, d in compare(*features)])


def perception(state):
    overall, cases, languages = score(state.completed, state.frozen)
    st.caption("Independent listener evaluation · frozen speech pairs only")
    if overall.rate is None:
        st.info("Awaiting independent evaluation")
    else:
        st.write(f"Recognition: {overall.correct}/{overall.completed} · {overall.rate:.1%}")
    st.caption(f"{len(overall.people)} listeners · {overall.completed} judgments · {len(overall.clips)} clips · "
               f"{len(overall.cases)} cases · {overall.skipped} skipped · {overall.missing} missing")
    st.caption("Unsure counts as unsuccessful. Repeated judgments do not increase the participant count. "
               "Results are descriptive; no population or causal inference.")
    if cases:
        st.table([{"Group": k, "Correct": g.correct, "Wrong": g.incorrect, "Unsure": g.unsure,
                   "Completed": g.completed, "Skipped": g.skipped, "Missing": g.missing}
                  for k, g in [("Overall", overall), *languages.items(), *cases.items()]])
        with st.expander("Ratings and paired choices by target · confidence ≥4 is high"):
            st.json({k: g.describe() for k, g in [("Overall", overall), *cases.items()]})
    st.caption(f"Offline simulation · {sum(s.simulation for s in state.completed)} completed sessions excluded.")


def history(state, feedback):
    if state.provider != "Offline tones" or not Fixture.capabilities.allow_sheet:
        st.warning("Experiment reports unavailable under current permissions.")
        return
    store = ExperimentStore(state.root)
    docs, bad = store.history()
    if bad:
        st.warning(f"Skipped {bad} unreadable run manifests.")
    if not docs:
        st.info("No local simulations yet. For speech findings, open Research Dashboard.")
        st.code("python -m bhaava.evaluate --simulate --reports")
        return
    doc = st.selectbox("Synthetic fixture runs", docs, format_func=lambda d:
                       f"{d.run.created:%Y-%m-%d %H:%M UTC} · {str(d.run.experiment_id)[:8]}")
    uid = doc.run.experiment_id
    st.caption(f"Run {uid} · seed {doc.run.config.seed} · offline simulation only")
    if feedback:
        st.info("Live feedback pending. The template contains no provider findings.")
    else:
        s = doc.summary()
        st.write(f"Fresh successes: {s.successful}/{s.requests} · Median fresh success: {fmt(s.median_ms)} ms · "
                 f"{s.hits} cached · {s.missing} unfilled slots")
        st.table(list(language_rows(doc)))
        if state.project_id and uid not in state.experiment_ids and st.button("Link run to current project"):
            state.experiment_ids += (uid,)
            st.success("Linked in memory. Save the project to keep the reference.")
        if uid in state.experiment_ids:
            st.caption("Linked to this project")
        with st.expander("Case and revision audit"):
            for a in doc.result.attempts:
                m = a.metadata
                st.caption(f"{m.case_id} / {m.take} · {m.request.direction.value} Hz · "
                           f"{'cached' if a.cached else m.status} · {a.revision_id}")
        for a in doc.result.attempts:
            if a.parent and a.digest:
                p = next(t for t in doc.result.attempts if t.revision_id == a.parent)
                st.write(f"Controlled follow-up · {a.metadata.case_id} · frequency only")
                for col, version in zip(st.columns(2), (p, a)):
                    col.caption(f"{version.metadata.request.direction.value} Hz · synthetic")
                    col.audio(recording(store.folder, version.metadata, version.digest), format="audio/wav")
    if st.toggle("Prepare Markdown downloads"):
        for name, text in reports(store, doc, state.acoustics).items():
            if feedback == (name == "BETA_FEEDBACK.md"):
                st.download_button(name, text, name, "text/markdown", on_click="ignore")
                if feedback:
                    st.markdown(text)


def section(state, name):
    if name == "Listener Evaluation":
        return perception(state)
    if name == "Dialogue Fidelity":
        st.info("Saaras offline · no speech clips reviewed. Confirmed errors and uncertain reviews: N/A.")
        for identity, result in state.practice.items():
            st.caption("Offline text demonstration · excluded from speech evidence")
            st.text(f"{result.original}\n{result.transcript}")
            st.write(f"WER: {'N/A' if result.wer is None else format(result.wer, '.2%')} · "
                     f"{state.practice_reviews.get(identity, 'Pending review')}")
        return
    try:
        if name in ("Experiment History", "Beta Feedback"):
            return history(state, name == "Beta Feedback")
        if state.provider != "Offline tones" or not Fixture.capabilities.allow_playback:
            st.warning("Recording analysis unavailable under current permissions.")
            return
        if not state.tracks:
            st.info("Generate a complete pair or reopen a project in Director Studio.")
            return
        if name == "Acoustic Analysis":
            pair_view(state, [state.tracks[s].current for s in "ab"])
            return
        pairs = [(p, v) for h in state.tracks.values() for v in h.versions
                 for p in h.versions if p.revision_id == v.parent_id]
        if not pairs:
            st.info("Revise a take in Director Studio to compare it with its parent.")
            return
        pair = st.selectbox("Parent → revision", pairs, format_func=lambda x: f"{x[0].label} → V{x[1].number}")
        st.caption("Changed: " + ", ".join(pair[1].changed) +
                   f" · frequency {pair[0].direction.setting.value} → {pair[1].direction.setting.value} Hz")
        pair_view(state, pair)
        for simulated, label in [(False, "Independent preference"), (True, "Offline preference practice")]:
            counts = preferences([r for r in state.preferences if r.versions == pair], simulation=simulated)
            n = sum(counts.values()) - counts["Skip"]
            st.write(f"{label} · {n} completed")
            st.caption(" · ".join(f"{k}: {v}" for k, v in counts.items()))
        st.caption("Preference does not measure recognition accuracy.")
    except (InvalidAudio, ValueError, OSError):
        st.error("Recording or run unavailable. Check integrity and private storage permissions.")
