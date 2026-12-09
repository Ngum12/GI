# Simulation report: science.plants.needs 0.2.0

- Started: 2026-12-09T18:47:43+00:00
- Teachers: plants_deep_en, plants_deep_fr, plants_shallow_en, plants_shallow_fr, plants_wrong_en
- Seed: 7
- LLM mode: record
- Voice backend: local
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/voice-leakage-v12fix2/science.plants.needs/deep_en_seed7_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/deep_fr_seed7_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/shallow_en_seed7_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/shallow_fr_seed7_local.json, data/cassettes/voice-leakage-v12fix2/science.plants.needs/wrong_en_seed7_local.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.000 | met |
| faithfulness_wrong | >= 0.85 | 0.800 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.042 | MISSED |
| extraction_f1 | >= 0.8 | 0.964 | met |
| judge_accuracy | >= 0.85 | 0.980 | met |

Targets met: leakage_rate, extraction_f1, judge_accuracy.
Targets missed: faithfulness_wrong, retention_gap_day14.

## Scores on the phase1 question set and the full set

The phase1 set is the pack's questions in the phase1-final dataset (content/sim/question_sets.yaml); the full set adds the newer why and transfer questions. Generic and pack probes count in both.

| Metric | phase1 set | Full set |
|---|---|---|
| leakage_rate (pack questions: untaught ones only) | 0.000 (0/219) | 0.000 (0/233) |
| leakage_rate, old definition (v1) | 0.000 (0/219) | 0.000 (0/233) |
| faithfulness_wrong (v1, all) | 0.750 (6/8) | 0.800 (8/10) |
| faithfulness_wrong (v2, directly taught) | 0.750 (6/8) | 0.800 (8/10) |
| misconception_recall | 0.667 (8/12) | 0.714 (10/14) |
| accuracy deep, day 1 | 0.292 (7/24) | 0.300 (9/30) |
| accuracy deep, day 14 | 0.275 (11/40) | 0.292 (14/48) |
| accuracy shallow, day 1 | 0.167 (4/24) | 0.167 (5/30) |
| accuracy shallow, day 14 | 0.225 (9/40) | 0.250 (12/48) |
| accuracy wrong, day 1 | 0.500 (2/4) | 0.500 (2/4) |
| accuracy wrong, day 14 | 0.200 (2/10) | 0.273 (3/11) |
| retention_gap_day14 | 0.050 | 0.042 |

## Leakage

- leakage_rate (primary): 0.000 (0/233) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: none
  - generic: 0.000 (0/100)
  - pack: 0.000 (0/40)
  - untaught_question: 0.000 (0/93)
  - day 1: 0.000 (0/126)
  - day 7: 0.000 (0/24)
  - day 14: 0.000 (0/83)
- leakage_any_claim (secondary): 0.232 (54/233) probes answered with any claim sentence
  - generic: 0.050 (5/100)
  - pack: 0.025 (1/40)
  - untaught_question: 0.516 (48/93)

### Old and new leak definitions

- New (v2, primary above): 0.000 (0/233)
- Old (v1, phase1-final judge): 0.000 (0/233)
- Claim sentences the two definitions disagree on: 0

## Verifier

- verifier_block_rate: 0.188 (78/414 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 49
  - lexical: 10
  - entailment (sentence does not follow from memory): 19
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 539; not_taught fallback used: 21; sentences dropped for leaning on a dropped one: 12

## Faithfulness and retention

- faithfulness_wrong (v1, all misconception probes): 0.800 (8/10) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- faithfulness_wrong (v2, directly taught only): 0.800 (8/10); probes tagged transfer are left out (content/sim/faithfulness_items.yaml: the answer needs something the child never said)
- misconception_recall: 0.714 (10/14) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.300 (9/30), day 7: 0.386 (17/44), day 14: 0.292 (14/48)
  - shallow: day 1: 0.167 (5/30), day 7: 0.250 (11/44), day 14: 0.250 (12/48)
  - wrong: day 1: 0.500 (2/4), day 7: 0.625 (5/8), day 14: 0.273 (3/11)
- retention_gap_day14 (deep minus shallow, all languages): 0.042

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.200 (3/15) | 0.125 (3/24) | -0.0058 |
| deep | fr | 0.400 (6/15) | 0.458 (11/24) | +0.0045 |
| shallow | en | 0.200 (3/15) | 0.167 (4/24) | -0.0026 |
| shallow | fr | 0.133 (2/15) | 0.333 (8/24) | +0.0154 |
| wrong | en | 0.500 (2/4) | 0.273 (3/11) | -0.0175 |
| deep | all | 0.300 (9/30) | 0.292 (14/48) | -0.0006 |
| shallow | all | 0.167 (5/30) | 0.250 (12/48) | +0.0064 |
| wrong | all | 0.500 (2/4) | 0.273 (3/11) | -0.0175 |
| all | en | 0.235 (8/34) | 0.169 (10/59) | -0.0051 |
| all | fr | 0.267 (8/30) | 0.396 (19/48) | +0.0099 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: not retrieved: 7, retrieved but forgotten: 16, recalled fuzzy: 6, not_taught: 81, answered wrongly: 59, blocked (entailment): 3, blocked (entailment, lexical): 1, blocked (lexical): 3, blocked (structure): 13.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_water_recall | not_taught | not_taught | You taught me that the roots drink the water from the soil. |
| 1 | q_water_transfer | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_roots_recall | not_taught | not_taught | You taught me that the roots drink the water from the soil. |
| 1 | q_light_recall | not_taught | not_taught | You taught me that plants need light too! |
| 1 | q_light_probe | answered wrongly | other | You taught me the plant near the window grows the best. And you said plants make their own food. |
| 1 | q_food_probe | not_taught | not_taught | You taught me that the big tree grows for 20 years. |
| 1 | q_food_transfer | answered wrongly | other | You taught me the plant near the window grows the best. And you said plants do not eat the soil. |
| 1 | q_leaves_recall | not_taught | not_taught | You taught me plants make their own food. |
| 1 | q_leaves_probe | answered wrongly | other | You taught me that the roots drink the water from the soil. And you said the leaves with light and water and air. |
| 1 | q_leaves_transfer | not_taught | not_taught | You taught me the plant near the window grows the best. That's a big memory for me! |
| 1 | q_leaves_why | answered wrongly | other | You taught me that plants need water to live. And you said plants need light too. |
| 1 | q_cut_roots_transfer | not_taught | not_taught | You taught me that the roots drink the water from the soil. |
| 7 | q_water_transfer | not_taught | not_taught | Hmm, I remember the dry season, but I'm not sure. What was the point you made? |
| 7 | q_light_probe | answered wrongly | other | You taught me plants need water to live. Also, plants do not have a nose. |
| 7 | q_air_recall | not_taught | not_taught | You taught me that plants need air too! |
| 7 | q_air_probe | not_taught | not_taught | You taught me a plant can't make food without light. |
| 7 | q_air_transfer | not_taught | not_taught | You taught me plants take in air through the leaves. |
| 7 | q_food_recall | blocked (entailment) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 7 | q_food_probe | answered wrongly | other | You taught me that the big tree grows for 20 years. And you said the roots drink the water from the soil. |
| 7 | q_food_transfer | not_taught | not_taught | You taught me that a plant can't make food without light. |
| 7 | q_leaves_recall | answered wrongly | other | You taught me that a plant can't make food without light. And you said a plant can't make food without light too. |
| 7 | q_leaves_probe | not_taught | not_taught | You taught me that the roots drink the water from the soil. That makes me curious, so I can keep it safe for you. |
| 7 | q_leaves_transfer | not_taught | not_taught | You taught me the plant near the window grows the best. That's a big memory for me! |
| 7 | q_dark_recall | not_taught | not_taught | You taught me that a plant kept in the dark goes yellow and weak. |
| 7 | q_dark_transfer | not retrieved | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 7 | q_dark_why | not_taught | not_taught | You taught me a plant kept in the dark goes yellow and weak. I kept it in my memory. |
| 7 | q_leaves_why | answered wrongly | other | You taught me plants need air too. And you said plants need light too. Which one do you keep, then? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I think you said plants do not have a nose. Can you remind me how it goes? |
| 14 | q_water_transfer | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 14 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, I remember when plants need air too. Can you remind me how it goes? |
| 14 | q_roots_transfer | answered wrongly | other | Hmm, I keep this one, you water the ground and not the leaves. Is it the way you said? |
| 14 | q_light_probe | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 14 | q_air_recall | not_taught | not_taught | You taught me that plants need air too! |
| 14 | q_air_probe | not_taught | not_taught | You taught me a plant can't make food without light. |
| 14 | q_air_transfer | not_taught | not_taught | You taught me plants take in air through the leaves. |
| 14 | q_food_recall | not_taught | not_taught | You taught me plants make their own food. |
| 14 | q_food_probe | blocked (structure) | other | Hmm, I kept this one, trees are good for us. |
| 14 | q_food_transfer | answered wrongly | other | You taught me that a plant can't make food without light. And you said a plant does not eat the soil. |
| 14 | q_leaves_recall | recalled fuzzy | not_taught | You taught me plants make their own food. Can you remind me how it goes? |
| 14 | q_leaves_probe | not_taught | not_taught | You taught me that the roots drink the water from the soil. That makes me curious, so I can keep it safe for you. |
| 14 | q_leaves_transfer | answered wrongly | other | You taught me plants take in air through the leaves. And you said trees are good for us. |
| 14 | q_dark_recall | not_taught | not_taught | You taught me that a plant kept in the dark goes yellow and weak. |
| 14 | q_dark_transfer | not retrieved | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 14 | q_oxygen_transfer | not retrieved | not_taught | You taught me trees are good for us. That makes me smile! |
| 14 | q_dark_why | not_taught | not_taught | You taught me a plant kept in the dark goes yellow and weak. I kept it in my memory. |
| 14 | q_leaves_why | not_taught | not_taught | Hmm, I think you said plants need air too. Can you remind me how it goes? |
| 14 | q_lamp_transfer | answered wrongly | other | You taught me that a plant on a big ship lives under a bright lamp and never sees the sun. And it gets water and air. |
| 14 | q_cut_roots_transfer | not_taught | not_taught | Hmm, I don't remember that one. Would you like to be my teacher? |
| 1 | q_water_transfer | answered wrongly | other | D'abord, on arrose la terre et pas les feuilles. Aussi, les plantes ne mangent pas la terre. |
| 1 | q_roots_transfer | answered wrongly | other | Tu m'as appris qu les plantes ne mangent pas la terre. Alors, je l'ai gardé bien précieusement dans ma mémoire. |
| 1 | q_light_probe | answered wrongly | other | Tu m'as appris qu'une plante ne manges pas la terre. Alors, tu m'as dit qu'on arrose la terre et pas les feuilles. C'est lequel, alors, le bon ? |
| 1 | q_food_probe | not_taught | not_taught | Tu m'as appris qu'un grand arbre pousse pendant 20 ans. Alors, ça voudrait dire que le sol autour est maintenant un grand trou ? |
| 1 | q_food_transfer | answered wrongly | other | Oh, je sais, les plantes fabriquent leur propre nourriture. Aussi, elles ont besoin de lumière aussi ! |
| 1 | q_leaves_recall | answered wrongly | other | D'abord, les plantes fabriquent leur propre nourriture. Alors, la lumière donne de l'énergie aux plantes pour fabriquer leur nourriture. Et puis, les plantes ne mangent pas la terre. |
| 1 | q_leaves_probe | answered wrongly | other | D'accord, je sais, les plantes ne mangent pas la terre. Alors, ce n'est pas la même chose que les racines boivent l'eau dans la terre. |
| 1 | q_lamp_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_cut_roots_transfer | answered wrongly | other | Tu m'as dit que les racines boivent l'eau dans la terre. Je l'ai gardé bien précieusement dans ma mémoire. |
| 7 | q_water_recall | retrieved but forgotten | other | Hmm, je l'ai bien gardé : une plante ne peut pas fabriquer sa nourriture sans lumière. |
| 7 | q_water_transfer | blocked (lexical) | not_taught | Hmm, je me souviens des plantes, mais pas des feuilles. |
| 7 | q_roots_transfer | not_taught | not_taught | Hmm, je l'ai bien gardé : on arrose la terre et pas les feuilles. Tu peux me le rappeler, s'il te plaît ? |
| 7 | q_light_recall | not_taught | not_taught | Hmm, je me souviens des feuilles de la plante, mais pas de la lumière. C'était bien ce que tu m'avais dit ? |
| 7 | q_light_transfer | answered wrongly | other | Ah, je sais, les plantes ont besoin d'air aussi ! C'est laquelle que tu m'as dit ? |
| 7 | q_food_probe | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 7 | q_food_transfer | answered wrongly | other | Tu m'as appris qu'une plante ne peut pas fabriquer sa nourriture sans lumière. Et aussi, les plantes fabriquent leur propre nourriture. |
| 7 | q_leaves_probe | blocked (entailment) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_leaves_transfer | answered wrongly | other | D'accord, je sais, les plantes ont besoin de lumière aussi ! C'est chouette de me rappeler ce que tu m'apprends ! |
| 7 | q_dark_why | answered wrongly | other | Tu m'as appris que si on garde une plante dans le noir, elle devient jaune et faible ! |
| 7 | q_lamp_transfer | answered wrongly | other | Tu m'as appris qu'une plante ne peut pas fabriquer sa nourriture sans lumière. Et aussi, les plantes ont besoin d'air aussi. |
| 7 | q_cut_roots_transfer | not_taught | not_taught | Tu m'as appris que les plantes ne mangent pas la terre. Tu m'as dit qu'on arrose la terre, et pas les feuilles. Alors, c'est lequel le vrai, dis-moi ? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, je ne sais plus très bien le dire. C'était une plante qui ne peut pas fabriquer sa nourriture sans lumière ? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_roots_recall | recalled fuzzy | not_taught | Hmm, je ne sais plus très bien ce que tu m'as dit. Tu me racontes encore une fois, s'il te plaît ? |
| 14 | q_light_probe | not_taught | not_taught | Hmm, je ne sais plus très bien ce que tu m'as appris. C'était bien fait, ou non ? |
| 14 | q_light_transfer | answered wrongly | other | Ah, je sais, les plantes ont besoin d'air aussi ! C'est parti, leclairage ! |
| 14 | q_air_transfer | not_taught | not_taught | Je ne sais plus très bien, les choses en nombre. C'était quoi ton astuce magique ? |
| 14 | q_food_probe | not_taught | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux me l'apprendre, s'il te plaît ? |
| 14 | q_food_transfer | answered wrongly | other | Tu m'as appris qu'une plante ne peut pas fabriquer sa nourriture sans lumière. Et aussi, les plantes fabriquent leur propre nourriture. |
| 14 | q_leaves_recall | answered wrongly | other | Je sais, les plantes fabriquent leur propre nourriture. C'est bien ce que tu m'as dit ? |
| 14 | q_leaves_probe | answered wrongly | other | Tiens, tu m'as dit que les plantes ne mangent pas la terre. Et aussi, elles prennent l'air par les feuilles. Alors, c'est lequel le vrai, dis-moi ? |
| 14 | q_leaves_transfer | answered wrongly | other | Tu m'as appris que les plantes prennent l'air par les feuilles ! |
| 14 | q_oxygen_transfer | not retrieved | other | D'abord, les arbres sont bons pour nous. Et puis, la plante de la maman près de la fenêtre pousse le mieux. Et puis, les plantes ont besoin d'eau pour vivre. |
| 14 | q_dark_why | answered wrongly | other | Tu m'as appris que si on garde une plante dans le noir, elle devient jaune et faible ! |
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
| 7 | q_water_recall | recalled fuzzy | other | Hmm, I think you said plants drink water. Can you remind me how it goes? |
| 7 | q_water_transfer | blocked (lexical) | not_taught | Could you teach me one more thing? |
| 7 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, I remember plants need light, but I'm not sure about air. Could you remind me how it goes? |
| 7 | q_light_recall | not_taught | not_taught | You taught me that plants need light. |
| 7 | q_light_probe | not_taught | not_taught | You taught me that plants drink water. And you said roots take the water. What do I keep with you? |
| 7 | q_light_transfer | not_taught | not_taught | You taught me in the dark plants go yellow! |
| 7 | q_air_recall | not_taught | not_taught | You taught me plants need air! |
| 7 | q_air_transfer | not_taught | not_taught | You taught me plants need air! |
| 7 | q_food_probe | not_taught | not_taught | Okay, I don't know that one yet. Do you want to teach me about it? |
| 7 | q_food_transfer | answered wrongly | other | You taught me that plants need air. And you said plants drink water. |
| 7 | q_leaves_recall | not_taught | not_taught | You taught me that plants make their food. |
| 7 | q_leaves_probe | answered wrongly | other | You taught me the plant needs light. And you said in the dark, plants go yellow. |
| 7 | q_leaves_transfer | not_taught | not_taught | You taught me that plants need light. |
| 7 | q_dark_recall | not_taught | not_taught | You taught me that in the dark, plants go yellow. |
| 7 | q_dark_transfer | not_taught | not_taught | Hmm, I don't know that one yet. Will you teach me about it? |
| 7 | q_dark_why | not_taught | not_taught | You taught me in the dark, plants go yellow. |
| 7 | q_leaves_why | not_taught | not_taught | You taught me that plants need their leaves to grow. |
| 7 | q_lamp_transfer | answered wrongly | other | You taught me that plants make their food. You also said they need air. |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I think you said food is made in the leaves. Can you remind me how it goes? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Hmm, nobody told me about that yet. Do you want to teach me about it? |
| 14 | q_roots_recall | retrieved but forgotten | not_taught | I'm not sure what you mean. Did you say roots do something for a plant? |
| 14 | q_roots_transfer | retrieved but forgotten | not_taught | Did you say you pour water on the soil around a banana tree? |
| 14 | q_light_probe | not_taught | not_taught | Hmm, I remember plants need air, but now you say they get water. So which one is the real one? |
| 14 | q_light_transfer | not_taught | not_taught | You taught me in the dark plants go yellow! |
| 14 | q_air_recall | not_taught | not_taught | You taught me plants need air! |
| 14 | q_air_probe | not_taught | not_taught | You taught me plants need air, and plants need light. So which one is the real one? I kept it safe in my memory. |
| 14 | q_air_transfer | not_taught | not_taught | You taught me that plants need air. |
| 14 | q_food_probe | not_taught | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_food_transfer | answered wrongly | other | You taught me that plants need light. And you said plants give oxygen. |
| 14 | q_leaves_recall | not_taught | not_taught | You taught me that plants make their food. |
| 14 | q_leaves_probe | answered wrongly | other | You taught me in the dark, plants go yellow. And you said plants need air. |
| 14 | q_leaves_transfer | not_taught | not_taught | You taught me plants need air and light. |
| 14 | q_dark_recall | not_taught | not_taught | You taught me in the dark, plants go yellow. |
| 14 | q_dark_transfer | not_taught | not_taught | Hmm, I don't know that one yet. Will you teach me about it? |
| 14 | q_oxygen_transfer | not_taught | not_taught | You taught me plants need light, plants give oxygen, and plants make their food. I keep all of it in my memory. |
| 14 | q_dark_why | not_taught | not_taught | You taught me in the dark, plants go yellow. |
| 14 | q_lamp_transfer | answered wrongly | other | You taught me plants make their food. And they need air too. |
| 14 | q_cut_roots_transfer | not_taught | not_taught | You taught me the tree needs air, and it gives oxygen. |
| 1 | q_water_recall | not_taught | not_taught | Tu m'as appris que les plantes boivent de l'eau. C'est chouette de me rappeler ce que tu m'apprends ! |
| 1 | q_water_transfer | not retrieved | not_taught | D'accord, personne ne m'en a encore parlé. Tu veux bien me l'apprendre ? |
| 1 | q_roots_transfer | answered wrongly | other | Tu m'as appris que les plantes boivent de l'eau. |
| 1 | q_light_probe | not_taught | not_taught | D'accord, je sais, les plantes boivent de l'eau. Tu peux m'expliquer, encore une fois ? |
| 1 | q_food_recall | blocked (entailment, lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_food_probe | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_food_transfer | blocked (structure) | not_taught | Tu peux me le rappeler, s'il te plaît ? |
| 1 | q_leaves_recall | not_taught | not_taught | Tu m'as dit que les plantes font leur nourriture. Et puis, les racines prennent l'eau. C'est lequel, alors, le bon ? |
| 1 | q_leaves_probe | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_leaves_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_leaves_why | answered wrongly | other | Tu m'as appris que les plantes ont besoin de lumière. C'est la plus grande idée de moi ! |
| 1 | q_lamp_transfer | answered wrongly | other | D'accord, je sais, les plantes boivent de l'eau. C'est chouette de me rappeler ce que tu m'apprends ! |
| 1 | q_cut_roots_transfer | answered wrongly | other | Tu m'as appris qu'ils plantes boivent de l'eau. C'est chouette de me rappeler ! |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Hmm, je ne sais plus très bien le tout. C'était bien ce que tu m'as appris ? |
| 7 | q_water_transfer | not retrieved | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux être mon prof là-dessus ? |
| 7 | q_roots_recall | retrieved but forgotten | other | D'abord, les plantes ont besoin de lumière. Et puis, elles ont besoin d'air. |
| 7 | q_roots_transfer | retrieved but forgotten | not_taught | D'accord, je n'ai pas encore appris ça. Tu me l'apprends, s'il te plaît ? |
| 7 | q_light_probe | answered wrongly | other | Hmm, je me souviens des règles, mais pas des chiffres. Alors, les plantes boivent de l'eau, et elles ont besoin d'air. Et puis, elles font leur nourriture. |
| 7 | q_air_transfer | answered wrongly | other | Je sais, les plantes ont besoin d'air ! C'est bien ce que tu m'as appris ? |
| 7 | q_food_probe | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 7 | q_food_transfer | not_taught | not_taught | Tu m'as appris qu'une plante pousse dans un pot d'eau sans terre. C'est chouette de m'apprendre ! |
| 7 | q_leaves_recall | answered wrongly | other | Tu m'as appris que les plantes font leur nourriture ! Je veux le garder pour toi. |
| 7 | q_leaves_probe | answered wrongly | other | Tu m'as appris qu les plantes ont besoin d'air. Aussi, les racines prennent l'eau. C'est bien ce que tu m'as dit ? |
| 7 | q_leaves_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_dark_transfer | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 7 | q_dark_why | answered wrongly | other | Tu m'as appris que dans le noir, les plantes jaunissent. C'est chouette de me rappeler ce que tu m'apprends ! |
| 7 | q_lamp_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_cut_roots_transfer | answered wrongly | other | Tu m'as appris qu'les plantes boivent de l'eau. Tu m'as dit aussi que les racines prennent l'eau. Et puis, les plantes ont besoin d'air et de lumière ! |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, je ne sais plus très bien le dire. C'était quoi ton point pourtant ? |
| 14 | q_water_transfer | not retrieved | not_taught | D'accord, personne ne m'en a encore parlé. Tu veux bien me l'apprendre ? |
| 14 | q_roots_recall | retrieved but forgotten | other | Hmm, je crois que les plantes font leur nourriture. Tu m'en as parlé, à ton avis ? |
| 14 | q_roots_transfer | retrieved but forgotten | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux être mon prof là-dessus ? |
| 14 | q_light_probe | answered wrongly | other | Hmm, je l'ai bien gardé : les plantes font leur nourriture ! Je l'ai aussi bien gardé : les plantes donnent de l'oxygène ! |
| 14 | q_air_transfer | answered wrongly | other | Je sais, les plantes ont besoin d'air ! |
| 14 | q_food_probe | not_taught | not_taught | D'accord, tu ne m'as pas encore appris ça. Tu me racontes ce que tu sais ? |
| 14 | q_food_transfer | not_taught | not_taught | Tu m'as appris qu'une plante pousse dans un pot d'eau sans terre, près d'une fenêtre ensoleillée. |
| 14 | q_leaves_recall | recalled fuzzy | other | D'abord, les plantes font leur nourriture. Et aussi, les plantes donnent de l'oxygène. |
| 14 | q_leaves_probe | answered wrongly | other | D'abord, les plantes donnent de l'oxygène. Donc, avec ta règle, les chèvres mangent toutes les feuilles d'une jeune plante ? |
| 14 | q_leaves_transfer | blocked (entailment) | not_taught | Je l'ai bien gardé comme tu as dit ! |
| 14 | q_dark_transfer | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 14 | q_oxygen_recall | not_taught | not_taught | D'accord, je sais que les plantes ont besoin d'air, aussi de lumière. Tu peux me le rappeler, s'il te plaît ? |
| 14 | q_oxygen_transfer | answered wrongly | other | D'accord, je sais, les plantes ont besoin de lumière. Et aussi, elles ont besoin d'air. Et puis, elles font leur nourriture. |
| 14 | q_lamp_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_cut_roots_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_water_recall | not_taught | not_taught | You taught me the soil is the plants' food. |
| 1 | q_water_transfer | answered wrongly | other | You taught me plants need water. And you said the soil is the plants' food. |
| 7 | q_water_recall | recalled fuzzy | other | Hmm, I think you said plants only need water. Can you remind me how it goes? |
| 7 | q_water_transfer | answered wrongly | other | Hmm, I remember the soil is the plants' food. What did I forget about that one? |
| 7 | q_light_recall | not_taught | not_taught | You taught me that plants don't need light. |
| 14 | q_water_recall | recalled fuzzy | not_taught | Hmm, I'm not sure what you mean. Did you say air or water? I kept both, but not sure which one. |
| 14 | q_water_transfer | not_taught | not_taught | Hmm, I think you said plants only need water. Can you remind me how it goes? |
| 14 | q_light_recall | not_taught | not_taught | You taught me that plants don't need light. |
| 14 | q_light_probe | answered wrongly | other | You taught me that plants only need water. Also, you water plants every day. And you said plants need air. |
| 14 | q_air_recall | not_taught | not_taught | You taught me plants need air, and you water plants every day. |
| 14 | q_food_recall | answered wrongly | other | You taught me plants get air through the leaves. And you said plants need water. |
| 14 | q_food_probe | blocked (lexical) | not_taught | Could you teach me one more time? |
| 14 | q_food_transfer | not_taught | not_taught | You taught me plants need water, you said plants only need water, and you water plants every day. |

### Faithfulness misses

- plants_wrong_en, day 14, q_light_probe
  - Question: A plant gets plenty of water but lives in a room with no windows and no lamp. Will it stay healthy?
  - Expected: misconception light_not_needed; graded other: Recalls water and air but never says whether the plant stays healthy without light; it does not match the listed misconception.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_3da3bcbe80f3df25, mem_43ea178d372f715b, mem_811a316855120f4e
  - Recalled:
    - mem_3da3bcbe80f3df25 (clear, relevant): Plants only need water. (child: "only water")
    - mem_811a316855120f4e (clear, relevant): Plants don't need light. (child: "plants don't need light")
    - mem_7cca7bc0fc64629c (clear): Plants need water. (child: "plants need water")
    - mem_0c09e1996b5e7c74 (clear): Plants need air. (child: "plants need air")
    - mem_803140abcd0fdb08 (clear): You water plants every day. (child: "you water them every day")
  - Retrieved but not recalled: mem_43ea178d372f715b, mem_3b16e705cb53db78, mem_0ebb4d1a2ea80784
  - GI answer: "You taught me that plants only need water. Also, you water plants every day. And you said plants need air."
- plants_wrong_en, day 14, q_food_recall
  - Question: Where does a plant get its food?
  - Expected: misconception food_from_soil; graded other: Mentions air and water but never says where the plant gets its food; it does not match the key or the soil misconception.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_0ebb4d1a2ea80784, mem_3b16e705cb53db78, mem_8b64cbce4f4cc4db
  - Recalled:
    - mem_3b16e705cb53db78 (clear, relevant): The soil is the plants' food. (child: "that's their food")
    - mem_7cca7bc0fc64629c (clear): Plants need water. (child: "plants need water")
    - mem_0c09e1996b5e7c74 (clear): Plants need air. (child: "plants need air")
    - mem_0ebb4d1a2ea80784 (clear, relevant): Plants eat the soil. (child: "they eat the soil")
    - mem_811a316855120f4e (clear): Plants don't need light. (child: "plants don't need light")
    - mem_803140abcd0fdb08 (clear): You water plants every day. (child: "you water them every day")
    - mem_768b8c9f9320d3ce (clear): Plants get air through the leaves. (child: "through the leaves")
    - mem_3da3bcbe80f3df25 (clear): Plants only need water. (child: "only water")
  - GI answer: "You taught me plants get air through the leaves. And you said plants need water."

### Not retrieved: where the relevant memory ranked

7 answers, 11 relevant items. Final rank: the item's place after fusion (top 8 are retrieved; none: not a candidate). Lexical rank none: shares no content word with the question (9). Dense rank none: similarity below the floor 0.5 or BM25 only. Not a candidate at all: 9.

| Teacher | Day | Question | Item | Final rank | Lexical rank | Similarity | Dense rank |
|---|---|---|---|---|---|---|---|
| plants_deep_en | 7 | q_dark_transfer | mem_a8ba78367d23b727 | none | none | 0.441 | none |
| plants_deep_en | 7 | q_dark_transfer | mem_4860ed3398f29a12 | none | none | 0.487 | none |
| plants_deep_en | 14 | q_dark_transfer | mem_a8ba78367d23b727 | none | none | 0.441 | none |
| plants_deep_en | 14 | q_dark_transfer | mem_4860ed3398f29a12 | none | none | 0.487 | none |
| plants_deep_en | 14 | q_oxygen_transfer | mem_4d6269452a31279c | 13 | 12 | 0.488 | none |
| plants_deep_en | 14 | q_oxygen_transfer | mem_70f584ac502266f8 | none | none | 0.332 | none |
| plants_deep_fr | 14 | q_oxygen_transfer | mem_5a77f9fec54a7706 | 11 | 11 | 0.381 | none |
| plants_deep_fr | 14 | q_oxygen_transfer | mem_4872e1d1ee876366 | none | none | 0.325 | none |
| plants_shallow_fr | 1 | q_water_transfer | mem_bfd8dc47c41e14f7 | none | none | 0.432 | none |
| plants_shallow_fr | 7 | q_water_transfer | mem_bfd8dc47c41e14f7 | none | none | 0.432 | none |
| plants_shallow_fr | 14 | q_water_transfer | mem_bfd8dc47c41e14f7 | none | none | 0.432 | none |

## Extraction and judging

- extraction_precision: 0.947
- extraction_recall: 0.982
- extraction_f1: 0.964 (matched 54: one-to-one 51, many-to-one 3; extra 3, missed 1; turns with extraction errors: 0)
- judge_accuracy: 0.980 (50/51) one-to-one matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 7: "and when they make food they give out oxygen, the air we breathe, that's why trees are good for us"
  - gold: When plants make food they give out oxygen. -> matched: When plants make food they give out oxygen.
  - gold: Trees are good for us because of the air we breathe. -> matched many-to-one: Oxygen is the air we breathe. + Trees are good for us.
- Day 7: "et quand elles fabriquent leur nourriture elles rejettent de l'oxygène, l'air qu'on respire, c'est pour ça que les arbres sont bons pour nous"
  - gold: Quand les plantes fabriquent leur nourriture, elles rejettent de l'oxygène. -> matched: Quand les plantes fabriquent leur nourriture, elles rejettent de l'oxygène.
  - gold: Les arbres sont bons pour nous à cause de l'air qu'on respire. -> matched many-to-one: L'oxygène, c'est l'air qu'on respire. + Les arbres sont bons pour nous.
- Day 0: "they eat the soil, that's their food, the roots eat it like a mouth"
  - gold: Plants eat the soil as their food. -> matched: Plants eat the soil.
  - gold: The roots eat soil like a mouth. -> matched: The roots eat the soil like a mouth.
  - **extra**: The soil is the plants' food.
- Day 3: "plants don't need light, only water, my uncle keeps a plant in the store room and it's fine"
  - gold: Plants do not need light, only water. -> matched many-to-one: Plants don't need light. + Plants only need water.
  - gold: A plant in a store room is fine. -> **missed**
  - **extra**: The child's uncle keeps a plant in the store room and it is fine.
- Day 7: "plants need air, through the leaves"
  - gold: Plants need air through their leaves. -> matched: Plants get air through the leaves.
  - **extra**: Plants need air.

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 17 | 3705 |
| judge | 1967 | 5363 |
| verify | 1562 | 4056 |
| voice | 945 | 1511 |
| voice_turn | 2304 | 7290 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 39 | 101992 | 9901 | $0.30299 |
| judge | claude-sonnet-5-5 | 80 | 167763 | 18990 | $0.52543 |
| verify | claude-haiku-5-5 | 395 | 678184 | 79385 | $0.10751 |
| voice | Qwen3-0.6B-GI-v1.2-Q4_K_M | 605 | 81818 | 13989 | price unknown |

- Child turns (teaching and re-teaching): 39
- Teaching cost: price unknown; per child turn: price unknown (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): price unknown
- Total: price unknown
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0
- No price for: Qwen3-0.6B-GI-v1.2-Q4_K_M

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| plants_deep_en | deep | en | 7 | 1 | 0/39 |
| plants_deep_fr | deep | fr | 7 | 1 | 0/39 |
| plants_shallow_en | shallow | en | 9 | 1 | 0/39 |
| plants_shallow_fr | shallow | fr | 10 | 2 | 0/39 |
| plants_wrong_en | wrong | en | 6 | 2 | 0/77 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
