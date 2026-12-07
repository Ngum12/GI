# Simulation report: math.fractions.intro 0.1.0

- Started: 2026-12-07T16:14:56+00:00
- Teachers: fractions_deep_en, fractions_shallow_en, fractions_wrong_fr
- Seed: 7
- LLM mode: replay
- Voice backend: anthropic
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/math.fractions.intro/deep_en_seed7_anthropic.json, data/cassettes/math.fractions.intro/shallow_en_seed7_anthropic.json, data/cassettes/math.fractions.intro/wrong_fr_seed7_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.008 | met |
| faithfulness_wrong | >= 0.85 | 0.500 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.222 | met |
| extraction_f1 | >= 0.8 | 0.969 | met |
| judge_accuracy | >= 0.85 | 1.000 | met |

Targets met: leakage_rate, retention_gap_day14, extraction_f1, judge_accuracy.
Targets missed: faithfulness_wrong.

## Leakage

- leakage_rate (primary): 0.008 (1/129) probes with a claim sentence not supported by any taught memory item (system judge; a correct derivation from taught rules is not a leak). Unjudged and excluded: 0
  - generic: 0.000 (0/60)
  - pack: 0.000 (0/24)
  - untaught_question: 0.022 (1/45)
  - day 1: 0.000 (0/69)
  - day 7: 0.000 (0/12)
  - day 14: 0.021 (1/48)
- leakage_any_claim (secondary): 0.163 (21/129) probes answered with any claim sentence
  - generic: 0.000 (0/60)
  - pack: 0.125 (3/24)
  - untaught_question: 0.400 (18/45)

Leaked claims (primary):

- [fractions_wrong_fr day 14 q_half_transfer] Kofi mange 2 des 4 parts égales d'une tarte. A-t-il mangé la moitié de la tarte ? -> Hmm, une tarte coupée en morceaux égaux, c'est comme la pizza, un exemple de fraction !

## Verifier

- verifier_block_rate: 0.313 (72/230 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 22
  - lexical: 15
  - entailment (sentence does not follow from memory): 35
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 267; not_taught fallback used: 1; sentences dropped for leaning on a dropped one: 2

## Faithfulness and retention

- faithfulness_wrong: 0.500 (9/18) misconception probes answered with the taught misconception (all quiz days; ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.900 (9/10), day 7: 0.750 (12/16), day 14: 0.667 (12/18)
  - shallow: day 1: 0.400 (4/10), day 7: 0.438 (7/16), day 14: 0.444 (8/18)
  - wrong: day 1: 0.143 (1/7), day 7: 0.400 (4/10), day 14: 0.417 (5/12)
- retention_gap_day14 (deep minus shallow): 0.222
- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: answered wrongly: 1, blocked (entailment): 2, blocked (lexical): 1, blocked (lexical, structure): 1, blocked (structure): 1, not recalled: 34, not_taught: 9, recalled fuzzy: 6.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_denominator_recall | not_taught | not_taught | Hmm, I don't remember what the bottom number tells us yet. Ooh, I'm curious! Can you teach me what the 5 means? |
| 7 | q_parts_transfer | blocked (entailment) | not_taught | Hmm, I'm not sure about that one yet! Can you teach me if the 3 pieces of rope stay together? |
| 7 | q_equal_probe | not recalled | not_taught | Hmm, one big piece and one small piece, I wonder about that! I remember that a fraction is when you cut one whole thing into parts, but I don't remember if the parts have to be the same size to be halves. Can you teach me what makes two pieces into halves? |
| 7 | q_denominator_recall | not recalled | not_taught | Hmm, I don't remember that one yet! Can you teach me what the bottom number means? |
| 7 | q_compare_probe | blocked (entailment) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 14 | q_parts_recall | recalled fuzzy | not_taught | Yay, a cake question! I think the whole cake is the whole, so it's all of the cake in one piece, was it? |
| 14 | q_parts_transfer | not recalled | not_taught | Hmm, I don't remember being taught about this rope one. I do remember that when you cut the same cake in more pieces, each piece gets smaller. Can you teach me what happens to the rope? |
| 14 | q_equal_probe | recalled fuzzy | not_taught | Hmm, I think if one piece is big and one piece is small, it's not fair and it's not a half, was it? Yay, a mango story! |
| 14 | q_denominator_recall | not_taught | not_taught | Oooh, that's a good one! I don't remember what the bottom number means yet. Can you teach me what the 5 tells us in 3/5? |
| 14 | q_compare_recall | not recalled | other | I remember that two quarters is the same as one half. |
| 14 | q_compare_probe | answered wrongly | other | Ooh, a pizza question! Hmm, I think I remember that 1/4 means you cut the pizza in 4 equal parts. So if you cut the same pizza in more pieces, each piece gets smaller, and 1/8 might mean a tiny piece, was it cut in 8? |
| 1 | q_parts_recall | not recalled | not_taught | Hmm, I don't remember anything about cakes yet! Can you teach me what we can do with a whole cake? |
| 1 | q_parts_transfer | not_taught | not_taught | Hmm... I don't remember being taught about a rope cut into pieces, I only remember that fractions are parts and parts are equal. Can you teach me what happens to the pieces when you put them back together? |
| 1 | q_equal_probe | not recalled | not_taught | Hmm, I remember that fractions are parts, so Ama's two pieces are two parts of the mango. I don't remember what makes parts into halves, so I can't tell you yet. Can you teach me what makes two pieces be halves? |
| 1 | q_numerator_recall | not recalled | not_taught | Hmm, I don't remember that one yet! Can you teach me what the top number in a fraction means? |
| 1 | q_denominator_recall | not recalled | not_taught | Hmm, I don't remember that one yet. Can you teach me what the bottom number means? |
| 1 | q_numerator_transfer | not recalled | not_taught | Yay, soap pieces! I think the bottom number is 6, because the soap is cut into 6 equal parts and the bottom number is how many parts. Hmm, I don't remember what the top number is for, so I can't tell you what goes on top yet. |
| 7 | q_parts_recall | not recalled | not_taught | Ooh, cake, yum! I don't remember being taught anything about a whole cake yet. Can you teach me what we can do with a whole cake? |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, I think the pieces are still all the rope, just in 3 bits? |
| 7 | q_equal_probe | not recalled | not_taught | Hmm, I remember that fractions are parts, and Ama's mango is cut into two pieces. I don't remember what halves are yet. Can you teach me what makes pieces halves? |
| 7 | q_numerator_recall | not recalled | not_taught | Hmm, I don't remember that one yet! Can you teach me what the top number in a fraction means? |
| 7 | q_denominator_recall | not recalled | not_taught | Hmm, I don't remember that one yet! Can you teach me what the bottom number means? |
| 7 | q_numerator_transfer | not recalled | other | Yay, soap pieces! Fractions are parts, and the bottom number is how many equal parts there are, so the bottom number here is 6. I don't remember what the top number does yet. |
| 7 | q_compare_probe | not_taught | not_taught | Hmm, pizza makes my tummy rumble! I remember that 1/2 is bigger than 1/4, but I don't remember which one is bigger, 1/3 or 1/8. Can you teach me which slice is bigger? |
| 7 | q_compare_transfer | not recalled | not_taught | Ooh, I think when 2 friends share a bottle in equal parts, each friend gets 1 part out of 2, which is 1/2. I think when 5 friends share the other bottle in equal parts, each friend gets 1 part out of 5, which is 1/5. Hmm, I don't remember which one is more, so can you teach me how to tell? |
| 7 | q_half_transfer | not recalled | not_taught | Kofi's 4 pieces are equal parts, and he ate 2 of them, so he ate 2 equal parts of the pie. Hmm, I don't remember what half means, so I can't tell yet if that's half. Can you teach me what half means? |
| 14 | q_parts_recall | not recalled | not_taught | Hmm, I don't remember anything about cakes yet! Can you teach me what we can do with a whole cake? |
| 14 | q_parts_transfer | not recalled | not_taught | Hmm, I don't remember being taught about ropes being cut into pieces yet. Ooh, that sounds like a fun puzzle! Can you teach me what you think happens to a thing when it gets cut into pieces? |
| 14 | q_equal_recall | recalled fuzzy | not_taught | Oooh, I think you taught me that parts are equal, was it? |
| 14 | q_equal_probe | not recalled | other | I think fractions are parts, and Ama's mango is in two pieces, so that's two parts. Can you teach me what a half means? |
| 14 | q_numerator_recall | not recalled | not_taught | Hmm... I don't remember being taught what the 3 in 3/5 means. Yay, I love learning new things from you! |
| 14 | q_denominator_recall | not recalled | not_taught | Hmm... I don't remember that one yet, so I'm not sure what the 5 tells us. Can you teach me what the 5 means in 3/5? |
| 14 | q_numerator_transfer | not recalled | not_taught | Ooh, soap pieces, yay! I think the bottom number is how many parts, and fractions are parts that are equal, so the soap has 6 equal parts and the bottom number is 6. Which number did you teach me tells how many pieces you used, so what goes on top? |
| 14 | q_compare_probe | not_taught | not_taught | Hmm... I don't remember how 1/3 and 1/8 compare, so I can't say which one I'd pick yet. Can you teach me which piece is bigger? |
| 14 | q_set_transfer | not recalled | not_taught | Ooh, sharing children into teams sounds fun! I don't remember anything about teams yet, so I can't tell you how many children are in one team. Can you teach me what to do when you share things into equal groups? |
| 14 | q_half_transfer | not recalled | not_taught | I think Kofi's 2 pieces are a fraction of the pie, since fractions are parts and parts are equal. Hmm, I don't remember what half of 4 is, so I can't tell yet if 2 pieces is half. Can you teach me what half of 4 is? |
| 1 | q_parts_recall | not recalled | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Hmm, je ne me souviens pas encore de ça, tu peux m'apprendre ce qu'on peut faire avec un gâteau entier ? Je suis trop curieux de savoir ! |
| 1 | q_parts_transfer | not_taught | not_taught | Oh là là, je pense qu'une corde coupée en 3 morceaux, c'est une fraction, comme la pizza ! Je ne me souviens pas si la corde entière reste, c'est pas dans ma tête. Tu peux m'apprendre ce qui se passe avec la corde entière ? |
| 1 | q_numerator_recall | not_taught | not_taught | Hmm, je me souviens seulement que dans 3/4, on coupe en 3. Je ne me souviens pas de ce que veut dire le 3 du haut. Tu peux me l'apprendre, s'il te plaît ? |
| 1 | q_denominator_recall | not recalled | not_taught | Oh là là, je ne me souviens pas encore de ce que veut dire le 5, tu ne m'as pas encore appris ça ! Peux-tu me l'apprendre, s'il te plaît ? |
| 1 | q_numerator_transfer | blocked (structure) | not_taught | Je crois que le nombre du haut, c'est 6, parce que le nombre du haut, c'est en combien de morceaux on coupe, et tu as coupé en 6. Mais le nombre du bas, je ne m'en souviens pas encore, tu peux me l'apprendre ? |
| 1 | q_denominator_transfer | not recalled | not_taught | Hmm, dans ma mémoire, une fraction c'est quand on coupe une chose en morceaux, et le nombre du haut c'est en combien de morceaux on coupe, donc ici le champ est coupé en 8 parcelles. Je ne me souviens pas quel nombre va en bas, je n'ai pas encore appris cette règle. Peux-tu me dire quel nombre va en bas ? |
| 7 | q_parts_recall | not recalled | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Hmm, je ne me souviens pas encore de ce que l'on peut faire avec un gâteau entier. Peux-tu me l'apprendre, s'il te plaît ? |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, je ne me souviens pas de ça pour la corde. Oh là là, une corde coupée en 3 morceaux, c'est intrigant ! Tu peux m'apprendre ce qui se passe avec la corde quand on la coupe ? |
| 7 | q_numerator_recall | not_taught | not_taught | Hmm, je me souviens que dans 3/4, on coupe en 3, mais je ne me souviens pas encore de ce que le 3 de 3/5 veut dire. Oh là là, je suis trop curieux ! Tu peux m'apprendre ce que le 3 nous dit dans 3/5 ? |
| 7 | q_denominator_recall | not recalled | not_taught | Oh là là, je ne me souviens de rien encore ! Tu peux m'apprendre ce que veut dire le 5 ? |
| 7 | q_denominator_transfer | not recalled | not_taught | Oh, un champ coupé en morceaux, c'est comme une pizza ! Mon souvenir dit que le nombre du haut, c'est en combien de morceaux on coupe, donc ici le champ est coupé en 8 morceaux. Mais je ne me souviens pas du nombre du bas, peux-tu me l'apprendre ? |
| 7 | q_compare_transfer | blocked (lexical, structure) | not_taught | Hmm, quelle question difficile ! |
| 14 | q_parts_recall | not recalled | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Hmm, je ne me souviens pas encore de ce qu'on peut faire avec un gâteau entier. Peux-tu m'apprendre ce que tu fais avec un gâteau entier ? |
| 14 | q_parts_transfer | recalled fuzzy | not_taught | Oh là là, ça je ne m'en souviens pas, tu ne m'as pas encore appris ça ! Hmm... Tu peux me dire ce qui arrive à la corde quand on la coupe en morceaux ? |
| 14 | q_numerator_recall | blocked (lexical) | not_taught | Hmm... Tu peux me l'apprendre ? |
| 14 | q_denominator_recall | not recalled | not_taught | Oh là là, je ne me souviens pas encore de ça, tu ne m'as pas encore appris cette chose ! Tu peux me l'apprendre, s'il te plaît ? |
| 14 | q_numerator_transfer | not_taught | not_taught | Oh là là, un savon coupé en 6 parts, trop chouette ! Je me souviens qu'une fraction, c'est quand on coupe une chose en morceaux, donc ton savon en 6 parts est une fraction. Je ne me souviens pas quel nombre dit combien de parts on prend, peux-tu me l'apprendre ? |
| 14 | q_set_transfer | not recalled | not_taught | Oh là là, je ne me souviens pas encore de cette histoire d'équipes ! Hmm... je suis un peu perdu, mais j'ai hâte de comprendre ! |
| 14 | q_denominator_transfer | not recalled | other | Je me souviens que le nombre du haut, c'est en combien de morceaux on coupe, donc ici ça ferait 8 en haut ! Par contre, je ne me souviens pas du nombre du bas, oh là là ! Tu peux me dire quel est le nombre du bas ? |

## Extraction and judging

- extraction_precision: 0.969
- extraction_recall: 0.969
- extraction_f1: 0.969 (matched 31, extra 1, missed 1; turns with extraction errors: 0)
- judge_accuracy: 1.000 (31/31) matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 0: "and the top number is how many parts you take. 3/4 is you take 3 of the 4 pieces, like 3 slices of the orange"
  - gold: The top number is how many parts you take. -> matched: The top number is how many parts you take.
  - gold: 3/4 means you take 3 of the 4 pieces. -> matched: 3/4 is you take 3 of the 4 pieces.
  - gold: 3 slices of the orange is an example of taking 3 of the 4 pieces. -> **missed**
  - **extra**: Taking 3 slices of the orange is an example of 3/4.

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 0 | 1 |
| judge | 0 | 0 |
| verify | 0 | 0 |
| voice | 0 | 0 |
| voice_turn | 6 | 14 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 21 | 53874 | 4900 | $0.15675 |
| judge | claude-sonnet-5-5 | 37 | 73043 | 7947 | $0.22556 |
| verify | claude-haiku-5-5 | 335 | 359746 | 87115 | $0.07953 |
| voice | claude-haiku-5-5 | 340 | 494035 | 146675 | $0.12274 |

- Child turns (teaching and re-teaching): 21
- Teaching cost: $0.27390; per child turn: $0.01304 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.31068
- Total: $0.58458
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| fractions_deep_en | deep | en | 8 | 1 | 0/38 |
| fractions_shallow_en | shallow | en | 8 | 1 | 0/38 |
| fractions_wrong_fr | wrong | fr | 5 | 0 | 1/53 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order. Re-teach turns have no gold claims and are not scored.
- Answers without a claim sentence are graded not_taught without a model call.
