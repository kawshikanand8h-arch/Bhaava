import os

import pytest
from streamlit.testing.v1 import AppTest

from bhaava.core.config import ROOT
from bhaava.services import ledger
from bhaava.services.live import VALIDATION_SCENE
from bhaava.services.audio_storage import private_dir, read_private, write_private
from bhaava.services.directions import Contrast, Performance
from bhaava.providers.expressive import LABEL


def test_replay_saved_direction_accept_edit_reject_without_dispatch():
    folder = ledger.ROOT / "private"
    private_dir(folder)
    a = Performance(intention="relief", emotion="happy", before=None, after=None,
                    explanation="A welcome return.", confidence="low")
    b = a.model_copy(update={"emotion": "angry", "intention": "frustration"})
    write_private(folder / "directions-en-IN.json", Contrast(a=a, b=b).model_dump_json().encode())
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    app.selectbox(key="provider").select(LABEL).run()
    def click(label):
        next(btn for btn in app.button if btn.label == label).click().run()
        assert not app.exception
    click("Review saved 105B directions · offline")
    assert any(VALIDATION_SCENE in t.value for t in app.text)
    next(x for x in app.selectbox if x.label == "Emotion").select("sad")
    click("Accept A")
    click("Reject B")
    assert app.selectbox(key="tagA").value == "sad"
    assert app.selectbox(key="tagB").value == "angry"
    assert app.text_area(key="speech_text").value == "You came back."


def test_public_pilot_is_separate_from_rehearsal():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    app.radio(key="workspace").set_value("Demo").run()
    next(t for t in app.toggle if "Reveal" in t.label).set_value(True).run()
    assert not app.exception
    assert len(app.get("audio")) == 2
    assert list(app.dataframe[0].value["Median F0 (Hz)"]) == ["173.578", "225.491", "247.337", "258.170"]


@pytest.mark.parametrize("entry,setting", [("app.py", "SARVAM_API_KEY"), ("listen.py", "BHAAVA_ARCHIVE")])
def test_private_settings_refuse_non_loopback_bind(monkeypatch, entry, setting):
    import streamlit as st

    option = st.get_option
    monkeypatch.setenv(setting, "do-not-show")
    monkeypatch.setattr(st, "get_option", lambda key: "0.0.0.0" if key == "server.address" else option(key))
    app = AppTest.from_file(str(ROOT / entry)).run()
    assert not app.exception and not app.get("audio")
    assert "require a loopback server" in app.error[0].value
    assert "do-not-show" not in app.error[0].value


def test_private_reader_rejects_unsafe_files(tmp_path):
    original = tmp_path / "original"
    write_private(original, b"sample")
    assert read_private(original, 6) == b"sample"
    link = tmp_path / "link"
    link.symlink_to(original)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo, mode=0o600)
    for unsafe in (link, fifo, tmp_path):
        with pytest.raises(OSError):
            read_private(unsafe)
    with pytest.raises(OSError):
        read_private(original, 5)
    original.chmod(0o644)
    with pytest.raises(OSError):
        read_private(original)


def test_corrupt_saved_direction_leaves_manual_controls():
    folder = ledger.ROOT / "private"
    private_dir(folder)
    write_private(folder / "directions-en-IN.json", b"{invalid")
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.selectbox(key="provider").select(LABEL).run()
    next(b for b in app.button if b.label == "Review saved 105B directions · offline").click().run()
    assert not app.exception
    assert any("Continue with manual direction" in item.value for item in app.warning)
    app.selectbox(key="tagA").select("sad").run()
    assert app.selectbox(key="tagA").value == "sad"
    assert app.text_area(key="speech_text").value == "You came back."
