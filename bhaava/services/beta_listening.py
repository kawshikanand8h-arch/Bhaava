"""Fixed, single-use English and Malayalam comparisons with no audio persistence."""
from bhaava.core.exceptions import PlanError
from bhaava.providers.expressive import Expressive, Script
from bhaava.services import ledger as accounting
from bhaava.services.ledger import Ledger, fingerprint
from bhaava.services.live import EXAMPLES

EXPERIMENT = "beta-listening-01"
MAXIMUM = 4
OBSERVED_CHARACTERS = 21
OBSERVED_MICRO_INR = 20_000


def observed_estimate(characters):
    """Extrapolate from one dashboard row, rounded to the nearest micro-INR."""
    return (characters*OBSERVED_MICRO_INR + OBSERVED_CHARACTERS//2) // OBSERVED_CHARACTERS


class ListeningPair(Ledger):
    def __init__(self, language, *, authorized=False, playback=False, ceiling=0, root=None,
                 observed=False, acknowledged=False):
        super().__init__(EXPERIMENT, approved=authorized is True and playback is True,
                         maximum=MAXIMUM, ceiling=ceiling, root=root)
        self.observed = observed is True
        self.acknowledged = acknowledged is True
        code, text = EXAMPLES[language]
        self.scripts = tuple(Script(original=text, language_code=code, emotion=emotion)
                             for emotion in ("happy", "angry"))
        self.identities = tuple(fingerprint(s.payload()) for s in self.scripts)

    def events(self):
        return {row["identity"]: row for row in self.history() if row["identity"] in self.identities}

    def costs(self):
        return [self.price("tts", len(script.text)) for script in self.scripts]

    def estimated_cost(self):
        return observed_estimate(sum(len(script.text) for script in self.scripts))

    def check_pair(self):
        rows = self.history()
        if any(row["identity"] in self.identities for row in rows):
            raise PlanError("This pair has already been reserved.")
        if len(rows) % 2:
            raise PlanError("Another pair is incomplete. Review usage before proceeding.")
        self._check_pricing_mode(rows)
        if self.observed:
            self._check_observed(rows, len(self.scripts))
        else:
            self.check(self.costs())

    def _check_pricing_mode(self, rows):
        if any((row["cost"] is None) != self.observed for row in rows):
            raise PlanError("The first reservation fixes the pricing mode for this experiment.")

    def _check_observed(self, rows, count):
        if accounting.tariff() is not None:
            raise PlanError("Verified TTS pricing available. Observed-cost mode is disabled.")
        if not self.approved or self.stop_file.exists():
            raise PlanError("Live execution disabled or emergency stop active.")
        if not self.acknowledged:
            raise PlanError("Acknowledge the cost uncertainty for this pair.")
        if any(row["outcome"] != "ok" for row in rows):
            raise PlanError("Experiment locked. Reconcile pending or failed usage.")
        if len(rows) + count > MAXIMUM:
            raise PlanError("Request limit exceeded.")

    def _reservation(self, service, units, identity):
        # Ledger calls this inside BEGIN IMMEDIATE. Recheck funding for the
        # entire pair before its first request, even with multiple studio tabs.
        requests = dict(zip(self.identities, self.scripts))
        if service != "tts" or identity not in requests or units != len(requests[identity].text):
            raise PlanError("Only the fixed TTS pair is permitted.")
        if identity == self.identities[0]:
            self.check_pair()
        else:
            rows = self.history()
            if not rows or len(rows) % 2 != 1 or rows[-1]["identity"] != self.identities[0]:
                raise PlanError("The Happy attempt must precede Angry in the same pair.")
            self._check_pricing_mode(rows)
            if self.observed:
                self._check_observed(rows, 1)
        if self.observed:
            return None  # The dashboard extrapolation is neither an actual debit nor a ceiling.
        return super()._reservation(service, units, identity)

    def generate(self, *, transport=None):
        self.check_pair()
        for script, identity in zip(self.scripts, self.identities):
            context = dict(language=script.language_code, emotion=script.emotion, speaker=script.speaker,
                           acoustic_settings=script.settings.model_dump(), retries=0)
            if self.observed:
                context.update(observed_cost_acknowledged=True,
                               estimated_micro_inr=observed_estimate(len(script.text)))
            yield script.emotion, Expressive(transport).render(script, self, identity, context)
