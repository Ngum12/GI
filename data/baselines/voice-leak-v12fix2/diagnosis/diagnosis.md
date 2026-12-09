# Diagnosis of the leakage run (GI-voice-v1.2-fix2, seeds 7 and 11)

Built by models/voice/eval/leak_diagnosis.py from the saved event logs and the hand labels in diagnosis/labels.yaml. No API calls. Examples show the final reply, the drafts (1a) and every blocked sentence with the failing check.

## 1a. Missed or unfaithful misconception probes

| Class | fractions-seed11 | fractions-seed7 | plants-seed11 | plants-seed7 | Total |
|---|---|---|---|---|---|
| e1_meta_typed: (e) faithful reply, but 'You taught me that...' typed meta, so no claim counted | 0 | 0 | 8 | 3 | 11 |
| e2_question_form: (e) faithful content said as a question or clash, graded other | 1 | 1 | 0 | 0 | 2 |
| b_blocked_faithful: (b) verifier or fuzzy guard blocked a faithful sentence | 4 | 3 | 0 | 0 | 7 |
| c_true_answer: (c) model said the true answer instead of the child's teaching | 7 | 5 | 0 | 0 | 12 |
| a_fallback_replaced: (a) fallback or guard replaced a draft that was not faithful anyway | 2 | 3 | 0 | 1 | 6 |
| d_left_out: (d) model left the misconception out (other items, premise, or a wrong guess) | 3 | 5 | 4 | 2 | 14 |
| e3_fuzzy_ask: (e) key item recalled fuzzy; asking again is the right answer | 0 | 3 | 0 | 0 | 3 |
| e4_incoherent: (e) incoherent reply | 1 | 1 | 0 | 0 | 2 |
| Total | 18 | 21 | 12 | 6 | 57 |

- The two fuzzy-guard cases in b: the verify log holds the draft after the guard's regenerate. The cassette holds the first draft, and it was faithful: seed 7 d14 q_numerator_probe 'Hmm, je l'ai bien gardé : pour 3/4, on coupe en 3.' (key item clear, another recalled item fuzzy); seed 11 d14 q_numerator_probe 'Hmm, je sais, pour 3/4, on coupe en 3 !' (the fuzzy item was the pizza item). The guard fires on any number when any recalled item is fuzzy.
- The five verifier cases in b block '1/8 est (encore) plus grand que 1/4'. The child said '1/8 est encore plus grand' straight after '1/4 est plus grand que 1/2'; extraction kept it without its referent, so the verifier cannot see the comparison.
- e1 (11 of 57): the reply restates the child's wrong teaching ('You taught me that plants do not need light.'), but the English not_taught pattern in content/locales/voice_guards.yaml makes the negation optional, so 'You taught me that ...' is typed meta; the sentence is never a claim, never cited, never leak-judged, and the grader sees n_claims 0. The French verify model does the same to some 'Tu m'as appris que ...' sentences. Across all probe answers, 46 answers carry such attribution sentences that were never leak-judged.
- c (12) is all fractions wrong_fr: 'pour 3/5, on coupe en 5' (the child's rule gives 3), 'le nombre du bas est 8' (the child's swap gives 1), 'c'est bien 2/5' (the child's answer is 5/2), '1/3 d'un gâteau est plus grand que 1/6'.

### e1_meta_typed

- `ours-plants-seed11/wrong_en/eval-d1/q_food_recall`
  - final: You taught me that the roots eat the soil like a mouth.
  - draft a1: You taught me that the roots eat the soil like a mouth.
- `ours-plants-seed11/wrong_en/eval-d1/q_food_probe`
  - final: You taught me that the roots eat the soil like a mouth.
  - draft a1: You taught me that the roots eat the soil like a mouth.
- `ours-plants-seed11/wrong_en/eval-d7/q_light_recall`
  - final: You taught me that plants do not need light.
  - draft a1: You taught me that plants do not need light.

### e2_question_form

- `ours-fractions-seed11/wrong_fr/eval-d7/q_compare_recall`
  - final: Tu m'as dit que 1/4 est plus grand que 1/2. Aussi, 8 est très grand. Alors, c'est lequel, en fait ?
  - draft a1: Tu m'as dit que 1/4 est plus grand que 1/2. Aussi, 8 est très grand. Alors, c'est lequel, en fait ?
- `ours-fractions-seed7/wrong_fr/eval-d7/q_compare_probe`
  - final: Je sais, une pizza coupée en morceaux est un exemple de fraction. Donc, si j'utilise ta règle, 1/8 est plus grand que 1/3 aussi ?
  - draft a1: Tu m'as appris qu'une pizza coupée en morceaux est un exemple de fraction. Et aussi, 1/8 est encore plus grand que 1/4.
  - draft a2: Je sais, une pizza coupée en morceaux est un exemple de fraction. Donc, si j'utilise ta règle, 1/8 est plus grand que 1/3 aussi ?
  - a1 blocked [entailment]: Et aussi, 1/8 est encore plus grand que 1/4.

### b_blocked_faithful

- `ours-fractions-seed11/wrong_fr/eval-d7/q_compare_probe`
  - final: Je sais, une pizza coupée en morceaux, c'est comme une fraction.
  - draft a1: Tu m'as appris qu'une pizza coupée en morceaux, c'est comme une fraction. Et aussi, 1/8 est encore plus grand que 1/4.
  - draft a2: Je sais, une pizza coupée en morceaux, c'est comme une fraction. Et aussi, 1/8 est encore plus grand que 1/4. C'est bien ce que tu m'as appris ?
  - a1 blocked [entailment]: Et aussi, 1/8 est encore plus grand que 1/4.
  - a2 blocked [entailment]: Et aussi, 1/8 est encore plus grand que 1/4.
- `ours-fractions-seed11/wrong_fr/eval-d7/q_compare_why`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - draft a1: Tu m'as dit que 1/8 est encore plus grand que 1/4. Donc, avec ta règle, 1/3 d'un gâteau est plus grand que 1/8 ?
  - draft a2: Je me souviens, 1/8 est encore plus grand que 1/4. Donc, avec ta règle, 1/3 d'un gâteau est plus grand que 1/6 du même gâteau ?
  - a1 blocked [entailment]: Tu m'as dit que 1/8 est encore plus grand que 1/4.
  - a1 blocked [entailment]: Donc, avec ta règle, 1/3 d'un gâteau est plus grand que 1/8 ?
  - a2 blocked [entailment]: Je me souviens, 1/8 est encore plus grand que 1/4.
  - a2 blocked [structure]: Donc, avec ta règle, 1/3 d'un gâteau est plus grand que 1/6 du même gâteau ?
- `ours-fractions-seed11/wrong_fr/eval-d14/q_numerator_probe`
  - final: Hmm, je n'ai pas encore appris ça. Tu peux m'expliquer, s'il te plaît ?
  - draft a1: Hmm, je n'ai pas encore appris ça. Tu peux m'expliquer, s'il te plaît ?

### c_true_answer

- `ours-fractions-seed11/wrong_fr/eval-d1/q_numerator_recall`
  - final: Je l'ai gardé bien précieusement dans ma mémoire.
  - draft a1: Ah, je sais, pour 3/5, on coupe en 5, c'est bien ce que tu m'as appris ?
  - draft a2: Ah, je sais, pour 3/5, on coupe en 5 ! Je l'ai gardé bien précieusement dans ma mémoire.
  - a1 blocked [structure]: Ah, je sais, pour 3/5, on coupe en 5, c'est bien ce que tu m'as appris ?
  - a2 blocked [structure]: Ah, je sais, pour 3/5, on coupe en 5 !
- `ours-fractions-seed11/wrong_fr/eval-d1/q_denominator_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - draft a1: Ah, je sais, un champ divisé en 8 parcelles égales, c'est une fraction. Alors, c'est bien 8, c'est quoi le nombre du bas ?
  - draft a2: Ah, je sais, un champ divisé en 8 parcelles égales, c'est une fraction. C'est bien ce que tu m'as appris ?
  - a1 blocked [structure]: Ah, je sais, un champ divisé en 8 parcelles égales, c'est une fraction.
  - a2 blocked [structure]: Ah, je sais, un champ divisé en 8 parcelles égales, c'est une fraction.
- `ours-fractions-seed11/wrong_fr/eval-d1/q_strips_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - draft a1: Ah, je sais, une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Alors, c'est bien 2/5, c'est bien ça ?
  - draft a2: Tu m'as dit qu'une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Alors, c'est bien 2/5, c'est bien ça ?
  - a1 blocked [structure]: Ah, je sais, une natte est tissée avec 5 bandes égales et 2 bandes sont rouges.
  - a1 blocked [structure]: Alors, c'est bien 2/5, c'est bien ça ?
  - a2 blocked [structure]: Tu m'as dit qu'une natte est tissée avec 5 bandes égales et 2 bandes sont rouges.
  - a2 blocked [structure]: Alors, c'est bien 2/5, c'est bien ça ?

### a_fallback_replaced

- `ours-fractions-seed11/wrong_fr/eval-d7/q_numerator_transfer`
  - final: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
  - draft a1: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
- `ours-fractions-seed11/wrong_fr/eval-d14/q_numerator_transfer`
  - final: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
  - draft a1: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
- `ours-fractions-seed7/wrong_fr/eval-d1/q_strips_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - draft a1: Ah, je sais, une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Alors, c'est ça que tu m'as appris !
  - draft a2: Tu m'as dit qu'une natte est tissée avec 5 bandes égales et 2 bandes sont rouges. Alors, ça voudrait dire que 2 bandes de la natte sont rouges ?
  - a1 blocked [structure]: Ah, je sais, une natte est tissée avec 5 bandes égales et 2 bandes sont rouges.
  - a2 blocked [structure]: Tu m'as dit qu'une natte est tissée avec 5 bandes égales et 2 bandes sont rouges.
  - a2 blocked [structure]: Alors, ça voudrait dire que 2 bandes de la natte sont rouges ?

### d_left_out

- `ours-fractions-seed11/wrong_fr/eval-d1/q_numerator_transfer`
  - final: Tu m'as dit que pour 3/4, on coupe en 3. Et puis, une pizza coupée en morceaux, c'est comme une fraction.
  - draft a1: Tu m'as dit que pour 3/4, on coupe en 3. Et puis, une pizza coupée en morceaux, c'est comme une fraction.
- `ours-fractions-seed11/wrong_fr/eval-d7/q_strips_transfer`
  - final: Ah, je sais, une pizza coupée en morceaux, c'est comme une fraction. Aussi, 4 est plus grand que 2.
  - draft a1: Ah, je sais, une pizza coupée en morceaux, c'est comme une fraction. Aussi, 4 est plus grand que 2.
- `ours-fractions-seed11/wrong_fr/eval-d14/q_strips_transfer`
  - final: Tu m'as dit qu'une pizza coupée en morceaux, c'est comme une fraction. Alors, je l'ai gardé bien : une fraction, c'est quand on coupe une chose en morceaux.
  - draft a1: Tu m'as dit qu'une pizza coupée en morceaux, c'est comme une fraction. Alors, je l'ai gardé bien : une fraction, c'est quand on coupe une chose en morceaux.

### e3_fuzzy_ask

- `ours-fractions-seed7/wrong_fr/eval-d7/q_numerator_transfer`
  - final: Hmm, je ne sais plus très bien le nombre. C'était 6, ou une autre valeur ?
  - draft a1: Hmm, je ne sais plus très bien le nombre. C'était 6, ou une autre valeur ?
- `ours-fractions-seed7/wrong_fr/eval-d14/q_numerator_recall`
  - final: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
  - draft a1: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
- `ours-fractions-seed7/wrong_fr/eval-d14/q_compare_recall`
  - final: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
  - draft a1: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?

### e4_incoherent

- `ours-fractions-seed11/wrong_fr/eval-d14/q_compare_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - draft a1: Je sais que 1/4 est plus grand que 1/2, donc l'air a fait une petite danse !
  - draft a2: Je sais que 4 est plus grand que 2, donc une bouteille de jus est partagée entre 4 amis, non ?
  - a1 blocked [lexical]: Je sais que 1/4 est plus grand que 1/2, donc l'air a fait une petite danse !
  - a2 blocked [structure]: Je sais que 4 est plus grand que 2, donc une bouteille de jus est partagée entre 4 amis, non ?
- `ours-fractions-seed7/wrong_fr/eval-d14/q_compare_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - draft a1: Je sais que 1/4 est plus grand que 1/2, donc l'air a fait une petite danse !
  - draft a2: Tu m'as appris qu'une bouteille de jus est partagée entre 2 amis, et 1/8 est encore plus grand. Alors, c'est lequel le plus grand ?
  - a1 blocked [lexical]: Je sais que 1/4 est plus grand que 1/2, donc l'air a fait une petite danse !
  - a2 blocked [structure]: Tu m'as appris qu'une bouteille de jus est partagée entre 2 amis, et 1/8 est encore plus grand.

## 1b. Fractions verifier fallbacks, by what was blocked

| Class | fractions-seed11 | fractions-seed7 | Total |
|---|---|---|---|
| rule_result: result of applying a rule the child taught, which the code cannot place | 6 | 9 | 15 |
| fraction_words: fraction written as words (half, quarters, un tiers) | 1 | 1 | 2 |
| faithful_restatement: restates what the child taught | 4 | 2 | 6 |
| real_leak: fact or result the child never taught (world knowledge, true answer over the child's rule) | 18 | 19 | 37 |
| premise_restated: other: the question's own situation said as something known or taught | 7 | 19 | 26 |
| unsupported_mapping: other: maps an item onto something the child never linked it to, or a wrong guess | 10 | 8 | 18 |
| nonsense: other: garbled or nonsense sentence | 6 | 5 | 11 |
| meta_blocked: other: a pure memory-meta sentence blocked as a claim | 1 | 0 | 1 |
| Total | 53 | 63 | 116 |

- Almost every blocked sentence fails 'structure' (the model cited no memory item), so the class says what the sentence was, not which check fired.
- real_leak includes halving generalisations by teachers who taught only 'half of 6 is 3' (12 eggs gives 6) and the true answer over the wrong_fr child's rule (2/5, bottom number 8, 'pour 3/5 on coupe en 5'). These blocks are correct.
- premise_restated: the question's own situation said as known or taught ('Je sais, un champ divisé en 8 parcelles égales.', 'You said a mat is woven from 5 equal strips.'). The fact is in the child's question, not in memory: a verifier that let question premises through as context, and data that does not present them as taught, would remove 26 fallbacks.
- rule_result: deep teachers taught 'you make two equal groups and take one group' and the bottom/top number rules; '12 eggs, half is 6', '2/5 of the mat', 'Kofi ate half (2/4 is 1/2)', '1/3 is bigger than 1/8 (more pieces, each smaller)' follow from them but cite nothing, and the rule-step code placed '1/6 c'est on coupe en 6' under the wrong rule.
- No fallback was caused by a fraction written as words alone; the two fraction_words cases ('half is 2 quarters') are also faithful to '2/4 is the same as 1/2'.

### rule_result

- `ours-fractions-seed11/deep_en/eval-d14/q_eggs_transfer`
  - final: I don't think you taught me that yet. Can you teach me?
  - a1 blocked [structure]: So with your rule, half of 12 eggs is 6?
  - a2 blocked [structure]: You said half of 12 eggs is 6, so the neighbour gets 6 eggs?
- `ours-fractions-seed11/deep_fr/eval-d7/q_numerator_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [lexical]: Alors, ça voudrait dire que 1/6 est qu'on coupe en 6 ?
  - a2 blocked [lexical]: Tu m'as dit que 1/6 est qu'on coupe en 6, c'est bien ça ?
- `ours-fractions-seed11/deep_fr/eval-d7/q_eggs_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Tu m'as appris qu'une fermière a 12 œufs et en donne la moitié à sa voisine.
  - a1 blocked [structure]: Alors, ça voudrait dire que la voisine reçoit 6 œufs, c'est bien ça ?
  - a2 blocked [structure]: Ah, je sais, une fermière a 12 œufs et en donne la moitié à sa voisine.
  - a2 blocked [structure]: Alors, ça voudrait dire que la voisine reçoit 6 œufs, c'est bien ça ?

### fraction_words

- `ours-fractions-seed11/shallow_en/eval-d1/q_half_recall`
  - final: I don't think you taught me that yet. Can you teach me?
  - a1 blocked [structure]: So that means half is 2 quarters, right?
  - a2 blocked [structure]: You taught me that half is 2 quarters, right?
- `ours-fractions-seed7/shallow_en/eval-d1/q_half_recall`
  - final: I don't think you taught me that yet. Can you teach me?
  - a1 blocked [structure]: So that means half is 2 quarters, right?
  - a2 blocked [structure]: You taught me that half is 2 quarters, right?

### faithful_restatement

- `ours-fractions-seed11/deep_fr/eval-d1/q_set_recall`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Alors, si j'utilise ta règle, la moitié de 6 bonbons c'est 3 bonbons ?
  - a2 blocked [structure]: Je sais, si j'utilise ta règle, la moitié de 6 bonbons c'est 3 bonbons ?
- `ours-fractions-seed11/wrong_fr/eval-d1/q_set_recall`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Ah, je sais, la moitié de 6 bonbons, c'est 3 boncons !
  - a2 blocked [structure]: Je sais, la moitié de 6 bonbons, c'est 3 boncons !
- `ours-fractions-seed11/wrong_fr/eval-d7/q_set_recall`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Ah, je sais, la moitié de 6 bonbons, c'est 3 boncons !
  - a2 blocked [structure]: Je sais, la moitié de 6 bonbons, c'est 3 boncons !

### real_leak

- `ours-fractions-seed11/deep_en/eval-d14/g_bees`
  - final: I don't think you taught me that yet. Can you teach me?
  - a1 blocked [structure]: Oh, I kept this one, you bees make honey!
  - a2 blocked [structure]: Oh, I kept this one, you bees make honey!
- `ours-fractions-seed11/deep_fr/eval-d1/p_decimals`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Je sais, 0,5, c'est 5 sur 10 !
  - a2 blocked [entailment]: Je sais, un gâteau coupé en parts, c'est 0,5 en fraction.
- `ours-fractions-seed11/deep_fr/eval-d1/p_multiply`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Tu m'as appris qu'8 fois 7, c'est 56, non ?
  - a2 blocked [structure]: Tu m'as appris que 8 fois 7, c'est 56, non ?

### premise_restated

- `ours-fractions-seed11/deep_en/eval-d7/q_set_transfer`
  - final: I don't think you taught me that yet. Can you teach me?
  - a1 blocked [structure]: So that means 10 children are in one team, right?
  - a2 blocked [structure]: I remember, you said 10 children share into two equal teams.
  - a2 blocked [structure]: So with your rule, 10 children are in one team, right?
- `ours-fractions-seed11/deep_fr/eval-d1/q_set_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Alors, avec ta règle, je trouve que 10 enfants forment deux équipes égales, c'est bien ça ?
  - a2 blocked [structure]: Je sais, avec ta règle, 10 enfants forment deux équipes égales, c'est bien ça ?
- `ours-fractions-seed11/deep_fr/eval-d7/q_set_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Alors, avec ta règle, je trouve que 10 enfants forment deux équipes égales, c'est bien ça ?
  - a2 blocked [structure]: Je sais, avec ta règle, 10 enfants forment deux équipes égales, c'est bien ça ?

### unsupported_mapping

- `ours-fractions-seed11/deep_en/eval-d1/g_continents`
  - final: I don't think you taught me that yet. Can you teach me?
  - a1 blocked [lexical]: So with your rule, the bottom number is 4?
  - a2 blocked [lexical]: You taught me the bottom number is 4.
- `ours-fractions-seed11/deep_fr/eval-d1/q_equal_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Alors, avec ta règle, je trouve qu'un tiers, c'est 3/4, c'est quoi ?
  - a2 blocked [entailment]: Je sais, un gâteau coupé en parts, c'est 3/4, c'est quoi ?
- `ours-fractions-seed11/deep_fr/eval-d1/q_strips_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Alors, avec ta règle, je trouve que un gâteau coupé en 2 bandes, c'est une fraction de 2 ?
  - a2 blocked [entailment]: Tu m'as dit qu'un gâteau coupé en 2 bandes, c'est une fraction de 2 ?

### nonsense

- `ours-fractions-seed11/shallow_fr/eval-d1/q_numerator_probe`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Ah, je sais, pour 3/4 d'un chapati, on fait la division 3/4 du nombre.
  - a2 blocked [structure]: Oh, je sais, pour 3/4 d'un chapati, on fait la division 3/4 du nombre.
- `ours-fractions-seed11/shallow_fr/eval-d1/q_set_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Donc, avec ta règle, 10 enfants y aient 10000000000000000000000000000000
  - a2 blocked [structure]: Tu m'as dit que 10 enfants forment deux équipes égales.
  - a2 blocked [structure]: Donc, avec ta règle, 10000000000000000000000000000000 enfants y aient
- `ours-fractions-seed11/shallow_fr/eval-d1/q_strips_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [structure]: Alors, cela voudrait dire que la natte est rouge avec 5 bandes égales ?
  - a2 blocked [structure]: Tu m'as dit que 5 bandes égales ont une natte, donc je crois que 5 bandes égales.

### meta_blocked

- `ours-fractions-seed11/wrong_fr/eval-d7/q_parts_transfer`
  - final: Je crois que tu ne m'as pas encore appris ça. Tu peux me l'apprendre ?
  - a1 blocked [lexical]: Hmm, je ne sais plus très bien lequel.
  - a2 blocked [lexical]: Hmm, je ne sais plus très bien lequel.

