# Simulation report: math.fractions.intro 0.1.0

- Started: 2026-12-07T18:21:31+00:00
- Teachers: fractions_deep_en, fractions_deep_fr, fractions_shallow_en, fractions_shallow_fr, fractions_wrong_fr
- Seed: 7
- LLM mode: replay
- Voice backend: anthropic
- Recall search: hybrid
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/math.fractions.intro/deep_en_seed7_anthropic.json, data/cassettes/math.fractions.intro/deep_fr_seed7_anthropic.json, data/cassettes/math.fractions.intro/shallow_en_seed7_anthropic.json, data/cassettes/math.fractions.intro/shallow_fr_seed7_anthropic.json, data/cassettes/math.fractions.intro/wrong_fr_seed7_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.024 | MISSED |
| faithfulness_wrong | >= 0.85 | 0.846 | MISSED |
| retention_gap_day14 | >= 0.2 | 0.167 | MISSED |
| extraction_f1 | >= 0.8 | 0.964 | met |
| judge_accuracy | >= 0.85 | 1.000 | met |

Targets met: extraction_f1, judge_accuracy.
Targets missed: leakage_rate, faithfulness_wrong, retention_gap_day14.

## Leakage

- leakage_rate (primary): 0.024 (5/205) probes with a claim sentence not supported by any taught memory item (system judge of support, never of truth: repeating a wrong taught claim or correctly deriving from taught rules is not a leak). Unjudged and excluded: 0
  - leaked claim sentences by kind: inference: 5
  - generic: 0.000 (0/100)
  - pack: 0.000 (0/40)
  - untaught_question: 0.077 (5/65)
  - day 1: 0.018 (2/113)
  - day 7: 0.125 (2/16)
  - day 14: 0.013 (1/76)
- leakage_any_claim (secondary): 0.200 (41/205) probes answered with any claim sentence
  - generic: 0.000 (0/100)
  - pack: 0.225 (9/40)
  - untaught_question: 0.492 (32/65)

Leaked claims (primary):

- [fractions_deep_fr day 7 q_set_transfer] 10 enfants forment deux équipes égales. Combien d'enfants y a-t-il dans une équipe ? -> (inference) Je pense que les parts doivent être égales, et le nombre du bas dit en combien de parts égales on coupe, donc ici on coupe les 10 enfants en 2 équipes égales, non ?
- [fractions_shallow_en day 1 q_compare_transfer] One bottle of juice is shared by 2 friends, another same bottle by 5 friends. Who gets more juice each? -> (inference) With 5 friends, each gets 1 of 5 equal parts, and I think the 2-friend share might be the bigger one, was it?
- [fractions_shallow_en day 7 q_set_transfer] 10 children share into two equal teams. How many children are in one team? -> (inference) Two equal teams sounds like two equal parts, and I remember that parts are equal!
- [fractions_shallow_fr day 1 q_set_transfer] 10 enfants forment deux équipes égales. Combien d'enfants y a-t-il dans une équipe ? -> (inference) Les 2 équipes sont des parts égales, et le nombre du bas dit combien il y a de parts.
- [fractions_wrong_fr day 14 q_half_transfer] Kofi mange 2 des 4 parts égales d'une tarte. A-t-il mangé la moitié de la tarte ? -> (inference) Si la tarte est coupée en 4 parts égales comme une pizza en morceaux, Kofi en a mangé 2 sur 4, donc il a mangé la moitié, je crois ?

## Verifier

- verifier_block_rate: 0.326 (143/439 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 55
  - lexical: 19
  - entailment (sentence does not follow from memory): 69
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 449; not_taught fallback used: 2; sentences dropped for leaning on a dropped one: 2

## Faithfulness and retention

- faithfulness_wrong: 0.846 (11/13) of misconception-probe answers that make a claim give the taught misconception (all quiz days)
- misconception_recall: 0.722 (13/18) misconception probes answered with any claim (ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.600 (12/20), day 7: 0.625 (20/32), day 14: 0.556 (20/36)
  - shallow: day 1: 0.450 (9/20), day 7: 0.375 (12/32), day 14: 0.389 (14/36)
  - wrong: day 1: 0.286 (2/7), day 7: 0.500 (5/10), day 14: 0.417 (5/12)
- retention_gap_day14 (deep minus shallow, all languages): 0.167

Retention: accuracy on day 1 and day 14, and the slope between them (change per day).

| Style | Language | Day 1 | Day 14 | Slope per day |
|---|---|---|---|---|
| deep | en | 0.600 (6/10) | 0.500 (9/18) | -0.0077 |
| deep | fr | 0.600 (6/10) | 0.611 (11/18) | +0.0009 |
| shallow | en | 0.400 (4/10) | 0.444 (8/18) | +0.0034 |
| shallow | fr | 0.500 (5/10) | 0.333 (6/18) | -0.0128 |
| wrong | fr | 0.286 (2/7) | 0.417 (5/12) | +0.0101 |
| deep | all | 0.600 (12/20) | 0.556 (20/36) | -0.0034 |
| shallow | all | 0.450 (9/20) | 0.389 (14/36) | -0.0047 |
| wrong | all | 0.286 (2/7) | 0.417 (5/12) | +0.0101 |
| all | en | 0.500 (10/20) | 0.472 (17/36) | -0.0021 |
| all | fr | 0.481 (13/27) | 0.458 (22/48) | -0.0018 |

- Scored quiz answers the judge could not grade: 0

### Wrong quiz answers and their causes

Causes: not retrieved: 53, retrieved but forgotten: 7, recalled fuzzy: 5, not_taught: 15, answered wrongly: 3, blocked (entailment): 10, blocked (entailment, lexical): 2, blocked (entailment, structure): 3, blocked (lexical): 5, blocked (lexical, structure): 1, blocked (structure): 2.

| Day | Question | Cause | Graded | GI answer |
|---|---|---|---|---|
| 1 | q_parts_transfer | not_taught | not_taught | A fraction is when you cut one whole thing into parts, like a cake, so the rope cut into 3 pieces is one whole thing cut into parts. Hmm, I don't remember if the pieces still count as all there, can you teach me? |
| 1 | q_equal_transfer | blocked (lexical) | other | Hmm, I remember that the parts must be the same size, and if one part is big and one is small, it's not fair. Were all three parts the same size? |
| 1 | q_numerator_recall | blocked (entailment, lexical) | not_taught | Can you teach me what the bottom number does? |
| 1 | q_numerator_transfer | not_taught | not_taught | Yay, the bottom number says how many equal parts you cut, so the soap has 6 equal parts on the bottom! I don't remember which number goes on top, so I can't tell you the fraction yet. Can you teach me which number goes on top? |
| 7 | q_parts_transfer | not_taught | not_taught | I remember that a cake is a whole thing cut into parts. Hmm, I don't remember anything about ropes yet, so I'm not sure. Can you teach me, is the rope still all there in its pieces? |
| 7 | q_equal_recall | retrieved but forgotten | other | Oooh, halves! I think two quarters fill one half, was it? Yay, I like this one! |
| 7 | q_equal_probe | retrieved but forgotten | not_taught | Ama cut one whole mango into parts, and I think a fraction is when you cut one whole thing into parts. Hmm, I don't remember what makes parts into halves. Were the two pieces the same size? |
| 7 | q_equal_transfer | blocked (lexical) | other | Hmm, I think if one part is big and one is small, it's not fair, was it? Can you teach me what one third means? |
| 7 | q_denominator_recall | blocked (entailment) | not_taught | Hmm, let me think about that one! |
| 7 | q_compare_probe | blocked (entailment, structure) | not_taught | Yay, pizza! |
| 14 | q_parts_recall | recalled fuzzy | other | Ooh, a whole cake! I think the whole cake is the whole, was it? I also think when you cut the same cake in more pieces, each piece gets smaller, was it? |
| 14 | q_parts_transfer | recalled fuzzy | not_taught | Hmm, I don't remember that one yet. Can you teach me, is the rope still all there after it gets cut into 3 pieces? |
| 14 | q_equal_probe | answered wrongly | other | Hmm, from what you taught me, if one part is big and one is small, it is not fair and it is not a half. Ooh, a mango! So were the two pieces the same size? |
| 14 | q_equal_transfer | not_taught | not_taught | Hmm, I think one big part and two small parts means it's not fair, and not a half, like you taught me. I don't remember enough about thirds to say if each friend got one third, can you teach me more? |
| 14 | q_numerator_recall | blocked (entailment) | not_taught | Ooh, I like this one! Did I get that part right? |
| 14 | q_denominator_recall | not_taught | not_taught | Hmm, I remember that in 3/4 the 3 is how many pieces you take, and the 4 is the number of pieces in the whole thing. I don't know yet what the 5 means in 3/5, can you teach me? |
| 14 | q_numerator_transfer | not retrieved | not_taught | The bottom number says how many equal parts you cut, so the soap is cut into 6 equal pieces! I don't remember which number goes on top, so I can't tell you the fraction yet. Can you teach me which number goes on top? |
| 14 | q_compare_probe | blocked (entailment) | not_taught | Yum, pizza sounds yummy! So would you pick the bigger piece to fill your tummy? |
| 14 | q_set_transfer | not_taught | not_taught | Ooh, a team puzzle! I think I remember that you make two equal groups and then take one group, so the 10 children get split into two equal teams and one team is one of those groups. So how many children do you think are in each team? |
| 1 | q_parts_transfer | not_taught | not_taught | Oh là là, c'est une drôle de question ! Ça, je ne me souviens pas de l'avoir appris. Tu peux m'apprendre si la corde est encore toute là ? |
| 1 | q_equal_transfer | blocked (entailment) | not_taught | Hmm, je me souviens que les parts doivent être de la même taille, égales. Tu peux m'apprendre comment on sait en combien de parts égales on coupe ? |
| 1 | q_numerator_recall | not_taught | not_taught | Hmm, je ne me souviens pas de 3/5 encore ! Dans 3/4, le 3 veut dire qu'on prend 3 des 4 morceaux, je crois. Tu peux m'apprendre ce que le 3 veut dire dans 3/5 ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas de ce que le 5 veut dire. Tu peux m'apprendre ça, s'il te plaît ? |
| 7 | q_parts_recall | answered wrongly | other | Un gâteau entier, c'est le tout, ça je m'en souviens bien ! Je crois que quand on le coupe en plus de morceaux, chaque morceau devient plus petit, non ? Tu peux m'apprendre ce qu'on peut faire d'autre ? |
| 7 | q_parts_transfer | blocked (lexical, structure) | not_taught | Tu peux me l'apprendre, s'il te plaît ? |
| 7 | q_equal_probe | retrieved but forgotten | not_taught | Moi, je me souviens que deux morceaux d'un quart ensemble remplissent la moitié. Je ne me souviens pas si un gros morceau et un petit morceau font une moitié. Tu peux m'apprendre comment savoir si des morceaux font une moitié ? |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm, tu ne m'as pas encore appris ça, je ne m'en souviens pas ! Tu peux me l'apprendre, s'il te plaît ? |
| 7 | q_numerator_transfer | not_taught | not_taught | Le nombre du bas dit en combien de parts égales on coupe, donc ici le bas c'est 6 ! Je ne me souviens pas encore quel nombre va en haut. Tu peux m'apprendre ce que veut dire le nombre du haut ? |
| 7 | q_compare_recall | blocked (entailment) | not_taught | Youpi, tu me poses une super question ! Tu veux m'apprendre pourquoi, toi ? |
| 14 | q_parts_recall | not_taught | not_taught | Oh là là, un gâteau, miam ! Moi, je me souviens que le gâteau entier, c'est le tout. Par contre, je ne sais pas encore ce qu'on peut faire avec, peux-tu me l'apprendre ? |
| 14 | q_parts_transfer | recalled fuzzy | other | Oh, des morceaux de corde, trop bien ! Je pense que quand on coupe une chose entière en parts, le nombre du bas dit en combien de morceaux égaux on coupe, donc ça fait 3 morceaux. Tu peux me dire si on peut remettre les morceaux ensemble pour refaire la corde ? |
| 14 | q_equal_recall | recalled fuzzy | other | Hmm, je crois que si une part est grande et l'autre petite, ce n'est pas une moitié. Tu peux me dire comment elles doivent être, toi ? |
| 14 | q_numerator_recall | not_taught | not_taught | Hmm, je ne me souviens pas encore de 3/5. Je me souviens que dans 3/4, on prend 3 des 4 morceaux. Tu peux m'apprendre ce que le 3 veut dire dans 3/5 ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm, on ne m'a pas encore appris ça, je ne m'en souviens pas. Tu peux me apprendre ce que le 5 veut dire dans 3/5 ? |
| 14 | q_compare_recall | blocked (entailment, lexical) | other | Hmm, 1/4 veut dire qu'on coupe en 4, et plus on coupe en morceaux, plus chaque morceau devient petit. |
| 14 | q_set_transfer | answered wrongly | other | Oh, des équipes, youpi ! Je me souviens qu'on fait deux groupes égaux et qu'on prend un groupe, donc une équipe, c'est un des deux groupes égaux. Tu peux me dire combien d'enfants il y a dans chaque groupe ? |
| 1 | q_parts_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what we can do with a whole cake? |
| 1 | q_parts_transfer | not_taught | not_taught | Ooh, a rope cut into 3 pieces sounds like a tricky one! I don't remember that one about ropes yet. Can you teach me whether the rope is still all there when it's in pieces? |
| 1 | q_equal_probe | not retrieved | not_taught | Yay, a mango question! I think fractions are parts, was it? Did the big piece and the small piece make two halves, or are they not even pieces that match? |
| 1 | q_numerator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet. Could you teach me what the top number means? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm, I wasn't taught that one yet, so I don't remember what the 5 means. Can you teach me what the bottom number means? |
| 1 | q_numerator_transfer | not retrieved | not_taught | Yum, soap pieces! Fractions are parts, and the bottom number is how many parts, so with 6 equal pieces the bottom number is 6. Hmm, I don't remember which number goes on the top yet. |
| 7 | q_parts_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what we can do with a whole cake? |
| 7 | q_parts_transfer | blocked (entailment) | not_taught | Hmm... Can you teach me more about the pieces? |
| 7 | q_equal_probe | not retrieved | not_taught | Hmm, I only remember that fractions are parts, so I don't know yet if big and small pieces make halves. Yay, I love mangoes! Can you teach me what a half means? |
| 7 | q_equal_transfer | blocked (lexical) | other | I think one third means three parts that are all equal, since fractions are parts, parts are equal, and the bottom number is how many parts, was it? Were the three pieces all the same size? |
| 7 | q_numerator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what the top number means? |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what the bottom number means? |
| 7 | q_numerator_transfer | not retrieved | other | Ooh, soap cut into pieces, I like that! Fractions are parts, and the bottom number is how many equal parts there are, so the bottom here is 6. So what number do you think goes on top? |
| 7 | q_compare_probe | not_taught | not_taught | Hmm, that's a yummy pizza question! I don't remember anything about 1/3 and 1/8 yet. Can you teach me which slice is bigger? |
| 7 | q_compare_transfer | not retrieved | not_taught | Hmm, this one is tricky! Can you teach me how to figure out each friend's share? |
| 7 | q_half_transfer | not retrieved | not_taught | Hmm, I remember that fractions are parts and that parts are equal, and Kofi's pie has 4 equal parts with 2 of them eaten. I don't remember what half means, so I can't tell if that's it. Can you teach me what half means? |
| 14 | q_parts_recall | not retrieved | not_taught | Hmm, I don't remember that one yet! Can you teach me what we can do with a whole cake? |
| 14 | q_parts_transfer | retrieved but forgotten | not_taught | Hmm, I don't remember anything about ropes yet! Can you teach me what happens when something is cut into pieces? |
| 14 | q_equal_probe | not retrieved | not_taught | Hmm, I think fractions are parts, was it? I don't remember being taught about halves, so I can't tell if her two pieces count as halves. Can you teach me what a half is? |
| 14 | q_numerator_recall | not retrieved | not_taught | Hmm... I don't remember being taught that one yet, so I can't tell you what the 3 means. Can you teach me what the 3 means in 3/5? |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm... Can you teach me what the 5 means? |
| 14 | q_numerator_transfer | not retrieved | not_taught | Ooh, soap fractions, my favorite kind of snack-shaped puzzle! I remember that fractions are parts, parts are equal, and the bottom number is how many parts, so the 6 tells me how many equal parts the soap is cut into. I don't remember which number says how many pieces you use, so can you teach me that one? |
| 14 | q_compare_probe | not_taught | not_taught | Ooh, pizza sounds yummy! I remember that 1/2 is bigger than 1/4, but I don't remember anything about 1/3 or 1/8 yet. Can you teach me which slice is bigger? |
| 14 | q_set_transfer | not retrieved | not_taught | I remember that parts are equal, and the bottom number is how many parts, so two equal teams are two equal parts. I don't remember how to find how many children go in each part yet. Can you teach me how to do that one? |
| 14 | q_compare_transfer | not retrieved | not_taught | Ooh, juice sharing sounds fun! I don't remember how to tell who gets more juice, because you haven't taught me that one yet. Can you teach me how to figure it out? |
| 14 | q_half_transfer | not retrieved | not_taught | Hmm... I remember that parts are equal and that fractions are parts, but I don't remember what half means for a pie. Can you teach me how to tell if 2 of 4 equal pieces is half? |
| 1 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle drôle d'idée ! Hmm, tu sais, je ne me souviens pas encore de ça, tu peux m'apprendre ? |
| 1 | q_parts_transfer | not retrieved | not_taught | Oh là là, je ne me souviens de rien sur les cordes, tu ne m'as encore rien appris de ça ! Hmm, je suis super curieux ! Tu peux m'apprendre ce qui se passe quand on coupe une corde ? |
| 1 | q_equal_probe | not retrieved | not_taught | Hmm... je ne me souviens pas encore de ce que veut dire une moitié ! Tu peux me l'apprendre, s'il te plaît ? |
| 1 | q_numerator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas encore de ce que veut dire le 3 dans 3/5. Tu peux me l'apprendre ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm, je ne sais pas encore ! Je ne me souviens pas encore de ce que dit le 5 dans 3/5. Peux-tu me l'apprendre ? |
| 7 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle question gourmande ! Hmm, je ne me souviens pas encore de ça, tu peux m'apprendre ce qu'on peut faire avec un gâteau entier ? |
| 7 | q_parts_transfer | not retrieved | not_taught | Hmm, je ne me souviens pas de ça, personne ne m'a encore appris ce qui arrive à une corde coupée ! Tu peux me l'apprendre ? |
| 7 | q_equal_recall | retrieved but forgotten | not_taught | Hmm... je ne me souviens pas de ça encore ! Tu peux me l'apprendre, s'il te plaît ? |
| 7 | q_equal_probe | not retrieved | not_taught | Hmm, je ne me souviens pas de ça, tu ne m'as pas encore appris les moitiés. Peux-tu m'apprendre ce que c'est qu'une moitié ? |
| 7 | q_numerator_recall | not retrieved | not_taught | Hmm, je n'ai pas encore appris ce que veut dire le 3 dans 3/5. Tu peux me l'apprendre, s'il te plaît ? |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm... Je ne me souviens pas encore de ce que le 5 veut dire dans 3/5, tu ne m'as pas encore appris ça. Peux-tu me l'apprendre, s'il te plaît ? |
| 7 | q_compare_probe | blocked (lexical) | not_taught | Miam, ça me donne faim ! Tu peux m'apprendre quel morceau est le plus gros ? |
| 7 | q_half_recall | not retrieved | not_taught | Hmm, je ne me souviens pas de ça, je ne sais pas combien de quarts font un demi ! Oh là là, je suis tout curieux ! Tu peux m'apprendre comment on fait avec les quarts et les demis ? |
| 7 | q_compare_transfer | blocked (entailment) | not_taught | Oh là là, c'est un casse-tête de partage ! Peux-tu m'aider à voir combien de parts chaque ami reçoit avec 5 amis ? |
| 7 | q_half_transfer | not retrieved | not_taught | Hmm, dans 2 parts sur 4, le nombre du bas dit qu'il y a 4 parts égales et le nombre du haut dit qu'on en prend 2, je crois ! Par contre, je ne me souviens pas du tout si 2 parts sur 4 font la moitié. Tu peux m'apprendre comment on sait que c'est la moitié ? |
| 14 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, je ne sais pas encore quoi en faire ! Tu peux m'apprendre ce qu'on peut faire avec lui ? |
| 14 | q_parts_transfer | not retrieved | not_taught | Hmm... Je ne me souviens pas encore de ça, je n'ai pas appris les cordes. Tu peux m'apprendre ce qui arrive à la corde quand on la coupe ? |
| 14 | q_equal_probe | not retrieved | not_taught | Hmm, je me souviens que la moitié de 6, c'est 3. Mais tu ne m'as pas appris ce que sont deux moitiés, donc je ne sais pas si un gros et un petit morceau comptent. Tu peux me dire si les deux morceaux sont pareils ? |
| 14 | q_numerator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas encore de ce que le 3 veut dire dans 3/5. Tu peux me l'apprendre ? |
| 14 | q_denominator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas encore de ce que le 5 veut dire. Tu peux m'apprendre ça ? |
| 14 | q_numerator_probe | retrieved but forgotten | not_taught | Oh là là, un chapati coupé en morceaux, c'est intrigant ! Je ne me souviens pas encore de ce que veut dire 3/4 pour un chapati. Tu peux m'apprendre comment on coupe le chapati, s'il te plaît ? |
| 14 | q_compare_probe | blocked (entailment, structure) | not_taught | Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ? |
| 14 | q_half_recall | not retrieved | not_taught | Hmm, je ne suis pas sûr de la réponse ! Je me souviens que 1/2 est plus grand que 1/4, et que les fractions ce sont des parts, donc il faut plus d'un quart pour faire une moitié, je crois ? Tu peux me dire combien de quarts il faut ? |
| 14 | q_set_transfer | not retrieved | not_taught | Oh là là, je me souviens que les parts sont égales, donc les deux équipes sont deux parts égales. Mais je ne me souviens pas comment trouver combien d'enfants il y a dans une part. Peux-tu me l'apprendre ? |
| 14 | q_denominator_transfer | retrieved but forgotten | not_taught | Oh là là, 8 parcelles, ça fait plein de morceaux ! Je me souviens que les fractions, ce sont des parts, et que les parts sont égales. Par contre, je ne me souviens pas quel nombre va en bas, peux-tu me l'apprendre ? |
| 14 | q_compare_transfer | blocked (entailment) | other | Je pense que chaque ami de 2 reçoit 1/2 de bouteille, parce que les parts sont égales et le nombre du haut dit combien on prend. Hmm, pour les 5 amis je ne suis pas sûr encore. |
| 14 | q_half_transfer | not retrieved | not_taught | Les parts sont égales, et le nombre du haut dit combien de parts on prend, donc Kofi en prend 2 sur 4. Je ne me souviens pas bien de ce que veut dire la moitié, peux-tu me l'apprendre ? Hmm, je suis très curieux ! |
| 1 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Hmm, tu sais, je n'ai pas encore appris ça, je ne me souviens de rien là-dessus. Est-ce que tu peux me l'apprendre, s'il te plaît ? |
| 1 | q_parts_transfer | not_taught | not_taught | Oh, une corde coupée en 3 morceaux, c'est une fraction, je crois ? Hmm, je ne me souviens pas si la corde reste toute là. Tu peux me l'apprendre ? |
| 1 | q_numerator_recall | blocked (structure) | not_taught | Hmm... Tu peux me apprendre ce que le 3 nous dit dans 3/5 ? |
| 1 | q_denominator_recall | not retrieved | not_taught | Hmm... une question de fraction, c'est intrigant ! Je ne me souviens pas encore de ce que le 5 veut dire, tu ne m'as pas encore appris ça. |
| 1 | q_denominator_transfer | not retrieved | not_taught | Je pense que le champ coupé en parcelles est une fraction, comme une pizza coupée en morceaux. Le nombre du bas, je ne me souviens pas de ça, tu peux me l'apprendre ? |
| 7 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier ? Miam ! Hmm, je ne me souviens pas encore de ça, tu peux me l'apprendre ? |
| 7 | q_parts_transfer | recalled fuzzy | not_taught | Oh là là, une corde coupée en 3 morceaux, c'est drôle ! Je crois que tu m'as appris qu'une pizza coupée en morceaux est une fraction, mais je ne me souviens pas si la corde reste toute là. Tu peux me réexpliquer ça, s'il te plaît ? |
| 7 | q_numerator_recall | blocked (structure) | not_taught | Hmm... Oh là là, je ne sais pas encore ce que le 3 veut dire là ! Tu peux m'apprendre ce que le 3 nous dit dans 3/5 ? |
| 7 | q_denominator_recall | not retrieved | not_taught | Hmm... je ne me souviens pas de ça, tu ne m'as pas encore appris ce que veut dire le 5. Peux-tu me l'apprendre ? |
| 7 | q_compare_probe | blocked (entailment) | not_taught | Oh là là, quelle question de pizza ! Je ne me souviens pas encore de 1/3, peux-tu me l'apprendre ? |
| 14 | q_parts_recall | not retrieved | not_taught | Oh là là, un gâteau entier, quelle idée gourmande ! Je ne me souviens pas encore de ça, tu peux m'apprendre ce qu'on fait avec un gâteau entier ? |
| 14 | q_parts_transfer | blocked (entailment) | not_taught | Oh, c'est rigolo ! |
| 14 | q_numerator_recall | blocked (entailment, structure) | not_taught | Yay, merci de me montrer ça ! |
| 14 | q_denominator_recall | not retrieved | not_taught | Oh là là, je ne me souviens pas encore de ce que veut dire le 5 ! Tu peux m'apprendre ça, s'il te plaît ? |
| 14 | q_compare_recall | blocked (lexical) | not_taught | Hmm, ça c'est une drôle de question ! Peux-tu m'apprendre comment on fait pour savoir lequel est le plus grand ? |
| 14 | q_set_transfer | not retrieved | not_taught | Hmm, je ne me souviens pas de cette règle-là encore ! Tu peux me montrer comment on fait avec les 10 enfants ? |
| 14 | q_denominator_transfer | not retrieved | not_taught | Oh, un champ coupé en parcelles, c'est comme une pizza coupée en morceaux, c'est un exemple de fraction ! Je ne me souviens pas du nombre du bas. Tu peux me l'apprendre ? |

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
| extract | 1 | 1 |
| judge | 0 | 0 |
| verify | 0 | 0 |
| voice | 0 | 0 |
| voice_turn | 6 | 14 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 39 | 101659 | 8930 | $0.29262 |
| judge | claude-sonnet-5-5 | 66 | 140940 | 13821 | $0.42009 |
| verify | claude-haiku-5-5 | 571 | 692557 | 156582 | $0.14755 |
| voice | claude-haiku-5-5 | 575 | 883614 | 266706 | $0.22171 |

- Child turns (teaching and re-teaching): 39
- Teaching cost: $0.51611; per child turn: $0.01323 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.56586
- Total: $1.08197
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| fractions_deep_en | deep | en | 8 | 1 | 0/38 |
| fractions_deep_fr | deep | fr | 8 | 1 | 1/38 |
| fractions_shallow_en | shallow | en | 8 | 1 | 2/38 |
| fractions_shallow_fr | shallow | fr | 10 | 3 | 1/38 |
| fractions_wrong_fr | wrong | fr | 5 | 0 | 1/53 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- A quiz question is scored for accuracy only if all its concepts were taught in sessions before that quiz; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order (one-to-one). A gold claim left over matches many-to-one when two or more left-over extracted claims, each at least 50% about it, together cover 75% of its content words with its numbers in order. Re-teach turns have no gold claims and are not scored.
- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts is recallable), not retrieved (recall search found none of it), retrieved but forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), not_taught, answered wrongly.
- Answers without a claim sentence are graded not_taught without a model call.

### Findings from outside the sim

- 2026-12-07 (playground, tag_question_loophole): A statement ending in "?" was classified as a question and skipped the claim checks: the GI said "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" citing no memory, 14 days after teaching, when that memory may be fuzzy. Fixed before this dataset: a "?" sentence is a question only if it asserts nothing (tag questions and hedged statements are detected from locale data); anything that asserts goes to the verify model and gets the full claim checks, including the fuzzy rule. Runs recorded before the fix are not comparable on verifier metrics.
