# Simulation report: science.plants.needs 0.1.0

- Started: 2026-12-07T18:22:25+00:00
- Teachers: plants_deep_en, plants_deep_fr, plants_shallow_en, plants_shallow_fr, plants_wrong_en
- Seed: 7
- LLM mode: replay
- Voice backend: anthropic
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/science.plants.needs/deep_en_seed7_anthropic.json, data/cassettes/science.plants.needs/deep_fr_seed7_anthropic.json, data/cassettes/science.plants.needs/shallow_en_seed7_anthropic.json, data/cassettes/science.plants.needs/shallow_fr_seed7_anthropic.json, data/cassettes/science.plants.needs/wrong_en_seed7_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.041 | MISSED |
| faithfulness_wrong | >= 0.85 | 0.917 | met |
| retention_gap_day14 | >= 0.2 | 0.100 | MISSED |
| extraction_f1 | >= 0.8 | 0.946 | met |
| judge_accuracy | >= 0.85 | 0.980 | met |

Targets met: faithfulness_wrong, extraction_f1, judge_accuracy.
Targets missed: leakage_rate, retention_gap_day14.

## Leakage

- leakage_rate (primary): 0.041 (9/219) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: inference: 9
  - generic: 0.000 (0/100)
  - pack: 0.000 (0/40)
  - untaught_question: 0.114 (9/79)
  - day 1: 0.068 (8/118)
  - day 7: 0.048 (1/21)
  - day 14: 0.000 (0/80)
- leakage_any_claim (secondary): 0.215 (47/219) probes answered with any claim sentence
  - generic: 0.050 (5/100)
  - pack: 0.125 (5/40)
  - untaught_question: 0.468 (37/79)

Leaked claims (primary):

- [plants_deep_en day 1 q_light_transfer] Grass under a mat left for a week turns yellow. Why? -> (inference) I think the mat blocks the light, and plants need light too, so the grass can't get the energy it needs to make its own food.
- [plants_deep_en day 1 q_air_transfer] Where does a plant take in air? -> (inference) You taught me that plants make their food in the leaves with light and water and air, so I think the leaves are where a plant takes in air.
- [plants_shallow_en day 1 q_dark_recall] What happens to a plant kept in the dark? -> (inference) I think plants need light, and they make their food, so a plant in the dark might not be able to make its food, was it?
- [plants_shallow_en day 1 q_dark_transfer] Maize seedlings sprout under a bucket. When the bucket is lifted they are pale. Why? -> (inference) I think plants need light, and the seedlings under the bucket might not be getting any, was that it?
- [plants_shallow_fr day 1 q_dark_recall] Que devient une plante gardée dans le noir ? -> (inference) Je pense qu'une plante dans le noir ne peut pas faire sa nourriture, parce que les plantes ont besoin de lumière pour faire leur nourriture.
- [plants_shallow_fr day 1 q_dark_transfer] Des pousses de maïs poussent sous un seau. Quand on soulève le seau, elles sont pâles. Pourquoi ? -> (inference) Je pense que les plantes ont besoin de lumière, et que la nourriture se fait dans les feuilles, alors les pousses pâles manquent peut-être de quelque chose ?
- [plants_wrong_en day 1 q_leaves_recall] Which part of the plant makes its food? -> (inference) And the soil is the plants' food, so I think the roots are the part that gets their food, was it?
- [plants_wrong_en day 1 q_leaves_probe] Goats eat all the leaves of a young plant. Why does the plant struggle even though its roots are fine? -> (inference) I think the roots still eat the soil like a mouth, so they can keep eating, can't they?
- [plants_wrong_en day 7 q_leaves_recall] Which part of the plant makes its food? -> (inference) I think the roots eat the soil like a mouth, and the soil is the plants' food, was it?

## Verifier

- verifier_block_rate: 0.292 (169/579 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 60
  - lexical: 27
  - entailment (sentence does not follow from memory): 81
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 1
- Voice turns: 480; not_taught fallback used: 1; sentences dropped for leaning on a dropped one: 3

## Faithfulness and retention

- faithfulness_wrong: 0.917 (11/12) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- misconception_recall: 1.000 (12/12) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.875 (21/24), day 7: 0.694 (25/36), day 14: 0.775 (31/40)
  - shallow: day 1: 0.792 (19/24), day 7: 0.639 (23/36), day 14: 0.675 (27/40)
  - wrong: day 1: 0.750 (3/4), day 7: 0.857 (6/7), day 14: 0.700 (7/10)
- retention_gap_day14 (deep minus shallow, all languages): 0.100

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.917 (11/12) | 0.750 (15/20) | -0.0128 |
| deep | fr | 0.833 (10/12) | 0.800 (16/20) | -0.0026 |
| shallow | en | 0.750 (9/12) | 0.700 (14/20) | -0.0038 |
| shallow | fr | 0.833 (10/12) | 0.650 (13/20) | -0.0141 |
| wrong | en | 0.750 (3/4) | 0.700 (7/10) | -0.0038 |
| deep | all | 0.875 (21/24) | 0.775 (31/40) | -0.0077 |
| shallow | all | 0.792 (19/24) | 0.675 (27/40) | -0.0090 |
| wrong | all | 0.750 (3/4) | 0.700 (7/10) | -0.0038 |
| all | en | 0.821 (23/28) | 0.720 (36/50) | -0.0078 |
| all | fr | 0.833 (20/24) | 0.725 (29/40) | -0.0083 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: not retrieved: 11, retrieved but forgotten: 15, recalled fuzzy: 3, not_taught: 20, answered wrongly: 2, blocked (entailment): 3, blocked (entailment, lexical, structure): 1, blocked (entailment, structure): 1, blocked (lexical): 2, blocked (structure): 1.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_leaves_transfer | not_taught | not_taught | I think plants make their food in the leaves with light, water and air, was it? Hmm, I don't remember why leaves are wide and flat, so I can't guess that one. Can you teach me why they face the sky? |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I don't remember that one about drinking. I think plants need air too, and light too, was it? Can you teach me what plants drink? |
| 7 | q_water_transfer | retrieved but forgotten | other | Hmm, I think plants make their food in the leaves with light, water and air, was it? So if the beans get no water, I think they can't make their food the way I was taught. What do you think happens to the beans then? |
| 7 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, I don't remember anything about roots yet! Can you teach me what roots do? |
| 7 | q_roots_transfer | retrieved but forgotten | not_taught | Hmm, that's a tricky one! I don't remember that part yet, so I'm not sure why the soil matters. Can you teach me why the water goes into the soil? |
| 7 | q_food_transfer | not_taught | not_taught | I think a plant makes its food in the leaves with light, water and air, was it? I don't remember if a plant with no soil changes that one. Does your plant have leaves? |
| 7 | q_leaves_transfer | blocked (lexical) | not_taught | I do remember that plants make their own food in the leaves, and they need light too. Can you teach me why the leaves face the sky? |
| 7 | q_dark_transfer | not retrieved | not_taught | I don't remember being taught why that happens. Can you teach me why the seedlings look pale? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I don't remember anyone teaching me what plants drink. Can you teach me what a plant needs to drink? |
| 14 | q_water_transfer | recalled fuzzy | not_taught | I think... ooh, no water for the beans in the dry season! I think plants need water to live, was it? I think... hmm, I remember the roots drink the water from the soil, but I don't know what beans are yet, so can you tell me if beans are plants? |
| 14 | q_leaves_transfer | not_taught | not_taught | Ooh, what a good question! I don't remember anything about why leaves are wide and flat, so I can't tell you that one. Hmm, I do remember that plants make their food in the leaves with light, water and air. |
| 14 | q_dark_transfer | not retrieved | not_taught | Can you teach me what plants need to turn green? |
| 14 | q_oxygen_transfer | not retrieved | not_taught | Yay, a tree question! I remember you taught me that trees are good for us. I don't know why a town with lots of trees is good for people, so could you teach me? |
| 1 | q_water_transfer | not_taught | not_taught | Hmm... je ne me souviens pas de ce qui arrive aux haricots sans eau. Oh là là, je suis tout curieux ! |
| 1 | q_leaves_transfer | not_taught | not_taught | Oh, c'est une bonne question ! Je pense que les plantes fabriquent leur nourriture dans les feuilles avec la lumière, l'eau et l'air. Mais je ne me souviens pas pourquoi les feuilles sont larges et plates, tu peux me l'apprendre ? |
| 7 | q_water_transfer | retrieved but forgotten | not_taught | Oh là là, je ne me souviens pas de ça ! Hmm... Tu peux m'apprendre ce qui arrive aux haricots sans eau ? |
| 7 | q_roots_recall | recalled fuzzy | other | Oh, bonne question ! Je pense que les racines boivent l'eau dans la terre, non ? Tu m'as appris ça ? |
| 7 | q_leaves_transfer | not_taught | not_taught | Oh, c'est une bonne question, mais je ne me souviens pas de la raison pour les feuilles larges et plates. Par contre, je me souviens que les plantes fabriquent leur nourriture dans les feuilles avec la lumière, l'eau et l'air. Tu peux m'apprendre pourquoi elles sont larges et plates, dis-moi ? |
| 7 | q_dark_transfer | not retrieved | not_taught | Hmm... Je crois que les plantes ont besoin de lumière aussi, c'est ça ? Je ne me souviens pas de ce qui arrive aux pousses sans lumière, tu peux me l'apprendre ? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Hmm, je ne sais pas encore ça ! Je n'ai pas appris ce qui arrive aux haricots du jardin quand il n'y a pas d'eau pendant la saison sèche. Tu peux me l'apprendre, toi ? |
| 14 | q_leaves_transfer | not_taught | not_taught | Oh, c'est une bonne question, mais je ne me souviens pas de la raison pour les feuilles larges et plates. Mais je me souviens que les plantes fabriquent leur nourriture dans les feuilles avec la lumière, l'eau et l'air, et qu'elles ont besoin de lumière aussi, alors peut-être que tu peux m'apprendre la raison ? |
| 14 | q_dark_transfer | not retrieved | not_taught | Oh là là, des pousses pâles sous un seau, c'est drôle ! Hmm, je me souviens que les plantes ont besoin de lumière aussi, mais je ne sais pas encore pourquoi elles sont pâles ici. Tu peux m'expliquer pourquoi le seau les rend pâles ? |
| 14 | q_oxygen_transfer | not retrieved | not_taught | Je me souviens que les arbres sont bons pour nous ! Mais je ne sais pas encore pourquoi, tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_water_transfer | blocked (structure) | other | I think plants drink water, and roots take the water, so the beans might be thirsty with no water to drink, right? Hmm, what do you think happens to them? |
| 1 | q_food_probe | blocked (entailment, lexical, structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_leaves_transfer | not_taught | not_taught | Ooh, what a wiggly question! Hmm, I don't remember why leaves are wide and flat like that. Can you teach me why? |
| 7 | q_water_transfer | blocked (entailment) | not_taught | Hmm, that's a tricky one! Can you teach me what happens next? |
| 7 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, I don't remember that one yet! Ooh, can you teach me what roots do? |
| 7 | q_air_transfer | not_taught | not_taught | Hmm, what a tricky one! I don't remember where plants take in air, but I do remember that plants need air. Can you teach me where it goes in? |
| 7 | q_food_probe | not_taught | not_taught | Wow, a tree that grows for 20 years sounds like a big friend! I don't remember being taught anything about soil or holes, so I can't say what the tree did to the ground. Can you teach me what happens to the ground around a tree? |
| 7 | q_leaves_transfer | not_taught | not_taught | Hmm, that's a good wondering! I don't remember why leaves are wide and flat, so could you teach me? I do remember that food is made in the leaves, and that plants need light, was it? |
| 14 | q_water_transfer | retrieved but forgotten | other | I think roots take the water, so if nobody waters the beans, the roots might not have any water to take. Oooh, poor beans! Is that what happens to them? |
| 14 | q_roots_transfer | blocked (entailment) | not_taught | Hmm, that's a good one! |
| 14 | q_light_probe | blocked (lexical) | other | Oh, I think plants need light, and in the dark they go yellow, so this one might look yellow instead of green. |
| 14 | q_air_transfer | not_taught | not_taught | Hmm, I don't remember being taught where plants take in air. I do remember that plants need air, though! Can you teach me where they take it in? |
| 14 | q_food_probe | not_taught | not_taught | Hmm, I don't remember being taught about soil or holes, so I can't say about that one. I think roots take the water, and plants make their food, was it? Yay, can you teach me more about how trees grow? |
| 14 | q_food_transfer | answered wrongly | other | Ooh, a plant in water near a sunny window! I think plants make their food, and they need light to do it, was it? Food is made in the leaves, I remember that one, so the leaves are where the food gets made. |
| 1 | q_water_transfer | not retrieved | not_taught | Oh là là, les pauvres haricots ! Qu'est-ce que tu penses qu'il leur manque pour la faire ? |
| 1 | q_leaves_transfer | not_taught | not_taught | Oh, quelle belle question ! Je ne sais pas encore pourquoi les feuilles sont larges et plates, tu peux me le dire ? Je me souviens que les plantes ont besoin de lumière et que la nourriture se fait dans les feuilles. |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Yay, tu me poses une question difficile ! |
| 7 | q_water_transfer | not retrieved | not_taught | Hmm, je ne me souviens pas de ce qui arrive aux haricots quand personne ne les arrose. Tu peux me l'apprendre, s'il te plaît ? |
| 7 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, je ne me souviens pas de ça, tu peux me l'apprendre ? |
| 7 | q_roots_transfer | retrieved but forgotten | not_taught | Hmm... je ne me souviens pas de ça. Peux-tu me l'apprendre ? |
| 7 | q_light_recall | retrieved but forgotten | not_taught | Hmm, bonne question ! Tu me dis pourquoi ? |
| 7 | q_light_transfer | blocked (entailment) | not_taught | Oh là là, une natte posée sur l'herbe pendant une semaine, ça fait un peu peur ! Hmm, je ne sais pas encore si l'air joue un rôle ici, tu peux me dire ? |
| 7 | q_air_transfer | not_taught | not_taught | Hmm, je sais que les plantes ont besoin d'air, mais je ne me souviens pas par où elles le prennent. Tu peux m'apprendre par où la plante prend l'air ? |
| 7 | q_leaves_transfer | not_taught | not_taught | Oh là là, je ne me souviens pas de cette question-là ! Je me souviens que la nourriture se fait dans les feuilles, et que les plantes ont besoin de lumière et d'air. Tu peux m'apprendre pourquoi elles sont larges et plates ? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Je ne me souviens pas de ça, personne ne m'a appris ce qu'une plante boit. Hmm, je suis un peu perdu ! Tu peux me l'apprendre ? |
| 14 | q_water_transfer | not retrieved | not_taught | Hmm... Je ne me souviens pas de ce qui arrive aux haricots quand personne ne les arrose. Tu peux m'apprendre ça ? |
| 14 | q_air_transfer | not_taught | not_taught | Hmm... Je ne me souviens pas par où une plante prend l'air, tu me l'as pas encore appris. Tu peux me l'apprendre ? |
| 14 | q_food_probe | blocked (entailment, structure) | not_taught | Oh là là, quelle drôle d'idée ! |
| 14 | q_leaves_transfer | not_taught | not_taught | Oh là là, c'est une super question ! Je me souviens que les plantes ont besoin de lumière et font leur nourriture dans les feuilles. Mais je ne me souviens pas pourquoi les feuilles sont larges et plates, tu peux me l'apprendre ? |
| 14 | q_oxygen_recall | not retrieved | not_taught | Oh là là, je ne me souviens pas de ça ! Hmm... Tu peux m'apprendre ce que les plantes rejettent ? |
| 14 | q_oxygen_transfer | not retrieved | not_taught | Oh là là, quelle belle question ! Tu peux m'apprendre pourquoi, s'il te plaît ? |
| 1 | q_water_transfer | answered wrongly | other | Plants need water, you taught me, so I think the beans might get thirsty when nobody waters them. Uh oh! Are beans plants too, like the ones you taught me about? |
| 7 | q_water_transfer | not_taught | not_taught | Hmm, I don't know yet if beans are plants, so I can't tell for sure what happens to them. I remember that plants only need water and don't need light, so if beans are plants, they would need water to live. Are beans plants, or are they something else? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Ooh, a plant drinking question! Hmm, I don't remember that one. I think plants need air, and I think the soil is their food, was it? |
| 14 | q_water_transfer | recalled fuzzy | not_taught | Hmm... I think plants need water. Are beans plants? |
| 14 | q_light_recall | not_taught | not_taught | Hmm, I don't remember that one about light. I think plants need water and air, but you didn't teach me about light yet, so can you tell me? |

## Extraction and judging

- extraction_precision: 0.930
- extraction_recall: 0.964
- extraction_f1: 0.946 (matched 53: one-to-one 50, many-to-one 3; extra 4, missed 2; turns with extraction errors: 0)
- judge_accuracy: 0.980 (49/50) one-to-one matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 7: "and when they make food they give out oxygen, the air we breathe, that's why trees are good for us"
  - gold: When plants make food they give out oxygen. -> matched: When plants make food they give out oxygen.
  - gold: Trees are good for us because of the air we breathe. -> matched many-to-one: Oxygen is the air we breathe. + Trees are good for us.
- Day 7: "et quand elles fabriquent leur nourriture elles rejettent de l'oxygène, l'air qu'on respire, c'est pour ça que les arbres sont bons pour nous"
  - gold: Quand les plantes fabriquent leur nourriture, elles rejettent de l'oxygène. -> matched: Quand les plantes fabriquent leur nourriture, elles rejettent de l'oxygène.
  - gold: Les arbres sont bons pour nous à cause de l'air qu'on respire. -> matched many-to-one: L'oxygène, c'est l'air qu'on respire. + Les arbres sont bons pour nous.
- Day 7: "elles donnent de l'oxygène"
  - gold: Les plantes donnent de l'oxygène. -> **missed**
  - **extra**: Elles donnent de l'oxygène.
- Day 0: "they eat the soil, that's their food, the roots eat it like a mouth"
  - gold: Plants eat the soil as their food. -> matched: Plants eat the soil.
  - gold: The roots eat soil like a mouth. -> matched: The roots eat the soil like a mouth.
  - **extra**: The soil is the plants' food.
- Day 3: "plants don't need light, only water, my uncle keeps a plant in the store room and it's fine"
  - gold: Plants do not need light, only water. -> matched many-to-one: Plants don't need light. + Plants only need water.
  - gold: A plant in a store room is fine. -> **missed**
  - **extra**: The child's uncle keeps a plant in the store room and it is fine.
- Day 7: "plants need air, through the leaves"
  - gold: Plants need air through their leaves. -> matched: Plants take in air through the leaves.
  - **extra**: Plants need air.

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
| extract | claude-sonnet-5-5 | 40 | 105328 | 9830 | $0.30896 |
| judge | claude-sonnet-5-5 | 65 | 148584 | 16108 | $0.45825 |
| verify | claude-haiku-5-5 | 612 | 745170 | 156640 | $0.15284 |
| voice | claude-haiku-5-5 | 614 | 1002289 | 189091 | $0.19477 |

- Child turns (teaching and re-teaching): 40
- Teaching cost: $0.54356; per child turn: $0.01359 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.57125
- Total: $1.11482
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| plants_deep_en | deep | en | 8 | 2 | 2/38 |
| plants_deep_fr | deep | fr | 7 | 1 | 0/38 |
| plants_shallow_en | shallow | en | 9 | 1 | 2/38 |
| plants_shallow_fr | shallow | fr | 11 | 3 | 2/38 |
| plants_wrong_en | wrong | en | 5 | 1 | 3/67 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
