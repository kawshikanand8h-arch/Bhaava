from streamlit.testing.v1 import AppTest

from bhaava.core.config import ROOT


def test_cloud_demo_stays_offline_even_with_private_environment(monkeypatch):
    from bhaava.services.recordings import Archive
    from bhaava.ui import projects

    def forbidden(*args, **kwargs):
        raise AssertionError("Public demo accessed private storage")

    monkeypatch.setenv("SARVAM_API_KEY", "fixture-only")
    monkeypatch.setenv("BHAAVA_ARCHIVE", "/fixture/private")
    monkeypatch.setenv("BHAAVA_PRIVATE_PLAYBACK", "1")
    monkeypatch.setenv("BHAAVA_PRIVATE_DEMO", "1")
    monkeypatch.setattr(Archive, "configured", forbidden)
    monkeypatch.setattr(projects, "manage", forbidden)
    app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run()
    assert not app.exception and len(app.get("audio")) == 2
    assert set(app.radio(key="workspace").options) == {
        "Demo", "Director Studio", "Revision Comparison", "Research Dashboard",
    }
    app.radio(key="workspace").set_value("Director Studio").run()
    provider = next(s for s in app.selectbox if s.label == "Provider")
    assert provider.disabled and provider.options == ["Offline tones"]
    assert not any(t.label == "Save locally" for t in app.toggle)
    next(b for b in app.button if b.label == "Generate Pair").click().run()
    assert not app.exception and len(app.get("audio")) == 2
    app.selectbox(key="frequency_a").select("550").run()
    next(b for b in app.button if b.label == "Revise Take A").click().run()
    app.radio(key="workspace").set_value("Revision Comparison").run()
    assert not app.exception and len(app.get("audio")) == 2
    app.radio(key="workspace").set_value("Research Dashboard").run()
    assert not app.exception and not app.get("audio")
    assert len(app.dataframe[0].value) == 4
