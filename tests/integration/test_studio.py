from streamlit.testing.v1 import AppTest

from bhaava.core.config import ROOT
from bhaava.providers.fixture import Fixture


def launch():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=12).run()
    assert not app.exception
    return app


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


def go(app, workspace):
    app.radio(key="workspace").set_value(workspace).run()
    assert not app.exception


def test_start_and_unavailable():
    app = launch()
    assert len(app.selectbox(key="example").options) == 13
    assert app.text_area(key="dialogue").value == "You made it."
    app.selectbox(key="provider").select("Sarvam's latest TTS model").run()
    assert app.warning and next(b for b in app.button if b.label == "Generate Pair").disabled
    assert [h.value for h in app.subheader][:2] == ["Take A", "Take B"]
    assert len(app.code) == 2
    assert any(e.label.startswith("Experiment settings") for e in app.expander)
    assert app.session_state.studio.attempts == 0


def test_draft_navigation_and_stale_audio():
    app = launch()
    app.selectbox(key="example").select("ML01").run()
    assert app.text_area(key="dialogue").value == "നീ വന്നല്ലോ."
    click(app, "Generate Pair")
    app.text_area(key="dialogue").set_value("നീ വന്നല്ലോ!").run()
    assert app.warning and app.session_state.studio.dirty
    go(app, "Session Results")
    go(app, "Director Studio")
    assert app.text_area(key="dialogue").value == "നീ വന്നല്ലോ!"
    assert app.session_state.studio.fixtures == 2
    click(app, "Generate Pair")
    assert app.session_state.studio.result.pair.a.metadata.case_id == "CUSTOM"


def test_ui_cache_and_two_rounds(monkeypatch):
    calls = []
    original = Fixture.synthesize

    async def count(self, request, key):
        calls.append(request)
        return await original(self, request, key)

    monkeypatch.setattr(Fixture, "synthesize", count)
    app = launch()
    click(app, "Generate Pair")
    click(app, "Generate Pair")
    assert len(calls) == 2 and app.session_state.studio.hits == 2
    go(app, "Blind Listening")
    for _ in range(2):
        click(app, "Start simulation")
        active = app.session_state.studio.session
        assert active is not None
        order = active.trials[0].order
        app.run()
        assert app.session_state.studio.session.trials[0].order == order
        assert not app.text_area and not app.text_input
        visible = " ".join(m.value for m in [*app.markdown, *app.caption, *app.subheader])
        for hint in ["Relieved", "Proud", "take A", "440", "660", "train", "EN01", ".wav"]:
            assert hint not in visible
        app.radio[1].set_value("Can't tell")
        click(app, "Submit response")
        assert app.session_state.studio.session.done
        click(app, "New session")
    assert len(app.session_state.studio.completed) == 2 and len(calls) == 2
    go(app, "Director Studio")
    app.selectbox(key="frequency_b").select("880").run()
    assert len(calls) == 2
    click(app, "Generate Pair")
    assert len(calls) == 3 and app.session_state.studio.hits == 3


def test_study_and_skip():
    app = launch()
    click(app, "Generate Pair")
    app.selectbox(key="example").select("MX01").run()
    click(app, "Generate Pair")
    go(app, "Blind Listening")
    app.radio[1].set_value("Study").run()
    click(app, "Start simulation")
    click(app, "Skip")
    assert not app.session_state.studio.session.done
    assert all(s.value is None for s in app.selectbox)
    app.radio[1].set_value("Clip 1")
    click(app, "Submit response")
    assert len(app.session_state.studio.completed) == 1
    assert app.session_state.studio.session.responses[-1].confidence is None


def test_review_notes_without_synthesis_and_restore_manual():
    app = launch()
    click(app, "Suggest Directions")
    app.selectbox(key="note_a_1_delivery").select("direct")
    click(app, "Accept A")
    assert app.session_state.studio.accepted["a"].delivery == "direct"
    click(app, "Reject B")
    click(app, "Restore manual A")
    assert app.text_input(key="emotion_a").value == "Relieved"
    assert app.session_state.studio.result is None and app.session_state.studio.fixtures == 0


def test_text_practice_isolated():
    app = launch()
    click(app, "Generate Pair")
    assert next(b for b in app.button if b.label == "Check Words").disabled
    app.toggle(key="text_demo").set_value(True).run()
    click(app, "Check Words")
    assert any("16.67%" in item.value for item in app.markdown)
    state = app.session_state.studio
    assert state.fixtures == 2 and not state.transcripts.requests and not state.transcripts.cache


def test_revision_comparison_selection_and_restore():
    app = launch()
    click(app, "Generate Pair")
    app.selectbox(key="frequency_a").select("550").run()
    click(app, "Revise Take A")
    app.toggle(key="compare_a").set_value(True).run()
    assert len(app.get("audio")) == 4
    click(app, "Select Take")
    go(app, "Session Results")
    go(app, "Director Studio")
    assert app.session_state.studio.selected.revision.number == 2
    version = next(s for s in app.selectbox if s.label == "Version")
    version.select(1).run()
    click(app, "Restore Version")
    state = app.session_state.studio
    assert state.tracks["a"].active == 1 and state.selected.revision.number == 2
    assert state.fixtures == 3 and app.selectbox(key="frequency_a").value == "440"


def test_accepted_note_follows_version_and_manual_override():
    app = launch()
    click(app, "Suggest Directions")
    click(app, "Accept A")
    click(app, "Generate Pair")
    v1 = app.session_state.studio.tracks["a"].current
    assert v1.direction.advisory.emotion == "relief"
    app.text_input(key="emotion_a").set_value("Manual interpretation").run()
    click(app, "Generate Pair")
    studio = app.session_state.studio
    assert studio.tracks["a"].current.direction.advisory is None
    assert studio.fixtures == 2 and studio.hits == 2
    assert not studio.director.requests and not studio.transcripts.requests and not studio.attempts


def test_lazy_dashboard_and_simulation_exclusion(tmp_path):
    app = launch()
    state = app.session_state.studio
    state.root = tmp_path
    click(app, "Generate Pair")
    app.selectbox(key="frequency_a").select("550").run()
    click(app, "Revise Take A")
    go(app, "Blind Listening")
    click(app, "Start preference simulation")
    assert app.radio(key="workspace").disabled
    next(r for r in app.radio if r.label == "Preference").set_value("Tie").run()
    click(app, "Record preference")
    assert state.preferences[0].outcome == "Tie" and not state.completed
    go(app, "Session Results")
    assert not state.acoustics.entries
    for section in ("Acoustic Analysis", "Revision Comparison", "Dialogue Fidelity",
                    "Experiment History", "Beta Feedback", "Listener Evaluation"):
        app.selectbox(key="research").select(section).run()
        assert not app.exception
    assert len(state.acoustics.entries) == 3 and state.acoustics.hits == 1
    assert "Awaiting independent evaluation" in app.info[0].value


def test_project_widgets(tmp_path):
    app = launch()
    app.session_state.studio.root = tmp_path
    app.text_input(key="project_name").set_value("Demo").run()
    click(app, "New project")
    app.run()
    click(app, "Generate Pair")
    click(app, "Save project")
    click(app, "Open project")
    restored = app.session_state.studio
    assert restored.project_name == "Demo" and restored.result and not restored.fixtures
