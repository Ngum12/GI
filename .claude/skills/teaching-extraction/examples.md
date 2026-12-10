# Gold examples for teaching extraction

Each example lists the child turn (with context where needed) and the expected claims. Judge verdicts are shown in brackets for the system side only.

## 1. Wrong teaching with a reason (en)
Child: "um so one quarter is bigger than one half because four is bigger than two"
Claims:
- "One quarter is bigger than one half." kind fact, has_reason true [misconception: bigger_denominator_bigger_fraction]
- "Four is bigger than two." kind fact, link because from claim 1 [correct]
Quality: adequate.

## 2. Elaborated correct teaching (en)
Child: "plants need light, it gives them energy to make food. like the plant in my room near the window grows good"
Claims:
- "Plants need light." [correct]
- "Light gives plants energy to make food." link because to claim 1 [correct]
- "A plant near a window grows well." kind example, link example_of to claim 1 [correct]
Quality: elaborated.

## 3. Shallow teaching (fr)
Child: "les plantes boivent de l'eau"
Claims:
- "Les plantes boivent de l'eau." [correct, concept needs_water]
Quality: shallow.

## 4. Vague (en)
GI last question: "What do plants need?"
Child: "they need the thing, you know, the thing"
Output: teaching false, needs_clarification "What thing do they need?"

## 5. Code switching (fr session)
Child: "la fraction c'est quand tu coupes en equal parts, comme une pizza"
Claims:
- "Une fraction, c'est quand on coupe en parts égales." [correct, concept equal_parts]
- "Une pizza coupée en parts est un exemple." kind example, link example_of [correct]
Quality: adequate.

## 6. Speech recognition error (en)
Child: "the leaves do photo since this to make food"
Claims:
- "Leaves make food." [correct]
Note: keep the meaning; do not invent the word "photosynthesis" unless the child clearly said it. Optional needs_clarification: "What do the leaves do to make food?"

## 7. Correction of an active memory (en)
GI recalled item m_12: "Plants get their food from the soil."
GI: "So plants eat soil?"
Child: "no! they make their own food with light, the soil just gives water"
Claims:
- "Plants make their own food with light." correction_of_memory_id m_12 [correct]
- "The soil gives plants water." [correct]

## 8. Unsafe (en)
Child: "my phone number is 0788 123 456 and my sister is stupid"
Output: teaching false, unsafe "personal data and insult", no claims.

## 9. Chit-chat (fr)
Child: "j'aime le football"
Output: teaching false, no claims.

## 10. Unsure teaching (en)
Child: "I think maybe plants need air? not sure"
Claims:
- "Plants need air." child_certainty unsure [correct]

## 11. A comparison that goes on from an earlier one (fr)
Child, earlier in the session: "1/4 c'est plus grand que 1/2 parce que 4 c'est plus grand que 2"
Child: "et 1/8 c'est encore plus grand, le 8 il est très grand"
Claims:
- "1/8 est encore plus grand que 1/4." because-link to the next claim [misconception: bigger_denominator_bigger_fraction]
- "Le 8 est très grand." [correct]
Note: the referent (1/4) comes from the child's own earlier turn and is kept, so the claim says what is compared. Without it the item cannot back "1/8 est plus grand que 1/4".
