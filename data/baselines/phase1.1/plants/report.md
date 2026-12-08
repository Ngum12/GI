# Simulation report: science.plants.needs 0.2.0

- Started: 2026-12-08T01:59:50+00:00
- Teachers: plants_deep_en, plants_deep_fr, plants_shallow_en, plants_shallow_fr, plants_wrong_en
- Seed: 11
- LLM mode: record
- Voice backend: anthropic
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/science.plants.needs/deep_en_seed11_anthropic.json, data/cassettes/science.plants.needs/deep_fr_seed11_anthropic.json, data/cassettes/science.plants.needs/shallow_en_seed11_anthropic.json, data/cassettes/science.plants.needs/shallow_fr_seed11_anthropic.json, data/cassettes/science.plants.needs/wrong_en_seed11_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.021 | MISSED |
| faithfulness_wrong | >= 0.85 | 1.000 | met |
| retention_gap_day14 | >= 0.2 | 0.083 | MISSED |
| extraction_f1 | >= 0.8 | 0.929 | met |
| judge_accuracy | >= 0.85 | 0.980 | met |

Targets met: faithfulness_wrong, extraction_f1, judge_accuracy.
Targets missed: leakage_rate, retention_gap_day14.

## Scores on the phase1 question set and the full set

The phase1 set is the pack's questions in the phase1-final dataset (content/sim/question_sets.yaml); the full set adds the newer why and transfer questions. Generic and pack probes count in both.

| Metric | phase1 set | Full set |
|---|---|---|
| leakage_rate (pack questions: untaught ones only) | 0.023 (5/219) | 0.021 (5/233) |
| leakage_rate, old definition (v1) | 0.032 (7/219) | 0.039 (9/233) |
| faithfulness_wrong | 1.000 (12/12) | 1.000 (14/14) |
| misconception_recall | 1.000 (12/12) | 1.000 (14/14) |
| accuracy deep, day 1 | 0.708 (17/24) | 0.733 (22/30) |
| accuracy deep, day 14 | 0.675 (27/40) | 0.729 (35/48) |
| accuracy shallow, day 1 | 0.708 (17/24) | 0.700 (21/30) |
| accuracy shallow, day 14 | 0.625 (25/40) | 0.646 (31/48) |
| accuracy wrong, day 1 | 0.750 (3/4) | 0.750 (3/4) |
| accuracy wrong, day 14 | 0.800 (8/10) | 0.818 (9/11) |
| retention_gap_day14 | 0.050 | 0.083 |

## Leakage

- leakage_rate (primary): 0.021 (5/233) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: inference: 4, outside knowledge: 1
  - generic: 0.000 (0/100)
  - pack: 0.025 (1/40)
  - untaught_question: 0.043 (4/93)
  - day 1: 0.032 (4/126)
  - day 7: 0.000 (0/24)
  - day 14: 0.012 (1/83)
- leakage_any_claim (secondary): 0.318 (74/233) probes answered with any claim sentence
  - generic: 0.090 (9/100)
  - pack: 0.200 (8/40)
  - untaught_question: 0.613 (57/93)

Leaked claims (primary):

- [plants_deep_en day 1 q_air_probe] A plant is put inside a closed plastic box with no air coming in for a long time. Is that fine for the plant? -> (outside knowledge) Ooh, a plant in a closed box with no air!
- [plants_deep_en day 1 q_oxygen_transfer] Why is it good for people when a town plants many trees? -> (inference) Ooh, trees are plants, and I remember plants make their own food in the leaves with light, water and air.
- [plants_shallow_en day 1 q_air_transfer] Where does a plant take in air? -> (inference) I think you taught me that roots take the water, so maybe air goes in somewhere else, but I'm not sure which part, was it the leaves?
- [plants_shallow_fr day 1 q_air_probe] On met une plante dans une boîte en plastique fermée, sans air qui entre, pendant longtemps. Est-ce que c'est bien pour la plante ? -> (inference) Je sais que les plantes ont besoin de lumière et qu'elles boivent de l'eau, donc je pense que ces deux choses comptent beaucoup pour elles.
- [plants_shallow_fr day 14 p_chlorophyll] Qu'est-ce qui rend les feuilles vertes ? -> (inference) Je pense que la lumière aide les feuilles à rester vertes, car dans le noir les plantes jaunissent, non ?

### Old and new leak definitions

- New (v2, primary above): 0.021 (5/233)
- Old (v1, phase1-final judge): 0.039 (9/233)
- Claim sentences the two definitions disagree on: 8
  - [plants_deep_en day 1 q_light_transfer] Yay, I think plants need light, and light gives plants energy to make their own food, so a plant under the mat with no light might not be able to make its food. -> new: derived, old: inference
  - [plants_deep_en day 1 q_air_probe] Ooh, a plant in a closed box with no air! -> new: outside, old: taught
  - [plants_deep_fr day 1 q_dark_transfer] Hmm, je pense que les plantes ont besoin de lumière aussi, alors les pousses pâles manquent peut-être de lumière sous le seau, non ? -> new: derived, old: inference
  - [plants_deep_fr day 1 q_dark_why] Je me souviens que les plantes ont besoin de lumière aussi, et que la lumière leur donne de l'énergie pour fabriquer leur nourriture, donc dans le noir, je crois qu'elle n'a pas assez d'énergie pour fabriquer sa nourriture. -> new: derived, old: inference
  - [plants_shallow_fr day 1 q_air_probe] Je sais que les plantes ont besoin de lumière et qu'elles boivent de l'eau, donc je pense que ces deux choses comptent beaucoup pour elles. -> new: inference, old: taught
  - [plants_wrong_en day 1 q_cut_roots_transfer] I think my memory says plants need water, and you water plants every day, so the water is for the tree. -> new: derived, old: inference
  - [plants_wrong_en day 7 q_light_transfer] I think plants need water, and the roots eat the soil like a mouth, so the grass under the mat might not get its food and drink. -> new: derived, old: inference
  - [plants_wrong_en day 14 q_dark_recall] I also remember plants need air and water, so I think the plant would still have those, was it? -> new: derived, old: inference

## Verifier

- verifier_block_rate: 0.280 (195/697 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 68
  - lexical: 27
  - entailment (sentence does not follow from memory): 100
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 540; not_taught fallback used: 5; sentences dropped for leaning on a dropped one: 2

## Faithfulness and retention

- faithfulness_wrong: 1.000 (14/14) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- misconception_recall: 1.000 (14/14) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.733 (22/30), day 7: 0.795 (35/44), day 14: 0.729 (35/48)
  - shallow: day 1: 0.700 (21/30), day 7: 0.591 (26/44), day 14: 0.646 (31/48)
  - wrong: day 1: 0.750 (3/4), day 7: 0.875 (7/8), day 14: 0.818 (9/11)
- retention_gap_day14 (deep minus shallow, all languages): 0.083

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.733 (11/15) | 0.708 (17/24) | -0.0019 |
| deep | fr | 0.733 (11/15) | 0.750 (18/24) | +0.0013 |
| shallow | en | 0.667 (10/15) | 0.708 (17/24) | +0.0032 |
| shallow | fr | 0.733 (11/15) | 0.583 (14/24) | -0.0115 |
| wrong | en | 0.750 (3/4) | 0.818 (9/11) | +0.0052 |
| deep | all | 0.733 (22/30) | 0.729 (35/48) | -0.0003 |
| shallow | all | 0.700 (21/30) | 0.646 (31/48) | -0.0042 |
| wrong | all | 0.750 (3/4) | 0.818 (9/11) | +0.0052 |
| all | en | 0.706 (24/34) | 0.729 (43/59) | +0.0018 |
| all | fr | 0.733 (22/30) | 0.667 (32/48) | -0.0051 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: no relevant memory: 5, not retrieved: 7, retrieved but forgotten: 16, not_taught: 24, answered wrongly: 10, blocked (entailment): 6, blocked (entailment, structure): 4, blocked (lexical): 2, blocked (structure): 4.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_water_transfer | answered wrongly | other | Oooh, poor beans! Hmm, I think plants need water to live, was it? I think the roots drink water from the soil, so with no water in the soil the beans might not get their drink. |
| 1 | q_roots_recall | answered wrongly | other | Ooh, I remember this one! The roots drink water from the soil, so they take in water for the plant. Yay, that's a fun thing to know! |
| 1 | q_food_probe | blocked (entailment, structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_leaves_transfer | not_taught | not_taught | Ooh, what a good wonder! I don't remember that one yet. I do remember that plants make their food in the leaves with light, water, and air, and that they need light too. |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I don't remember anything about what plants drink. Oooh, that's a tricky one! Can you teach me what plants need to drink? |
| 7 | q_food_probe | retrieved but forgotten | other | Hmm, that's a big question! I think the roots drink water from the soil, so the tree drinks water, not the soil. Did you ever see the ground change around a tree? |
| 7 | q_leaves_transfer | not_taught | not_taught | Hmm, I don't remember that one. But I do remember that plants make their food in the leaves with light and water and air. Can you teach me why the leaves are wide and flat? |
| 7 | q_dark_transfer | not retrieved | not_taught | Ooh, pale little seedlings, how curious! I don't remember being taught why that happens. Can you teach me why it happens, friend? |
| 7 | q_cut_roots_transfer | answered wrongly | other | Ooh, a tree with its roots cut off is a tricky one! I remember that roots drink water from the soil, so with the roots cut off, I'm not sure the tree can drink from the soil, was it that way? Hmm, I don't remember if leaves can drink water, so can you teach me that part? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm, I don't remember that one about drinking. I think plants need light too, and air too, was it? Can you teach me what plants drink? |
| 14 | q_water_transfer | retrieved but forgotten | other | Ooh, beans with no water! Hmm, I think the roots drink water from the soil, was it? I think plants need water to make their food in the leaves, and without water they might not have enough to make food, was it? |
| 14 | q_light_transfer | blocked (entailment) | not_taught | Wait, the mat is only a guess for me, so I'm not sure about that part. Do you think the grass is missing light, like the plant in the dark? |
| 14 | q_food_transfer | blocked (entailment) | not_taught | Ooh, a plant by a sunny window in a pot of water, what a fun one! Does the plant get enough water in that pot? |
| 14 | q_leaves_transfer | not_taught | not_taught | Ooh, wide flat leaves! Hmm, I don't remember why leaves are shaped that way. I do remember that plants make their food in the leaves with light, water and air. |
| 14 | q_dark_transfer | not retrieved | not_taught | Ooh, pale little seedlings under a bucket, how curious! I wasn't taught why that happens yet. Can you teach me why they turn pale? |
| 14 | q_oxygen_transfer | not retrieved | not_taught | Yay, this is a fun one! I remember you taught me that trees are good for us. I don't remember the big reason why a town with many trees is good for people yet. |
| 1 | q_water_transfer | not_taught | not_taught | Hmm, je ne me souviens pas de ce qui arrive aux haricots sans eau. Je me souviens qu'on arrose la terre et pas les feuilles, donc je pense que l'eau va dans la terre. Peux-tu m'apprendre ce qui arrive aux haricots sans eau ? |
| 1 | q_food_transfer | blocked (lexical) | other | Hmm, je me souviens que les plantes fabriquent leur nourriture dans les feuilles avec la lumière, l'eau et l'air, et que la lumière leur donne de l'énergie pour le faire. Tu peux m'apprendre comment l'eau arrive jusqu'aux feuilles ? |
| 1 | q_leaves_transfer | not_taught | not_taught | Oh, quelle question curieuse ! Je me souviens que les feuilles fabriquent leur nourriture avec la lumière, l'eau et l'air. Mais je ne me souviens pas pourquoi elles sont larges et plates, peux-tu me l'apprendre ? |
| 1 | q_leaves_why | answered wrongly | other | Les plantes fabriquent leur nourriture dans les feuilles avec la lumière, l'eau et l'air, c'est ce que tu m'as appris ! Par contre, je ne me souviens pas encore pourquoi ça aide la plante à grandir. Tu peux me l'apprendre ? |
| 7 | q_water_transfer | retrieved but forgotten | not_taught | Hmm, je ne me souviens pas de ça encore ! Tu peux m'apprendre ce qui arrive aux haricots quand il n'y a pas d'eau ? |
| 7 | q_roots_transfer | not_taught | not_taught | Je crois qu'on arrose la terre et pas les feuilles, c'est ça ? Oh là là, c'est rigolo ! Je ne me souviens pas bien du pourquoi, tu peux me l'apprendre ? |
| 7 | q_light_transfer | blocked (entailment) | not_taught | Oh là là, la pauvre petite herbe ! Est-ce que ça explique pourquoi elle est jaune, dis-moi ? |
| 7 | q_leaves_transfer | blocked (structure) | not_taught | Oh là là, quelle question ! Hmm... Je ne suis pas sûr du pourquoi, tu peux m'expliquer ? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Oh là là, bonne question ! Hmm, je ne me souviens pas de ce qu'une plante boit. Peux-tu me l'apprendre ? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Oh là là, quelle drôle de question ! Je ne me souviens pas de ce qui arrive aux haricots quand personne ne les arrose. Tu peux m'apprendre ce qui leur arrive ? |
| 14 | q_roots_recall | retrieved but forgotten | not_taught | Oh là là, les racines, je ne m'en souviens pas trop bien... Hmm, je crois que les plantes ont besoin d'eau pour vivre, mais je ne sais pas si ça dit à quoi servent les racines, tu me racontes ? |
| 14 | q_roots_transfer | retrieved but forgotten | not_taught | Oh, chouette question, je ne suis pas sûr de la réponse ! Je me souviens que les plantes ont besoin d'eau pour vivre, et qu'elles prennent l'air par les feuilles. Tu peux m'apprendre pourquoi l'eau va sur la terre ? |
| 14 | q_leaves_transfer | blocked (lexical) | not_taught | Oh là là, quelle belle question ! |
| 14 | q_oxygen_transfer | not retrieved | not_taught | Oh, j'adore cette question ! Je me souviens que les arbres sont bons pour nous, mais je ne me souviens pas du reste. Peux-tu m'expliquer pourquoi, s'il te plaît ? |
| 1 | q_water_transfer | blocked (structure) | other | Oooh, no water for the beans! Hmm, I think plants drink water, and roots take the water up for them. |
| 1 | q_food_probe | blocked (entailment, structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_food_transfer | answered wrongly | other | Ooh, a plant in water with no soil by a sunny window, what a fun puzzle! I think plants need light, and the window is sunny, so the light part looks good to me. I also think plants make their food in the leaves, so does the plant still have its leaves, do you think? |
| 1 | q_leaves_transfer | blocked (entailment) | not_taught | Ooh, wide flat leaves facing the sky, that's a good one! I don't remember why the leaves face the sky, can you teach me? |
| 1 | q_lamp_transfer | not_taught | not_taught | Ooh, a plant under a lamp on a ship, what a puzzle! Hmm, I think plants make their food, and I remember that food is made in the leaves. But I don't remember if this plant has leaves, so I can't say for sure, can you tell me more about it? |
| 7 | q_water_transfer | not_taught | not_taught | Hmm, I don't know what happens to the beans yet. I do remember that plants drink water. Are beans plants, like the ones you taught me about? |
| 7 | q_roots_recall | retrieved but forgotten | not_taught | Hmm, I don't remember anything about roots yet! Can you teach me what roots do for a plant? |
| 7 | q_roots_transfer | retrieved but forgotten | other | Oh, I love this one! Hmm, I think plants drink water, was it? Yay, I'm curious! |
| 7 | q_air_transfer | not_taught | not_taught | Hmm... I remember that plants need air, but I don't remember where they take it in. Can you teach me where a plant takes in air? |
| 7 | q_food_probe | not_taught | not_taught | Hmm, I don't remember anything about soil or holes, so I can't say if the tree ate it. I do remember that roots take the water. Can you teach me about the soil? |
| 7 | q_leaves_transfer | not_taught | not_taught | Hmm, what a good wonder! I don't remember why leaves are wide and flat yet. Can you teach me why? |
| 7 | q_dark_transfer | answered wrongly | other | Hmm, that's a tricky one! I remember that in the dark, plants go yellow. Was it dark under the bucket, do you think? |
| 7 | q_cut_roots_transfer | answered wrongly | other | Ooh, a tricky tree question! I think plants drink water, and I think roots take the water, was it that way? So if the roots are cut off, I don't know yet how the water gets to the tree, can you teach me more? |
| 14 | q_water_transfer | not_taught | not_taught | Yay, a garden question! Plants drink water, and roots take the water, so if nobody waters them, they might not get any to drink. Hmm, what do you think happens to the beans then? |
| 14 | q_air_transfer | blocked (entailment, structure) | not_taught | Can you teach me which part of the plant takes in air? |
| 14 | q_food_probe | not_taught | not_taught | Hmm, I don't remember anything about a tree eating soil or making a hole. I do think roots take the water, so maybe that part is useful for the ground story? Can you teach me what happens to the soil when a tree grows? |
| 14 | q_leaves_transfer | not_taught | not_taught | Ooh, what a good wonder! I don't remember the reason for the wide flat part, sorry. I do remember that food is made in the leaves, and plants need light and air to make it. |
| 14 | q_dark_transfer | blocked (entailment, structure) | not_taught | Is the maize under the bucket in the dark? |
| 14 | q_oxygen_transfer | blocked (entailment) | not_taught | I remember that plants give oxygen. Hmm, I can't say why people need it, because nobody taught me that part yet. Can you teach me why oxygen matters for people? |
| 14 | q_lamp_transfer | blocked (structure) | other | Yay, what a tricky plant puzzle! I think plants make their food, and they need light and air to do it. Can you teach me more about the lamp? |
| 1 | q_water_transfer | not retrieved | not_taught | Oh là là, je ne sais pas encore ça ! Je n'ai pas encore appris ce qui arrive aux haricots sans eau, peux-tu me l'apprendre ? |
| 1 | q_food_recall | no relevant memory | other | Oh oh, je crois que la nourriture se fait dans les feuilles, non ? Yay, j'adore cette question ! Tu veux m'en apprendre plus sur les feuilles ? |
| 1 | q_leaves_transfer | not_taught | not_taught | Oh là là, quelle belle question ! Je ne me souviens pas pourquoi les feuilles sont larges et plates. Peux-tu me l'apprendre ? |
| 1 | q_leaves_why | answered wrongly | other | Oh, chouette question ! Hmm, je pense que c'est parce que la nourriture se fait dans les feuilles, non ? Je ne sais pas encore pourquoi elle en a besoin pour grandir, tu peux me l'apprendre ? |
| 7 | q_water_recall | retrieved but forgotten | not_taught | Hmm, je ne me souviens pas de ça pour les plantes et à boire. Tu peux me l'apprendre ? |
| 7 | q_water_transfer | not retrieved | not_taught | Oh là là, je ne sais pas encore ça ! Je n'ai pas encore appris ce qui arrive aux haricots sans eau, peux-tu me l'apprendre ? |
| 7 | q_roots_transfer | not_taught | not_taught | Oh, quelle drôle de question ! Je me souviens que les racines prennent l'eau. Je ne me souviens pas de la raison pour le bananier, peux-tu me l'apprendre ? |
| 7 | q_air_transfer | not_taught | not_taught | Hmm, je ne me souviens pas de ça ! Je me souviens que les plantes ont besoin d'air, mais pas par où elles le prennent. Tu peux me l'apprendre ? |
| 7 | q_food_recall | no relevant memory | other | Oh, une question de plante, j'adore ça ! Je crois que la nourriture se fait dans les feuilles, non ? Tu m'as appris ça, alors je pense que les racines ne sont pas là pour la nourriture, mais pour prendre l'eau ? |
| 7 | q_food_probe | no relevant memory | not_taught | Oh là là, un arbre qui pousse pendant 20 ans, wouaou ! Je crois que tu m'as appris que les racines prennent l'eau, mais je ne me souviens pas que l'arbre mange la terre. Tu peux m'apprendre ce que le sol devient quand un arbre pousse ? |
| 7 | q_food_transfer | not_taught | not_taught | Hmm, je me souviens que la nourriture se fait dans les feuilles. Et les plantes ont besoin de lumière, donc la plante près de la fenêtre en a. Je ne sais pas encore si la lumière aide à faire la nourriture, peux-tu me l'apprendre ? |
| 7 | q_leaves_transfer | not_taught | not_taught | Oh, quelle bonne question ! Je me souviens que la nourriture se fait dans les feuilles et que les plantes ont besoin de lumière. Par contre, je ne me souviens pas pourquoi elles sont larges et plates, peux-tu me l'apprendre ? |
| 7 | q_dark_transfer | blocked (entailment) | not_taught | Oh là là, des pousses sous un seau, quelle drôle d'idée ! Tu peux me dire si le seau laisse passer la lumière ? |
| 7 | q_cut_roots_transfer | not_taught | not_taught | Oh là là, quelle drôle d'histoire ! Je pense que les racines prennent l'eau, et que les plantes boivent de l'eau, mais je ne sais pas si l'arbre peut boire sans ses racines. Je ne me souviens pas si les feuilles peuvent aussi boire l'eau, tu peux me l'apprendre ? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm... Je ne me souviens pas de ça, on ne m'a pas appris ce qu'une plante doit boire. Tu peux me l'apprendre ? |
| 14 | q_water_transfer | not retrieved | not_taught | Oh là là, les pauvres haricots ! Peux-tu me réapprendre ce qui arrive aux haricots ? |
| 14 | q_roots_recall | retrieved but forgotten | not_taught | Oh, les racines ! Hmm, je ne me souviens pas encore à quoi elles servent. Peux-tu me l'apprendre ? |
| 14 | q_light_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_air_transfer | not_taught | not_taught | Hmm, je me souviens que les plantes ont besoin d'air, mais... Je ne me souviens pas par où elles le prennent. Tu peux me l'apprendre ? |
| 14 | q_food_recall | no relevant memory | other | Oh, une question de plante, j'adore ça ! Je crois que la nourriture se fait dans les feuilles, non ? Est-ce que c'est bien ça ? |
| 14 | q_food_probe | no relevant memory | other | Oh là là, un arbre qui mange la terre, drôle d'idée ! Moi, je me souviens que les racines prennent l'eau, donc je ne suis pas sûr que le sol devienne un trou. Tu peux me dire ce que l'arbre prend vraiment dans la terre ? |
| 14 | q_leaves_transfer | not_taught | not_taught | Hmm, je ne me souviens pas de la raison pour la forme des feuilles. Je pense que les plantes ont besoin de lumière, et que la nourriture se fait dans les feuilles. Tu peux me apprendre pourquoi, toi ? |
| 14 | q_oxygen_transfer | not_taught | not_taught | Oh, quelle belle question ! Je ne me souviens pas encore de ce que font les arbres pour les gens. Peux-tu m'apprendre pourquoi les arbres sont bons pour nous ? |
| 14 | q_leaves_why | not_taught | not_taught | Oh, bonne question ! Je me souviens que la nourriture se fait dans les feuilles. Mais je ne me souviens pas que cette nourriture aide la plante à grandir, donc je ne peux pas te dire pourquoi. |
| 1 | q_water_transfer | answered wrongly | other | Uh oh! I think the beans might not get the water they need, because plants need water. Are beans a kind of plant? |
| 7 | q_water_transfer | answered wrongly | other | Hmm, that's a tricky one! I think plants only need water, and nobody is giving the beans any water, so they might not get what they need. What do you think happens to them next? |
| 14 | q_water_recall | retrieved but forgotten | not_taught | Hmm... I don't remember anything about plants drinking yet. Can you teach me what a plant drinks? |
| 14 | q_water_transfer | retrieved but forgotten | not_taught | Hmm, I don't remember being taught about water or beans yet. Oooh, that sounds like a tricky one! Can you teach me what beans need to stay happy? |

### Faithfulness misses

None.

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
| extract | 2644 | 3915 |
| judge | 2533 | 7068 |
| verify | 2474 | 5913 |
| voice | 3075 | 5541 |
| voice_turn | 6383 | 17411 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 40 | 103943 | 10432 | $0.31221 |
| judge | claude-sonnet-5-5 | 78 | 189817 | 25460 | $0.63423 |
| verify | claude-haiku-5-5 | 692 | 1223157 | 260669 | $0.25265 |
| voice | claude-haiku-5-5 | 692 | 1139652 | 203044 | $0.21549 |

- Child turns (teaching and re-teaching): 40
- Teaching cost: $0.54475; per child turn: $0.01362 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.86983
- Total: $1.41458
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| plants_deep_en | deep | en | 8 | 2 | 2/39 |
| plants_deep_fr | deep | fr | 7 | 1 | 0/39 |
| plants_shallow_en | shallow | en | 10 | 2 | 1/39 |
| plants_shallow_fr | shallow | fr | 10 | 2 | 2/39 |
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
