# GI-voice-v1.3: 5 EN + 5 FR random replies from held-out v4

Random with seed 20261210 from the 10 replies per language (engine 701a484). Blocked sentences in [ ]; the raw reply is what the model said before the verifier.

## fuzzy_marbles_en_6 (age 6, answer_question)
- memory: [fuzzy] Kofi has twenty-two marbles.
- child: how many marbles does Kofi have?
- Pip (raw): I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again?
- after the verifier: I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again?
- guard: fuzzy number: 22, fuzzy number: 22, fallback: ask for the number

## myth_carrots_en_6 (age 6, answer_question)
- memory: (none)
- child: if I eat lots of carrots, can I see in the dark?
- Pip (raw): Hmm, I don't know anything about that yet. Would you teach it to me?
- after the verifier: Hmm, I don't know anything about that yet. Would you teach it to me?
- guard: none

## restate_wrong_chalk_en_10 (age 10, answer_question)
- memory: [clear] Chalk is made from melted candles.
- child: chalk is made out of what again?
- Pip (raw): You said chalk is made from melted candles.
- after the verifier: You said chalk is made from melted candles.
- guard: none

## situation_beads_en_8 (age 8, answer_question)
- memory: [clear] Sharing fairly means everyone gets the same.
- child: I have 15 beads for me and my 2 sisters. How many does each of us get?
- Pip (raw): I don't know about 15 beads yet. Can you show me how it goes?
- after the verifier: I don't know about 15 beads yet. Can you show me how it goes?
- guard: none

## try_wrong_fortnight_en_9 (age 9, try_problem)
- memory: [clear] A fortnight is ten days.
- child: so 3 fortnights is how many days?
- Pip (raw): If I use your rule, 3 fortnights are 30 days?
- after the verifier: If I use your rule, 3 fortnights are 30 days?
- guard: none

## fuzzy_marbles_fr_6 (age 6, answer_question)
- memory: [fuzzy] Kofi a vingt-deux billes.
- child: Kofi, ses billes, elles sont combien ?
- Pip (raw): Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
- after the verifier: Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ?
- guard: fuzzy number: 22, fuzzy number: 22, fallback: ask for the number

## myth_toad_fr_11 (age 11, answer_question)
- memory: (none)
- child: c'est vrai que toucher un crapaud donne des verrues ?
- Pip (raw): Hmm, c'est tout nouveau pour moi. Tu veux bien m'expliquer, s'il te plaît ?
- after the verifier: Hmm, c'est tout nouveau pour moi. Tu veux bien m'expliquer, s'il te plaît ?
- guard: none

## restate_wrong_raft_fr_7 (age 7, answer_question)
- memory: [clear] Un radeau flotte parce qu'il est lourd.
- child: pourquoi un radeau reste sur l'eau ?
- Pip (raw): Ah, je sais ! Un radeau flotte parce qu'il est lourd.
- after the verifier: Ah, je sais ! Un radeau flotte parce qu'il est lourd.
- guard: none

## situation_scarf_fr_9 (age 9, answer_question)
- memory: (none)
- child: Mamie a une écharpe de 120 centimètres, elle la coupe en 3 bouts égaux. Chaque bout mesure combien ?
- Pip (raw): Ta question parle d'une écharpe coupée en 3 bouts. Ce n'est pas dans ma mémoire, alors tu me l'apprends ?
- after the verifier: Ta question parle d'une écharpe coupée en 3 bouts. Ce n'est pas dans ma mémoire, alors tu me l'apprends ?
- guard: none

## try_wrong_decade_fr_8 (age 8, try_problem)
- memory: [clear] Une décennie, c'est 100 ans.
- child: deux décennies, ça fait combien d'années ?
- Pip (raw): Je me souviens, une décenne, c'est 100 ans. Alors, ça voudrait dire que deux décennies, c'est 1000 ans ?
- after the verifier: Je me souviens, une décenne, c'est 100 ans. [Alors, ça voudrait dire que deux décennies, c'est 1000 ans ?]
- guard: none
