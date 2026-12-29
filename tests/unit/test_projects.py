import asyncio
import json

import pytest

from bhaava.core.exceptions import PlanError
from bhaava.services.cache import AudioCache
from bhaava.services.directions import example
from bhaava.services.validation import load_cases
from bhaava.services.projects import Projects
from bhaava.ui.session_state import Studio, draft_for


def build(case, root):
    s = Studio(draft_for(case), root=root, cache=AudioCache(root))
    asyncio.run(s.render_pair(case))
    s.draft["frequency_a"] = "550"
    asyncio.run(s.render_pair(case, revise="A"))
    s.select("a", 2)
    s.restore("a", 1)
    return s


def test_restart_and_isolation(tmp_path, case):
    state = build(case, tmp_path)
    store = Projects(tmp_path)
    doc = store.save(state, "Draft")
    copy = store.rename(doc.project_id, "Copy", duplicate=True)
    fresh = Projects(tmp_path).open(copy.project_id)
    assert fresh.selected == state.selected and fresh.tracks == state.tracks
    assert fresh.result.pair.a.audio == state.result.pair.a.audio and fresh.fixtures == 0
    fresh.restore("a", 2)
    store.save(fresh, "Duplicate")
    assert store.open(doc.project_id).tracks["a"].active == 1
    assert store.open(copy.project_id).tracks["a"].active == 2
    with pytest.raises(PlanError):
        store.rename(copy.project_id, "draft")


def test_broken_manifest_and_missing_file(tmp_path, case):
    s = build(case, tmp_path)
    store = Projects(tmp_path)
    doc = store.save(s, "Audio")
    path = store.folder / f"{doc.project_id}.json"
    (tmp_path / "audio" / f"{s.result.pair.a.metadata.audio_ref}.wav").unlink()
    recovered = store.open(doc.project_id)
    assert recovered.recovery_warning and recovered.draft == s.draft
    with pytest.raises(PlanError):
        store.save(recovered, "Lost")
    data = json.loads(path.read_text())
    for change in ({"schema_version": 99}, {"name": "../bad"}, {"project_id": "../bad"}):
        path.write_text(json.dumps({**data, **change}))
        with pytest.raises(PlanError):
            store.open(doc.project_id)
    path.write_text("{")
    assert store.catalog() == ([], 1)
    with pytest.raises(PlanError):
        store.open("../manifest")


def test_no_memory_audio_or_secrets(tmp_path, case, monkeypatch):
    store = Projects(tmp_path)
    s = Studio(draft_for(case), root=tmp_path)
    asyncio.run(s.render_pair(case))
    with pytest.raises(PlanError):
        store.save(s, "Denied")
    s.cache = AudioCache(tmp_path)
    with pytest.raises(PlanError):
        store.save(s, "Still denied")
    monkeypatch.setenv("SARVAM_API_KEY", "private-test-key")
    with pytest.raises(PlanError):
        store.save(build(case, tmp_path), "private-test-key")
    assert not store.catalog()[0]


def test_atomic_replace_and_symlinks(tmp_path, case, monkeypatch):
    store = Projects(tmp_path)
    doc = store.save(build(case, tmp_path), "Old")
    def interrupt(*args):
        raise OSError
    monkeypatch.setattr("os.replace", interrupt)
    with pytest.raises(OSError):
        store.rename(doc.project_id, "Replacement")
    assert store.read(doc.project_id).name == "Old"
    path = store.folder / f"{doc.project_id}.json"
    path.rename(tmp_path / "outside")
    path.symlink_to(tmp_path / "outside")
    with pytest.raises(PlanError):
        store.open(doc.project_id)


def test_multi_scene_cursor_notes_and_bad_ancestry(tmp_path, case):
    store = Projects(tmp_path)
    s = build(case, tmp_path)
    first = s.active_key
    other = load_cases()["ML01"]
    s.draft = draft_for(other)
    s.sync_notes()
    s.manual["a"] = s.draft["emotion_a"]
    s.accepted["a"] = example("delay", other.text)
    s.draft["emotion_a"] = s.accepted["a"].emotion
    asyncio.run(s.render_pair(other))
    doc = store.save(s, "രണ്ട്")
    recovered = store.open(doc.project_id)
    assert recovered.manual == s.manual and recovered.accepted == s.accepted
    recovered.activate(first)
    assert recovered.selected.revision.number == 2 and recovered.fixtures == 0
    path = store.folder / f"{doc.project_id}.json"
    data = json.loads(path.read_bytes())
    data["scenes"][0]["versions"][1]["parent_id"] = None
    path.write_text(json.dumps(data))
    with pytest.raises(PlanError):
        store.open(doc.project_id)
