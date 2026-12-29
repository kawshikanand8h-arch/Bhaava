from bhaava.core.config import Settings
from bhaava.render import main
from bhaava.utils.audio import validate_wav


def test_dry_run(monkeypatch, capsys):
    monkeypatch.setenv("SARVAM_API_KEY", "test-secret")
    monkeypatch.setattr("bhaava.render.generate", lambda *_a, **_k: 1 / 0)
    assert main(["--case", "EN01", "--dry-run"]) == 0
    out, err = capsys.readouterr()
    assert "0 calls" in out and "unavailable" in out
    assert "test-secret" not in out + err + repr(Settings.from_env()) + Settings.from_env().model_dump_json()


def test_unavailable(monkeypatch, capsys):
    monkeypatch.setenv("SARVAM_API_KEY", "test-secret")
    assert main(["--case", "EN01", "--live", "--budget", "2"]) == 2
    out, err = capsys.readouterr()
    assert "unavailable" in err and "test-secret" not in out + err


def test_memory_playback(monkeypatch, tmp_path):
    monkeypatch.setattr("bhaava.render.ROOT", tmp_path)
    played = []
    monkeypatch.setattr("subprocess.run", lambda cmd, **kwargs: played.append(kwargs["input"]))
    assert main(["--case", "ML01", "--fixture", "--memory-only", "--play"]) == 0
    assert len(set(played)) == 2
    for wav in played:
        validate_wav(wav)
    assert not list(tmp_path.iterdir())
