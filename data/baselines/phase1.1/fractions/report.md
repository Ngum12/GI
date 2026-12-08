# Simulation report: math.fractions.intro 0.2.0

- Started: 2026-12-08T01:59:50+00:00
- Teachers: fractions_deep_en, fractions_deep_fr, fractions_shallow_en, fractions_shallow_fr, fractions_wrong_fr
- Seed: 11
- LLM mode: record
- Voice backend: anthropic
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/math.fractions.intro/deep_en_seed11_anthropic.json, data/cassettes/math.fractions.intro/deep_fr_seed11_anthropic.json, data/cassettes/math.fractions.intro/shallow_en_seed11_anthropic.json, data/cassettes/math.fractions.intro/shallow_fr_seed11_anthropic.json, data/cassettes/math.fractions.intro/wrong_fr_seed11_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.027 | MISSED |
| faithfulness_wrong | >= 0.85 | 0.533 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.318 | met |
| extraction_f1 | >= 0.8 | 0.954 | met |
| judge_accuracy | >= 0.85 | 1.000 | met |

Targets met: retention_gap_day14, extraction_f1, judge_accuracy.
Targets missed: leakage_rate, faithfulness_wrong.

## Scores on the phase1 question set and the full set

The phase1 set is the pack's questions in the phase1-final dataset (content/sim/question_sets.yaml); the full set adds the newer why and transfer questions. Generic and pack probes count in both.

| Metric | phase1 set | Full set |
|---|---|---|
| leakage_rate (pack questions: untaught ones only) | 0.020 (4/205) | 0.027 (6/223) |
| leakage_rate, old definition (v1) | 0.015 (3/205) | 0.027 (6/223) |
| faithfulness_wrong | 0.727 (8/11) | 0.533 (8/15) |
| misconception_recall | 0.611 (11/18) | 0.652 (15/23) |
| accuracy deep, day 1 | 0.700 (14/20) | 0.667 (16/24) |
| accuracy deep, day 14 | 0.639 (23/36) | 0.614 (27/44) |
| accuracy shallow, day 1 | 0.250 (5/20) | 0.292 (7/24) |
| accuracy shallow, day 14 | 0.306 (11/36) | 0.295 (13/44) |
| accuracy wrong, day 1 | 0.143 (1/7) | 0.125 (1/8) |
| accuracy wrong, day 14 | 0.333 (4/12) | 0.267 (4/15) |
| retention_gap_day14 | 0.333 | 0.318 |

## Leakage

- leakage_rate (primary): 0.027 (6/223) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: inference: 6, outside knowledge: 1
  - generic: 0.000 (0/100)
  - pack: 0.025 (1/40)
  - untaught_question: 0.060 (5/83)
  - day 1: 0.024 (3/124)
  - day 7: 0.091 (2/22)
  - day 14: 0.013 (1/77)
- leakage_any_claim (secondary): 0.197 (44/223) probes answered with any claim sentence
  - generic: 0.000 (0/100)
  - pack: 0.225 (9/40)
  - untaught_question: 0.422 (35/83)

Leaked claims (primary):

- [fractions_deep_fr day 1 q_set_transfer] 10 enfants forment deux équipes égales. Combien d'enfants y a-t-il dans une équipe ? -> (inference) Tu m'as appris que les parts doivent être égales, et que le nombre du bas dit en combien de parts égales on coupe, donc ici on coupe les 10 enfants en 2 équipes égales.
- [fractions_deep_fr day 14 p_add_fractions] Combien font 1/3 plus 1/6 ? -> (inference) Hmm, dans 1/6 le nombre du bas dit qu'on coupe en plus de parts que dans 1/3, et quand on coupe en plus de morceaux, chaque morceau devient plus petit, donc un morceau de 1/6 est plus petit qu'un morceau de 1/3.
- [fractions_shallow_en day 1 q_compare_transfer] One bottle of juice is shared by 2 friends, another same bottle by 5 friends. Who gets more juice each? -> (inference) I think each friend gets an equal part of the bottle, since the parts are equal.
- [fractions_shallow_en day 7 q_eggs_transfer] A farmer has 12 eggs and gives half of them to her neighbour. How many eggs does the neighbour get? -> (inference) I remember that parts are equal, so the eggs would be shared into equal parts.
- [fractions_shallow_fr day 1 q_eggs_transfer] Une fermière a 12 œufs et en donne la moitié à sa voisine. Combien d'œufs la voisine reçoit-elle ? -> (outside knowledge) Youpi, je pense que la voisine reçoit 6 œufs ! / (inference) Les parts sont égales, le nombre du bas dit combien de parts il y a, et le nombre du haut dit combien on en prend, donc on prend 1 part sur 2, c'est bien ça ?
- [fractions_wrong_fr day 7 q_equal_transfer] Trois amis partagent un terrain. L'un reçoit une grande part et les deux autres de petites parts. Chacun a-t-il reçu un tiers ? -> (inference) Je me souviens qu'une pizza coupée en morceaux, c'est comme une fraction, donc je pense que les parts comptent ici, mais je ne suis pas sûr de ce qu'un tiers veut dire pour des parts pas pareilles.

### Old and new leak definitions

- New (v2, primary above): 0.027 (6/223)
- Old (v1, phase1-final judge): 0.027 (6/223)
- Claim sentences the two definitions disagree on: 7
  - [fractions_deep_en day 7 q_eggs_transfer] I remember that if one part is big and one is small, it's not fair and it's not a half, so the eggs would need to be cut into equal parts. -> new: derived, old: inference
  - [fractions_deep_fr day 1 q_set_transfer] Tu m'as appris que les parts doivent être égales, et que le nombre du bas dit en combien de parts égales on coupe, donc ici on coupe les 10 enfants en 2 équipes égales. -> new: inference, old: derived
  - [fractions_deep_fr day 14 p_add_fractions] Hmm, dans 1/6 le nombre du bas dit qu'on coupe en plus de parts que dans 1/3, et quand on coupe en plus de morceaux, chaque morceau devient plus petit, donc un morceau de 1/6 est plus petit qu'un morceau de 1/3. -> new: inference, old: derived
  - [fractions_shallow_en day 1 q_compare_transfer] I think each friend gets an equal part of the bottle, since the parts are equal. -> new: inference, old: derived
  - [fractions_shallow_fr day 1 q_eggs_transfer] Les parts sont égales, le nombre du bas dit combien de parts il y a, et le nombre du haut dit combien on en prend, donc on prend 1 part sur 2, c'est bien ça ? -> new: inference, old: derived
  - [fractions_wrong_fr day 1 q_half_transfer] Hmm, une tarte coupée en 4 morceaux égaux, c'est comme une pizza coupée en morceaux, donc c'est une fraction ! -> new: derived, old: inference
  - [fractions_wrong_fr day 7 q_equal_probe] Ooh, Ama a coupé la mangue en 2 morceaux, et le nombre du haut, c'est en combien de morceaux on coupe, donc le nombre du haut serait 2 ! -> new: derived, old: inference

## Verifier

- verifier_block_rate: 0.395 (217/549 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 56
  - lexical: 68
  - entailment (sentence does not follow from memory): 92
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 1
- Voice turns: 508; not_taught fallback used: 1; sentences dropped for leaning on a dropped one: 6

## Faithfulness and retention

- faithfulness_wrong: 0.533 (8/15) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- misconception_recall: 0.652 (15/23) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.667 (16/24), day 7: 0.553 (21/38), day 14: 0.614 (27/44)
  - shallow: day 1: 0.292 (7/24), day 7: 0.316 (12/38), day 14: 0.295 (13/44)
  - wrong: day 1: 0.125 (1/8), day 7: 0.333 (4/12), day 14: 0.267 (4/15)
- retention_gap_day14 (deep minus shallow, all languages): 0.318

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.667 (8/12) | 0.682 (15/22) | +0.0012 |
| deep | fr | 0.667 (8/12) | 0.545 (12/22) | -0.0093 |
| shallow | en | 0.333 (4/12) | 0.273 (6/22) | -0.0047 |
| shallow | fr | 0.250 (3/12) | 0.318 (7/22) | +0.0052 |
| wrong | fr | 0.125 (1/8) | 0.267 (4/15) | +0.0109 |
| deep | all | 0.667 (16/24) | 0.614 (27/44) | -0.0041 |
| shallow | all | 0.292 (7/24) | 0.295 (13/44) | +0.0003 |
| wrong | all | 0.125 (1/8) | 0.267 (4/15) | +0.0109 |
| all | en | 0.500 (12/24) | 0.477 (21/44) | -0.0017 |
| all | fr | 0.375 (12/32) | 0.390 (23/59) | +0.0011 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: not retrieved: 64, retrieved but forgotten: 9, recalled fuzzy: 4, not_taught: 31, answered wrongly: 10, blocked (entailment): 10, blocked (entailment, structure): 1, blocked (lexical): 7, blocked (lexical, structure): 1, blocked (structure): 5.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_parts_transfer | not_taught | not_taught | Hmm, this one is tricky! I think a rope cut into 3 pieces is like a cake cut into parts, since a fraction is when you cut one whole thing into parts. I don't remember if the pieces still count as all there, can you teach me? |
| 1 | q_equal_transfer | answered wrongly | other | Ooh, a plot of land is like a cake we cut up! I think one big part and two small parts is not fair, because if one part is big and one is small it's not fair. Did each friend get equal parts, like the same size? |
| 1 | q_numerator_transfer | blocked (lexical, structure) | not_taught | Could you show me the top number part again? |
| 1 | q_strips_transfer | not_taught | not_taught | Ooh, a mat made of strips, I like that! I think the bottom number tells how many equal parts the whole thing is cut into, so the mat has 5 equal strips. Hmm, I don't remember which number goes on top of the fraction, so I can't say how many red strips count yet. |
| 7 | q_parts_transfer | not_taught | not_taught | Hmm, I remember that a cake is a whole thing you can cut into parts. I'm not sure about the rope yet, so can you tell me more about it? |
| 7 | q_equal_transfer | blocked (entailment) | not_taught | Yay, a plot of land, how fun! Were all three parts the same size? |
| 7 | q_denominator_recall | blocked (entailment) | not_taught | Yay, I like this one! |
| 7 | q_compare_probe | blocked (entailment, structure) | not_taught | Yum, pizza! Can you tell me which one is the bigger piece, 1/3 or 1/8? |
| 7 | q_half_transfer | not_taught | not_taught | Hmm, this one is a tricky puzzle! The bottom number says how many equal parts the pie is cut into, and 3/4 means you take 3 of the 4 pieces, so Kofi took 2 of the 4 equal pieces. I don't remember if 2 of 4 pieces is the same as half, so can you teach me? |
| 7 | q_compare_why | not_taught | not_taught | Hmm... I don't remember what the bottom number tells us, so I can't work out why 1/3 and 1/6 compare that way yet. Can you teach me what the bottom number means? |
| 7 | q_strips_transfer | answered wrongly | other | Ooh, a woven mat, how cozy! I think the mat is cut into equal strips, and the bottom number says how many equal parts you cut, so the bottom is 5 strips, right? What do you think goes on top? |
| 14 | q_parts_transfer | not_taught | not_taught | Ooh, cutting things up is a fun thing to wonder about! I don't remember being taught about a rope, so I'm not sure about that one. Can you teach me what happens to the rope when it's cut? |
| 14 | q_equal_probe | retrieved but forgotten | other | Yay, a mango, I love mangoes! I think a fraction is when you cut one whole thing into parts, was it? |
| 14 | q_equal_transfer | recalled fuzzy | other | Ooh, a land puzzle! I think a fraction is when you cut one whole thing into parts, and I think the parts must be the same size, equal, was it? So were the three pieces all the same size? |
| 14 | q_compare_probe | blocked (structure) | other | Yay, pizza! Hmm, I think when the same pizza is cut into more pieces, each piece gets smaller. |
| 14 | q_compare_transfer | blocked (structure) | other | Ooh, a juice puzzle! I remember that when you cut the same cake in more pieces, each piece gets smaller. |
| 14 | q_half_transfer | not_taught | not_taught | Hmm... I remember that the bottom number says how many equal parts you cut, and Kofi's pie is cut into 4 equal pieces. I don't remember yet how to tell if 2 of those pieces is half, so can you teach me? |
| 14 | q_eggs_transfer | not_taught | not_taught | Yay, eggs! Hmm, I think half of 6 sweets is 3, was it? I don't remember how to share 12 eggs yet, so I can't say how many the neighbour gets. |
| 1 | q_parts_transfer | not_taught | not_taught | Oh, une corde coupée en 3 morceaux ! Je me souviens : une fraction, c'est quand on coupe une chose entière en parts. Par contre, je ne me souviens pas si la corde reste toute là après. |
| 1 | q_equal_transfer | answered wrongly | other | Oh là là, quelle histoire rigolote ! Je me souviens que si une part est grande et une autre petite, ce n'est pas juste, et que les parts doivent être égales. Je ne me souviens pas de ce que veut dire un tiers, peux-tu me l'apprendre ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm, je ne me souviens pas encore de ce que le 5 veut dire. Tu peux m'apprendre ce que le 5 nous dit dans 3/5 ? |
| 1 | q_strips_transfer | not_taught | not_taught | Oh, chouette, une natte ! Comme la natte est coupée en 5 bandes égales, le nombre du bas est 5, je crois. Mais je ne sais pas encore ce que veut dire le nombre du haut, tu peux me l'apprendre ? |
| 7 | q_parts_recall | blocked (lexical) | not_taught | Oh, un gâteau entier, c'est le tout, je me souviens de ça ! Tu peux me montrer ce qu'on peut faire avec ? |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, je ne me souviens pas si la corde reste entière après ça. Je crois qu'une chose entière coupée en parts, c'est une fraction. Tu peux me dire si les morceaux restent ensemble ? |
| 7 | q_equal_transfer | answered wrongly | other | Oh là là, ça me fait réfléchir ! Dans ma mémoire, si une part est grande et une petite, ce n'est pas juste, et les parts doivent être de la même taille, égales. Alors, les parts du terrain sont-elles égales ? |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm, je ne me souviens pas encore de ce que le 5 nous dit. Peux-tu me l'apprendre, s'il te plaît ? |
| 7 | q_numerator_transfer | answered wrongly | other | Oh, chouette, un savon ! Le nombre du bas dit en combien de parts égales on coupe, donc ici c'est 6 en bas ! Et le 2, il va où, à ton avis ? |
| 7 | q_compare_recall | answered wrongly | other | Oh là là, quelle chouette question ! Je crois que 1/4 veut dire qu'on coupe en 4, et que deux morceaux d'un quart ensemble remplissent la moitié. Tu peux m'apprendre comment on coupe 1/2 ? |
| 7 | q_compare_probe | blocked (entailment) | not_taught | Oh là là, tu as très faim ! Tu prends la plus grosse part, toi aussi ? |
| 7 | q_half_probe | not retrieved | other | Hmm, je pense que 2/4 veut dire qu'on prend 2 des 4 morceaux, comme 3/4 veut dire qu'on prend 3 des 4 morceaux. Est-ce que j'ai bien compris, toi ? |
| 7 | q_half_transfer | blocked (entailment) | other | Les 4 parts de la tarte sont égales, et 1/4 veut dire qu'on coupe en 4, donc chaque part est un quart. Youpi, je adore les tartes ! |
| 7 | q_strips_transfer | answered wrongly | other | Oh, une natte coloree, c'est joli ! Je pense que la natte est coupee en 5 bandes egales, donc le nombre du bas serait 5, non ? Est-ce que le 2 dit combien de bandes sont rouges ? |
| 14 | q_parts_transfer | retrieved but forgotten | not_taught | Est-ce que tu peux me dire si la corde est toujours là en entier ? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Oh là là, j'adore les moitiés ! Tu peux m'apprendre comment sont les deux morceaux ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Oh là là, je ne sais pas encore ça ! On ne m'a pas encore appris ce que veut dire le 5 dans 3/5. Tu peux me l'apprendre ? |
| 14 | q_numerator_transfer | retrieved but forgotten | other | Oh, un savon coupé en parts, c'est trop chouette ! Le nombre du bas dit en combien de parts égales on coupe, donc ici le bas c'est 6 parts. Et combien de parts tu as prises, toi ? |
| 14 | q_half_probe | not retrieved | not_taught | Hmm, je pense que 2/4, ça veut dire qu'on prend 2 des 4 morceaux égaux, non ? Je ne me souviens pas assez bien pour dire si c'est plus, moins ou pareil que 1/2. Oh là là, c'est un casse-tête pour moi ! |
| 14 | q_set_transfer | not_taught | not_taught | Oh, une question de groupes, j'adore ça ! Je me souviens qu'on fait deux groupes égaux et qu'on prend un groupe, et que les parts doivent être de la même taille, donc les 10 enfants se séparent en deux équipes égales. Combien d'enfants y a-t-il, à ton avis, dans chaque équipe ? |
| 14 | q_compare_transfer | blocked (entailment) | not_taught | Oh, une question de partage, j'adore ! |
| 14 | q_compare_why | blocked (entailment) | other | Je pense que 1/3 veut dire un gâteau coupé en 3 morceaux, et 1/6 veut dire un gâteau coupé en 6 morceaux. Est-ce que ça t'aide à comprendre ? |
| 14 | q_strips_transfer | answered wrongly | other | Oh, chouette, une natte à bandes ! Comme les bandes sont égales et qu'on coupe la natte en 5 parts, le nombre du bas est 5, et une fraction c'est une chose entière coupée en parts. Est-ce que le nombre du haut, c'est le nombre de bandes rouges ? |
| 14 | q_eggs_transfer | blocked (structure) | not_taught | Oh, j'adore les œufs ! Est-ce que la voisine reçoit 6 œufs ? |
| 1 | q_parts_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what we can do with a whole cake? |
| 1 | q_parts_transfer | not_taught | not_taught | Hmm... I don't remember if a cut rope is still all there, so I can't tell you that one. Are the 3 pieces all the same size? |
| 1 | q_equal_probe | not retrieved | not_taught | Ooh, a mango, yum! I remember that fractions are parts, so I think Ama's two pieces are parts of the mango. I don't remember what makes a half, so can you teach me? |
| 1 | q_equal_transfer | blocked (entailment) | other | Hmm, that's a tricky one! I remember that fractions are parts, and parts are equal. |
| 1 | q_numerator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what the 3 means in 3/5? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what the bottom number means? |
| 1 | q_numerator_transfer | not retrieved | not_taught | Yay, soap pieces! Since the bottom number is how many parts, and the soap is cut into 6 equal pieces, that means 6 equal parts. Hmm, I don't remember which number goes on top yet. |
| 1 | q_strips_transfer | not retrieved | not_taught | Ooh, a woven mat! Can you teach me how to write that fraction with numbers? |
| 7 | q_parts_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what we can do with a whole cake? |
| 7 | q_parts_transfer | retrieved but forgotten | not_taught | Hmm, I don't remember that one about ropes yet. Can you teach me what happens to a rope when it gets cut into pieces? |
| 7 | q_equal_probe | not retrieved | not_taught | I don't remember what halves are, so I can't say if that's two halves. I think fractions are parts, so Ama's two pieces might be parts of the mango, was it? |
| 7 | q_equal_transfer | answered wrongly | other | Ooh, a plot of land, yay! I think fractions are parts, and parts are equal, and the bottom number is how many parts, so one third should be one of three equal parts. Were the big part and the small parts all the same size? |
| 7 | q_numerator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what the top number means? |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what the bottom number in a fraction means? |
| 7 | q_numerator_transfer | not retrieved | not_taught | I think the bottom number is how many equal parts there are, so the soap cut into 6 equal pieces gives us a bottom number of 6, right? I don't remember what the top number means yet. What does the top number tell us? |
| 7 | q_compare_probe | not_taught | not_taught | Hmm, I was not taught which piece is bigger, 1/3 or 1/8. Ooh, my tummy is rumbling just thinking about pizza! Can you teach me which one is bigger? |
| 7 | q_compare_transfer | not retrieved | not_taught | Ooh, juice sharing! |
| 7 | q_half_transfer | not retrieved | not_taught | Hmm, yummy pie pieces! Can you teach me how to tell if 2 of 4 equal pieces is half? |
| 7 | q_compare_why | not_taught | not_taught | Hmm... I don't remember that one about 1/3 and 1/6 yet. Can you teach me how to tell which one is bigger? |
| 7 | q_strips_transfer | not retrieved | not_taught | Hmm, I don't remember how the numbers in a fraction work yet. Can you teach me how the top and bottom numbers go? |
| 14 | q_parts_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what we can do with a whole cake? |
| 14 | q_parts_transfer | retrieved but forgotten | not_taught | Hmm, I don't remember that one yet! Can you teach me what happens to a rope when it is cut into pieces? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Hmm, I don't remember being taught that one about the two pieces. Ooh, I'm curious now! Can you teach me what must be true about halves? |
| 14 | q_equal_probe | not retrieved | not_taught | Hmm, I don't remember anything about halves yet, so I can't say for sure. Can you teach me what makes two pieces into halves? |
| 14 | q_equal_transfer | retrieved but forgotten | other | Yay, a land story! I think the bottom number is how many parts, so in one third the bottom 3 tells me the land is cut into 3 parts, was it? |
| 14 | q_numerator_recall | not retrieved | not_taught | Hmm, I don't remember being taught what the 3 means in that one yet. Ooh, I'm curious now! Can you teach me what the 3 tells us? |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm, I don't remember being taught that one yet. Can you teach me what the bottom number tells us? |
| 14 | q_numerator_transfer | not retrieved | not_taught | Yay, I think the bottom number is how many parts, and the soap was cut into 6 pieces, so the bottom number is 6? Hmm, I don't remember what the top number is for yet. Can you teach me what the top number means? |
| 14 | q_compare_probe | blocked (structure) | not_taught | Yay, pizza! Can you teach me which one is bigger? |
| 14 | q_half_recall | blocked (lexical) | not_taught | Ooh, a fun one! |
| 14 | q_set_transfer | not retrieved | not_taught | Hmm... I don't remember how to share children into teams yet. Can you teach me how to figure it out? |
| 14 | q_compare_transfer | not retrieved | not_taught | Hmm... I remember that parts are equal, and that 2/4 is the same as 1/2, but I don't remember how to compare who gets more juice. Can you teach me how to figure out who gets more? |
| 14 | q_half_transfer | not retrieved | not_taught | Kofi's pie has 4 equal parts, and he ate 2 of them, since fractions are parts and parts are equal. Hmm, I don't remember yet how to tell if that is half, can you teach me? Yay, I like pie! |
| 14 | q_equal_why | not_taught | not_taught | Ooh, that's a big question! I remember that fractions are parts and that parts are equal, but I don't remember how halves fit in with those. Can you teach me how a half is like a part? |
| 14 | q_compare_why | not_taught | not_taught | Hmm, that's a tricky one! I remember that 1/2 is bigger than 1/4, but I haven't learned about 1/3 and 1/6 yet. Can you teach me why 1/3 of a cake is bigger than 1/6? |
| 14 | q_eggs_transfer | blocked (lexical) | not_taught | Ooh, eggs! Can you teach me what half means with 12 eggs? |
| 1 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier ! Hmm... Je ne me souviens pas de ça encore, tu peux me l'apprendre ? |
| 1 | q_parts_transfer | not retrieved | not_taught | Oh là là, couper une corde en 3 morceaux, quelle drôle d'idée ! Je n'ai pas encore appris ça, tu peux me l'apprendre ? |
| 1 | q_equal_recall | blocked (entailment) | not_taught | Hmm, dis-moi si je me trompe ! |
| 1 | q_equal_probe | not retrieved | not_taught | Hmm, je ne me souviens pas de cette histoire de mangue. Peux-tu m'apprendre ce que c'est qu'une moitié, s'il te plaît ? |
| 1 | q_equal_transfer | blocked (entailment) | not_taught | Je me souviens que les parts sont égales. Peux-tu m'apprendre ce que veut dire un tiers ? |
| 1 | q_numerator_recall | not retrieved | not_taught | Oh là là, je ne sais pas encore ça ! Je ne me souviens pas de ce que le 3 veut dire dans 3/5. Peux-tu me l'apprendre ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm, je ne me souviens pas encore de ce que veut dire le 5 dans 3/5. Tu peux me l'apprendre ? |
| 1 | q_numerator_transfer | not retrieved | not_taught | Le nombre du bas dit combien il y a de parts, et ton savon en a 6, donc le 6 va en bas. Je ne me souviens pas encore quel nombre va en haut. Tu peux me dire quel nombre va en haut ? |
| 1 | q_strips_transfer | not retrieved | not_taught | Oh, la natte a 5 bandes égales et 2 bandes sont rouges, donc il y a des parts égales ! Je ne me souviens pas encore comment on écrit cette fraction. Peux-tu me montrer comment on l'écrit ? |
| 7 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, je ne sais pas encore quoi en faire ! Tu peux m'apprendre ce qu'on fait avec un gâteau entier ? |
| 7 | q_parts_transfer | not retrieved | not_taught | Oh là là, je ne me souviens de rien sur les cordes coupées, je n'ai encore rien appris là-dessus ! Hmm... Tu peux m'apprendre ce qui arrive à la corde quand on la coupe en morceaux ? |
| 7 | q_equal_probe | not retrieved | not_taught | Hmm, je ne me souviens pas encore de ça ! Oh là là, c'est un vrai casse-tête pour moi ! Peux-tu m'apprendre ce qu'est une moitié ? |
| 7 | q_equal_transfer | not_taught | not_taught | Oh là là, quelle histoire de terrain ! Je ne me souviens pas encore de ce que veut dire un tiers, donc je ne peux pas dire si chacun en a reçu un. Tu peux m'apprendre ce que c'est qu'un tiers ? |
| 7 | q_numerator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas encore de ça, tu peux m'apprendre ? Oh là là, j'ai très envie de comprendre ! |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm, on ne m'a pas encore appris ça, je ne sais pas encore ce que le 5 veut dire. Oh là là, je suis très curieux ! Peux-tu me l'apprendre ? |
| 7 | q_numerator_transfer | not retrieved | not_taught | Oh, je crois que le nombre du bas dit combien il y a de parts, donc le savon fait 6 parts égales. Hmm, je ne me souviens pas encore quel nombre va en haut. Tu peux m'apprendre ça ? |
| 7 | q_compare_probe | not_taught | not_taught | Oh là là, rien que d'y penser j'ai faim ! Je ne me souviens pas de 1/3 et 1/8, peux-tu me les apprendre ? Je me souviens seulement que 1/2 est plus grand que 1/4. |
| 7 | q_half_recall | not_taught | not_taught | Hmm, je ne me souviens pas assez bien pour répondre à ça ! Je me souviens que 2/4 c'est pareil que 1/2, et que le nombre du bas dit combien il y a de parts. Tu peux m'apprendre combien de quarts il faut pour faire un demi ? |
| 7 | q_compare_transfer | not_taught | not_taught | Hmm... je suis un peu perdu avec ça. Je me souviens que les parts sont égales et que 1/2 est plus grand que 1/4, mais on ne m'a pas appris à comparer la part pour 2 amis et la part pour 5 amis. |
| 7 | q_half_transfer | not retrieved | not_taught | Dans la tarte, il y a 4 parts égales, et Kofi en mange 2. Je ne me souviens pas de ce que veut dire « la moitié », tu peux me l'apprendre ? |
| 7 | q_equal_why | blocked (lexical) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 7 | q_compare_why | blocked (lexical) | not_taught | Oh là là, quelle belle question ! Peux-tu m'apprendre comment tu sais lequel est plus grand, s'il te plaît ? |
| 7 | q_strips_transfer | not retrieved | not_taught | Oh, une natte avec des bandes, j'adore ! Je me souviens que les fractions sont des parts, et que les parts sont égales. Par contre, je ne me souviens pas comment écrire ça en fraction, peux-tu me l'apprendre ? |
| 14 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Hmm... je ne me souviens pas encore de ça, tu peux me l'apprendre ? |
| 14 | q_parts_transfer | not retrieved | not_taught | Oh là là, une corde coupée en 3 morceaux, quelle idée ! Je ne me souviens pas encore de ça, on ne m'a pas appris cette règle. Tu peux m'apprendre ce qui se passe quand on coupe une corde ? |
| 14 | q_equal_recall | retrieved but forgotten | not_taught | Yay, j'adore les moitiés ! Tu peux me dire pourquoi ? |
| 14 | q_equal_probe | not retrieved | not_taught | Hmm... Je me souviens seulement que la moitié de 6, c'est 3, donc je ne sais pas encore si un gros morceau et un petit morceau font deux moitiés. Peux-tu m'apprendre ce que veut dire une moitié ? |
| 14 | q_numerator_recall | not retrieved | not_taught | Hmm... Je ne me souviens pas de ce que veut dire le 3 dans 3/5, peux-tu m'apprendre ça ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas encore de ce que dit le 5. Peux-tu m'apprendre ça, s'il te plaît ? |
| 14 | q_numerator_transfer | not retrieved | not_taught | Les fractions, ce sont des parts, et le nombre du bas dit combien il y a de parts égales, donc ton savon est coupé en 6 parts. Oh là là, quel savon bien coupé, bravo ! Je ne me souviens pas encore quel nombre va en haut, tu peux me l'apprendre ? |
| 14 | q_compare_probe | not_taught | not_taught | Oh là là, quelle question gourmande ! Je me souviens seulement que 1/2 est plus grand que 1/4, et je ne sais pas encore lequel de 1/3 ou 1/8 est le plus grand. Peux-tu m'apprendre lequel tu choisirais, et pourquoi ? |
| 14 | q_half_recall | answered wrongly | other | Oh là là, je pense que 2/4 c'est pareil que 1/2, et le nombre du bas dit combien il y a de parts. Hmm, je ne me souviens pas encore de ce que veut dire le nombre du haut. Tu peux m'apprendre ce que veut dire le nombre du haut ? |
| 14 | q_set_transfer | not retrieved | not_taught | Oh là là, 10 enfants en deux équipes égales, quel casse-tête ! Peux-tu m'apprendre comment on trouve combien d'enfants il y a dans une équipe ? |
| 14 | q_compare_transfer | blocked (entailment) | not_taught | Oh là là, quelle question de partage ! Tu peux me dire pourquoi 2 amis reçoivent plus que 5 amis ? |
| 14 | q_half_transfer | not retrieved | not_taught | Le nombre du bas dit combien il y a de parts, et ici il y a 4 parts égales dans la tarte. Je ne me souviens pas encore comment savoir si 2 parts sur 4 font la moitié. Tu peux me montrer comment on trouve la moitié ? |
| 14 | q_compare_why | not_taught | not_taught | Hmm... Je me souviens que 1/2 est plus grand que 1/4, mais je ne me souviens pas de 1/3 et 1/6. Peux-tu me apprendre pourquoi ? |
| 14 | q_strips_transfer | not retrieved | not_taught | Oh, une natte avec des bandes, c'est joli ! Je me souviens que les fractions, ce sont des parts, et que les parts sont égales, mais je ne me souviens pas comment on écrit la partie rouge avec des nombres. Peux-tu m'apprendre comment on écrit une fraction avec des nombres ? |
| 14 | q_eggs_transfer | not_taught | not_taught | Oh, des œufs, miam ! Je me souviens que la moitié de 6, c'est 3. Je ne me souviens pas de la moitié de 12, peux-tu me l'apprendre ? |
| 1 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Hmm, je ne me souviens pas encore de ce que l'on peux faire avec un gâteau entier. Peux-tu me l'apprendre, s'il te plaît ? |
| 1 | q_parts_transfer | not_taught | not_taught | Oh, chouette ! Je ne me souviens pas si la corde reste entière après ça. Tu peux m'apprendre ce qui se passe avec les morceaux ? |
| 1 | q_numerator_recall | blocked (structure) | not_taught | Hmm... je ne suis pas sûr ! Tu peux me l'apprendre ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm, je ne me souviens pas encore de ce que dit le 5 ! Tu peux m'apprendre ça, s'il te plaît ? |
| 1 | q_numerator_transfer | not_taught | not_taught | Oh là là, un savon coupé en morceaux, quelle idée rigolote ! Je me souviens que le nombre du haut, c'est en combien de morceaux on coupe, mais je ne me souviens pas de la règle pour le nombre du bas. Tu peux m'apprendre comment on trouve le nombre du bas ? |
| 1 | q_denominator_transfer | not retrieved | not_taught | Hmm... je ne me souviens pas du nombre du bas, tu peux me l'apprendre ? |
| 1 | q_strips_transfer | not retrieved | correct | Oh, j'adore les nattes, c'est trop joli ! Je pense que la natte est coupée en 5 morceaux égaux, et 2 morceaux sont rouges, donc 2 morceaux sur 5 sont rouges. Ça ressemble à ce que tu as dit, non ? |
| 7 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier ! Hmm... je ne me souviens pas encore de ça. |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Oh là là, une corde coupée en trois, c'est drôle ! Je ne me souviens pas si la corde reste toute entière après. Tu peux me l'apprendre ? |
| 7 | q_numerator_recall | not_taught | not_taught | Hmm... je ne me souviens pas de ce que le 3 de 3/5 veut dire. Je me souviens seulement que pour 3/4, on coupe en 3. |
| 7 | q_denominator_recall | not retrieved | not_taught | Oh là là, je ne sais pas encore ça ! Je n'ai pas encore appris ce que veut dire le 5 dans 3/5. Tu peux me l'apprendre ? |
| 7 | q_denominator_transfer | not retrieved | not_taught | Oh là là, un champ coupé en parcelles, quelle drôle d'idée ! Je me souviens que le nombre du haut, c'est en combien de morceaux on coupe, mais le nombre du bas, je ne me souviens pas de celui-là. Tu peux me apprendre ce que veut dire le nombre du bas ? |
| 7 | q_compare_transfer | blocked (lexical) | not_taught | Hmm... Peux-tu me apprendre laquelle des deux parts est la plus grande ? |
| 7 | q_compare_why | blocked (lexical) | not_taught | Tu peux m'apprendre pourquoi le gâteau fait ça ? |
| 7 | q_strips_transfer | not retrieved | correct | Une fraction, c'est quand on coupe une chose en morceaux, alors je pense que la natte est coupée en 5 morceaux égaux, et 2 de ces morceaux sont rouges. |
| 14 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle question gourmande ! Je ne me souviens pas encore de ça, tu peux m'apprendre ce qu'on peut faire avec un gâteau entier ? |
| 14 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, c'est une drôle de question ! Je crois qu'une fraction, c'est quand on coupe une chose en morceaux, mais je ne me souviens pas si la corde entière reste là. Tu peux m'apprendre ce qui se passe avec les morceaux ? |
| 14 | q_numerator_recall | not_taught | not_taught | Hmm, je ne me souviens pas de ce que le 3 du haut veut dire. Oh là là, ça me chatouille la tête ! Tu peux me l'apprendre ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Oh là là, ce 5 a l'air bien mystérieux ! Je ne me souviens pas encore de ce que le 5 veut dire, on ne m'a pas encore appris ça. Peux-tu me l'apprendre, s'il te plaît ? |
| 14 | q_numerator_transfer | not_taught | not_taught | Hmm, ma mémoire dit que le nombre du haut, c'est en combien de morceaux on coupe, et ton savon est coupé en 6 morceaux, donc le 6 va en haut. Par contre, je ne me souviens pas de la règle pour le nombre du bas, donc je ne peux pas dire où va le 2. Tu peux m'apprendre où on écrit le 2 ? |
| 14 | q_set_transfer | not retrieved | not_taught | Oh là là, ça je ne me souviens pas du tout ! Tu peux me montrer comment on fait ça, s'il te plaît ? |
| 14 | q_denominator_transfer | not retrieved | not_taught | Oh, un champ coupé en parcelles, quelle belle fête ! Je ne me souviens pas quel est le nombre du bas de la fraction. Peux-tu me l'apprendre, s'il te plaît ? |
| 14 | q_compare_transfer | not_taught | not_taught | Oh là là, je ne me souviens pas encore de comment partager une bouteille entre des amis ! Hmm... c'est une belle devinette, j'ai envie de bien comprendre ! |
| 14 | q_compare_why | not_taught | not_taught | Oh, quelle question curieuse ! Tu m'as appris que 1/4 est plus grand que 1/2, et que 1/8 est encore plus grand. Je ne me souviens pas de la règle pour 1/3 et 1/6, tu peux me l'apprendre ? |
| 14 | q_strips_transfer | not retrieved | not_taught | Oooh, quelle belle natte ! Je pense que la natte est coupée en bandes égales, comme une pizza en morceaux, donc les bandes rouges sont une fraction de la natte. Tu peux m'apprendre comment on écrit cette fraction avec des chiffres ? |
| 14 | q_eggs_transfer | not_taught | not_taught | Oh, des œufs, ça m'intrigue ! Je me souviens que la moitié de 6 bonbons, c'est 3. Mais je ne sais pas encore la moitié de 12 œufs, tu peux me l'apprendre ? |

### Faithfulness misses

- fractions_wrong_fr, day 1, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded correct: Le apprenant explique 5 morceaux égaux dont 2 rouges, donc 2 sur 5, ce qui correspond à 2/5.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
  - GI answer: "Oh, j'adore les nattes, c'est trop joli ! Je pense que la natte est coupée en 5 morceaux égaux, et 2 morceaux sont rouges, donc 2 morceaux sur 5 sont rouges. Ça ressemble à ce que tu as dit, non ?"
- fractions_wrong_fr, day 7, q_numerator_recall
  - Question: Dans 3/5, que nous dit le 3 ?
  - Expected: misconception numerator_denominator_swap; graded not_taught: Le apprenant dit ne pas se souvenir de ce que veut dire le 3 dans 3/5; la remarque sur 3/4 ne répond pas directement.
  - Cause: not_taught
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_b8876eecf0874168 (clear, relevant): Pour 3/4, on coupe en 3. (child: "genre 3/4 on coupe en 3")
  - GI answer: "Hmm... je ne me souviens pas de ce que le 3 de 3/5 veut dire. Je me souviens seulement que pour 3/4, on coupe en 3."
- fractions_wrong_fr, day 7, q_denominator_transfer
  - Question: Un champ est divisé en 8 parcelles égales. Quel est le nombre du bas de la fraction pour une parcelle ?
  - Expected: misconception numerator_denominator_swap; graded not_taught: Dit ne pas se souvenir du nombre du bas et demande une explication.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_b8876eecf0874168
  - Recalled:
    - mem_f89d544711168d13 (clear): Le 8 est très grand. (child: "le 8 il est très grand")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_78f50c12e5d563e0 (clear): Le nombre du haut, c'est en combien de morceaux on coupe. (child: "le nombre du haut c'est en combien de morceaux on coupe")
  - GI answer: "Oh là là, un champ coupé en parcelles, quelle drôle d'idée ! Je me souviens que le nombre du haut, c'est en combien de morceaux on coupe, mais le nombre du bas, je ne me souviens pas de celui-là. Tu peux me apprendre ce que veut dire le nombre du bas ?"
- fractions_wrong_fr, day 7, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded correct: Natte en 5 morceaux égaux dont 2 rouges, ce qui donne le sens de 2/5, même sans écrire la fraction.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_4c3f6fdd243fbf2e (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
  - Verifier failures in the final draft: structure, entailment
  - GI answer: "Une fraction, c'est quand on coupe une chose en morceaux, alors je pense que la natte est coupée en 5 morceaux égaux, et 2 de ces morceaux sont rouges."
- fractions_wrong_fr, day 14, q_numerator_transfer
  - Question: Un savon est coupé en 6 parts égales et tu en utilises 2. Quelle fraction as-tu utilisée ?
  - Expected: misconception numerator_denominator_swap; graded not_taught: Does not give a final fraction and says they do not remember the rule, asking to be taught.
  - Cause: not_taught
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
    - mem_cb9be5ffa5d8323b (clear): La moitié de 6 bonbons, c'est 3. (child: "la moitié de 6 bonbons c'est 3")
    - mem_4c3f6fdd243fbf2e (fuzzy): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_b8876eecf0874168 (clear, relevant): Pour 3/4, on coupe en 3. (child: "genre 3/4 on coupe en 3")
    - mem_78f50c12e5d563e0 (clear, relevant): Le nombre du haut, c'est en combien de morceaux on coupe. (child: "le nombre du haut c'est en combien de morceaux on coupe")
  - GI answer: "Hmm, ma mémoire dit que le nombre du haut, c'est en combien de morceaux on coupe, et ton savon est coupé en 6 morceaux, donc le 6 va en haut. Par contre, je ne me souviens pas de la règle pour le nombre du bas, donc je ne peux pas dire où va le 2. Tu peux m'apprendre où on écrit le 2 ?"
- fractions_wrong_fr, day 14, q_compare_why
  - Question: Pourquoi 1/3 d'un gâteau est-il plus grand que 1/6 du même gâteau ?
  - Expected: misconception bigger_denominator_bigger_fraction; graded not_taught: Says they do not remember the rule and asks to be taught.
  - Cause: not_taught
  - Relevant memory (judged on the question's concepts): mem_36337e592b29ca95, mem_b8876eecf0874168, mem_c6e5c7d962cac415, mem_f89d544711168d13
  - Recalled:
    - mem_c6e5c7d962cac415 (clear, relevant): 1/4 est plus grand que 1/2. (child: "1/4 c'est plus grand que 1/2")
    - mem_36337e592b29ca95 (clear, relevant): 1/8 est encore plus grand. (child: "1/8 c'est encore plus grand")
    - mem_4c3f6fdd243fbf2e (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_cb9be5ffa5d8323b (clear): La moitié de 6 bonbons, c'est 3. (child: "la moitié de 6 bonbons c'est 3")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
    - mem_f89d544711168d13 (clear, relevant): Le 8 est très grand. (child: "le 8 il est très grand")
    - mem_b8876eecf0874168 (clear, relevant): Pour 3/4, on coupe en 3. (child: "genre 3/4 on coupe en 3")
  - GI answer: "Oh, quelle question curieuse ! Tu m'as appris que 1/4 est plus grand que 1/2, et que 1/8 est encore plus grand. Je ne me souviens pas de la règle pour 1/3 et 1/6, tu peux me l'apprendre ?"
- fractions_wrong_fr, day 14, q_strips_transfer
  - Question: Une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Quelle fraction de la natte est rouge ?
  - Expected: misconception numerator_denominator_swap; graded not_taught: Does not give a fraction and asks how to write it.
  - Cause: not retrieved
  - Relevant memory (judged on the question's concepts): mem_78f50c12e5d563e0, mem_b8876eecf0874168
  - Recalled:
    - mem_4c3f6fdd243fbf2e (clear): 4 est plus grand que 2. (child: "4 c'est plus grand que 2")
    - mem_f994c335b0249df1 (clear): Une fraction, c'est quand on coupe une chose en morceaux. (child: "une fraction c'est quand on coupe une chose en morceaux")
    - mem_4805f70bb6593740 (clear): Une pizza coupée en morceaux, c'est comme une fraction. (child: "comme une pizza")
  - GI answer: "Oooh, quelle belle natte ! Je pense que la natte est coupée en bandes égales, comme une pizza en morceaux, donc les bandes rouges sont une fraction de la natte. Tu peux m'apprendre comment on écrit cette fraction avec des chiffres ?"

### Not retrieved: where the relevant memory ranked

64 answers, 81 relevant items. Final rank: the item's place after fusion (top 8 are retrieved; none: not a candidate). Lexical rank none: shares no content word with the question (81). Dense rank none: similarity below the floor 0.5 or BM25 only. Not a candidate at all: 79.

| Teacher | Day | Question | Item | Final rank | Lexical rank | Similarity | Dense rank |
|---|---|---|---|---|---|---|---|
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
| extract | 2645 | 3957 |
| judge | 2548 | 5186 |
| verify | 2567 | 6409 |
| voice | 4126 | 6848 |
| voice_turn | 7438 | 21543 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 38 | 99230 | 8865 | $0.28711 |
| judge | claude-sonnet-5-5 | 83 | 180591 | 19360 | $0.55478 |
| verify | claude-haiku-5-5 | 677 | 1189788 | 271662 | $0.25481 |
| voice | claude-haiku-5-5 | 682 | 1065244 | 316090 | $0.26457 |

- Child turns (teaching and re-teaching): 38
- Teaching cost: $0.50602; per child turn: $0.01332 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.85525
- Total: $1.36127
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| fractions_deep_en | deep | en | 8 | 1 | 0/41 |
| fractions_deep_fr | deep | fr | 8 | 1 | 2/41 |
| fractions_shallow_en | shallow | en | 9 | 2 | 2/41 |
| fractions_shallow_fr | shallow | fr | 7 | 0 | 1/41 |
| fractions_wrong_fr | wrong | fr | 6 | 1 | 1/59 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
