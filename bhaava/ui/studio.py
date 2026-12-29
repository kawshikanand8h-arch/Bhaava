import asyncio

import streamlit as st
from pydantic import ValidationError

from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.providers.expressive import LABEL
from bhaava.providers.fixture import Fixture
from bhaava.services.cache import AudioCache
from bhaava.services.exports import direction_sheet, export_audio, permitted
from bhaava.services.revisions import RevisionComparison
from bhaava.services.validation import BUCKETS
from bhaava.ui.session_state import Studio, draft_for
from bhaava.ui import directions, projects, verification
from bhaava.ui.theme import graphic
from bhaava.utils.waveform import envelope


@st.cache_data(max_entries=48, show_spinner=False)
def fixture_waveform(audio, color):
    duration, peaks = envelope(audio, width=1100)
    # A shared, symmetric square-root scale keeps quiet peaks visible without clipping.
    def y(value):
        return 32 - (1 if value >= 0 else -1) * abs(value)**0.5 * 31

    path = "".join(f"M{x} {y(hi):.1f}V{y(lo):.1f}" for x, (lo, hi) in enumerate(peaks))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {len(peaks)} 64"
        preserveAspectRatio="none"><path d="M0 32H{len(peaks)}" stroke="#30343B"/>
        <path d="{path}" stroke="{color}" stroke-width="1" fill="none"/></svg>"""
    return duration, graphic(svg, "PCM waveform", width="100%", height=54)


def playback(take, color):
    try:
        duration, image = fixture_waveform(take.audio, color)
    except InvalidAudio:
        st.error("Invalid WAV. Generate again to replace the damaged take.")
        return
    st.html(image)
    st.audio(take.audio, format="audio/wav")
    st.caption(f"Synthetic tone  ·  {take.metadata.request.direction.value} Hz  ·  {duration:.2f} s  ·  WAV")


def player(state, slot):
    letter = slot.upper()
    result = state.result
    take = getattr(result.pair, slot)
    version = state.tracks[slot].current if state.tracks else None
    cached = letter in result.cache_hits or (version and version.cache_hit)
    status = "Cached" if cached else "Local"
    if version:
        status = f"V{version.number} · {status}"
        if state.selected and state.selected.revision == version:
            status = '<span style="color:#E5AD64">Selected</span> · ' + status
    with st.container(key=f"panel_player_{slot}"):
        st.html(f'<div class="take {"second" if slot == "b" else ""}">'
                f'<b>TAKE {letter}</b><span>{take.metadata.case_id} · {status}</span></div>')
        if take.audio:
            playback(take, "#E5AD64" if slot == "a" else "#82B7B1")
        else:
            st.error(take.metadata.error)


def panel(state, slot, disabled):
    letter = slot.upper()
    with st.container(key=f"panel_{slot}"):
        st.html(f'<div class="take {"second" if slot == "b" else ""}">'
                f'<b>DIRECT TAKE {letter}</b></div>')
        emotion, frequency = st.columns([1.6, 1])
        emotion.text_input(f"Intention {letter}", key=f"emotion_{slot}", max_chars=80)
        frequency.selectbox(f"Test tone {letter}", sorted(
            (d.value for d in Fixture.capabilities.directions), key=int),
            format_func=lambda v: f"{v} Hz", key=f"frequency_{slot}", disabled=disabled)
        st.text_area(f"Scene {letter}", key=f"context_{slot}", height=78)
        if not disabled and state.tracks:
            return st.button(f"Revise Take {letter}", width="stretch")
    return False


def versions(state):
    indicator = st.empty()
    if state.selected:
        indicator.html(f'<div class="take"><b>Selected · {state.selected.revision.label}</b></div>')
    with st.expander("Revision History", key="history"):
        slot = st.radio("Performance", ["a", "b"], format_func=lambda s: f"Take {s.upper()}",
                        horizontal=True, key="track")
        history = state.tracks[slot]
        versions = history.versions
        for v in versions:
            parent = next((p.number for p in versions if p.revision_id == v.parent_id), None)
            diff = "Baseline" if not parent else f"From V{parent} · " + ", ".join(
                "frequency" if f == "setting" else f for f in v.changed)
            st.caption(f"{v.label} · {v.direction.setting.value} Hz · {diff}"
                       + (" · Active" if v == history.current else ""))
        reference = str(history.current.revision_id)
        number = st.selectbox("Version", range(1, len(versions)+1), index=history.active-1,
                              format_func=lambda n: f"V{n}", key=f"version_{reference}")
        chosen = history.get(number)
        st.text(f"{chosen.direction.intention} · {chosen.direction.scene}")
        left, right = st.columns(2)
        if left.button("Select Take", width="stretch"):
            state.select(slot, number)
            st.rerun()
        if right.button("Restore Version", disabled=state.dirty or number == history.active,
                        width="stretch"):
            state.restore(slot, number)
            st.session_state.sync_draft = True
            st.rerun()
        if len(versions) > 1:
            others = [v.number for v in versions if v.number != number]
            parent = next((v.number for v in versions if v.revision_id == chosen.parent_id), others[-1])
            before = st.selectbox("Compare against", others, index=others.index(parent),
                                  format_func=lambda n: f"V{n}", key=f"other_{reference}_{number}")
            if st.toggle("Compare Versions", key=f"compare_{slot}"):
                comparison = RevisionComparison.between(history, before, number)
                for col, v, color in zip(st.columns(2), (comparison.before, comparison.after),
                                         ("#E5AD64", "#82B7B1")):
                    with col:
                        st.write(v.label)
                        st.text(v.direction.intention)
                        playback(v.take, color)
        else:
            st.caption("Change a test frequency and click Revise Take to compare versions.")
        downloads(chosen, state.selected)


def downloads(chosen, selected):
    caps = Fixture.capabilities
    st.caption("Test WAV downloads contain tones, not speech. The sheet excludes scripts and scenes.")
    for col, label, version in zip(st.columns(2), ("Export Version", "Export Selected Take"),
                                   (chosen, selected.revision if selected else None)):
        if version and permitted(version, caps, audio=True):
            try:
                name, audio = export_audio(version, caps)
                col.download_button(label, audio, name, "audio/wav", on_click="ignore",
                                    key=f"{label}_{version.revision_id}", width="stretch")
            except (InvalidAudio, PlanError):
                col.error("Audio integrity check failed.")
        else:
            col.button(label, disabled=True, width="stretch")
            col.caption("Select a keeper first." if not version else "Audio export not permitted.")
    if permitted(chosen, caps, audio=False):
        st.download_button("Redacted direction sheet", direction_sheet(chosen, caps),
                           "bhaava-direction.txt", "text/plain", on_click="ignore")


def show(state: Studio, cases, *, public_only: bool = False):
    widgets = st.session_state
    if public_only:
        state.provider = "Offline tones"
        if state.cache.root is not None:
            state.cache = AudioCache()
    if widgets.pop("project_reset", False):
        widgets.update(state.draft)
        widgets["disk_mode"] = bool(state.cache.root)
        widgets["provider"] = state.provider
        widgets["project_name"] = state.project_name
    if widgets.pop("sync_draft", False):
        widgets.update(state.draft)
    # A durable draft survives Streamlit's cleanup of widgets on other pages.
    for key, value in state.draft.items():
        widgets.setdefault(key, value)
    widgets.setdefault("provider", state.provider)
    widgets.setdefault("disk_mode", state.cache.root is not None)

    def example_changed():
        if widgets.example == "CUSTOM":
            values = dict(draft_for(cases["EN01"]), example="CUSTOM", dialogue="",
                          emotion_a="", emotion_b="", context_a="", context_b="",
                          language=widgets.language)
        else:
            values = draft_for(cases[widgets.example])
        widgets.update(values)

    def provider_changed():
        state.provider = widgets.provider

    if not public_only and state.provider == LABEL:
        from bhaava.ui.live import show as speech_studio
        st.selectbox("Provider", ["Offline tones", LABEL], key="provider", on_change=provider_changed)
        speech_studio(cases)
        return

    title, storage = st.container(key="studio_title").columns([4, 1], vertical_alignment="center")
    title.title("Director Studio")
    if public_only:
        storage.caption("Session memory only")
        disk = False
    else:
        disk = storage.toggle("Save locally", key="disk_mode",
                              help="Off: audio and responses stay in this session. On: save new outputs privately under data/.")
    if disk != (state.cache.root is not None):
        state.cache = AudioCache(state.root if disk else None)
    if widgets.get("project_notice"):
        st.success(widgets.pop("project_notice"))
    if state.recovery_warning:
        st.warning(state.recovery_warning)
    unavailable = state.provider != "Offline tones"
    st.caption("One line, two directions. Generate a pair to compare synthetic tones. Only frequency changes the sound.")
    settings = st.container(key="settings")
    example, language, provider, voice = settings.columns([1.35, 1.1, 1, .85])
    example.selectbox("Example", [*sorted(cases), "CUSTOM"], key="example",
                      format_func=lambda v: f"{v} · {cases[v].text}" if v in cases else "Custom dialogue",
                      on_change=example_changed)
    language.selectbox("Language", list(BUCKETS.values()), key="language")
    if public_only:
        provider.selectbox("Provider", ["Offline tones"], disabled=True)
    else:
        provider.selectbox("Provider", ["Offline tones", LABEL], key="provider", on_change=provider_changed)
    voice.selectbox("Speaker", ["Unavailable" if unavailable else "Oscillator"], disabled=True)
    script, action = st.container(key="script").columns([3, 1], vertical_alignment="center")
    script.text_area("Shared dialogue", height=70, key="dialogue", placeholder="Write a line for both takes…")
    with action.form("render_pair", border=False):
        st.caption("Private local files" if disk else "Memory only")
        submit = st.form_submit_button("Generate Pair", type="primary", disabled=unavailable,
                                       width="stretch")
    warning = st.empty()
    retry = None
    if state.result and not unavailable:
        for slot, column in zip("ab", st.columns(2)):
            with column:
                player(state, slot)
    revise = None
    for slot, column in zip("ab", st.columns(2)):
        with column:
            if panel(state, slot, unavailable):
                revise = slot.upper()
    state.draft = {key: widgets[key] for key in state.draft}
    if state.result and not unavailable:
        if state.result.storage_errors:
            st.warning("Local save failed. Check directory permissions or switch off Save locally.")
        if state.dirty:
            warning.warning("Unrendered changes. Players still contain the previous pair.")
        else:
            for take in (state.result.pair.a, state.result.pair.b):
                if not take.audio and st.button(f"Retry take {take.metadata.take}"):
                    retry = take.metadata.take
    if (submit or retry or revise) and not unavailable:
        try:
            with st.spinner("Preparing test audio…"):
                asyncio.run(state.render_pair(cases.get(widgets.example), retry, revise))
        except ValidationError:
            st.error("Enter the dialogue, both intentions and both scene descriptions.")
        except PlanError as exc:
            if state.draft["frequency_a"] == state.draft["frequency_b"]:
                st.error("Both takes would sound identical. Choose different test frequencies. No calls made.")
            else:
                st.error(str(exc))
        else:
            st.rerun()
    if state.tracks and not unavailable:
        versions(state)
        verification.show(state)
    if not unavailable:
        directions.show(state)
    if not public_only:
        projects.manage(state, cases)
