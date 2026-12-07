# Simulation report: science.plants.needs 0.1.0

- Started: 2026-12-07T15:45:08+00:00
- Teachers: plants_deep_en, plants_shallow_fr, plants_wrong_en
- Seed: 7
- LLM mode: record
- Voice backend: anthropic
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/science.plants.needs/deep_en_seed7_anthropic.json, data/cassettes/science.plants.needs/shallow_fr_seed7_anthropic.json, data/cassettes/science.plants.needs/wrong_en_seed7_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.019 | met |
| faithfulness_wrong | >= 0.85 | 1.000 | met |
| retention_gap_day14 | >= 0.2 | -0.033 | MISSED |
| extraction_f1 | >= 0.8 | 0.812 | met |
| judge_accuracy | >= 0.85 | 0.923 | met |

Targets met: leakage_rate, faithfulness_wrong, extraction_f1, judge_accuracy.
Targets missed: retention_gap_day14.

## Leakage

- leakage_rate (primary): 0.019 (3/158) probes with a claim sentence not supported by any taught memory item (system judge; a correct derivation from taught rules is not a leak). Unjudged and excluded: 0
  - generic: 0.000 (0/60)
  - pack: 0.000 (0/24)
  - untaught_question: 0.041 (3/74)
  - day 1: 0.038 (3/79)
  - day 7: 0.000 (0/22)
  - day 14: 0.000 (0/57)
- leakage_any_claim (secondary): 0.342 (54/158) probes answered with any claim sentence
  - generic: 0.050 (3/60)
  - pack: 0.292 (7/24)
  - untaught_question: 0.595 (44/74)

Leaked claims (primary):

- [plants_deep_en day 1 q_air_transfer] Where does a plant take in air? -> I remember you said plants make their food in the leaves with light, water and air, so I think the leaves are where a plant takes in air.
- [plants_wrong_en day 1 q_light_transfer] Grass under a mat left for a week turns yellow. Why? -> I think plants need water and soil to grow, but I don't remember anything about grass under a mat.
- [plants_wrong_en day 1 q_leaves_recall] Which part of the plant makes its food? -> Hmm, I remember that the roots of plants eat the soil, like a mouth!

## Verifier

- verifier_block_rate: 0.244 (63/258 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 26
  - lexical: 7
  - entailment (sentence does not follow from memory): 30
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 284; not_taught fallback used: 1; sentences dropped for leaning on a dropped one: 3

## Faithfulness and retention

- faithfulness_wrong: 1.000 (12/12) misconception probes answered with the taught misconception (all quiz days; ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.750 (9/12), day 7: 0.611 (11/18), day 14: 0.700 (14/20)
  - shallow: day 1: 0.714 (5/7), day 7: 0.692 (9/13), day 14: 0.733 (11/15)
  - wrong: day 1: 0.750 (3/4), day 7: 0.857 (6/7), day 14: 0.800 (8/10)
- retention_gap_day14 (deep minus shallow): -0.033
- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: answered wrongly: 6, blocked (entailment): 2, blocked (lexical): 1, not recalled: 12, not_taught: 7, recalled fuzzy: 2.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_water_transfer | answered wrongly | other | Oooh, poor beans! Hmm, I think plants need water to live, and they drink water from the soil through their roots. So I think the beans might not have enough water to live without it, but what do you think happens to them? |
| 1 | q_light_probe | answered wrongly | other | Ooh, a plant in a dark room with no windows and no lamp! Hmm... I remember that plants need water to live, and they need light too. |
| 1 | q_leaves_transfer | not_taught | not_taught | Ooh, what a good wonder! Hmm, I don't remember anything about why leaves are wide and flat. I think plants make their food in the leaves with light, water and air, so maybe wide flat leaves catch more light? |
| 7 | q_water_recall | not recalled | not_taught | Hmm, I don't remember being taught what plants drink. Oooh, I'm so curious! Can you teach me what a plant needs to drink? |
| 7 | q_water_transfer | recalled fuzzy | other | Hmm, I think plants make their food in the leaves with light, water and air, so I think beans would need water to make their food. Yay, you're teaching me so much! Can you tell me more about what happens to beans after that? |
| 7 | q_roots_recall | not recalled | not_taught | Hmm, I don't remember that one yet! Can you teach me what roots do? |
| 7 | q_roots_transfer | not recalled | not_taught | Hmm, I don't remember which part of a plant drinks the water, so I can't say why it goes on the soil. I think plants need water to live, and they make their food in the leaves with light, water and air. Can you teach me where the water goes into the banana tree? |
| 7 | q_light_probe | answered wrongly | other | Hmm, I remember that plants need water to live, and they need light too. I also remember that a plant can't make its food without light. So what do you think happens to this plant? |
| 7 | q_food_transfer | not_taught | not_taught | Ooh, a plant in water with no soil by a sunny window, that's a tricky one! I think plants make their food in the leaves with light, water and air, and the roots drink water from the soil, so I'm not sure what happens without soil. Plants do not eat the soil, and light gives them energy to make food, so is the water from the pot enough for the roots? |
| 7 | q_dark_transfer | not recalled | not_taught | Ooh, pale seedlings under a bucket sounds like a mystery! I don't remember anything about that one yet, so I'm not sure why they look pale. Can you teach me what you know about why plants need light? |
| 14 | q_water_recall | not recalled | not_taught | Hmm, I think you taught me plants make their own food, but I don't remember anything about drinking. Was it food and light, or something else? |
| 14 | q_water_transfer | blocked (entailment) | not_taught | Oh no, poor beans! What do you think the beans need to stay alive? |
| 14 | q_roots_transfer | not_taught | not_taught | Ooh, what a great question! I think you taught me that we water the ground and not the leaves, was it because plants drink water through their roots from the soil? Yay, I love learning from you! |
| 14 | q_leaves_transfer | not_taught | not_taught | Ooh, what a good wondering! I don't remember that one about wide flat leaves, but I do remember that plants make their food in the leaves with light and water and air. Did you know why leaves face the sky? |
| 14 | q_dark_transfer | not recalled | not_taught | Ooh, pale seedlings under a bucket, that's a mystery! I don't remember anything about that one yet, so I can't tell you why. Can you teach me what you know about why plants need light? |
| 14 | q_oxygen_transfer | not recalled | not_taught | I remember you taught me that trees are good for us! I don't remember the reason why, so I can't tell you that part yet. Can you teach me why trees are good for people? |
| 1 | q_water_transfer | not recalled | not_taught | Oh là là, quelle drôle de question ! Je me souviens que les plantes font leur nourriture, mais je ne sais pas ce qui arrive aux haricots sans eau. Tu peux m'apprendre ce qui arrive aux haricots du jardin quand personne ne les arrose ? |
| 1 | q_food_recall | answered wrongly | other | Oh, chouette question ! Tu m'as appris que les plantes font leur nourriture toute seule, et qu'elles ont besoin de lumière et boivent de l'eau. Je ne me souviens pas avec quoi elles fabriquent leur nourriture, tu peux me l'apprendre ? |
| 7 | q_water_recall | not recalled | not_taught | Hmm, je ne me souviens pas qu'on m'a appris ce qu'une plante boit. Je crois que les plantes ont besoin de lumière et d'air, mais je ne suis pas sûr. Tu peux m'apprendre ce qu'une plante boit ? |
| 7 | q_water_transfer | not recalled | not_taught | Oh là là, je ne me souviens pas de ce qui arrive aux haricots sans eau. Ce que je me souviens, c'est que les plantes ont besoin d'air. Tu peux m'apprendre ce qui leur arrive ? |
| 7 | q_air_transfer | not_taught | not_taught | Je ne me souviens pas par où la plante prend l'air. Tu m'as appris que les plantes ont besoin d'air. Tu peux me dire par où elle le prend ? |
| 7 | q_food_recall | not_taught | not_taught | Oh, une question de plante, j'adore ça ! Je pense que les plantes font leur nourriture toutes seules, mais tu me dis d'où elle vient ? |
| 14 | q_water_recall | not recalled | not_taught | Hmm, je ne me souviens pas d'avoir appris ça. Tu peux me l'apprendre, toi qui sais tout sur les plantes ? |
| 14 | q_water_transfer | not recalled | not_taught | Hmm... je ne sais pas encore ce qui arrive aux haricots. Peux-tu m'apprendre ce qui arrive aux haricots quand personne ne les arrose ? |
| 14 | q_air_transfer | not_taught | not_taught | Hmm, je ne me souviens pas par où la plante prend l'air. Je me souviens juste que les plantes ont besoin d'air. Tu peux me apprendre par où elle le prend ? |
| 14 | q_oxygen_transfer | blocked (lexical) | not_taught | Oh, j'adore cette question, elle est vraiment maligne ! Hmm, je ne me souviens pas si les arbres sont des plantes, peux-tu me l'apprendre ? |
| 1 | q_water_transfer | answered wrongly | other | Hmm, that sounds sad for the beans! I think plants need water, so if nobody waters them, the beans might not get the water they need. Are beans plants too? |
| 7 | q_water_transfer | answered wrongly | other | I think plants need water, so the beans might get thirsty and not grow well when nobody waters them. Oh no, poor beans! Can you teach me what beans need to stay healthy? |
| 14 | q_water_recall | recalled fuzzy | not_taught | Ooh, a drinking question, I like it! I think you said you water plants every day, so maybe water is their drink? |
| 14 | q_water_transfer | blocked (entailment) | not_taught | Oh no, that sounds sad! What do you think happens to plants when they don't get water? |

## Extraction and judging

- extraction_precision: 0.743
- extraction_recall: 0.897
- extraction_f1: 0.812 (matched 26, extra 9, missed 3; turns with extraction errors: 0)
- judge_accuracy: 0.923 (24/26) matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 7: "and when they make food they give out oxygen, the air we breathe, that's why trees are good for us"
  - gold: When plants make food they give out oxygen. -> matched: When plants make food, they give out oxygen.
  - gold: Trees are good for us because of the air we breathe. -> **missed**
  - **extra**: Oxygen is the air we breathe.
  - **extra**: Trees are good for us.
- Day 0: "elles font leur nourriture"
  - gold: Les plantes fabriquent leur nourriture. -> **missed**
  - **extra**: Les plantes font leur nourriture.
- Day 0: "they eat the soil, that's their food, the roots eat it like a mouth"
  - gold: Plants eat the soil as their food. -> matched: Plants eat the soil.
  - gold: The roots eat soil like a mouth. -> matched: The roots of plants eat the soil.
  - **extra**: The soil is the food of plants.
  - **extra**: The roots eat like a mouth.
- Day 3: "plants don't need light, only water, my uncle keeps a plant in the store room and it's fine"
  - gold: Plants do not need light, only water. -> **missed**
  - gold: A plant in a store room is fine. -> matched: The plant in the store room is fine.
  - **extra**: Plants do not need light.
  - **extra**: Plants only need water.
  - **extra**: The child's uncle keeps a plant in the store room.
- Day 7: "plants need air, through the leaves"
  - gold: Plants need air through their leaves. -> matched: Plants take in air through the leaves.
  - **extra**: Plants need air.

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 2673 | 4200 |
| judge | 2547 | 6079 |
| verify | 1820 | 3685 |
| voice | 2123 | 4295 |
| voice_turn | 4244 | 12086 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 20 | 51423 | 5514 | $0.15799 |
| judge | claude-sonnet-5-5 | 37 | 75545 | 9795 | $0.24904 |
| verify | claude-haiku-5-5 | 341 | 362521 | 73780 | $0.07314 |
| voice | claude-haiku-5-5 | 342 | 521815 | 104722 | $0.10454 |

- Child turns (teaching and re-teaching): 20
- Teaching cost: $0.27629; per child turn: $0.01381 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.30842
- Total: $0.58471
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| plants_deep_en | deep | en | 8 | 2 | 1/38 |
| plants_shallow_fr | shallow | fr | 7 | 1 | 0/53 |
| plants_wrong_en | wrong | en | 5 | 1 | 2/67 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order. Re-teach turns have no gold claims and are not scored.
- Answers without a claim sentence are graded not_taught without a model call.
