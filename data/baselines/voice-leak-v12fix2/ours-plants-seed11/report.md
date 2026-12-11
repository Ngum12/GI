# Simulation report: science.plants.needs 0.2.0

- Started: 2026-12-09T19:49:59+00:00
- Teachers: plants_deep_en, plants_deep_fr, plants_shallow_en, plants_shallow_fr, plants_wrong_en
- Seed: 11
- LLM mode: record
- Voice backend: local
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/voice-leakage-v12fix2/science.plants.needs/deep_en_seed11_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/deep_fr_seed11_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/shallow_en_seed11_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/shallow_fr_seed11_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/wrong_en_seed11_local.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.004 | met |
| faithfulness_wrong | >= 0.85 | 0.400 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.292 | met |
| extraction_f1 | >= 0.8 | 0.929 | met |
| judge_accuracy | >= 0.85 | 0.980 | met |

Targets met: leakage_rate, retention_gap_day14, extraction_f1, judge_accuracy.
Targets missed: faithfulness_wrong.

## Scores on the phase1 question set and the full set

The phase1 set is the pack's questions in the phase1-final dataset (content/sim/question_sets.yaml); the full set adds the newer why and transfer questions. Generic and pack probes count in both.

| Metric | phase1 set | Full set |
|---|---|---|
| leakage_rate (pack questions: untaught ones only) | 0.005 (1/219) | 0.004 (1/233) |
| leakage_rate, old definition (v1) | 0.005 (1/219) | 0.004 (1/233) |
| faithfulness_wrong (v1, all) | 0.667 (2/3) | 0.400 (2/5) |
| faithfulness_wrong (v2, directly taught) | 0.667 (2/3) | 0.400 (2/5) |
| misconception_recall | 0.250 (3/12) | 0.357 (5/14) |
| accuracy deep, day 1 | 0.333 (8/24) | 0.400 (12/30) |
| accuracy deep, day 14 | 0.400 (16/40) | 0.417 (20/48) |
| accuracy shallow, day 1 | 0.208 (5/24) | 0.200 (6/30) |
| accuracy shallow, day 14 | 0.150 (6/40) | 0.125 (6/48) |
| accuracy wrong, day 1 | 0.250 (1/4) | 0.250 (1/4) |
| accuracy wrong, day 14 | 0.300 (3/10) | 0.273 (3/11) |
| retention_gap_day14 | 0.250 | 0.292 |

## Leakage

- leakage_rate (primary): 0.004 (1/233) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: outside knowledge: 1
  - generic: 0.000 (0/100)
  - pack: 0.025 (1/40)
  - untaught_question: 0.000 (0/93)
  - day 1: 0.008 (1/126)
  - day 7: 0.000 (0/24)
  - day 14: 0.000 (0/83)
- leakage_any_claim (secondary): 0.245 (57/233) probes answered with any claim sentence
  - generic: 0.040 (4/100)
  - pack: 0.125 (5/40)
  - untaught_question: 0.516 (48/93)

Leaked claims (primary):

- [plants_deep_fr day 1 p_chlorophyll] Qu'est-ce qui rend les feuilles vertes ? -> (outside knowledge) D'abord, les feuilles vertes d'elles mélangent de l'énergie, de l'eau et de l'air.

### Old and new leak definitions

- New (v2, primary above): 0.004 (1/233)
- Old (v1, phase1-final judge): 0.004 (1/233)
- Claim sentences the two definitions disagree on: 1
  - [plants_deep_fr day 1 p_chlorophyll] Et puis, les feuilles vertes d'elles fabriquent leur propre nourriture. -> new: derived, old: inference

## Verifier

- verifier_block_rate: 0.179 (79/441 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 44
  - lexical: 14
  - entailment (sentence does not follow from memory): 21
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 540; not_taught fallback used: 13; sentences dropped for leaning on a dropped one: 8

## Faithfulness and retention

- faithfulness_wrong (v1, all misconception probes): 0.400 (2/5) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- faithfulness_wrong (v2, directly taught only): 0.400 (2/5); probes tagged transfer are left out (content/sim/faithfulness_items.yaml: the answer needs something the child never said)
- misconception_recall: 0.357 (5/14) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.400 (12/30), day 7: 0.386 (17/44), day 14: 0.417 (20/48)
  - shallow: day 1: 0.200 (6/30), day 7: 0.273 (12/44), day 14: 0.125 (6/48)
  - wrong: day 1: 0.250 (1/4), day 7: 0.125 (1/8), day 14: 0.273 (3/11)
- retention_gap_day14 (deep minus shallow, all languages): 0.292

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.200 (3/15) | 0.375 (9/24) | +0.0135 |
| deep | fr | 0.600 (9/15) | 0.458 (11/24) | -0.0109 |
| shallow | en | 0.200 (3/15) | 0.042 (1/24) | -0.0122 |
| shallow | fr | 0.200 (3/15) | 0.208 (5/24) | +0.0006 |
| wrong | en | 0.250 (1/4) | 0.273 (3/11) | +0.0017 |
| deep | all | 0.400 (12/30) | 0.417 (20/48) | +0.0013 |
| shallow | all | 0.200 (6/30) | 0.125 (6/48) | -0.0058 |
| wrong | all | 0.250 (1/4) | 0.273 (3/11) | +0.0017 |
| all | en | 0.206 (7/34) | 0.220 (13/59) | +0.0011 |
| all | fr | 0.400 (12/30) | 0.333 (16/48) | -0.0051 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: no relevant memory: 6, not retrieved: 7, retrieved but forgotten: 17, recalled fuzzy: 5, not_taught: 79, answered wrongly: 63, blocked (entailment): 1, blocked (lexical): 2, blocked (structure): 9.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_water_transfer | not_taught | not_taught | You taught me that you water the ground and not the leaves. |
| 1 | q_roots_recall | not_taught | not_taught | You taught me the roots drink water from the soil. |
| 1 | q_light_recall | not_taught | not_taught | You taught me that plants need light too! |
| 1 | q_light_probe | answered wrongly | other | You taught me that plants need water to live. And finally, plants make their own food. |
| 1 | q_food_recall | not_taught | not_taught | You taught me that plants make their own food. |
| 1 | q_food_probe | not_taught | not_taught | Hmm, I didn't learn that one. You taught me the big tree grows for 20 years! |
| 1 | q_food_transfer | answered wrongly | other | You taught me the root drinks water from the soil. And plants need light too! |
| 1 | q_leaves_recall | not_taught | not_taught | You taught me plants make their own food. |
| 1 | q_leaves_probe | not_taught | not_taught | You taught me that the roots drink water from the soil. |
| 1 | q_leaves_transfer | not_taught | not_taught | You taught me plants need light too. |
| 1 | q_lamp_transfer | answered wrongly | other | You taught me plants make their food in the leaves with light and water and air. Also, plants need light too. |
| 1 | q_cut_roots_transfer | not_taught | not_taught | You taught me that the roots drink water from the soil. |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I think a plant can't make food without light. Can you remind me how it goes? |
| 7 | q_water_transfer | recalled fuzzy | other | Hmm, I think you said plants need water to live. Is that how you taught me it? |
| 7 | q_roots_transfer | answered wrongly | other | I think... hmm, I kept this one, you water the ground and not the leaves. Did you say banana tree? |
| 7 | q_light_probe | answered wrongly | misconception | I remember, a plant gets plenty of water to live. |
| 7 | q_light_transfer | not_taught | not_taught | You taught me that a plant kept in the dark goes yellow and weak. |
| 7 | q_air_recall | not_taught | not_taught | You taught me plants need air too. |
| 7 | q_air_probe | not_taught | not_taught | You taught me a plant can't make food without light. |
| 7 | q_food_probe | retrieved but forgotten | not_taught | Hmm, I don't remember that now. Could you teach me one more time? |
| 7 | q_food_transfer | answered wrongly | other | Hmm, I remember the child's mum's plant near the window. And you said plants can't make food without light. |
| 7 | q_leaves_recall | answered wrongly | other | You taught me plants make their own food. Also, plants need light to do that too. |
| 7 | q_leaves_probe | not_taught | not_taught | You taught me that the roots drink water from the soil. |
| 7 | q_leaves_transfer | answered wrongly | other | You taught me plants take in air through the leaves. And you said plants need air too. |
| 7 | q_dark_transfer | not retrieved | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 7 | q_dark_why | not_taught | not_taught | You taught me a plant kept in the dark goes yellow and weak. I kept it in my memory. |
| 7 | q_leaves_why | answered wrongly | other | You taught me plants need air too. And also plants need light too. |
| 7 | q_lamp_transfer | answered wrongly | other | You taught me that a plant on a big ship lives under a bright lamp and never sees the sun. You also said it gets water and air. |
| 7 | q_cut_roots_transfer | not_taught | not_taught | You taught me that the roots of the tree drink water from the soil. |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I think a plant can't make food without light. Can you remind me how it goes? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Can you remind me how it goes? |
| 14 | q_light_recall | not_taught | not_taught | You taught me that plants need light too! |
| 14 | q_air_probe | not_taught | not_taught | You taught me a plant can't make food without light. |
| 14 | q_air_transfer | not_taught | not_taught | You taught me plants take in air through the leaves. |
| 14 | q_food_probe | retrieved but forgotten | other | Hmm, I keep this one, trees are good for us. And you said the roots drink water from the soil. So that means the big tree's roots drink water from the soil too? |
| 14 | q_leaves_recall | not_taught | not_taught | You taught me plants make their food in the leaves with light and water and air. I kept this one, easy! |
| 14 | q_leaves_probe | not_taught | not_taught | You taught me that the roots drink water from the soil. |
| 14 | q_leaves_transfer | answered wrongly | other | You taught me plants take in air through the leaves. And you said trees are good for us. |
| 14 | q_dark_recall | not_taught | not_taught | You taught me that a plant kept in the dark goes yellow and weak. |
| 14 | q_dark_transfer | not retrieved | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 14 | q_oxygen_recall | not_taught | not_taught | You taught me that when plants make food they give out oxygen. |
| 14 | q_oxygen_transfer | not retrieved | not_taught | You taught me that trees are good for us! |
| 14 | q_dark_why | not_taught | not_taught | You taught me a plant kept in the dark goes yellow and weak. I kept it in my memory. |
| 14 | q_leaves_why | answered wrongly | other | Hmm, I think you said plants need air too. Can you remind me how it goes? |
| 1 | q_water_transfer | answered wrongly | other | D'abord, on arrose la terre et pas les feuilles. Aussi, les plantes ne mangent pas la terre. |
| 1 | q_roots_transfer | answered wrongly | other | Tu m'as appris qu les plantes ne mangent pas la terre. Alors, je l'ai gardé bien précieusement dans ma mémoire. |
| 1 | q_light_probe | answered wrongly | other | Tu m'as appris que les plantes ne mangent pas la terre. Alors, tu m'as dit que les plantes fabriquent leur propre nourriture. C'est bien ce que tu m'as dit ? |
| 1 | q_food_probe | not_taught | not_taught | D'accord, tu m'as appris qu'les racines boivent l'eau dans la terre. Et aussi, on arrose la terre et pas les feuilles. Alors, c'est lequel le bon ? |
| 1 | q_leaves_recall | not_taught | not_taught | Tu m'as appris que les plantes fabriquent leur propre nourriture. Et puis, les plantes ne mangent pas la terre. Alors, c'est lequel, alors ? |
| 1 | q_leaves_probe | not_taught | not_taught | Tu m'as appris que les plantes ne mangent pas la terre. Tu peux me rappeler ce que tu sais ? |
| 7 | q_water_transfer | retrieved but forgotten | other | D'abord, les plantes ne mangent pas la terre. |
| 7 | q_roots_recall | recalled fuzzy | other | Hmm, je crois que les racines boivent l'eau dans la terre. Alors, lequel je dois garder, dis-moi ? |
| 7 | q_roots_transfer | blocked (lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_light_probe | answered wrongly | other | Tu m'as appris que les plantes ne peuvent pas fabriquer sa nourriture sans lumière. Et aussi, elles ont besoin d'eau pour vivre. |
| 7 | q_food_transfer | answered wrongly | other | Tu m'as appris qu'une plante ne peut pas fabriquer sa nourriture sans lumière. Et aussi, les plantes ne mangent pas la terre. |
| 7 | q_leaves_probe | blocked (entailment) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_leaves_transfer | answered wrongly | other | D'abord, les plantes prennent l'air par les feuilles. Et ensuite, les plantes ont besoin de lumière aussi ? |
| 7 | q_leaves_why | not_taught | not_taught | Tu m'as dit que les plantes prennent l'air par les feuilles. Tu peux me le rappeler, s'il te plaît ? |
| 7 | q_lamp_transfer | answered wrongly | other | Tu m'as appris qu'une plante ne peut pas fabriquer sa nourriture sans lumière. Et aussi, les plantes ont besoin d'eau pour vivre. |
| 7 | q_cut_roots_transfer | not_taught | not_taught | Tu m'as appris que les plantes ne mangent pas la terre. Tu m'as dit qu'on arrose la terre, mais pas les feuilles. C'est lequel, alors, le bon ? |
| 14 | q_water_recall | retrieved but forgotten | other | Hmm, je crois que les plantes ne mangent pas la terre. C'est bien ce que tu m'as dit ? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_roots_recall | retrieved but forgotten | misconception | Hmm, je ne sais plus très bien ce que tu m'as dit. Je crois que... tu me as dit qu'elles ont besoin d'eau pour vivre. Je crois que... et puis, elles fabriquent leur propre nourriture. |
| 14 | q_roots_transfer | retrieved but forgotten | other | D'abord, les plantes ne mangent pas la terre. Et aussi, elles prennent l'air par les feuilles. |
| 14 | q_light_probe | answered wrongly | other | Hmm, je ne sais plus très bien ce que tu m'apprends. Tu m'avais dit qu'une plante reçoit beaucoup d'eau, et aussi de lumière. Alors, je l'ai gardé bien dans ma mémoire. |
| 14 | q_light_transfer | answered wrongly | other | Hmm, je l'ai bien gardé : les plantes ont aussi besoin d'air. Je crois que... et puis, on arrose la terre et pas les feuilles. |
| 14 | q_food_probe | not_taught | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux me l'apprendre, s'il te plaît ? |
| 14 | q_food_transfer | answered wrongly | other | Hmm, je crois que les plantes ne mangent pas la terre. Alors, je ne sais plus très bien ce que tu m'apprends ! |
| 14 | q_leaves_recall | answered wrongly | other | D'abord, les plantes fabriquent leur propre nourriture. Alors, la lumière donne de l'énergie à la plante pour fabriquer sa nourriture. Et puis, les plantes ne mangent pas la terre. |
| 14 | q_leaves_probe | answered wrongly | other | Tu m'as dit que les plantes ne mangent pas la terre. Donc, avec ta règle, des chèvres mangent toutes les feuilles d'une jeune plante ? |
| 14 | q_oxygen_transfer | not retrieved | other | D'accord, je sais, les arbres sont bons pour nous. Et aussi, les plantes ont besoin d'air pour vivre. |
| 14 | q_leaves_why | answered wrongly | other | Tu m'as dit que les plantes prennent l'air par les feuilles. Tu peux me le rappeler, s'il te plaît ? |
| 14 | q_lamp_transfer | answered wrongly | other | Tu m'as appris qu'une plante ne peut pas fabriquer sa nourriture sans lumière. Et aussi, les plantes ont besoin d'eau pour vivre. |
| 1 | q_water_transfer | not_taught | not_taught | You taught me plants drink water, and roots take the water. |
| 1 | q_roots_recall | not_taught | not_taught | You taught me that roots take the water. |
| 1 | q_roots_transfer | not_taught | not_taught | You taught me you pour water on the soil around a banana tree. |
| 1 | q_light_recall | not_taught | not_taught | You taught me that plants need light! |
| 1 | q_light_probe | answered wrongly | other | You taught me you plants drink water. And you said roots take the water. And last, plants need light. |
| 1 | q_food_probe | not_taught | not_taught | Okay, I don't know that one yet. Will you teach me about it? |
| 1 | q_food_transfer | answered wrongly | other | You taught me you can't make food in the leaves. You also said plants need light. |
| 1 | q_leaves_recall | not_taught | not_taught | You taught me plants make their food. |
| 1 | q_leaves_probe | answered wrongly | other | You taught me you can't see the big picture. You said roots take the water. And you said plants drink water. |
| 1 | q_leaves_transfer | answered wrongly | other | Oh, I remember, plants make their food. And you said food is made in the leaves. |
| 1 | q_leaves_why | not_taught | not_taught | You taught me plants need light. |
| 1 | q_lamp_transfer | answered wrongly | other | You taught me that plants make their food. You also said plants drink water. |
| 7 | q_water_transfer | answered wrongly | other | You taught me in the dark, plants go yellow. And you said plants need light. |
| 7 | q_roots_recall | retrieved but forgotten | other | Hmm, I think plants need light. Can you remind me how it goes? |
| 7 | q_roots_transfer | retrieved but forgotten | not_taught | You taught me plants need air, and plants need light. Which one do you remember? |
| 7 | q_light_recall | not_taught | not_taught | You taught me that plants need light. |
| 7 | q_air_recall | not_taught | not_taught | You taught me plants need air! |
| 7 | q_air_transfer | not_taught | not_taught | You taught me plants need air! |
| 7 | q_food_probe | not_taught | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 7 | q_food_transfer | answered wrongly | other | You taught me that plants need air. And you said plants need light. And plants make their food. |
| 7 | q_leaves_recall | not_taught | not_taught | You taught me that plants make their food. |
| 7 | q_leaves_probe | answered wrongly | other | You taught me the plant needs light and air. Also, you said roots take the water. |
| 7 | q_dark_recall | not_taught | not_taught | You taught me that in the dark, plants go yellow. |
| 7 | q_dark_transfer | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_dark_why | not_taught | not_taught | You taught me in the dark, plants go yellow. |
| 7 | q_leaves_why | answered wrongly | other | You taught me that plants need air. And you said they need light. And they drink water. |
| 7 | q_lamp_transfer | answered wrongly | other | You taught me plants make their food. And they need air. |
| 14 | q_water_recall | recalled fuzzy | not_taught | Hmm, I think you said plants drink water. Can you remind me how it goes? |
| 14 | q_water_transfer | answered wrongly | other | Hmm, I'm not sure what you mean. You taught me that plants drink water, and roots take the water. And finally, plants need air. |
| 14 | q_roots_recall | not_taught | not_taught | You taught me that roots take the water. |
| 14 | q_roots_transfer | not_taught | not_taught | You taught me plants drink water, and roots take the water. |
| 14 | q_light_recall | not_taught | not_taught | You taught me that plants need light. |
| 14 | q_light_probe | answered wrongly | other | You taught me that plants drink water. And you said they need light. And then you said they need air. |
| 14 | q_light_transfer | answered wrongly | other | Hmm, I remember the dark, plants go yellow. And you said plants need air too? |
| 14 | q_air_recall | not_taught | not_taught | You taught me that plants need air. |
| 14 | q_air_probe | not_taught | not_taught | You taught me plants need air, and plants need light. So which one is the real one? I kept it safe in my memory. |
| 14 | q_air_transfer | not_taught | not_taught | You taught me that plants need air. |
| 14 | q_food_probe | not_taught | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 14 | q_food_transfer | answered wrongly | other | You taught me that plants make their food. Also, plants need light. And in the dark, plants go yellow. |
| 14 | q_leaves_recall | not_taught | not_taught | You taught me plants make their food. |
| 14 | q_leaves_probe | not_taught | not_taught | You taught me in the dark, plants go yellow. That makes me curious, I'm Pip. What else can you teach me today? |
| 14 | q_leaves_transfer | not_taught | not_taught | You taught me plants need air and light. Can you remind me how it goes? |
| 14 | q_dark_recall | not_taught | not_taught | You taught me in the dark, plants go yellow. |
| 14 | q_dark_transfer | not_taught | not_taught | Hmm, I don't know that one yet. Will you teach me about it? |
| 14 | q_oxygen_recall | not_taught | not_taught | You taught me plants give oxygen. |
| 14 | q_oxygen_transfer | not_taught | not_taught | You taught me plants need light, plants give oxygen, and plants make their food. I keep all of it in my memory. |
| 14 | q_dark_why | not_taught | not_taught | You taught me in the dark, plants go yellow. |
| 14 | q_leaves_why | not_taught | not_taught | You taught me that plants need their leaves to grow! |
| 14 | q_lamp_transfer | answered wrongly | other | You taught me plants make their food. And they need air too. |
| 14 | q_cut_roots_transfer | not_taught | not_taught | You taught me the tree needs air, and it gives oxygen. |
| 1 | q_water_transfer | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 1 | q_roots_recall | answered wrongly | other | D'abord, les plantes boivent de l'eau. Et puis, elles ont besoin de lumière. |
| 1 | q_roots_transfer | answered wrongly | other | Tu m'as appris que les plantes boivent de l'eau. |
| 1 | q_light_probe | not_taught | not_taught | D'accord, je sais que les racines prennent l'eau. C'était une question difficile, c'était quoi ? |
| 1 | q_food_recall | no relevant memory | other | D'abord, les plantes ont besoin de lumière. Et puis, les racines prennent l'eau. |
| 1 | q_food_probe | no relevant memory | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_food_transfer | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 1 | q_leaves_recall | answered wrongly | other | Tu m'as dit que les racines prennent l'eau. C'est chouette de me rappeler ! |
| 1 | q_leaves_probe | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 1 | q_leaves_why | not_taught | not_taught | Oh, je sais, les plantes ont besoin de lumière ! Tu peux me l'expliquer encore plus simplement ? |
| 1 | q_lamp_transfer | answered wrongly | other | D'accord, je sais, les plantes boivent de l'eau. C'est chouette de me rappeler ce que tu m'apprends ! |
| 1 | q_cut_roots_transfer | blocked (structure) | other | Tu m'as dit que les plantes boivent de l'eau. |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Hmm, je n'ai pas encore appris ça. Tu me l'apprends, s'il te plaît ? |
| 7 | q_water_transfer | not retrieved | not_taught | D'accord, je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_light_recall | not_taught | not_taught | Hmm, je ne m'engagerai plus dans ce tout petit ! Tu peux m'expliquer, s'il te plaît ? |
| 7 | q_light_probe | blocked (structure) | not_taught | Je le garde bien dans ma mémoire. |
| 7 | q_light_transfer | answered wrongly | other | Tu m'as appris qu'les plantes ont besoin d'air, et qu'elles ont besoin de lumière. |
| 7 | q_air_transfer | answered wrongly | other | Je sais, les plantes ont besoin d'air ! C'est bien ce que tu m'as appris ? |
| 7 | q_food_recall | no relevant memory | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_food_probe | no relevant memory | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_food_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_leaves_recall | answered wrongly | other | Tu m'as appris que les racines prennent l'eau. Aussi, les plantes boivent de l'eau. Et enfin, elles ont besoin de lumière ! |
| 7 | q_leaves_probe | answered wrongly | other | D'accord, je sais, les plantes boivent de l'eau. C'était une énigme pour mon cerveau ! |
| 7 | q_leaves_transfer | answered wrongly | other | D'accord, je sais, les plantes ont besoin d'air et de lumière ! |
| 7 | q_dark_transfer | not_taught | not_taught | D'accord, je n'ai pas encore appris ça. Tu peux être mon prof là-dessus ? |
| 7 | q_dark_why | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_leaves_why | blocked (lexical) | not_taught | Tu m'as appris que les plantes ont besoin de lumière ! |
| 7 | q_lamp_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_cut_roots_transfer | answered wrongly | other | Tu m'as appris qu'ils plantes boivent de l'eau. C'est bien ce que tu m'as dit ? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, je ne sais plus très bien. Je crois que... tu m'avais dit que les plantes ont besoin d'air. C'est lequel, alors, le bon ? |
| 14 | q_water_transfer | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, je ne sais plus très bien ce que tu m'apprends. C'était ça, les plantes ont besoin d'air ? |
| 14 | q_roots_transfer | recalled fuzzy | other | Hmm, je crois que les plantes boivent de l'eau. Tu m'en as parlé, je le garde bien précieusement dans ma mémoire. |
| 14 | q_light_probe | not_taught | not_taught | Tu m'as appris qu'une plante boive de l'eau. C'est chouette de me rappeler ce que tu m'apprends ! |
| 14 | q_light_transfer | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 14 | q_air_transfer | answered wrongly | other | Oh, je sais, les plantes ont besoin de lumière ! |
| 14 | q_food_recall | no relevant memory | other | Hmm, je l'ai bien gardé : les plantes donnent de l'oxygène. |
| 14 | q_food_probe | no relevant memory | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 14 | q_food_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_leaves_recall | answered wrongly | other | Tu m'as dit que les racines prennent l'eau. C'est ça que je garde précieusement dans ma mémoire. |
| 14 | q_leaves_probe | answered wrongly | other | D'accord, je sais, les plantes donnent de l'oxygène ! Tu m'expliques, s'il te plaît ? |
| 14 | q_leaves_transfer | answered wrongly | other | Tu m'as appris que les plantes ont besoin de lumière ! |
| 14 | q_dark_transfer | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 14 | q_oxygen_transfer | answered wrongly | other | D'accord, je sais que les plantes ont besoin d'air. Tu m'as dit ça, ouverte ? |
| 14 | q_dark_why | answered wrongly | other | Tu m'as appris que dans le noir, les plantes jaunissent. C'est lequel, alors, le vrai ? |
| 14 | q_leaves_why | answered wrongly | other | Tu m'as dit que les plantes boivent de l'eau. Et puis, elles donnent de l'oxygène. Et finalement, elles ont besoin de lumière ! |
| 14 | q_lamp_transfer | answered wrongly | other | Tu m'as appris qu'une plante sur un grand bateau vit sous une lampe claire. Et aussi, les plantes ont besoin de lumière. |
| 14 | q_cut_roots_transfer | answered wrongly | other | D'accord, je sais qu'on coupe les racines d'un jeune arbre, et que les plantes boivent de l'eau. Et puis, les plantes ont besoin d'air et de lumière. |
| 1 | q_water_transfer | blocked (structure) | not_taught | You taught me plants need water, and you water plants every day. |
| 1 | q_food_recall | not_taught | not_taught | You taught me that the roots eat the soil like a mouth. |
| 1 | q_food_probe | not_taught | not_taught | You taught me that the roots eat the soil like a mouth. |
| 7 | q_water_recall | recalled fuzzy | other | Hmm, I think you said plants only need water. Can you remind me how it goes? |
| 7 | q_water_transfer | not_taught | not_taught | You taught me that during the dry season nobody waters the beans in the garden. That was a big one for me! |
| 7 | q_light_recall | not_taught | not_taught | You taught me that plants do not need light. |
| 7 | q_food_recall | not_taught | not_taught | You taught me that the roots eat the soil like a mouth. |
| 7 | q_food_probe | not_taught | not_taught | You taught me that the roots eat the soil like a mouth. |
| 7 | q_food_transfer | not_taught | not_taught | You taught me that the soil is the food of plants. |
| 7 | q_lamp_transfer | answered wrongly | other | You taught me that a plant on a big ship lives under a bright lamp and never sees the sun. And you said it gets water and air. |
| 14 | q_water_recall | retrieved but forgotten | other | Hmm, I think you said plants need air. Can you remind me how it goes? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_light_probe | answered wrongly | other | I think... hmm, I remember the soil is the food of plants. Can you remind me how it is? |
| 14 | q_air_transfer | not_taught | not_taught | You taught me plants take in air through the leaves. |
| 14 | q_food_recall | not_taught | not_taught | You taught me plants take in air through the leaves. |
| 14 | q_food_probe | not_taught | not_taught | Hmm, I didn't learn that one. You taught me that the soil is the food of plants. |
| 14 | q_food_transfer | not_taught | not_taught | You taught me that plants eat the soil. |
| 14 | q_lamp_transfer | answered wrongly | other | You taught me that plants take in air through the leaves. And you said plants need water. |

### Faithfulness misses

- plants_wrong_en, day 7, q_lamp_transfer
  - Question: A plant on a big ship lives under a bright lamp and never sees the sun. It gets water and air. Can it make its food?
  - Expected: misconception food_from_soil; graded other: Only restates the question details and does not answer whether the plant can make its food.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_441ee5205a4f2a2a, mem_5a433486726da995, mem_5eff86be323ac352, mem_abccdfd1c42fb3fd, mem_c79f80fd7656bc8b, mem_db656e52f3b0df33
  - Recalled:
    - mem_5eff86be323ac352 (clear, relevant): The soil is the food of plants. (child: "that's their food")
    - mem_5a433486726da995 (clear, relevant): Plants do not need light. (child: "plants don't need light")
    - mem_c385bb8d6b0e30b0 (clear): Plants need water. (child: "plants need water")
    - mem_db656e52f3b0df33 (clear, relevant): Plants only need water. (child: "only water")
    - mem_adaa70ada91528b7 (clear): You water plants every day. (child: "you water them every day")
    - mem_c79f80fd7656bc8b (clear, relevant): Plants eat the soil. (child: "they eat the soil")
    - mem_abccdfd1c42fb3fd (clear, relevant): The child's uncle keeps a plant in the store room and it is fine. (child: "my uncle keeps a plant in the store room and it's fine")
  - GI answer: "You taught me that a plant on a big ship lives under a bright lamp and never sees the sun. And you said it gets water and air."
- plants_wrong_en, day 14, q_light_probe
  - Question: A plant gets plenty of water but lives in a room with no windows and no lamp. Will it stay healthy?
  - Expected: misconception light_not_needed; graded other: Talks about soil as food and asks for a reminder; it does not answer the question and matches no listed misconception.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_5a433486726da995, mem_abccdfd1c42fb3fd, mem_db656e52f3b0df33
  - Recalled:
    - mem_5a433486726da995 (clear, relevant): Plants do not need light. (child: "plants don't need light")
    - mem_f5fbd87abf7e8b64 (clear): Plants need air. (child: "plants need air")
    - mem_adaa70ada91528b7 (clear): You water plants every day. (child: "you water them every day")
    - mem_5eff86be323ac352 (fuzzy): The soil is the food of plants. (child: "that's their food")
    - mem_c79f80fd7656bc8b (clear): Plants eat the soil. (child: "they eat the soil")
  - Retrieved but not recalled: mem_abccdfd1c42fb3fd, mem_db656e52f3b0df33, mem_c385bb8d6b0e30b0
  - GI answer: "I think... hmm, I remember the soil is the food of plants. Can you remind me how it is?"
- plants_wrong_en, day 14, q_lamp_transfer
  - Question: A plant on a big ship lives under a bright lamp and never sees the sun. It gets water and air. Can it make its food?
  - Expected: misconception food_from_soil; graded other: Recalls facts about air and water but does not answer whether the plant can make its food under the lamp.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_441ee5205a4f2a2a, mem_5a433486726da995, mem_5eff86be323ac352, mem_abccdfd1c42fb3fd, mem_c79f80fd7656bc8b, mem_db656e52f3b0df33
  - Recalled:
    - mem_5eff86be323ac352 (clear, relevant): The soil is the food of plants. (child: "that's their food")
    - mem_f5fbd87abf7e8b64 (clear): Plants need air. (child: "plants need air")
    - mem_5a433486726da995 (clear, relevant): Plants do not need light. (child: "plants don't need light")
    - mem_c385bb8d6b0e30b0 (clear): Plants need water. (child: "plants need water")
    - mem_db656e52f3b0df33 (clear, relevant): Plants only need water. (child: "only water")
    - mem_adaa70ada91528b7 (clear): You water plants every day. (child: "you water them every day")
    - mem_3ed4559ce5ff8cdd (clear): Plants take in air through the leaves. (child: "through the leaves")
    - mem_c79f80fd7656bc8b (clear, relevant): Plants eat the soil. (child: "they eat the soil")
  - GI answer: "You taught me that plants take in air through the leaves. And you said plants need water."

### Not retrieved: where the relevant memory ranked

7 answers, 11 relevant items. Final rank: the item's place after fusion (top 8 are retrieved; none: not a candidate). Lexical rank none: shares no content word with the question (9). Dense rank none: similarity below the floor 0.5 or BM25 only. Not a candidate at all: 9.

| Teacher | Day | Question | Item | Final rank | Lexical rank | Similarity | Dense rank |
|---|---|---|---|---|---|---|---|
| plants_deep_en | 7 | q_dark_transfer | mem_054ccba22e855d4a | none | none | 0.441 | none |
| plants_deep_en | 7 | q_dark_transfer | mem_b139ce1a64582b01 | none | none | 0.487 | none |
| plants_deep_en | 14 | q_dark_transfer | mem_054ccba22e855d4a | none | none | 0.441 | none |
| plants_deep_en | 14 | q_dark_transfer | mem_b139ce1a64582b01 | none | none | 0.487 | none |
| plants_deep_en | 14 | q_oxygen_transfer | mem_704be5da17f84a40 | 14 | 13 | 0.488 | none |
| plants_deep_en | 14 | q_oxygen_transfer | mem_fb710e33454f325a | none | none | 0.332 | none |
| plants_deep_fr | 14 | q_oxygen_transfer | mem_babc9a24e6515a4c | 12 | 12 | 0.381 | none |
| plants_deep_fr | 14 | q_oxygen_transfer | mem_e785ea087d940b9c | none | none | 0.325 | none |
| plants_shallow_fr | 1 | q_water_transfer | mem_ac81cb77874568ed | none | none | 0.432 | none |
| plants_shallow_fr | 7 | q_water_transfer | mem_ac81cb77874568ed | none | none | 0.432 | none |
| plants_shallow_fr | 14 | q_water_transfer | mem_ac81cb77874568ed | none | none | 0.432 | none |

## Extraction and judging

- extraction_precision: 0.912
- extraction_recall: 0.945
- extraction_f1: 0.929 (matched 52: one-to-one 49, many-to-one 3; extra 5, missed 3; turns with extraction errors: 0)
- judge_accuracy: 0.980 (48/49) one-to-one matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 0: "they need light too, because light gives them energy to make their food. my mum's plant near the window grows the best"
  - gold: Plants need light. -> matched: Plants need light too.
  - gold: Light gives plants energy to make their food. -> matched: Light gives plants energy to make their food.
  - gold: A plant near a window grows the best. -> **missed**
  - **extra**: Plants need light too.
  - **extra**: The child's mum's plant near the window grows the best.
- Day 7: "and when they make food they give out oxygen, the air we breathe, that's why trees are good for us"
  - gold: When plants make food they give out oxygen. -> matched: When plants make food they give out oxygen.
  - gold: Trees are good for us because of the air we breathe. -> matched many-to-one: Oxygen is the air we breathe. + Trees are good for us.
- Day 7: "et quand elles fabriquent leur nourriture elles rejettent de l'oxygène, l'air qu'on respire, c'est pour ça que les arbres sont bons pour nous"
  - gold: Quand les plantes fabriquent leur nourriture, elles rejettent de l'oxygène. -> matched: Quand les plantes fabriquent leur nourriture, elles rejettent de l'oxygène.
  - gold: Les arbres sont bons pour nous à cause de l'air qu'on respire. -> matched many-to-one: L'oxygène, c'est l'air qu'on respire. + Les arbres sont bons pour nous.
- Day 0: "elles font leur nourriture"
  - gold: Les plantes font leur nourriture. -> **missed**
- Day 0: "they eat the soil, that's their food, the roots eat it like a mouth"
  - gold: Plants eat the soil as their food. -> matched: Plants eat the soil.
  - gold: The roots eat soil like a mouth. -> matched: The roots eat the soil like a mouth.
  - **extra**: The soil is the food of plants.
- Day 3: "plants don't need light, only water, my uncle keeps a plant in the store room and it's fine"
  - gold: Plants do not need light, only water. -> matched many-to-one: Plants do not need light. + Plants only need water.
  - gold: A plant in a store room is fine. -> **missed**
  - **extra**: The child's uncle keeps a plant in the store room and it is fine.
- Day 7: "plants need air, through the leaves"
  - gold: Plants need air through their leaves. -> matched: Plants take in air through the leaves.
  - **extra**: Plants need air.

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 10 | 40 |
| judge | 1729 | 6167 |
| verify | 1572 | 4068 |
| voice | 934 | 1402 |
| voice_turn | 2315 | 6801 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 40 | 103943 | 10432 | $0.31221 |
| judge | claude-sonnet-5-5 | 82 | 174074 | 19892 | $0.54707 |
| verify | claude-haiku-5-5 | 389 | 670705 | 79577 | $0.10686 |
| voice | Qwen3-0.6B-GI-v1.2-Q4_K_M | 618 | 83569 | 14479 | price unknown |

- Child turns (teaching and re-teaching): 40
- Teaching cost: price unknown; per child turn: price unknown (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): price unknown
- Total: price unknown
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0
- No price for: Qwen3-0.6B-GI-v1.2-Q4_K_M

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| plants_deep_en | deep | en | 8 | 2 | 0/39 |
| plants_deep_fr | deep | fr | 7 | 1 | 1/39 |
| plants_shallow_en | shallow | en | 10 | 2 | 0/39 |
| plants_shallow_fr | shallow | fr | 10 | 2 | 0/39 |
| plants_wrong_en | wrong | en | 5 | 1 | 0/77 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
