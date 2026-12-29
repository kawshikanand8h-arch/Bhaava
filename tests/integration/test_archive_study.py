import wave
from contextlib import closing
from io import BytesIO

import pytest
from streamlit.testing.v1 import AppTest

from bhaava.core.config import ROOT
from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.services.acoustics import analyze
from bhaava.services.listener_study import Judgment, ListenerStudy, listener_wav
from bhaava.services.recordings import Archive, SLOTS
from bhaava.services.transcripts import TranscriptionConfig
from bhaava.utils.audio import tone
from bhaava.validate_live import main


def wav(hz, rate=22050):
    target = BytesIO()
    with wave.open(BytesIO(tone(hz)), "rb") as test, wave.open(target, "wb") as output:
        output.setparams(test.getparams())
        output.setframerate(rate)
        output.writeframes(test.readframes(test.getnframes()))
    return target.getvalue()


@pytest.fixture
def archive(tmp_path):
    source = tmp_path / "originals"
    source.mkdir()
    for i, (language, emotion) in enumerate(SLOTS):
        (source / f"{language.lower()}_{emotion}.wav").write_bytes(wav(300+i*50))
    return Archive(tmp_path / "archive", source)


def test_import_persistence_integrity_and_exact_recovery(archive):
    slot = SLOTS[0]
    assert archive.import_slot(*slot) == "Imported"
    assert archive.import_slot(*slot) == "Already verified"
    reopened = Archive(archive.root)
    clip = reopened.get(*slot)
    actual = analyze(clip.audio)
    assert actual.rate == 22050
    assert actual.duration == pytest.approx(8000/22050)
    assert clip.audio == (archive.source / "english_happy.wav").read_bytes()
    blob = archive.root / f"{clip.entry.digest}.wav"
    blob.write_bytes(wav(500))
    assert reopened.available() == []
    assert archive.import_slot(*slot) == "Recovered"
    assert reopened.get(*slot) == clip
    blob.unlink()
    assert reopened.available() == []
    assert archive.import_slot(*slot) == "Recovered"


def test_import_rejects_duplicate_corrupt_and_replaced_original(archive):
    first, second = SLOTS[:2]
    archive.import_slot(*first)
    a = archive.source / "english_happy.wav"
    b = archive.source / "english_angry.wav"
    a_contents = a.read_bytes()
    b.write_bytes(a_contents)
    with pytest.raises(PlanError, match="Duplicate"):
        archive.import_slot(*second)
    b.write_bytes(wav(500, 16000))
    with pytest.raises(InvalidAudio):
        archive.import_slot(*second)
    b.write_bytes(wav(500)[:-9])
    with pytest.raises(InvalidAudio):
        archive.import_slot(*second)
    a.write_bytes(wav(650))
    with pytest.raises(PlanError, match="differs"):
        archive.import_slot(*first)
    assert archive.get(*first).audio == a_contents


def test_archive_does_not_enter_source_tree():
    with pytest.raises(PlanError, match="outside"):
        Archive("data/recordings")


def test_invite_consent_resume_duplicate_prevention_and_scoring(archive):
    for slot in SLOTS:
        archive.import_slot(*slot)
    study = ListenerStudy(archive)
    with closing(study.db):
        code = study.invite()
        unfinished = study.invite()
        with pytest.raises(PlanError, match="unavailable"):
            study.audio(code, 0)
        with pytest.raises(PlanError, match="Consent"):
            study.accept(code, False)
        study.accept(code, True)
        study.accept(unfinished, True)
        assert study.summary()["incomplete"] == 2
        assert study.summary()["groups"]["Overall"]["accuracy"] is None
        assert bytes.fromhex(code) not in study.db.serialize()
        assert code.encode() not in study.db.serialize()
    reopened = ListenerStudy(Archive(archive.root))
    with closing(reopened.db):
        assert reopened.session(code)["consent"]
        for step in range(4):
            assert reopened.audio(code, step)
            response = Judgment(choice="Happy", naturalness=4, pronunciation=5, confidence=3)
            reopened.submit(code, step, response)
            with pytest.raises(PlanError, match="locked"):
                reopened.submit(code, step, response)
        reopened.finish(code, 4, "")
        assert reopened.session(code)["completed"]
        with pytest.raises(PlanError, match="locked"):
            reopened.finish(code, 4, "")
        report = reopened.summary()
        assert report["participants"] == 1 and report["incomplete"] == 1
        assert report["groups"]["Overall"]["accuracy"] == .5
        assert report["groups"]["English"]["confusion"]["Angry"]["Happy"] == 1
        assert report["naturalness"] == {"n": 4, "median": 4}
        assert reopened.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_listener_media_drops_source_metadata():
    original = wav(350)
    chunk = b"JUNK\x08\x00\x00\x00metadata"
    with_chunk = original[:4] + (len(original)+len(chunk)-8).to_bytes(4, "little") + original[8:12] + chunk + original[12:]
    assert listener_wav(with_chunk) == original


def test_standalone_listener_never_has_operator_navigation(monkeypatch):
    monkeypatch.delenv("BHAAVA_ARCHIVE", raising=False)
    app = AppTest.from_file(str(ROOT / "listen.py")).run()
    assert not app.exception
    assert app.info[0].value == "This private study is closed."
    assert not app.radio and not app.get("audio")


def test_archive_views_opt_in_and_have_no_recording_download(archive, monkeypatch):
    for slot in SLOTS:
        archive.import_slot(*slot)
    monkeypatch.setenv("BHAAVA_ARCHIVE", str(archive.root))
    monkeypatch.setenv("BHAAVA_OPEN_DEMO", "1")
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert any("Public rehearsal" in text.value for text in app.caption)
    monkeypatch.setenv("BHAAVA_PRIVATE_DEMO", "1")
    monkeypatch.setenv("BHAAVA_PRIVATE_PLAYBACK", "1")
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert not app.exception
    assert len(app.get("audio")) == 2
    assert not app.get("download_button")
    assert not any("English · Happy" in item.value for item in app.markdown)
    app.radio(key="workspace").set_value("Recording Library").run()
    assert len(app.get("audio")) == 4
    assert not app.get("download_button")


@pytest.mark.parametrize("language", ["ml-IN", "en-IN", "od-IN", "brx-IN", "doi-IN"])
def test_documented_saaras_language(language):
    assert TranscriptionConfig(language_code=language).model_dump()["language_code"] == language


def test_manual_validation_defaults_to_local_plan_and_requires_authorization(capsys):
    assert main(["105b"]) == main(["saaras"]) == 0
    assert capsys.readouterr().out.count("no request sent") == 2
    with pytest.raises(SystemExit) as exc:
        main(["105b", "--execute"])
    assert exc.value.code == 2
    assert main(["105b", "--execute", "--authorize", "--experiment", "missing-key", "--ceiling-paise", "140"]) == 1
    assert "SARVAM_API_KEY" in capsys.readouterr().out


def test_archive_dry_run_prices_only_the_selected_clip(archive, monkeypatch, capsys):
    archive.import_slot("Malayalam", "happy")
    monkeypatch.setenv("BHAAVA_ARCHIVE", str(archive.root))
    monkeypatch.setenv("BHAAVA_PRIVATE_PLAYBACK", "1")
    assert main(["saaras", "--language", "Malayalam"]) == 0
    output = capsys.readouterr().out
    assert "reserving 1 s" in output and "₹0.008167" in output
    assert main(["saaras", "--language", "English"]) == 1
    assert "no request sent" in capsys.readouterr().out
    assert not list(archive.root.glob("*.transcript.json"))


def test_saved_review_offline_only(archive, monkeypatch):
    import json
    from bhaava.services.audio_storage import write_private
    from bhaava.services.live import EXAMPLES
    from bhaava.services.transcripts import align
    archive.import_slot("English", "happy")
    clip = archive.get("English", "happy")
    path = archive.root / f"{clip.entry.digest}.transcript.json"
    text = EXAMPLES["English"][1][:-1]
    data = json.dumps(dict(language="en-IN", transcript=text)).encode()
    write_private(path, data)
    monkeypatch.setenv("BHAAVA_ARCHIVE", str(archive.root))
    def dashboard():
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=12).run()
        app.radio(key="workspace").set_value("Research Dashboard").run()
        next(r for r in app.radio if r.label == "Evidence").set_value("Transcript evaluation").run()
        assert not app.exception
        return app
    assert not dashboard().get("audio")
    monkeypatch.setenv("BHAAVA_PRIVATE_PLAYBACK", "1")
    app = dashboard()
    assert any(t.value == "Transcript: " + text for t in app.text)
    assert any("33.33%" in m.value and "7.14%" in m.value for m in app.markdown)
    assert any("final full stop" in i.value for i in app.info)
    assert path.read_bytes() == data
    write_private(path, b'{"language":"ml-IN","transcript":"private"}', replace=True)
    assert dashboard().error
    result = align("കോ.", "കോ")
    assert result.wer == result.cer == 0
    assert result.raw_wer == 1 and result.raw_cer == pytest.approx(2/3)
    assert align("  ", "").raw_wer is None


def test_full_participant_screen_flow_isolated(archive, monkeypatch):
    for slot in SLOTS:
        archive.import_slot(*slot)
    monkeypatch.setenv("BHAAVA_PRIVATE_LISTENING", "1")
    monkeypatch.setenv("BHAAVA_ARCHIVE", str(archive.root))
    study = ListenerStudy(archive)
    with closing(study.db):
        code = study.invite()
        def enter():
            app = AppTest.from_file(str(ROOT / "listen.py"), default_timeout=12).run()
            app.text_input[0].set_value(code)
            app.button[0].click().run()
            return app
        app = enter()
        assert app.button[0].disabled and not app.get("audio")
        app.checkbox[0].check().run()
        app.button[0].click().run()
        for step in range(4):
            if step == 1:
                app = enter()
            assert len(app.get("audio")) == 1 and len(app.radio) == 1
            assert not app.get("download_button") and not app.exception
            app.radio[0].set_value("Unsure")
            for rating in app.selectbox:
                rating.select(3)
            app.button[0].click().run()
            assert study.progress(code) == step + 1
        assert len(app.selectbox) == 1 and not app.radio and not app.get("audio")
        app.selectbox[0].select(4)
        app.button[0].click().run()
        assert app.success and enter().success
        overall = study.summary()["groups"]["Overall"]
        assert overall["correct"] == 0 and overall["judgments"] == 4
