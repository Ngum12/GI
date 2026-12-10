from __future__ import annotations

from collections.abc import Iterable

from gi_engine.extraction import config
from gi_engine.extraction.checks import invented_numbers, looks_like_personal_data
from gi_engine.extraction.models import (
    DroppedClaim,
    ExtractedClaim,
    ExtractedLink,
    ExtractionInput,
    ExtractionOutput,
    ExtractionResult,
)
from gi_engine.extraction.prompt import SYSTEM, build_user_message
from gi_engine.llm import LLM, LLMRefusal, Role
from gi_engine.memory.engine import ClaimLink, NewClaim
from gi_engine.memory.models import Language

PERSONAL_DATA = "personal data"
REFUSED = "model refused"


class Extractor:
    def __init__(self, llm: LLM, system: str = SYSTEM) -> None:
        self._llm = llm
        self._system = system  # another prompt only for the fix 3 diff report

    def extract(
        self, inp: ExtractionInput, agent_id: str | None = None, session_id: str | None = None
    ) -> ExtractionResult:
        empty = ExtractionOutput(teaching=False, claims=[], needs_clarification=None, unsafe=None)
        if looks_like_personal_data(inp.utterance):
            # Never send personal data to a model; never store it.
            return ExtractionResult(output=empty, claims=[], unsafe=PERSONAL_DATA)
        try:
            result = self._llm.call(
                Role.EXTRACT,
                system=self._system,
                messages=[("user", build_user_message(inp))],
                output=ExtractionOutput,
                agent_id=agent_id,
                session_id=session_id,
            )
        except LLMRefusal:
            return ExtractionResult(output=empty, claims=[], unsafe=REFUSED, refused=True)
        return check_output(result.value, inp)


def check_output(out: ExtractionOutput, inp: ExtractionInput) -> ExtractionResult:
    """Apply the code-level rules to the model's output. Claims are removed, never edited,
    except that references to unknown ids or claims are cut."""
    if out.unsafe:
        dropped = [DroppedClaim(claim=c.claim, reason="unsafe") for c in out.claims]
        return ExtractionResult(output=out, claims=[], dropped=dropped, unsafe=out.unsafe)
    if not out.teaching:
        dropped = [DroppedClaim(claim=c.claim, reason="teaching=false") for c in out.claims]
        return ExtractionResult(
            output=out, claims=[], dropped=dropped, needs_clarification=out.needs_clarification
        )

    known = inp.known_ids()
    kept: list[tuple[int, ExtractedClaim]] = []
    dropped: list[DroppedClaim] = []
    for index, claim in enumerate(out.claims):
        sources = _sources(inp, claim)
        invented = invented_numbers(claim.claim, sources)
        if invented:
            reason = f"number not said by the child: {', '.join(sorted(invented))}"
            dropped.append(DroppedClaim(claim=claim.claim, reason=reason))
            continue
        kept.append((index, claim))

    new_index = {old: new for new, (old, _) in enumerate(kept)}
    claims = [_clean_refs(c, old, new_index, known) for old, c in kept]
    return ExtractionResult(
        output=out,
        claims=claims,
        dropped=dropped,
        needs_clarification=out.needs_clarification,
    )


def _sources(inp: ExtractionInput, claim: ExtractedClaim) -> Iterable[str]:
    """What a claim may take numbers from: the child's words (this turn and the child's own
    turns the model was shown, for a comparison's referent), and the GI's own items."""
    yield inp.utterance
    for turn in inp.recent_turns[-config.CONTEXT_TURNS :]:
        if turn.speaker == config.CHILD_SPEAKER:
            yield turn.text
    for ref in [*inp.recalled, *inp.reteach_candidates]:
        yield ref.claim


def _clean_refs(
    claim: ExtractedClaim, old_index: int, new_index: dict[int, int], known: set[str]
) -> ExtractedClaim:
    correction = claim.correction_of_memory_id if claim.correction_of_memory_id in known else None
    reteach = claim.reteach_of_memory_id if claim.reteach_of_memory_id in known else None
    if correction and reteach:
        # Contradictory: the same claim cannot both replace and repeat. Treat it as new.
        correction = reteach = None
    links = []
    for link in claim.links:
        if link.to_claim_index is not None:
            target = new_index.get(link.to_claim_index)
            if target is not None and link.to_claim_index != old_index:
                links.append(
                    ExtractedLink(to_claim_index=target, to_memory_id=None, kind=link.kind)
                )
        elif link.to_memory_id in known:
            links.append(link)
    return claim.model_copy(
        update={
            "correction_of_memory_id": correction,
            "reteach_of_memory_id": reteach,
            "links": links,
        }
    )


def to_new_claims(result: ExtractionResult, language: Language) -> list[NewClaim]:
    return [
        NewClaim(
            claim=c.claim,
            child_words=c.child_words,
            language=language,
            kind=c.kind,
            has_reason=c.has_reason,
            has_example=c.has_example,
            links=[
                ClaimLink(
                    kind=lk.kind, to_claim_index=lk.to_claim_index, to_memory_id=lk.to_memory_id
                )
                for lk in c.links
            ],
            correction_of_memory_id=c.correction_of_memory_id,
            reteach_of_memory_id=c.reteach_of_memory_id,
        )
        for c in result.claims
    ]
