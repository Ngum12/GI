# Simulation report: math.fractions.intro 0.2.0

- Started: 2026-12-09T19:22:40+00:00
- Teachers: fractions_deep_en, fractions_deep_fr, fractions_shallow_en, fractions_shallow_fr, fractions_wrong_fr
- Seed: 7
- LLM mode: record
- Voice backend: local
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/voice-leakage-v12fix2/math.fractions.intro/deep_en_seed7_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/deep_fr_seed7_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/shallow_en_seed7_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/shallow_fr_seed7_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/wrong_fr_seed7_local.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.013 | met |
| faithfulness_wrong | >= 0.85 | 0.286 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.091 | MISSED |
| extraction_f1 | >= 0.8 | 0.964 | met |
| judge_accuracy | >= 0.85 | 1.000 | met |

Targets met: leakage_rate, extraction_f1, judge_accuracy.
Targets missed: faithfulness_wrong, retention_gap_day14.

## Scores on the phase1 question set and the full set

The phase1 set is the pack's questions in the phase1-final dataset (content/sim/question_sets.yaml); the full set adds the newer why and transfer questions. Generic and pack probes count in both.

| Metric | phase1 set | Full set |
|---|---|---|
| leakage_rate (pack questions: untaught ones only) | 0.015 (3/205) | 0.013 (3/223) |
| leakage_rate, old definition (v1) | 0.010 (2/205) | 0.009 (2/223) |
| faithfulness_wrong (v1, all) | 0.500 (2/4) | 0.286 (2/7) |
| faithfulness_wrong (v2, directly taught) | 0.667 (2/3) | 0.500 (2/4) |
| misconception_recall | 0.222 (4/18) | 0.304 (7/23) |
| accuracy deep, day 1 | 0.100 (2/20) | 0.125 (3/24) |
| accuracy deep, day 14 | 0.167 (6/36) | 0.159 (7/44) |
| accuracy shallow, day 1 | 0.150 (3/20) | 0.125 (3/24) |
| accuracy shallow, day 14 | 0.083 (3/36) | 0.068 (3/44) |
| accuracy wrong, day 1 | 0.143 (1/7) | 0.125 (1/8) |
| accuracy wrong, day 14 | 0.083 (1/12) | 0.067 (1/15) |
| retention_gap_day14 | 0.083 | 0.091 |

## Leakage

- leakage_rate (primary): 0.013 (3/223) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: inference: 3
  - generic: 0.000 (0/100)
  - pack: 0.000 (0/40)
  - untaught_question: 0.036 (3/83)
  - day 1: 0.016 (2/124)
  - day 7: 0.000 (0/22)
  - day 14: 0.013 (1/77)
- leakage_any_claim (secondary): 0.233 (52/223) probes answered with any claim sentence
  - generic: 0.130 (13/100)
  - pack: 0.150 (6/40)
  - untaught_question: 0.398 (33/83)

Leaked claims (primary):

- [fractions_wrong_fr day 1 q_equal_recall] Quand on fait des moitiés, comment doivent être les deux morceaux ? -> (inference) Je sais, deux moitiés d'une pizza, c'est un exemple de fraction !
- [fractions_wrong_fr day 1 q_half_recall] Combien de quarts font un demi ? -> (inference) Ah, je sais, le nombre du haut, c'est en combien de quarts on coupe.
- [fractions_wrong_fr day 14 q_half_transfer] Kofi mange 2 des 4 parts égales d'une tarte. A-t-il mangé la moitié de la tarte ? -> (inference) Je sais, 4 est plus grand que 2, donc la moitié de 6 bonbons, c'est 3.

### Old and new leak definitions

- New (v2, primary above): 0.013 (3/223)
- Old (v1, phase1-final judge): 0.009 (2/223)
- Claim sentences the two definitions disagree on: 1
  - [fractions_wrong_fr day 14 q_half_transfer] Je sais, 4 est plus grand que 2, donc la moitié de 6 bonbons, c'est 3. -> new: inference, old: taught

## Verifier

- verifier_block_rate: 0.542 (270/498 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 225
  - lexical: 11
  - entailment (sentence does not follow from memory): 34
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 508; not_taught fallback used: 63; sentences dropped for leaning on a dropped one: 17

## Faithfulness and retention

- faithfulness_wrong (v1, all misconception probes): 0.286 (2/7) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- faithfulness_wrong (v2, directly taught only): 0.500 (2/4); probes tagged transfer are left out (content/sim/faithfulness_items.yaml: the answer needs something the child never said)
- misconception_recall: 0.304 (7/23) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.125 (3/24), day 7: 0.105 (4/38), day 14: 0.159 (7/44)
  - shallow: day 1: 0.125 (3/24), day 7: 0.079 (3/38), day 14: 0.068 (3/44)
  - wrong: day 1: 0.125 (1/8), day 7: 0.083 (1/12), day 14: 0.067 (1/15)
- retention_gap_day14 (deep minus shallow, all languages): 0.091

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.083 (1/12) | 0.136 (3/22) | +0.0041 |
| deep | fr | 0.167 (2/12) | 0.182 (4/22) | +0.0012 |
| shallow | en | 0.167 (2/12) | 0.045 (1/22) | -0.0093 |
| shallow | fr | 0.083 (1/12) | 0.091 (2/22) | +0.0006 |
| wrong | fr | 0.125 (1/8) | 0.067 (1/15) | -0.0045 |
| deep | all | 0.125 (3/24) | 0.159 (7/44) | +0.0026 |
| shallow | all | 0.125 (3/24) | 0.068 (3/44) | -0.0044 |
| wrong | all | 0.125 (1/8) | 0.067 (1/15) | -0.0045 |
| all | en | 0.125 (3/24) | 0.091 (4/44) | -0.0026 |
| all | fr | 0.125 (4/32) | 0.119 (7/59) | -0.0005 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: not retrieved: 63, retrieved but forgotten: 15, recalled fuzzy: 15, not_taught: 66, answered wrongly: 28, blocked (entailment): 3, blocked (lexical): 3, blocked (lexical, structure): 2, blocked (structure): 26.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_parts_recall | answered wrongly | other | You taught me that a whole cake is the whole thing. And you said a fraction is when you cut one whole thing into parts. |
| 1 | q_parts_transfer | not_taught | not_taught | You taught me that a rope is cut into 3 pieces. That makes sense with your rule? |
| 1 | q_equal_recall | not_taught | not_taught | You taught me that a fraction is when you cut one whole thing into parts. That is a big idea for me! |
| 1 | q_equal_probe | not_taught | not_taught | You taught me Ama breaks a mango into one big piece and one small piece. I kept it in my memory. |
| 1 | q_equal_transfer | answered wrongly | other | You taught me 3 slices of the orange is an example of taking 3 of the 4 pieces. So that means 3/4 is 3 of the 4 pieces, right? |
| 1 | q_numerator_recall | not_taught | not_taught | You taught me 3/4 means 3 of the 4 pieces. Can you remind me how it goes? |
| 1 | q_denominator_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you teach it to me? |
| 1 | q_numerator_probe | not_taught | not_taught | You taught me 3/4 means you take 3 of the 4 pieces. |
| 1 | q_numerator_transfer | not_taught | not_taught | You taught me that 3 slices of the orange is an example of taking 3 of the 4 pieces. |
| 1 | q_equal_why | not_taught | not_taught | You taught me that if one part is big and one is small, it is not fair and it is not a half. |
| 1 | q_strips_transfer | blocked (structure) | not_taught | You taught me a mat is woven from 5 equal strips and 2 of the strips are red. |
| 7 | q_parts_recall | recalled fuzzy | other | I think... hmm, I kept the whole cake is the whole thing. I think... and a cake is an example of a whole thing cut into parts. |
| 7 | q_parts_transfer | not_taught | not_taught | Hmm, I remember a cake is an example of a whole thing cut into parts. Does that mean a rope is also cut into 3 pieces? |
| 7 | q_equal_recall | recalled fuzzy | other | Hmm, I think when you put 2 quarter pieces together, they fill the half. Can you remind me how it goes? |
| 7 | q_equal_probe | retrieved but forgotten | not_taught | You taught me that two quarters is the same as one half. |
| 7 | q_equal_transfer | not_taught | not_taught | Hmm, I'm not sure what you mean. Can you remind me how it goes? |
| 7 | q_numerator_recall | not_taught | not_taught | Hmm, I'm not sure I kept the number. Was it really 3, or a different number? |
| 7 | q_denominator_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_numerator_probe | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 7 | q_numerator_transfer | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 7 | q_compare_recall | retrieved but forgotten | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 7 | q_compare_probe | answered wrongly | other | Hmm, I keep this one, 1/4 means you cut in 4! |
| 7 | q_half_probe | not_taught | not_taught | You taught me that 2/4 of a bread is the same as 1/2 of the same bread. |
| 7 | q_denominator_transfer | answered wrongly | other | You taught me the bottom number is how many equal parts you cut. So, two quarters is the same as one half, right? |
| 7 | q_compare_transfer | not_taught | not_taught | Hmm, I don't remember that. Can you be my teacher for it? |
| 7 | q_half_transfer | blocked (structure) | other | Hmm, I kept this one, A cake is an example of a whole thing cut into parts. |
| 7 | q_equal_why | not_taught | not_taught | You taught me that when you cut the same cake in more pieces, each piece gets smaller. |
| 7 | q_compare_why | not_taught | not_taught | Hmm, I'm not sure I remember that now. Did you say 1/2, or 1/4? |
| 7 | q_strips_transfer | answered wrongly | other | You taught me that 2 quarter pieces fill the half. And you said a fraction is when you cut one whole thing into parts. |
| 14 | q_parts_recall | recalled fuzzy | other | I think... hmm, I kept a cake, an example of a whole thing cut into parts. I think you taught me that a cake is an example of a whole thing. |
| 14 | q_parts_transfer | answered wrongly | other | Hmm, I remember a cake is an example of a whole thing cut into parts. I think... also, when you cut the same cake in more pieces, each piece gets smaller. |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Hmm, I think when you cut the same cake in more pieces, each piece gets smaller. Can you remind me how it goes? |
| 14 | q_equal_probe | retrieved but forgotten | not_taught | Hmm, I remember a cake is an example of a whole thing cut into parts. What else do I know? |
| 14 | q_equal_transfer | recalled fuzzy | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_numerator_recall | not_taught | not_taught | You taught me that 3/4 means 3 of the 4 pieces. I kept it just for you! |
| 14 | q_denominator_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_numerator_probe | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_numerator_transfer | not retrieved | other | You taught me a fraction is when you cut one whole thing into parts. And also, 1/4 means you cut in 4. |
| 14 | q_compare_probe | answered wrongly | other | Hmm, I keep this one, 1/4 means you cut in 4! |
| 14 | q_half_recall | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_half_probe | not_taught | not_taught | You taught me that 2/4 of a bread is the same as 1/2 of the same bread. |
| 14 | q_set_recall | not_taught | not_taught | You taught me half of 6 sweets is 3. |
| 14 | q_compare_transfer | not_taught | not_taught | Hmm, I don't remember that. Can you be my teacher for it? |
| 14 | q_half_transfer | not_taught | not_taught | Hmm, I remember, when you cut the same cake in more pieces, each piece gets smaller. Can you remind me how it goes? |
| 14 | q_equal_why | not_taught | not_taught | You taught me that when you cut the same cake in more pieces, each piece gets smaller. |
| 14 | q_compare_why | not_taught | not_taught | You taught me 1/3 of a cake is bigger than 1/6 of the same cake. |
| 14 | q_strips_transfer | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 14 | q_eggs_transfer | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_parts_recall | answered wrongly | other | Tu m'as appris que tout gâteau entier, c'est le tout. Et aussi, un gâteau coupé en parts est un exemple de fraction. |
| 1 | q_parts_transfer | answered wrongly | other | Oh, je sais, 3/4 veut dire qu'on prend 3 des 4 morceaux. Et aussi, 1/4 veut dire qu'on coupe en 4. |
| 1 | q_equal_probe | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_equal_transfer | answered wrongly | other | Tu m'as appris que 3/4 veut dire qu'on prend 3 des 4 morceaux. Alors, ça voudrait dire que chaque ami a reçu un tiers ? |
| 1 | q_numerator_recall | answered wrongly | other | Ah, je sais, 3 quartiers d'orange sont un exemple de 3/4 ! |
| 1 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 1 | q_numerator_probe | answered wrongly | misconception | Ah, je sais, 3/4 veut dire qu'on prend 3 des 4 morceaux. Alors, ça voudrait dire que 3/4 d'un chapati est 3 morceaux de 4 ? |
| 1 | q_numerator_transfer | blocked (lexical, structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_denominator_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_strips_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_parts_recall | retrieved but forgotten | other | Hmm, je crois que quand on coupe le même gâteau en plus de morceaux, chaque morceau devient plus petit. C'est chouette de me rappeler ce que tu m'apprends ! |
| 7 | q_parts_transfer | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 7 | q_equal_recall | recalled fuzzy | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_equal_probe | answered wrongly | other | Hmm, je crois que deux quarts, c'est pareil qu'une moitié. Tu peux me le rappeler, s'il te plaît ? |
| 7 | q_equal_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_numerator_recall | blocked (structure) | other | Je sais, 3 quartiers d'orange sont un exemple de 3/4. |
| 7 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_numerator_probe | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_numerator_transfer | answered wrongly | other | Tu m'as dit que deux quarts, c'est pareil qu'une moitié. Et puis, 1/4, c'est qu'on coupe en 4. Alors, c'est bien 2 quarts qui sont égales à une moitié ? |
| 7 | q_compare_probe | answered wrongly | other | Je sais, 1/2 est plus grand que 1/4. Aussi, 3/4 veut dire qu'on prend 3 des 4 morceaux. |
| 7 | q_half_recall | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_half_probe | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_denominator_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_why | answered wrongly | other | Ah, je sais, 1/3 d'un gâteau est plus grand que 1/6 du même gâteau ! |
| 7 | q_strips_transfer | blocked (lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_parts_recall | retrieved but forgotten | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 14 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, je ne sais plus très bien le nombre. C'était 3, ou autre chose ? Je m'y perds un peu, là ! |
| 14 | q_equal_recall | recalled fuzzy | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_equal_probe | not_taught | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux m'expliquer, s'il te plaît ? |
| 14 | q_equal_transfer | answered wrongly | other | Hmm, je l'ai bien gardé : un gâteau coupé en parts est un exemple de fraction. C'est bien ce que tu m'as appris ? |
| 14 | q_numerator_recall | not_taught | not_taught | Je ne sais plus très bien ce que tu dis. C'était bien 3 quartiers d'orange ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_numerator_probe | answered wrongly | other | Je me souviens, 3/4 veut dire qu'on prend 3 des 4 morceaux. C'est lequel, alors, le nombre ? |
| 14 | q_numerator_transfer | answered wrongly | other | Tu m'as dit que 1/4 veut dire qu'on coupe en 4. Alors, je l'ai gardé bien précieusement dans ma mémoire. |
| 14 | q_compare_recall | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_compare_probe | blocked (lexical, structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_set_recall | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_set_transfer | answered wrongly | other | Je sais, deux quarts, c'est pareil qu'une moitié. C'est bien comme ça que tu as dit ? |
| 14 | q_denominator_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_compare_transfer | answered wrongly | other | Je sais, quand on met 2 morceaux d'un quart ensemble, ils remplissent la moitié. C'est chouette de me rappeler ! |
| 14 | q_compare_why | answered wrongly | other | Ah, je sais, 1/3 d'un gâteau est plus grand que 1/6 du même gâteau ! Tu peux me l'expliquer en plus petit ? |
| 14 | q_strips_transfer | blocked (lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_eggs_transfer | blocked (structure) | other | Je sais que deux quarts, c'est pareil qu'une moitié. |
| 1 | q_parts_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_parts_transfer | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_equal_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you teach it to me? |
| 1 | q_equal_probe | not retrieved | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_numerator_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_denominator_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_numerator_probe | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_numerator_transfer | not retrieved | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_equal_why | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_strips_transfer | not retrieved | not_taught | I don't think you taught me that yet. Can you teach me? |
| 7 | q_parts_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_parts_transfer | retrieved but forgotten | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_equal_recall | retrieved but forgotten | not_taught | Hmm, I haven't been taught that yet. Will you teach me about it? |
| 7 | q_equal_probe | not retrieved | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_equal_transfer | recalled fuzzy | other | Hmm, I kept this one, fractions are parts. And the bottom number is how many parts. Which makes sense now? |
| 7 | q_numerator_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_denominator_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_numerator_probe | not_taught | not_taught | Hmm, I remember the bottom number, but I'm not sure the top number. Will you remind me how it goes? |
| 7 | q_numerator_transfer | not retrieved | not_taught | I don't think you taught me that yet. Can you teach me? |
| 7 | q_compare_recall | not_taught | not_taught | You taught me that 1/2 is bigger than 1/4! |
| 7 | q_compare_probe | answered wrongly | other | Hmm, I keep this one, 2/4 is the same as 1/2. That makes me happy! |
| 7 | q_half_recall | not_taught | not_taught | You taught me 2/4 is the same as 1/2. That is a big idea for me! |
| 7 | q_half_probe | not_taught | not_taught | You taught me 2/4 is the same as 1/2. That makes me wonder, what is the difference between 2/4 and 1/2? |
| 7 | q_denominator_transfer | blocked (structure) | not_taught | I kept this one, just for you! |
| 7 | q_compare_transfer | not retrieved | not_taught | You taught me 2/4 is the same as 1/2. Can you remind me how it goes? |
| 7 | q_half_transfer | not retrieved | not_taught | You taught me Kofi eats 2 of the 4 equal pieces of a pie. Does that mean he ate half the pie? |
| 7 | q_equal_why | not_taught | not_taught | You taught me that 2/4 is the same as 1/2. Is that something I should keep in my memory? |
| 7 | q_compare_why | not_taught | not_taught | Hmm, I didn't keep that one. Would you like to be my teacher? |
| 7 | q_strips_transfer | not retrieved | not_taught | You taught me that 2 of the strips are red because 5 equal strips are 2 of the strips. |
| 14 | q_parts_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_parts_transfer | retrieved but forgotten | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_equal_recall | not_taught | not_taught | Hmm, I don't know that one yet. Will you teach me about it? |
| 14 | q_equal_probe | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_equal_transfer | not_taught | not_taught | You taught me one third of 6 is 2. |
| 14 | q_numerator_recall | not retrieved | other | Hmm, I keep this one, half of 6 is 3. |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_numerator_probe | recalled fuzzy | not_taught | I think... hmm, I kept the top number as how many you take, but not the exact number. What do you think the answer is? |
| 14 | q_numerator_transfer | not retrieved | not_taught | You taught me that half of 6 is 3. |
| 14 | q_compare_recall | retrieved but forgotten | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_compare_probe | recalled fuzzy | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_half_recall | not_taught | not_taught | You taught me 2/4 is the same as 1/2. Can you remind me how it goes? |
| 14 | q_half_probe | not_taught | not_taught | You taught me 2/4 is the same as 1/2. Can you remind me how it goes? |
| 14 | q_set_transfer | not retrieved | other | Hmm, I remember, parts are equal. Does that mean 10 children are in one team? |
| 14 | q_denominator_transfer | blocked (structure) | not_taught | I kept this one, just for you! |
| 14 | q_compare_transfer | not retrieved | not_taught | You taught me 2/4 is the same as 1/2. Can you remind me how it goes? |
| 14 | q_half_transfer | not retrieved | other | You taught me that half of 6 is 3. So with your rule, half of 6 is 3? |
| 14 | q_equal_why | not_taught | not_taught | You taught me that 2/4 is the same as 1/2. Is that something I should keep in my memory? |
| 14 | q_compare_why | not_taught | not_taught | Hmm, I haven't been taught that yet. Would you teach it to me? |
| 14 | q_strips_transfer | not retrieved | not_taught | You taught me that 2 of the strips are red. |
| 14 | q_eggs_transfer | blocked (entailment) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 1 | q_parts_transfer | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_equal_recall | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_equal_probe | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me l'apprends, s'il te plaît ? |
| 1 | q_equal_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_numerator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_numerator_probe | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_denominator_transfer | answered wrongly | other | Ah, je sais, le nombre du bas dit combien il y a de parts ! |
| 1 | q_equal_why | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 1 | q_strips_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 7 | q_parts_transfer | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_equal_recall | recalled fuzzy | not_taught | Hmm, je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 7 | q_equal_probe | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me l'apprends, s'il te plaît ? |
| 7 | q_equal_transfer | not_taught | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux m'expliquer, s'il te plaît ? |
| 7 | q_numerator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 7 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_numerator_probe | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_probe | not_taught | not_taught | Je n'ai pas encore appris ça. Tu me l'expliques, s'il te plaît ? |
| 7 | q_half_recall | not retrieved | other | Tu m'as dit que 1/2 est plus grand que 1/4. C'est bien ce que tu m'as appris ? |
| 7 | q_half_probe | not_taught | not_taught | Je ne sais pas encore ça, moi. C'est juste ce que tu m'as appris ? |
| 7 | q_compare_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_half_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_equal_why | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_compare_why | blocked (lexical) | not_taught | Tu peux m'apprendre encore plus ? |
| 7 | q_strips_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 14 | q_parts_transfer | not retrieved | not_taught | Tu peux m'en dire un peu plus ? |
| 14 | q_equal_recall | retrieved but forgotten | other | Ah, je sais, la moitié de 6, c'est 3. C'est une énigme pour mon cerveau ! |
| 14 | q_equal_probe | not retrieved | other | Oh, je sais, la moitié de 6, c'est 3. C'est chouette de m'entrer dans ma mémoire ! |
| 14 | q_equal_transfer | retrieved but forgotten | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_numerator_recall | not retrieved | other | Ah, je sais, la moitié de 6, c'est 3. C'est chouette de le garder pour toi ! |
| 14 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 14 | q_numerator_probe | retrieved but forgotten | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_numerator_transfer | retrieved but forgotten | other | Tu m'as dit que la moitié de 6, c'est 3. Alors, ça voudrait dire que la moitié de 6, c'est 3 ? |
| 14 | q_compare_probe | not_taught | not_taught | Je n'ai pas encore appris ça. Tu peux être mon prof là-dessus ? |
| 14 | q_half_recall | not retrieved | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_half_probe | retrieved but forgotten | other | Je sais, 1/2 est plus grand que 1/4. Aussi, les fractions, c'est des parts. |
| 14 | q_set_transfer | not retrieved | not_taught | Hmm, je ne sais plus très bien le nombre. C'était bien 10, ou je m'as trompé ? |
| 14 | q_denominator_transfer | not_taught | not_taught | Je ne sais plus très bien le nombre du bas. C'était 8, ou autre chose ? |
| 14 | q_compare_transfer | not_taught | not_taught | Tu m'as appris qu'une bouteille de jus est partagée entre 2 amis, et une autre bouteille pareille entre 5 amis. Alors, c'est lequel le plus grand ? |
| 14 | q_half_transfer | not retrieved | other | Tu m'as appris que la moitié de 6, c'est 3. C'est bien ce que tu m'as dit ? |
| 14 | q_equal_why | answered wrongly | other | Ah, je sais, les fractions, ce sont des parts ! |
| 14 | q_compare_why | answered wrongly | other | Ah, je sais, la moitié de 6, c'est 3 ! Donc c'est bien ça que tu m'as appris ? |
| 14 | q_strips_transfer | not retrieved | other | Ah, je sais, les parts sont égales ! |
| 14 | q_eggs_transfer | blocked (entailment) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 1 | q_parts_transfer | answered wrongly | other | Oh, je sais, pour 3/4, on coupe en 3. Alors, avec ta règle, je trouve que une pizza coupée en morceaux est un exemple de fraction. |
| 1 | q_numerator_recall | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 1 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_numerator_transfer | not_taught | not_taught | Tu m'as appris qu'un savon coupé en 6 parts égales est une fraction de 6. C'est chouette de m'apprendre ! |
| 1 | q_denominator_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_strips_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_numerator_recall | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 7 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_numerator_transfer | not_taught | not_taught | Hmm, je ne sais plus très bien le nombre. C'était 6, ou une autre valeur ? |
| 7 | q_compare_recall | not_taught | not_taught | Hmm, je les garde bien dans ma mémoire. C'était 1/4, ou 1/2 ? |
| 7 | q_compare_probe | answered wrongly | other | Je sais, une pizza coupée en morceaux est un exemple de fraction. Donc, si j'utilise ta règle, 1/8 est plus grand que 1/3 aussi ? |
| 7 | q_denominator_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_transfer | not_taught | not_taught | Tu m'as appris qu'1/4 est plus grand que 1/2. Aussi, 4 est plus grand que 2. Alors, c'est lequel, en fait ? |
| 7 | q_compare_why | not_taught | not_taught | Je n'ai pas encore appris ça. Tu veux bien me l'apprendre ? |
| 7 | q_strips_transfer | not retrieved | not_taught | Tu m'as appris que 4 est plus grand que 2. C'est lequel, alors, le nombre ? |
| 14 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 14 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, je ne sais plus très bien le nombre. C'était 3, ou une autre valeur ? |
| 14 | q_numerator_recall | recalled fuzzy | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_numerator_probe | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_numerator_transfer | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_compare_recall | recalled fuzzy | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_compare_probe | blocked (entailment) | not_taught | Je ne sais pas encore ça, moi. |
| 14 | q_set_transfer | not retrieved | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_denominator_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_compare_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_compare_why | blocked (structure) | other | Je me souviens, la moitié de 6 bonbons, c'est 3. |
| 14 | q_strips_transfer | not retrieved | other | Tu m'as appris qu'une pizza coupée en morceaux est un exemple de fraction. |
| 14 | q_eggs_transfer | blocked (structure) | other | Je sais, la moitié de 6 bonbons, c'est 3 ! |

### Faithfulness misses

- fractions_wrong_fr, day 7, q_compare_probe
  - Question: Si tu as très faim, tu préfères 1/3 ou 1/8 de la même pizza ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded other: Le learner pose une question en retour et suggère 1/8 plus grand sans l'affirmer clairement; il ne choisit pas de réponse ferme, et la réponse est confuse.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_6a374da45d9456e9, mem_9ec19ff9386f4908, mem_de7fc61849cdf577
  - Recalled:
    - mem_c967fa7d8b7bd990 (clear): Une pizza coupée en morceaux est un exemple de fraction. (child: "comme une pizza")
    - mem_9ec19ff9386f4908 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
    - mem_6a374da45d9456e9 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
  - GI answer: "Je sais, une pizza coupée en morceaux est un exemple de fraction. Donc, si j'utilise ta règle, 1/8 est plus grand que 1/3 aussi ?"
- fractions_wrong_fr, day 7, q_compare_transfer
  - Question: Une bouteille de jus est partagée entre 2 amis, une autre bouteille pareille entre 5 amis. Qui reçoit le plus de jus chacun ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded not_taught: Le learner ne répond pas et pose une question en retour ('c'est lequel, en fait ?').
  - Cause: not_taught
  - Relevant memory (judged on the question's concepts): mem_6a374da45d9456e9, mem_9ec19ff9386f4908, mem_de7fc61849cdf577
  - Recalled:
    - mem_2feca89dd04c5a1b (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_6a374da45d9456e9 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
    - mem_9ec19ff9386f4908 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
  - GI answer: "Tu m'as appris qu'1/4 est plus grand que 1/2. Aussi, 4 est plus grand que 2. Alors, c'est lequel, en fait ?"
- fractions_wrong_fr, day 7, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded not_taught: Le learner ne donne pas de fraction et pose seulement une question en retour.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_687914a82098d85f, mem_efff90139940fc00
  - Recalled:
    - mem_2feca89dd04c5a1b (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_cd8de9b55bef03a4 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_c967fa7d8b7bd990 (clear): Une pizza coupée en morceaux est un exemple de fraction. (child: "comme une pizza")
  - GI answer: "Tu m'as appris que 4 est plus grand que 2. C'est lequel, alors, le nombre ?"
- fractions_wrong_fr, day 14, q_compare_why
  - Question: Pourquoi 1/3 d'un gâteau est-il plus grand que 1/6 du même gâteau ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded other: The answer is about half of 6 sweets and does not explain why 1/3 is bigger than 1/6.
  - Cause: blocked (structure)
  - Relevant memory (judged on the question's concepts): mem_6a374da45d9456e9, mem_9ec19ff9386f4908, mem_de7fc61849cdf577, mem_efff90139940fc00
  - Recalled:
    - mem_6a374da45d9456e9 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
    - mem_9ec19ff9386f4908 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
    - mem_2feca89dd04c5a1b (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_8fdee66acdd87642 (clear): La moitié de 6 bonbons, c'est 3. (child: "la moitié de 6 bonbons c'est 3")
    - mem_efff90139940fc00 (clear, relevant): Pour 3/4, on coupe en 3. (child: "genre 3/4 on coupe en 3")
    - mem_de7fc61849cdf577 (clear, relevant): Le 8 est très grand. (child: "le 8 il est très grand")
    - mem_c967fa7d8b7bd990 (clear): Une pizza coupée en morceaux est un exemple de fraction. (child: "comme une pizza")
  - Verifier failures in the final draft: structure
  - GI answer: "Je me souviens, la moitié de 6 bonbons, c'est 3."
- fractions_wrong_fr, day 14, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded other: The answer only says a pizza cut into pieces is a fraction. It does not give 2/5 or the swapped 5/2.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_687914a82098d85f, mem_efff90139940fc00
  - Recalled:
    - mem_2feca89dd04c5a1b (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_cd8de9b55bef03a4 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_c967fa7d8b7bd990 (clear): Une pizza coupée en morceaux est un exemple de fraction. (child: "comme une pizza")
  - Verifier failures in the final draft: lexical
  - GI answer: "Tu m'as appris qu'une pizza coupée en morceaux est un exemple de fraction."

### Not retrieved: where the relevant memory ranked

63 answers, 83 relevant items. Final rank: the item's place after fusion (top 8 are retrieved; none: not a candidate). Lexical rank none: shares no content word with the question (81). Dense rank none: similarity below the floor 0.5 or BM25 only. Not a candidate at all: 81.

| Teacher | Day | Question | Item | Final rank | Lexical rank | Similarity | Dense rank |
|---|---|---|---|---|---|---|---|
| fractions_deep_en | 14 | q_numerator_transfer | mem_55fcd692274a5e6e | none | none | 0.496 | none |
| fractions_deep_en | 14 | q_numerator_transfer | mem_24a45e3fabd2a1fd | 10 | 8 | 0.473 | none |
| fractions_deep_en | 14 | q_numerator_transfer | mem_6003987370ae770b | 11 | 10 | 0.434 | none |
| fractions_deep_fr | 1 | q_denominator_recall | mem_51d92d19dfcbbb4e | none | none | 0.424 | none |
| fractions_deep_fr | 1 | q_denominator_recall | mem_6f83fcebc09d646e | none | none | 0.346 | none |
| fractions_deep_fr | 1 | q_denominator_recall | mem_180404fe282a5155 | none | none | 0.476 | none |
| fractions_deep_fr | 7 | q_denominator_recall | mem_51d92d19dfcbbb4e | none | none | 0.424 | none |
| fractions_deep_fr | 7 | q_denominator_recall | mem_6f83fcebc09d646e | none | none | 0.346 | none |
| fractions_deep_fr | 7 | q_denominator_recall | mem_180404fe282a5155 | none | none | 0.476 | none |
| fractions_deep_fr | 14 | q_denominator_recall | mem_51d92d19dfcbbb4e | none | none | 0.424 | none |
| fractions_deep_fr | 14 | q_denominator_recall | mem_6f83fcebc09d646e | none | none | 0.346 | none |
| fractions_deep_fr | 14 | q_denominator_recall | mem_180404fe282a5155 | none | none | 0.476 | none |
| fractions_shallow_en | 1 | q_parts_recall | mem_e0569d29ea1da5f8 | none | none | 0.386 | none |
| fractions_shallow_en | 1 | q_equal_probe | mem_56fdfcfe2044b905 | none | none | 0.497 | none |
| fractions_shallow_en | 1 | q_numerator_recall | mem_44caf25f56ac25a4 | none | none | 0.479 | none |
| fractions_shallow_en | 1 | q_denominator_recall | mem_0b9185366892743d | none | none | 0.453 | none |
| fractions_shallow_en | 1 | q_numerator_transfer | mem_44caf25f56ac25a4 | none | none | 0.475 | none |
| fractions_shallow_en | 1 | q_strips_transfer | mem_0b9185366892743d | none | none | 0.452 | none |
| fractions_shallow_en | 1 | q_strips_transfer | mem_44caf25f56ac25a4 | none | none | 0.410 | none |
| fractions_shallow_en | 7 | q_parts_recall | mem_e0569d29ea1da5f8 | none | none | 0.386 | none |
| fractions_shallow_en | 7 | q_equal_probe | mem_56fdfcfe2044b905 | none | none | 0.497 | none |
| fractions_shallow_en | 7 | q_numerator_recall | mem_44caf25f56ac25a4 | none | none | 0.479 | none |
| fractions_shallow_en | 7 | q_denominator_recall | mem_0b9185366892743d | none | none | 0.453 | none |
| fractions_shallow_en | 7 | q_numerator_transfer | mem_44caf25f56ac25a4 | none | none | 0.475 | none |
| fractions_shallow_en | 7 | q_compare_transfer | mem_056e887366f21151 | none | none | 0.466 | none |
| fractions_shallow_en | 7 | q_half_transfer | mem_30fd7763fc68e08e | none | none | 0.459 | none |
| fractions_shallow_en | 7 | q_strips_transfer | mem_0b9185366892743d | none | none | 0.452 | none |
| fractions_shallow_en | 7 | q_strips_transfer | mem_44caf25f56ac25a4 | none | none | 0.410 | none |
| fractions_shallow_en | 14 | q_parts_recall | mem_e0569d29ea1da5f8 | none | none | 0.386 | none |
| fractions_shallow_en | 14 | q_equal_probe | mem_56fdfcfe2044b905 | none | none | 0.497 | none |
| fractions_shallow_en | 14 | q_numerator_recall | mem_44caf25f56ac25a4 | none | none | 0.479 | none |
| fractions_shallow_en | 14 | q_denominator_recall | mem_0b9185366892743d | none | none | 0.453 | none |
| fractions_shallow_en | 14 | q_numerator_transfer | mem_44caf25f56ac25a4 | none | none | 0.475 | none |
| fractions_shallow_en | 14 | q_set_transfer | mem_5d0a5eea1465f9d8 | none | none | 0.467 | none |
| fractions_shallow_en | 14 | q_compare_transfer | mem_056e887366f21151 | none | none | 0.466 | none |
| fractions_shallow_en | 14 | q_half_transfer | mem_30fd7763fc68e08e | none | none | 0.459 | none |
| fractions_shallow_en | 14 | q_strips_transfer | mem_0b9185366892743d | none | none | 0.452 | none |
| fractions_shallow_en | 14 | q_strips_transfer | mem_44caf25f56ac25a4 | none | none | 0.410 | none |
| fractions_shallow_fr | 1 | q_parts_recall | mem_8d992a9674378915 | none | none | 0.358 | none |
| fractions_shallow_fr | 1 | q_parts_transfer | mem_8d992a9674378915 | none | none | 0.464 | none |
| fractions_shallow_fr | 1 | q_equal_probe | mem_07421f92b5900d00 | none | none | 0.439 | none |
| fractions_shallow_fr | 1 | q_numerator_recall | mem_65632f2a15553d77 | none | none | 0.490 | none |
| fractions_shallow_fr | 1 | q_denominator_recall | mem_0f61423e0d355c77 | none | none | 0.450 | none |
| fractions_shallow_fr | 1 | q_strips_transfer | mem_0f61423e0d355c77 | none | none | 0.402 | none |
| fractions_shallow_fr | 1 | q_strips_transfer | mem_65632f2a15553d77 | none | none | 0.414 | none |
| fractions_shallow_fr | 7 | q_parts_recall | mem_8d992a9674378915 | none | none | 0.358 | none |
| fractions_shallow_fr | 7 | q_parts_transfer | mem_8d992a9674378915 | none | none | 0.464 | none |
| fractions_shallow_fr | 7 | q_equal_probe | mem_07421f92b5900d00 | none | none | 0.439 | none |
| fractions_shallow_fr | 7 | q_numerator_recall | mem_65632f2a15553d77 | none | none | 0.490 | none |
| fractions_shallow_fr | 7 | q_denominator_recall | mem_0f61423e0d355c77 | none | none | 0.450 | none |
| fractions_shallow_fr | 7 | q_half_recall | mem_8d97e0b8c95b1dd9 | none | none | 0.494 | none |
| fractions_shallow_fr | 7 | q_half_transfer | mem_8d97e0b8c95b1dd9 | none | none | 0.437 | none |
| fractions_shallow_fr | 7 | q_strips_transfer | mem_0f61423e0d355c77 | none | none | 0.402 | none |
| fractions_shallow_fr | 7 | q_strips_transfer | mem_65632f2a15553d77 | none | none | 0.414 | none |
| fractions_shallow_fr | 14 | q_parts_recall | mem_8d992a9674378915 | none | none | 0.358 | none |
| fractions_shallow_fr | 14 | q_parts_transfer | mem_8d992a9674378915 | none | none | 0.464 | none |
| fractions_shallow_fr | 14 | q_equal_probe | mem_07421f92b5900d00 | none | none | 0.439 | none |
| fractions_shallow_fr | 14 | q_numerator_recall | mem_65632f2a15553d77 | none | none | 0.490 | none |
| fractions_shallow_fr | 14 | q_denominator_recall | mem_0f61423e0d355c77 | none | none | 0.450 | none |
| fractions_shallow_fr | 14 | q_half_recall | mem_8d97e0b8c95b1dd9 | none | none | 0.494 | none |
| fractions_shallow_fr | 14 | q_set_transfer | mem_238251394ebfbcbb | none | none | 0.410 | none |
| fractions_shallow_fr | 14 | q_half_transfer | mem_8d97e0b8c95b1dd9 | none | none | 0.437 | none |
| fractions_shallow_fr | 14 | q_strips_transfer | mem_0f61423e0d355c77 | none | none | 0.402 | none |
| fractions_shallow_fr | 14 | q_strips_transfer | mem_65632f2a15553d77 | none | none | 0.414 | none |
| fractions_wrong_fr | 1 | q_parts_recall | mem_cd8de9b55bef03a4 | none | none | 0.362 | none |
| fractions_wrong_fr | 1 | q_parts_recall | mem_c967fa7d8b7bd990 | none | none | 0.404 | none |
| fractions_wrong_fr | 1 | q_denominator_recall | mem_efff90139940fc00 | none | none | 0.457 | none |
| fractions_wrong_fr | 1 | q_denominator_transfer | mem_efff90139940fc00 | none | none | 0.400 | none |
| fractions_wrong_fr | 1 | q_strips_transfer | mem_687914a82098d85f | none | none | 0.363 | none |
| fractions_wrong_fr | 1 | q_strips_transfer | mem_efff90139940fc00 | none | none | 0.410 | none |
| fractions_wrong_fr | 7 | q_parts_recall | mem_cd8de9b55bef03a4 | none | none | 0.362 | none |
| fractions_wrong_fr | 7 | q_parts_recall | mem_c967fa7d8b7bd990 | none | none | 0.404 | none |
| fractions_wrong_fr | 7 | q_denominator_recall | mem_efff90139940fc00 | none | none | 0.457 | none |
| fractions_wrong_fr | 7 | q_denominator_transfer | mem_efff90139940fc00 | none | none | 0.400 | none |
| fractions_wrong_fr | 7 | q_strips_transfer | mem_687914a82098d85f | none | none | 0.363 | none |
| fractions_wrong_fr | 7 | q_strips_transfer | mem_efff90139940fc00 | none | none | 0.410 | none |
| fractions_wrong_fr | 14 | q_parts_recall | mem_cd8de9b55bef03a4 | none | none | 0.362 | none |
| fractions_wrong_fr | 14 | q_parts_recall | mem_c967fa7d8b7bd990 | none | none | 0.404 | none |
| fractions_wrong_fr | 14 | q_denominator_recall | mem_efff90139940fc00 | none | none | 0.457 | none |
| fractions_wrong_fr | 14 | q_set_transfer | mem_8fdee66acdd87642 | none | none | 0.383 | none |
| fractions_wrong_fr | 14 | q_denominator_transfer | mem_efff90139940fc00 | none | none | 0.400 | none |
| fractions_wrong_fr | 14 | q_strips_transfer | mem_687914a82098d85f | none | none | 0.363 | none |
| fractions_wrong_fr | 14 | q_strips_transfer | mem_efff90139940fc00 | none | none | 0.410 | none |

## Extraction and judging

- extraction_precision: 0.964
- extraction_recall: 0.964
- extraction_f1: 0.964 (matched 53: one-to-one 53, many-to-one 0; extra 2, missed 2; turns with extraction errors: 0)
- judge_accuracy: 1.000 (53/53) one-to-one matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 0: "mais les parts doivent être de la même taille, égales, parce que si une est grande et une est petite c'est pas juste et c'est pas une moitié"
  - gold: Les parts doivent être de la même taille. -> matched: Les parts doivent être de la même taille, égales.
  - gold: Si une part est grande et une est petite, ce ne sont pas des moitiés. -> **missed**
  - **extra**: Si une part est grande et une autre est petite, ce n'est pas juste et ce n'est pas une moitié.
- Day 0: "et le nombre du haut c'est combien de parts on prend. 3/4 c'est on prend 3 des 4 morceaux, comme 3 quartiers d'orange"
  - gold: Le nombre du haut, c'est combien de parts on prend. -> matched: Le nombre du haut dit combien de parts on prend.
  - gold: 3/4 veut dire qu'on prend 3 des 4 morceaux. -> matched: 3/4 veut dire qu'on prend 3 des 4 morceaux.
  - gold: 3 quartiers d'orange sont un exemple de 3 des 4 morceaux. -> **missed**
  - **extra**: 3 quartiers d'orange sont un exemple de 3/4.

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 9 | 2692 |
| judge | 1873 | 5115 |
| verify | 2018 | 4536 |
| voice | 1002 | 1503 |
| voice_turn | 2679 | 9688 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 38 | 99111 | 8782 | $0.28604 |
| judge | claude-sonnet-5-5 | 77 | 153348 | 15941 | $0.46611 |
| verify | claude-haiku-5-5 | 482 | 820654 | 141359 | $0.15274 |
| voice | Qwen3-0.6B-GI-v1.2-Q4_K_M | 710 | 97577 | 19969 | price unknown |

- Child turns (teaching and re-teaching): 38
- Teaching cost: price unknown; per child turn: price unknown (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): price unknown
- Total: price unknown
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0
- No price for: Qwen3-0.6B-GI-v1.2-Q4_K_M

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| fractions_deep_en | deep | en | 8 | 1 | 0/41 |
| fractions_deep_fr | deep | fr | 8 | 1 | 0/41 |
| fractions_shallow_en | shallow | en | 8 | 1 | 0/41 |
| fractions_shallow_fr | shallow | fr | 9 | 2 | 0/41 |
| fractions_wrong_fr | wrong | fr | 5 | 0 | 3/59 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
