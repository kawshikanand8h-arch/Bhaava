"""Allowlisted local Markdown. No user scripts, free-form error bodies or participant IDs."""
from bhaava.core.exceptions import InvalidAudio, PlanError
from bhaava.providers.fixture import Fixture
from bhaava.services.acoustics import AcousticCache
from bhaava.services.audio_storage import private_dir, write_private
from bhaava.services.projects import recording


def fmt(value):
    return "N/A" if value is None else f"{value:.3f}"


def language_rows(doc):
    for language in dict.fromkeys(item.case.bucket for item in doc.run.cases):
        items = [i for i in doc.run.cases if i.case.bucket == language]
        attempts = [a for a in doc.result.attempts if not a.investigation
                    and a.metadata.request.dialogue.language == language]
        fresh = [a for a in attempts if not a.cached]
        ok = sum(a.metadata.status == "success" for a in fresh)
        hits = len(attempts)-len(fresh)
        yield {"Script category": language, "Cases": len(items), "Fresh OK / calls": f"{ok}/{len(fresh)}",
               "Cached": hits, "Unfilled": 2*len(items)-ok-hits}


def reports(store, doc, cache=None):
    caps = Fixture.capabilities
    if not (caps.allow_sheet and caps.allow_storage and caps.allow_playback) or caps.unavailable_reason:
        raise PlanError("Research export unavailable.")
    store._check()
    if store.load(doc.run.experiment_id) != doc:
        raise PlanError("Reload the saved run before reporting.")
    cache = cache or AcousticCache()
    c = doc.run.config
    voice = doc.run.cases[0].requests[0].voice
    header = f"""**Synthetic fixture only · no speech benchmark**

Run {doc.run.experiment_id} · {doc.run.created.isoformat()} · config v{c.version} · seed {c.seed}

Objective: test reproducible paired rendering and signal analysis. Emotional recognition requires independent speech judgments.

Provider: {caps.provider} · model {voice.model_version} · speaker {voice.speaker}.
{len(doc.run.cases)} scripts. Language categories describe text, not verified speech support.
Hold script, speaker, model and PCM format fixed. A = 440 Hz, B = 660 Hz.
Budgets: {c.budget} baseline, {c.investigation_budget} separate follow-ups.

Reproduce with `python -m bhaava.evaluate --simulate --seed {c.seed} --budget {c.budget} --investigation-budget {c.investigation_budget}{' --extended' if c.extended else ''} --reports`.
Use an empty private simulation cache for fresh timings. Preserve first valid takes. Review failures before explicit retry.
"""
    protocol = "# Experiment protocol\n\n" + header + """
## Planned speech evaluation · pending permissions

Freeze first valid pairs. Randomize order and target. Use one eligible response per
anonymous listener and case, excluding pilot overlap. Correct / completed includes
unsure as unsuccessful; report skipped and missing separately. Report optional
confidence and naturalness medians with counts. Compare same-target revisions in
separate blind rounds. Repeated judgments are not independent participants.
"""
    for item in doc.run.cases:
        protocol += f"\n- {item.case.id} · {item.case.bucket} · {item.case.text} · planned order {item.order}, target {item.target}"
    report = "# Evaluation report\n\n" + header + """
## Sarvam's latest TTS model · excluded from this simulation

Awaiting independent evaluation. Eligible speech clips, listeners, cases and judgments: none.
Recognition, confidence, naturalness, generation success, latency and revision preference: N/A.
Transcript discrepancies: pending. Confirmed wording errors / reviewed speech clips: N/A.
Uncertain reviews: N/A. Access, controls and permissions are unverified.

## Synthetic fixture · local software checks
"""
    for group in (False, True):
        s = doc.summary(group)
        rate = f"{s.successful/s.requests:.1%}" if s.requests else "N/A"
        report += (f"\n- {'Investigations' if group else 'Baseline'}: {s.successful}/{s.requests} fresh successes "
                   f"({rate}); {s.hits} cache hits; median successful fresh latency {fmt(s.median_ms)} ms.")
    report += "\n\nBaseline by script category:\n"
    for row in language_rows(doc):
        report += "\n- " + " · ".join(f"{k}: {v}" for k, v in row.items())
    report += "\n\nUnfilled baseline slots (failed, skipped or not run): " + (", ".join(
        f"{i.case.id}/{slot}" for i in doc.run.cases for slot, req in zip("AB", i.requests)
        if not doc.result.first((i.case.id, slot, req.direction.value))) or "none")
    report += "\n\n### Recording audit · synthetic measurements only\n"
    for a in doc.result.attempts:
        m = a.metadata
        report += (f"\n- {m.case_id}/{m.take} · {a.revision_id} · recording {m.take_id} · "
                   f"{m.request.direction.value} Hz · {'cache' if a.cached else m.status}")
        if a.parent:
            base = next(p for p in doc.result.attempts if p.revision_id == a.parent)
            report += (f" · parent {a.parent}, {base.metadata.request.direction.value} → "
                       f"{m.request.direction.value} Hz; reproduce via `--resume {doc.run.experiment_id} "
                       f"--investigate {m.case_id} {m.take} {m.request.direction.value}` with `--simulate`")
        if m.status == "success":
            try:
                f = cache.measure(recording(store.folder, m, a.digest))
                report += (f" · {fmt(f.duration)} s · RMS {fmt(f.rms)} FS · F0 {fmt(f.pitch)} Hz "
                           f"· centroid {fmt(f.centroid)} Hz · silence fraction {fmt(f.silence_ratio)}")
            except (OSError, InvalidAudio, PlanError):
                report += " · recording unavailable; measurements N/A"
    report += "\n\nSynthetic tones validate computation only. Acoustic differences cannot establish emotional recognition.\n"
    feedback = """# Beta feedback draft · pending live validation

No eligible speech run. No provider issue or strength established. Local template only.

"""
    feedback += "Provider: Sarvam's latest TTS model. Keep trace IDs and private configuration local.\n\n"
    for label in ("Case identifier", "Exact original dialogue (if permitted)",
                  "Speaker", "Language", "Verified configuration", "Expected behavior",
                  "Observed behavior on first valid take", "Reproduction procedure", "Number of attempts",
                  "Changed variable and values", "Revision outcome", "Acoustic observations",
                  "Independent listener observations", "Remaining uncertainty", "Suggested product improvement"):
        feedback += f"- {label}: pending\n"
    return {"EXPERIMENT_PROTOCOL.md": protocol, "EVALUATION_REPORT.md": report, "BETA_FEEDBACK.md": feedback}


def write_reports(store, doc):
    files = reports(store, doc)
    directory = store.folder / str(doc.run.experiment_id)
    private_dir(directory)
    for name, text in files.items():
        write_private(directory / name, text.encode(), replace=True)
    return directory
