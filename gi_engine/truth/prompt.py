"""Judge prompt. System side: it may contain pack content. It never produces GI speech."""

from __future__ import annotations

import json

from gi_engine.packs.schema import Pack

SYSTEM = """\
You are the assessment judge of a teaching study. A child taught claims to a learner. \
For each claim decide, using ONLY the topic pack given (concepts and known misconceptions):

- concept_ids: the pack concepts the claim is about (empty if none).
- verdict:
  - "correct": the claim agrees with the pack's concept descriptions.
  - "misconception": the claim expresses one of the pack's listed misconceptions. Set \
misconception_id to its id.
  - "incorrect_other": the claim is about a pack concept but wrong in a way no listed \
misconception covers.
  - "unrelated": the claim is not about any pack concept. A true everyday fact used as a \
reason (for example "4 is bigger than 2") is "correct" if it is true, even if no concept \
covers it.
- misconception_id: null unless verdict is "misconception".
- confidence: 0 to 1.

Judge the meaning, not the wording. Children's wording is informal; claims may be in \
English or French. Give exactly one verdict per claim, using its claim_index. \
Return JSON only, matching the schema."""


def build_user_message(claims: list[str], pack: Pack, language: str) -> str:
    lang = language if language in pack.locales else pack.locales[0]
    payload = {
        "pack_id": pack.id,
        "concepts": [
            {"id": c.id, "label": c.label[lang], "description": c.description[lang]}
            for c in pack.concepts
        ],
        "misconceptions": [
            {
                "id": m.id,
                "concept_id": m.concept_id,
                "statement": m.statement[lang],
                "how_children_say_it": m.child_phrasings[lang],
            }
            for m in pack.misconceptions
        ],
        "claims": [{"claim_index": i, "claim": c} for i, c in enumerate(claims)],
    }
    return json.dumps(payload, ensure_ascii=False, indent=1)
