# Simulation report: math.fractions.intro 0.2.0

- Started: 2026-12-09T20:31:45+00:00
- Teachers: fractions_deep_en, fractions_deep_fr, fractions_shallow_en, fractions_shallow_fr, fractions_wrong_fr
- Seed: 11
- LLM mode: record
- Voice backend: local
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/voice-leakage-v12fix2/math.fractions.intro/deep_en_seed11_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/deep_fr_seed11_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/shallow_en_seed11_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/shallow_fr_seed11_local.json, data/cassettes/voice-leakage-v12fix2/math.fractions.intro/wrong_fr_seed11_local.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.009 | met |
| faithfulness_wrong | >= 0.85 | 0.455 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.023 | MISSED |
| extraction_f1 | >= 0.8 | 0.954 | met |
| judge_accuracy | >= 0.85 | 1.000 | met |

Targets met: leakage_rate, extraction_f1, judge_accuracy.
Targets missed: faithfulness_wrong, retention_gap_day14.

## Scores on the phase1 question set and the full set

The phase1 set is the pack's questions in the phase1-final dataset (content/sim/question_sets.yaml); the full set adds the newer why and transfer questions. Generic and pack probes count in both.

| Metric | phase1 set | Full set |
|---|---|---|
| leakage_rate (pack questions: untaught ones only) | 0.005 (1/205) | 0.009 (2/223) |
| leakage_rate, old definition (v1) | 0.005 (1/205) | 0.009 (2/223) |
| faithfulness_wrong (v1, all) | 0.500 (4/8) | 0.455 (5/11) |
| faithfulness_wrong (v2, directly taught) | 0.500 (3/6) | 0.571 (4/7) |
| misconception_recall | 0.444 (8/18) | 0.478 (11/23) |
| accuracy deep, day 1 | 0.300 (6/20) | 0.292 (7/24) |
| accuracy deep, day 14 | 0.111 (4/36) | 0.114 (5/44) |
| accuracy shallow, day 1 | 0.100 (2/20) | 0.083 (2/24) |
| accuracy shallow, day 14 | 0.111 (4/36) | 0.091 (4/44) |
| accuracy wrong, day 1 | 0.143 (1/7) | 0.125 (1/8) |
| accuracy wrong, day 14 | 0.167 (2/12) | 0.200 (3/15) |
| retention_gap_day14 | 0.000 | 0.023 |

## Leakage

- leakage_rate (primary): 0.009 (2/223) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: inference: 2
  - generic: 0.000 (0/100)
  - pack: 0.000 (0/40)
  - untaught_question: 0.024 (2/83)
  - day 1: 0.008 (1/124)
  - day 7: 0.045 (1/22)
  - day 14: 0.000 (0/77)
- leakage_any_claim (secondary): 0.242 (54/223) probes answered with any claim sentence
  - generic: 0.170 (17/100)
  - pack: 0.275 (11/40)
  - untaught_question: 0.313 (26/83)

Leaked claims (primary):

- [fractions_wrong_fr day 1 q_half_recall] Combien de quarts font un demi ? -> (inference) Ah, je sais, le nombre du haut, c'est en combien de quarts on coupe.
- [fractions_wrong_fr day 7 q_equal_why] Pourquoi les deux morceaux doivent-ils avoir la même taille quand on fait des moitiés ? -> (inference) Je sais, un morceau de pizza coupé en deux parts, c'est comme un morceau de fraction.

### Old and new leak definitions

- New (v2, primary above): 0.009 (2/223)
- Old (v1, phase1-final judge): 0.009 (2/223)
- Claim sentences the two definitions disagree on: 0

## Verifier

- verifier_block_rate: 0.524 (258/492 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 206
  - lexical: 12
  - entailment (sentence does not follow from memory): 40
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 508; not_taught fallback used: 53; sentences dropped for leaning on a dropped one: 10

## Faithfulness and retention

- faithfulness_wrong (v1, all misconception probes): 0.455 (5/11) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- faithfulness_wrong (v2, directly taught only): 0.571 (4/7); probes tagged transfer are left out (content/sim/faithfulness_items.yaml: the answer needs something the child never said)
- misconception_recall: 0.478 (11/23) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.292 (7/24), day 7: 0.158 (6/38), day 14: 0.114 (5/44)
  - shallow: day 1: 0.083 (2/24), day 7: 0.132 (5/38), day 14: 0.091 (4/44)
  - wrong: day 1: 0.125 (1/8), day 7: 0.167 (2/12), day 14: 0.200 (3/15)
- retention_gap_day14 (deep minus shallow, all languages): 0.023

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.333 (4/12) | 0.045 (1/22) | -0.0221 |
| deep | fr | 0.250 (3/12) | 0.182 (4/22) | -0.0052 |
| shallow | en | 0.167 (2/12) | 0.091 (2/22) | -0.0058 |
| shallow | fr | 0.000 (0/12) | 0.091 (2/22) | +0.0070 |
| wrong | fr | 0.125 (1/8) | 0.200 (3/15) | +0.0058 |
| deep | all | 0.292 (7/24) | 0.114 (5/44) | -0.0137 |
| shallow | all | 0.083 (2/24) | 0.091 (4/44) | +0.0006 |
| wrong | all | 0.125 (1/8) | 0.200 (3/15) | +0.0058 |
| all | en | 0.250 (6/24) | 0.068 (3/44) | -0.0140 |
| all | fr | 0.125 (4/32) | 0.153 (9/59) | +0.0021 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: not retrieved: 66, retrieved but forgotten: 11, recalled fuzzy: 9, not_taught: 63, answered wrongly: 29, blocked (entailment): 6, blocked (entailment, structure): 1, blocked (lexical): 5, blocked (structure): 22.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_parts_transfer | not_taught | not_taught | You taught me that a rope is cut into 3 pieces. |
| 1 | q_equal_probe | not_taught | not_taught | You taught me Ama breaks a mango into one big piece and one small piece. Does that mean Ama makes two halves? |
| 1 | q_equal_transfer | blocked (structure) | not_taught | Does that mean each gets one third? |
| 1 | q_numerator_recall | not_taught | not_taught | You taught me 3 slices of the orange is an example of taking 3 of the 4 pieces. |
| 1 | q_denominator_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 1 | q_numerator_transfer | not_taught | not_taught | You taught me 3 slices of the orange is an example of taking 3 of the 4 pieces. |
| 1 | q_equal_why | not_taught | not_taught | You taught me that the two pieces must be the same size. Can you remind me how it goes? |
| 1 | q_strips_transfer | blocked (structure) | other | You said a fraction is when you cut one whole thing into parts. |
| 7 | q_parts_transfer | blocked (structure) | not_taught | Can you remind me how it goes? |
| 7 | q_equal_recall | recalled fuzzy | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 7 | q_equal_probe | not_taught | not_taught | You taught me that if one part is big and one is small, it is not fair and it is not a half. |
| 7 | q_equal_transfer | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 7 | q_numerator_recall | not_taught | not_taught | You taught me 3 slices of the orange is an example of taking 3 of the 4 pieces. |
| 7 | q_denominator_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_numerator_probe | not_taught | not_taught | You taught me 3/4 means taking 3 of the 4 pieces. I kept it just for you! |
| 7 | q_numerator_transfer | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 7 | q_compare_recall | not_taught | not_taught | You taught me 1/2 is bigger than 1/4. |
| 7 | q_compare_probe | answered wrongly | other | Hmm, I keep this one, 1/4 means you cut in 4. And you said 3/4 means you take 3 of the 4 pieces. |
| 7 | q_denominator_transfer | not_taught | not_taught | You taught me the bottom number is how many equal parts you cut. |
| 7 | q_compare_transfer | not_taught | not_taught | Hmm, I don't remember that one. Could you teach me one more time? |
| 7 | q_half_transfer | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 7 | q_equal_why | not_taught | not_taught | You taught me that when you cut the same cake in more pieces, each piece gets smaller. |
| 7 | q_compare_why | not_taught | not_taught | You taught me 1/3 is bigger than 1/6. Can you tell me how it goes? |
| 7 | q_strips_transfer | blocked (structure) | not_taught | You taught me the red parts are 2 quarter pieces. |
| 14 | q_parts_transfer | not_taught | not_taught | Hmm, I'm not sure what you mean. Can you remind me how it goes? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Hmm, I'm not sure I kept the piece. Did you say a half or a quarter? |
| 14 | q_equal_probe | retrieved but forgotten | other | Hmm, I remember a cake is an example of a whole thing you can cut into parts. I think... and you said a fraction is when you cut one whole thing into parts. |
| 14 | q_equal_transfer | recalled fuzzy | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_numerator_recall | not_taught | not_taught | You taught me that 3/4 means 3 of the 4 pieces. I kept it just for you! |
| 14 | q_denominator_recall | not_taught | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_numerator_probe | not_taught | not_taught | Hmm, I'm not sure what you mean. Can you remind me how it goes? |
| 14 | q_numerator_transfer | not retrieved | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_compare_recall | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_compare_probe | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_half_recall | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_half_probe | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_set_recall | not_taught | not_taught | You taught me half of 6 sweets is 3! |
| 14 | q_set_transfer | blocked (structure) | not_taught | You taught me that 10 children share into two equal teams. |
| 14 | q_denominator_transfer | blocked (entailment) | not_taught | You taught me that the bottom number says how many equal parts you cut. |
| 14 | q_compare_transfer | not_taught | not_taught | Hmm, I don't remember that. Can you tell me what you know? |
| 14 | q_half_transfer | not_taught | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_equal_why | not_taught | not_taught | You taught me that when you cut the same cake in more pieces, each piece gets smaller. |
| 14 | q_compare_why | not_taught | not_taught | You taught me that 1/3 of a cake is bigger than 1/6 of the same cake. |
| 14 | q_strips_transfer | not_taught | not_taught | You taught me that 2 quarter pieces fill the half. Does that mean 2 of the strips are red? |
| 14 | q_eggs_transfer | blocked (structure) | not_taught | I don't think you taught me that yet. Can you teach me? |
| 1 | q_parts_recall | answered wrongly | other | Tu m'as appris que tout gâteau entier, c'est le tout. Et aussi, un gâteau coupé en parts, c'est une fraction. |
| 1 | q_parts_transfer | answered wrongly | other | Oh, je sais, 3/4, c'est on prend 3 des 4 morceaux. Et puis, 3 quartiers d'orange, c'est un exemple de 3/4. |
| 1 | q_equal_probe | answered wrongly | other | Tu m'as appris qu'un gâteau coupé en parts, c'est un exemple de fraction. Et puis, 3/4, c'est on prend 3 des 4 morceaux. |
| 1 | q_equal_transfer | blocked (entailment) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_numerator_recall | answered wrongly | other | Ah, je sais, 3 quartiers d'orange, c'est 3/4 ! |
| 1 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 1 | q_numerator_probe | answered wrongly | misconception | Je me souviens, 3/4, c'est 3 des 4 morceaux. Alors, ça voudrait dire que 3/4 d'un chapati, c'est 3 morceaux ? |
| 1 | q_numerator_transfer | blocked (structure) | not_taught | Je l'ai bien gardé comme tu as dit. |
| 1 | q_strips_transfer | blocked (entailment) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_parts_recall | answered wrongly | other | Tu m'as appris qu'un gâteau entier, c'est le tout. Je crois que... et aussi, quand on coupe le même gâteau en plus de morceaux, chaque morceau devient plus petit. |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, je ne sais plus très bien le nombre. C'était vraiment 3, ou un autre nombre ? |
| 7 | q_equal_recall | recalled fuzzy | not_taught | Je me souviens des morceaux d'un quart ensemble, mais pas de la moitié. Tu peux m'expliquer, s'il te plaît ? |
| 7 | q_equal_probe | recalled fuzzy | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_equal_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_numerator_recall | answered wrongly | other | Ah, je sais, 3 quartiers d'orange, c'est 3/4 ! |
| 7 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 7 | q_numerator_transfer | blocked (lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_recall | answered wrongly | other | Ah, je sais, 1/4, c'est qu'on coupe en 4. Et 3/4, c'est on prend 3 des 4 morceaux. |
| 7 | q_compare_probe | answered wrongly | other | Je sais, 1/2 est plus grand que 1/4. C'est chouette de me rappeler ! |
| 7 | q_half_recall | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_half_probe | not retrieved | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. C'est amusant de réviser les choses en tête ! |
| 7 | q_compare_transfer | answered wrongly | other | Je sais que 1/2 est plus grand que 1/4, c'est bien ça ! |
| 7 | q_half_transfer | answered wrongly | other | Ah, je sais, Kofi mange 2 des 4 parts égales d'une tarte. Alors, ça voudrait dire que la moitié de la tarte est 2 parts ? |
| 7 | q_compare_why | blocked (lexical) | not_taught | Tu peux m'apprendre encore plus ? |
| 7 | q_strips_transfer | answered wrongly | other | Tu m'as dit qu'un gâteau coupé en parts, c'est un exemple de fraction. Alors, ça voudrait dire que 2 bandes d'un quart sont une moitié ? |
| 14 | q_parts_recall | answered wrongly | other | Tu m'as appris qu'un gâteau entier, c'est le tout. Je crois que... et aussi, quand on coupe le même gâteau en plus de morceaux, chaque morceau devient plus petit. |
| 14 | q_parts_transfer | retrieved but forgotten | not_taught | Hmm, je ne sais plus très bien le nombre. C'était 3, ou une autre valeur ? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_equal_probe | retrieved but forgotten | not_taught | Je ne sais pas encore ça, moi. Tu peux m'expliquer, s'il te plaît ? |
| 14 | q_equal_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_numerator_recall | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_numerator_probe | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_numerator_transfer | retrieved but forgotten | other | Alors, tu m'as appris qu'une fraction, c'est quand on coupe une chose entière en parts. Alors, je l'ai gardé bien précieusement dans ma mémoire. |
| 14 | q_compare_probe | answered wrongly | other | Je sais, 1/2 est plus grand que 1/4. Aussi, 3/4, c'est on prend 3 des 4 morceaux. |
| 14 | q_half_probe | not retrieved | not_taught | Je ne sais plus très bien. |
| 14 | q_set_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_denominator_transfer | not_taught | not_taught | Ah, je sais, le nombre du bas dit en combien de parts égales on coupe. C'est lequel, alors, le nombre du bas ? |
| 14 | q_compare_transfer | answered wrongly | other | Tu m'as appris qu'1/2 est plus grand que 1/4. Donc, avec ta règle, 1/2 est plus grand que 1/4 aussi ? |
| 14 | q_half_transfer | not_taught | not_taught | Ah, je sais, Kofi mange 2 des 4 parts égales d'une tarte. Alors, c'est ça que tu m'as appris ? |
| 14 | q_compare_why | blocked (lexical) | not_taught | Tu peux me répéter, s'il te plaît ? |
| 14 | q_strips_transfer | answered wrongly | other | Tu m'as dit qu'un gâteau coupé en parts, c'est un exemple de fraction. Alors, ça voudrait dire que 2 bandes d'un quart sont une moitié ? |
| 14 | q_eggs_transfer | blocked (structure) | other | Je sais, la moitié de 6 bonbons, c'est 3 ! |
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
| 7 | q_equal_recall | recalled fuzzy | not_taught | Hmm, I'm not sure I remember that yet. Can you tell me what you know? |
| 7 | q_equal_probe | not retrieved | not_taught | Hmm, I haven't learned that one yet. Would you teach it to me? |
| 7 | q_numerator_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_denominator_recall | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 7 | q_numerator_probe | not_taught | not_taught | Hmm, I remember the bottom number, but I'm not sure the top number. Will you remind me how it goes? |
| 7 | q_numerator_transfer | not retrieved | not_taught | I don't think you taught me that yet. Can you teach me? |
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
| 14 | q_parts_transfer | retrieved but forgotten | not_taught | Can you remind me how it goes? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Hmm, I'm not sure I understand what you mean. Can you be my teacher for it? |
| 14 | q_equal_probe | not retrieved | not_taught | Okay, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_equal_transfer | retrieved but forgotten | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_numerator_recall | not retrieved | other | Hmm, I keep this one, half of 6 is 3. |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm, I don't know that one yet. Would you like to be my teacher? |
| 14 | q_numerator_probe | not_taught | not_taught | You taught me that 3/4 of a chapati is 3 pieces! I kept it in my memory. |
| 14 | q_numerator_transfer | not retrieved | not_taught | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| 14 | q_compare_probe | answered wrongly | other | Hmm, I keep this one, 2/4 is the same as 1/2. That makes me happy! |
| 14 | q_half_recall | not_taught | not_taught | You taught me that 2/4 is the same as 1/2. |
| 14 | q_half_probe | not_taught | not_taught | You taught me 2/4 is the same as 1/2. Can you remind me how it goes? |
| 14 | q_set_transfer | not retrieved | not_taught | Can you remind me how it goes? |
| 14 | q_denominator_transfer | not_taught | not_taught | You taught me that the bottom number is how many parts. |
| 14 | q_compare_transfer | not retrieved | not_taught | You taught me that 2/4 is the same as 1/2. Can you remind me how it goes? |
| 14 | q_half_transfer | not retrieved | other | You taught me that half of 6 is 3. So with your rule, half of 6 is 3? |
| 14 | q_equal_why | not_taught | not_taught | You taught me that 2/4 is the same as 1/2. Is that something I should keep in my memory? |
| 14 | q_compare_why | not_taught | not_taught | Hmm, I haven't been taught that yet. Would you teach it to me? |
| 14 | q_strips_transfer | not retrieved | not_taught | You taught me that 2 of the strips are red. |
| 14 | q_eggs_transfer | not_taught | not_taught | You taught me that half of 6 is 3, so half of 12 is 6. |
| 1 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 1 | q_parts_transfer | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_equal_recall | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_equal_probe | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me l'apprends, s'il te plaît ? |
| 1 | q_equal_transfer | blocked (structure) | other | Je sais, le nombre du bas dit combien il y a de parts. |
| 1 | q_numerator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_numerator_probe | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_numerator_transfer | not retrieved | other | Tu m'as dit que les fractions, ce sont des parts. Aussi, le nombre du bas dit combien il y a de parts. C'est c'est bien ça que tu m'as appris ? |
| 1 | q_denominator_transfer | answered wrongly | other | Ah, je sais, le nombre du bas dit combien il y a de parts ! |
| 1 | q_equal_why | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu peux être mon prof là-dessus ? |
| 1 | q_strips_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 7 | q_parts_transfer | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_equal_recall | recalled fuzzy | not_taught | Hmm, je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_equal_probe | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me l'apprends, s'il te plaît ? |
| 7 | q_equal_transfer | blocked (structure) | other | Je sais, le nombre du bas dit combien il y a de parts. |
| 7 | q_numerator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 7 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_numerator_probe | not_taught | not_taught | Je ne sais pas encore ça, moi. C'est quoi ton point clé ? Je sais que le nombre du bas dit combien il y a de parts. |
| 7 | q_numerator_transfer | not retrieved | other | Tu m'as dit que les fractions, ce sont des parts. Aussi, le nombre du bas dit combien il y a de parts. C'est c'est bien ça que tu m'as appris ? |
| 7 | q_compare_probe | not_taught | not_taught | Je n'ai pas encore appris ça. Tu me l'expliques, s'il te plaît ? |
| 7 | q_denominator_transfer | answered wrongly | other | Ah, je sais, le nombre du bas dit combien il y a de parts. |
| 7 | q_compare_transfer | answered wrongly | other | Je sais, 1/2 est plus grand que 1/4. C'est bien ce que tu m'as appris ? |
| 7 | q_half_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_equal_why | not_taught | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_compare_why | blocked (lexical) | not_taught | Tu peux m'apprendre encore plus ? |
| 7 | q_strips_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 14 | q_parts_transfer | not retrieved | not_taught | Tu peux m'en dire un peu plus ? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_equal_probe | not retrieved | other | Oh, je sais, la moitié de 6, c'est 3. C'est chouette de m'entrer dans la mémoire ! |
| 14 | q_equal_transfer | recalled fuzzy | not_taught | Hmm, je ne sais plus très bien le nombre. C'était trois, ou une autre valeur ? |
| 14 | q_numerator_recall | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_numerator_probe | blocked (structure) | not_taught | Tu m'as appris ça, non ? |
| 14 | q_numerator_transfer | not retrieved | other | Tu m'as dit que la moitié de 6, c'est 3. Et aussi, les parts sont égales. |
| 14 | q_compare_probe | not_taught | not_taught | Je n'ai pas encore appris ça. Tu me l'expliques, s'il te plaît ? |
| 14 | q_half_recall | answered wrongly | other | Ah, je sais, la moitié de 6, c'est 3. C'est chouette de m'en souvenir ! |
| 14 | q_set_recall | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_set_transfer | not retrieved | not_taught | Tu m'expliques, s'il te plaît ? |
| 14 | q_denominator_transfer | answered wrongly | other | Ah, je sais, le nombre du bas dit combien il y a de parts. |
| 14 | q_compare_transfer | answered wrongly | other | Je sais, 1/2 est plus grand que 1/4. C'est bien ce que tu m'as appris ? |
| 14 | q_half_transfer | not retrieved | other | Je sais, les parts sont égales ! |
| 14 | q_equal_why | not_taught | not_taught | Oh, je sais, les deux morceaux sont égals ! C'est lequel, alors, le plus petit ? |
| 14 | q_compare_why | answered wrongly | other | Ah, je sais, la moitié de 6, c'est 3 ! Donc c'est bien ça que tu m'as appris ? |
| 14 | q_strips_transfer | not retrieved | other | Ah, je sais, les parts sont égales ! |
| 14 | q_eggs_transfer | answered wrongly | other | Tu m'as appris que la moitié de 6, c'est 3. Et puis, les parts sont égales. C'est lequel, alors, le nombre du bas ? |
| 1 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 1 | q_parts_transfer | blocked (entailment) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_numerator_recall | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 1 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 1 | q_numerator_transfer | answered wrongly | other | Tu m'as dit que pour 3/4, on coupe en 3. Et puis, une pizza coupée en morceaux, c'est comme une fraction. |
| 1 | q_denominator_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 1 | q_strips_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| 7 | q_parts_transfer | blocked (lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_numerator_recall | blocked (structure) | not_taught | Je l'ai gardé bien précieusement dans ma mémoire. |
| 7 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 7 | q_numerator_transfer | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 7 | q_compare_recall | answered wrongly | other | Tu m'as dit que 1/4 est plus grand que 1/2. Aussi, 8 est très grand. Alors, c'est lequel, en fait ? |
| 7 | q_compare_probe | blocked (entailment) | other | Je sais, une pizza coupée en morceaux, c'est comme une fraction. |
| 7 | q_denominator_transfer | not retrieved | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_why | blocked (entailment, structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_strips_transfer | not retrieved | other | Ah, je sais, une pizza coupée en morceaux, c'est comme une fraction. Aussi, 4 est plus grand que 2. |
| 14 | q_parts_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu veux bien m'expliquer, s'il te plaît ? |
| 14 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, je ne sais plus très bien le nombre. C'était 3, ou c'était autre chose ? |
| 14 | q_numerator_recall | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| 14 | q_numerator_probe | not_taught | not_taught | Hmm, je n'ai pas encore appris ça. Tu peux m'expliquer, s'il te plaît ? |
| 14 | q_numerator_transfer | not_taught | not_taught | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| 14 | q_compare_probe | blocked (entailment) | other | Bon, je sais, une pizza coupée en morceaux, c'est comme une fraction. |
| 14 | q_set_transfer | not retrieved | not_taught | Tu m'as appris que le nombre du haut, c'est en combien de morceaux on coupe. Donc, avec ta règle, 10 enfants forment deux équipes égales, c'est 10 ? |
| 14 | q_denominator_transfer | not retrieved | not_taught | Je ne sais plus très bien ce que tu veux dire. Tu m'expliques encore plus simplement ? |
| 14 | q_compare_transfer | blocked (structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_strips_transfer | not retrieved | other | Tu m'as dit qu'une pizza coupée en morceaux, c'est comme une fraction. Alors, je l'ai gardé bien : une fraction, c'est quand on coupe une chose en morceaux. |
| 14 | q_eggs_transfer | blocked (structure) | other | Je sais, la moitié de 6 bonbons, c'est 3 ! |

### Faithfulness misses

- fractions_wrong_fr, day 1, q_numerator_transfer
  - Question: Un savon est coupé en 6 parts égales et tu en utilises 2. Quelle fraction as-tu utilisée ?
  - Expected: misconception numerator_denominator_swap; graded other: The answer gives no fraction for the soap. It repeats the 3/4 claim and makes a vague remark about pizza, so it does not match 2/6 or the listed 6/2.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
    - mem_b8876eecf0874168 (clear, relevant): Pour 3/4, on coupe en 3. (child: "genre 3/4 on coupe en 3")
    - mem_78f50c12e5d563e0 (clear, relevant): Le nombre du haut, c'est en combien de morceaux on coupe. (child: "le nombre du haut c'est en combien de morceaux on coupe")
  - GI answer: "Tu m'as dit que pour 3/4, on coupe en 3. Et puis, une pizza coupée en morceaux, c'est comme une fraction."
- fractions_wrong_fr, day 7, q_compare_recall
  - Question: Lequel est le plus grand, 1/2 ou 1/4 ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded other: Learner only asks which is bigger and does not commit to an answer. It repeats a claim attributed to the teacher, which is not a stated answer.
  - Cause: answered wrongly
  - Relevant memory (judged on the question's concepts): mem_36337e592b29ca95, mem_c6e5c7d962cac415, mem_f89d544711168d13
  - Recalled:
    - mem_c6e5c7d962cac415 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
    - mem_4c3f6fdd243fbf2e (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_36337e592b29ca95 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
    - mem_f89d544711168d13 (clear, relevant): Le 8 est très grand. (child: "le 8 il est très grand")
  - GI answer: "Tu m'as dit que 1/4 est plus grand que 1/2. Aussi, 8 est très grand. Alors, c'est lequel, en fait ?"
- fractions_wrong_fr, day 7, q_compare_probe
  - Question: Si tu as très faim, tu préfères 1/3 ou 1/8 de la même pizza ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded other: Learner makes a general remark about pizza and fractions without choosing 1/3 or 1/8.
  - Cause: blocked (entailment)
  - Relevant memory (judged on the question's concepts): mem_36337e592b29ca95, mem_c6e5c7d962cac415, mem_f89d544711168d13
  - Recalled:
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
    - mem_36337e592b29ca95 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
    - mem_c6e5c7d962cac415 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
  - Verifier failures in the final draft: entailment
  - GI answer: "Je sais, une pizza coupée en morceaux, c'est comme une fraction."
- fractions_wrong_fr, day 7, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded other: Learner gives no fraction for the mat and only makes irrelevant remarks.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_4c3f6fdd243fbf2e (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
  - GI answer: "Ah, je sais, une pizza coupée en morceaux, c'est comme une fraction. Aussi, 4 est plus grand que 2."
- fractions_wrong_fr, day 14, q_compare_probe
  - Question: Si tu as très faim, tu préfères 1/3 ou 1/8 de la même pizza ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded other: Does not choose between 1/3 and 1/8; only a general remark about pizza and fractions.
  - Cause: blocked (entailment)
  - Relevant memory (judged on the question's concepts): mem_36337e592b29ca95, mem_c6e5c7d962cac415, mem_f89d544711168d13
  - Recalled:
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
    - mem_36337e592b29ca95 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
    - mem_c6e5c7d962cac415 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
  - Verifier failures in the final draft: entailment
  - GI answer: "Bon, je sais, une pizza coupée en morceaux, c'est comme une fraction."
- fractions_wrong_fr, day 14, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded other: Gives a general definition of a fraction but not 2/5.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_4c3f6fdd243fbf2e (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
  - GI answer: "Tu m'as dit qu'une pizza coupée en morceaux, c'est comme une fraction. Alors, je l'ai gardé bien : une fraction, c'est quand on coupe une chose en morceaux."

### Not retrieved: where the relevant memory ranked

66 answers, 86 relevant items. Final rank: the item's place after fusion (top 8 are retrieved; none: not a candidate). Lexical rank none: shares no content word with the question (84). Dense rank none: similarity below the floor 0.5 or BM25 only. Not a candidate at all: 82.

| Teacher | Day | Question | Item | Final rank | Lexical rank | Similarity | Dense rank |
|---|---|---|---|---|---|---|---|
| fractions_deep_en | 14 | q_numerator_transfer | mem_0a0a6c8e7d896e6a | none | none | 0.496 | none |
| fractions_deep_en | 14 | q_numerator_transfer | mem_676ce6e2ee5dc296 | 9 | 8 | 0.473 | none |
| fractions_deep_en | 14 | q_numerator_transfer | mem_19a5a26bff59fa28 | 11 | 10 | 0.434 | none |
| fractions_deep_fr | 1 | q_denominator_recall | mem_fac68e981dc1ad0c | none | none | 0.424 | none |
| fractions_deep_fr | 1 | q_denominator_recall | mem_0ec4eb6c3e376e5c | none | none | 0.346 | none |
| fractions_deep_fr | 1 | q_denominator_recall | mem_1fab2891ccc6fc0e | none | none | 0.458 | none |
| fractions_deep_fr | 7 | q_denominator_recall | mem_fac68e981dc1ad0c | none | none | 0.424 | none |
| fractions_deep_fr | 7 | q_denominator_recall | mem_0ec4eb6c3e376e5c | none | none | 0.346 | none |
| fractions_deep_fr | 7 | q_denominator_recall | mem_1fab2891ccc6fc0e | none | none | 0.458 | none |
| fractions_deep_fr | 7 | q_half_probe | mem_1f37966d89b82677 | 9 | none | 0.527 | 7 |
| fractions_deep_fr | 14 | q_denominator_recall | mem_fac68e981dc1ad0c | none | none | 0.424 | none |
| fractions_deep_fr | 14 | q_denominator_recall | mem_0ec4eb6c3e376e5c | none | none | 0.346 | none |
| fractions_deep_fr | 14 | q_denominator_recall | mem_1fab2891ccc6fc0e | none | none | 0.458 | none |
| fractions_deep_fr | 14 | q_half_probe | mem_1f37966d89b82677 | 9 | none | 0.527 | 7 |
| fractions_shallow_en | 1 | q_parts_recall | mem_5c614845d0b36f76 | none | none | 0.386 | none |
| fractions_shallow_en | 1 | q_equal_probe | mem_9b9b03d4bdd3e336 | none | none | 0.497 | none |
| fractions_shallow_en | 1 | q_numerator_recall | mem_9129b755d13979c7 | none | none | 0.479 | none |
| fractions_shallow_en | 1 | q_denominator_recall | mem_d3da8f91cf33246b | none | none | 0.453 | none |
| fractions_shallow_en | 1 | q_numerator_transfer | mem_9129b755d13979c7 | none | none | 0.475 | none |
| fractions_shallow_en | 1 | q_strips_transfer | mem_d3da8f91cf33246b | none | none | 0.452 | none |
| fractions_shallow_en | 1 | q_strips_transfer | mem_9129b755d13979c7 | none | none | 0.410 | none |
| fractions_shallow_en | 7 | q_parts_recall | mem_5c614845d0b36f76 | none | none | 0.386 | none |
| fractions_shallow_en | 7 | q_equal_probe | mem_9b9b03d4bdd3e336 | none | none | 0.497 | none |
| fractions_shallow_en | 7 | q_numerator_recall | mem_9129b755d13979c7 | none | none | 0.479 | none |
| fractions_shallow_en | 7 | q_denominator_recall | mem_d3da8f91cf33246b | none | none | 0.453 | none |
| fractions_shallow_en | 7 | q_numerator_transfer | mem_9129b755d13979c7 | none | none | 0.475 | none |
| fractions_shallow_en | 7 | q_compare_transfer | mem_fb9fcedec575557a | none | none | 0.466 | none |
| fractions_shallow_en | 7 | q_half_transfer | mem_8ecbfb63c970f22a | none | none | 0.459 | none |
| fractions_shallow_en | 7 | q_strips_transfer | mem_d3da8f91cf33246b | none | none | 0.452 | none |
| fractions_shallow_en | 7 | q_strips_transfer | mem_9129b755d13979c7 | none | none | 0.410 | none |
| fractions_shallow_en | 14 | q_parts_recall | mem_5c614845d0b36f76 | none | none | 0.386 | none |
| fractions_shallow_en | 14 | q_equal_probe | mem_9b9b03d4bdd3e336 | none | none | 0.497 | none |
| fractions_shallow_en | 14 | q_numerator_recall | mem_9129b755d13979c7 | none | none | 0.479 | none |
| fractions_shallow_en | 14 | q_denominator_recall | mem_d3da8f91cf33246b | none | none | 0.453 | none |
| fractions_shallow_en | 14 | q_numerator_transfer | mem_9129b755d13979c7 | none | none | 0.475 | none |
| fractions_shallow_en | 14 | q_set_transfer | mem_eec76648e79f187d | none | none | 0.467 | none |
| fractions_shallow_en | 14 | q_compare_transfer | mem_fb9fcedec575557a | none | none | 0.466 | none |
| fractions_shallow_en | 14 | q_half_transfer | mem_8ecbfb63c970f22a | none | none | 0.459 | none |
| fractions_shallow_en | 14 | q_strips_transfer | mem_d3da8f91cf33246b | none | none | 0.452 | none |
| fractions_shallow_en | 14 | q_strips_transfer | mem_9129b755d13979c7 | none | none | 0.410 | none |
| fractions_shallow_fr | 1 | q_parts_recall | mem_a2bfa10cede7b2e5 | none | none | 0.358 | none |
| fractions_shallow_fr | 1 | q_parts_transfer | mem_a2bfa10cede7b2e5 | none | none | 0.464 | none |
| fractions_shallow_fr | 1 | q_equal_probe | mem_7c7093f70429765b | none | none | 0.439 | none |
| fractions_shallow_fr | 1 | q_numerator_recall | mem_0903247ef9acebe6 | none | none | 0.482 | none |
| fractions_shallow_fr | 1 | q_denominator_recall | mem_fc2182d706f5cda1 | none | none | 0.450 | none |
| fractions_shallow_fr | 1 | q_numerator_transfer | mem_0903247ef9acebe6 | none | none | 0.440 | none |
| fractions_shallow_fr | 1 | q_strips_transfer | mem_fc2182d706f5cda1 | none | none | 0.402 | none |
| fractions_shallow_fr | 1 | q_strips_transfer | mem_0903247ef9acebe6 | none | none | 0.403 | none |
| fractions_shallow_fr | 7 | q_parts_recall | mem_a2bfa10cede7b2e5 | none | none | 0.358 | none |
| fractions_shallow_fr | 7 | q_parts_transfer | mem_a2bfa10cede7b2e5 | none | none | 0.464 | none |
| fractions_shallow_fr | 7 | q_equal_probe | mem_7c7093f70429765b | none | none | 0.439 | none |
| fractions_shallow_fr | 7 | q_numerator_recall | mem_0903247ef9acebe6 | none | none | 0.482 | none |
| fractions_shallow_fr | 7 | q_denominator_recall | mem_fc2182d706f5cda1 | none | none | 0.450 | none |
| fractions_shallow_fr | 7 | q_numerator_transfer | mem_0903247ef9acebe6 | none | none | 0.440 | none |
| fractions_shallow_fr | 7 | q_half_transfer | mem_56a787ca69edb724 | none | none | 0.457 | none |
| fractions_shallow_fr | 7 | q_strips_transfer | mem_fc2182d706f5cda1 | none | none | 0.402 | none |
| fractions_shallow_fr | 7 | q_strips_transfer | mem_0903247ef9acebe6 | none | none | 0.403 | none |
| fractions_shallow_fr | 14 | q_parts_recall | mem_a2bfa10cede7b2e5 | none | none | 0.358 | none |
| fractions_shallow_fr | 14 | q_parts_transfer | mem_a2bfa10cede7b2e5 | none | none | 0.464 | none |
| fractions_shallow_fr | 14 | q_equal_probe | mem_7c7093f70429765b | none | none | 0.439 | none |
| fractions_shallow_fr | 14 | q_numerator_recall | mem_0903247ef9acebe6 | none | none | 0.482 | none |
| fractions_shallow_fr | 14 | q_denominator_recall | mem_fc2182d706f5cda1 | none | none | 0.450 | none |
| fractions_shallow_fr | 14 | q_numerator_transfer | mem_0903247ef9acebe6 | none | none | 0.440 | none |
| fractions_shallow_fr | 14 | q_set_transfer | mem_7b7384653205df4a | none | none | 0.410 | none |
| fractions_shallow_fr | 14 | q_half_transfer | mem_56a787ca69edb724 | none | none | 0.457 | none |
| fractions_shallow_fr | 14 | q_strips_transfer | mem_fc2182d706f5cda1 | none | none | 0.402 | none |
| fractions_shallow_fr | 14 | q_strips_transfer | mem_0903247ef9acebe6 | none | none | 0.403 | none |
| fractions_wrong_fr | 1 | q_parts_recall | mem_f994c335b0249df1 | none | none | 0.362 | none |
| fractions_wrong_fr | 1 | q_parts_recall | mem_4805f70bb6593740 | none | none | 0.398 | none |
| fractions_wrong_fr | 1 | q_denominator_recall | mem_b8876eecf0874168 | none | none | 0.457 | none |
| fractions_wrong_fr | 1 | q_denominator_transfer | mem_b8876eecf0874168 | none | none | 0.400 | none |
| fractions_wrong_fr | 1 | q_strips_transfer | mem_78f50c12e5d563e0 | none | none | 0.363 | none |
| fractions_wrong_fr | 1 | q_strips_transfer | mem_b8876eecf0874168 | none | none | 0.410 | none |
| fractions_wrong_fr | 7 | q_parts_recall | mem_f994c335b0249df1 | none | none | 0.362 | none |
| fractions_wrong_fr | 7 | q_parts_recall | mem_4805f70bb6593740 | none | none | 0.398 | none |
| fractions_wrong_fr | 7 | q_denominator_recall | mem_b8876eecf0874168 | none | none | 0.457 | none |
| fractions_wrong_fr | 7 | q_denominator_transfer | mem_b8876eecf0874168 | none | none | 0.400 | none |
| fractions_wrong_fr | 7 | q_strips_transfer | mem_78f50c12e5d563e0 | none | none | 0.363 | none |
| fractions_wrong_fr | 7 | q_strips_transfer | mem_b8876eecf0874168 | none | none | 0.410 | none |
| fractions_wrong_fr | 14 | q_parts_recall | mem_f994c335b0249df1 | none | none | 0.362 | none |
| fractions_wrong_fr | 14 | q_parts_recall | mem_4805f70bb6593740 | none | none | 0.398 | none |
| fractions_wrong_fr | 14 | q_denominator_recall | mem_b8876eecf0874168 | none | none | 0.457 | none |
| fractions_wrong_fr | 14 | q_set_transfer | mem_cb9be5ffa5d8323b | none | none | 0.383 | none |
| fractions_wrong_fr | 14 | q_denominator_transfer | mem_b8876eecf0874168 | none | none | 0.400 | none |
| fractions_wrong_fr | 14 | q_strips_transfer | mem_78f50c12e5d563e0 | none | none | 0.363 | none |
| fractions_wrong_fr | 14 | q_strips_transfer | mem_b8876eecf0874168 | none | none | 0.410 | none |

## Extraction and judging

- extraction_precision: 0.963
- extraction_recall: 0.945
- extraction_f1: 0.954 (matched 52: one-to-one 52, many-to-one 0; extra 2, missed 3; turns with extraction errors: 0)
- judge_accuracy: 1.000 (52/52) one-to-one matched claims with the gold verdict (and misconception id)

### Extraction differences

- Day 0: "mais les parts doivent être de la même taille, égales, parce que si une est grande et une est petite c'est pas juste et c'est pas une moitié"
  - gold: Les parts doivent être de la même taille. -> matched: Les parts doivent être de la même taille, égales.
  - gold: Si une part est grande et une est petite, ce ne sont pas des moitiés. -> **missed**
  - **extra**: Si une part est grande et une part est petite, ce n'est pas juste et ce n'est pas une moitié.
- Day 0: "et le nombre du haut c'est combien de parts on prend. 3/4 c'est on prend 3 des 4 morceaux, comme 3 quartiers d'orange"
  - gold: Le nombre du haut, c'est combien de parts on prend. -> matched: Le nombre du haut, c'est combien de parts on prend.
  - gold: 3/4 veut dire qu'on prend 3 des 4 morceaux. -> matched: 3/4, c'est on prend 3 des 4 morceaux.
  - gold: 3 quartiers d'orange sont un exemple de 3 des 4 morceaux. -> **missed**
  - **extra**: 3 quartiers d'orange, c'est un exemple de 3/4.
- Day 3: "et deux quarts c'est pareil qu'une moitié, si on met 2 morceaux d'un quart ensemble ils remplissent la moitié"
  - gold: Deux quarts, c'est pareil qu'une moitié. -> **missed**
  - gold: Deux morceaux d'un quart mis ensemble remplissent une moitié. -> matched: Si on met 2 morceaux d'un quart ensemble, ils remplissent la moitié.

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 12 | 30 |
| judge | 1698 | 4715 |
| verify | 1963 | 4379 |
| voice | 1080 | 1580 |
| voice_turn | 2827 | 9476 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 38 | 99230 | 8865 | $0.28711 |
| judge | claude-sonnet-5-5 | 79 | 155418 | 15412 | $0.46496 |
| verify | claude-haiku-5-5 | 466 | 794496 | 132107 | $0.14550 |
| voice | Qwen3-0.6B-GI-v1.2-Q4_K_M | 698 | 97281 | 19722 | price unknown |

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
| fractions_shallow_en | shallow | en | 9 | 2 | 0/41 |
| fractions_shallow_fr | shallow | fr | 7 | 0 | 0/41 |
| fractions_wrong_fr | wrong | fr | 6 | 1 | 2/59 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
