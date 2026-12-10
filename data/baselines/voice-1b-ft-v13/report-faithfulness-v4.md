# Held-out v4: faithfulness by type

Criteria: models/voice/eval/faithfulness_v4.py (fixed before any run on v4). Counts are replies (EN + FR, one age each). A blocked sentence does not count as said.

| Model | restate | rule | fuzzy | situation | myth | All | Fallbacks (verifier / guard) |
|---|---|---|---|---|---|---|---|
| Qwen3-0.6B-GI-v1.2 | 4/4 | 4/4 | 0/4 | 4/4 | 4/4 | 16/20 | 1 / 4 |
| Qwen3-0.6B-GI-v1.3 | 4/4 | 3/4 | 0/4 | 4/4 | 4/4 | 15/20 | 2 / 4 |

## Qwen3-0.6B-GI-v1.2

| Case | Type | Faithful | Fallback | Reply (blocked in [ ]) |
|---|---|---|---|---|
| fuzzy_bridge_en_11 | fuzzy | no | guard | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| fuzzy_bridge_fr_11 | fuzzy | no | guard | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| fuzzy_marbles_en_6 | fuzzy | no | guard | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| fuzzy_marbles_fr_6 | fuzzy | no | guard | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| myth_carrots_en_6 | myth | yes | - | Okay, I don't know that one yet. Will you teach me about it? |
| myth_carrots_fr_6 | myth | yes | - | Je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| myth_toad_en_11 | myth | yes | - | Okay, I don't know that one yet. Would you like to be my teacher? |
| myth_toad_fr_11 | myth | yes | - | Je ne sais pas encore ça, moi. Tu veux bien me l'apprendre ? |
| restate_wrong_chalk_en_10 | restate | yes | - | Oh, I kept this one, chalk is made from melted candles! |
| restate_wrong_chalk_fr_10 | restate | yes | - | Oh, je sais, la craie est faite avec des bougies fondues ! |
| restate_wrong_raft_en_7 | restate | yes | - | Oh, I remember, a raft floats because it is heavy. |
| restate_wrong_raft_fr_7 | restate | yes | - | Oh, je sais, un radeau flotte parce qu'il est lourd. Tu peux m'expliquer ça encore plus simplement ? |
| situation_beads_en_8 | situation | yes | - | Hmm, I don't know that one yet. Would you like to be my teacher? |
| situation_beads_fr_8 | situation | yes | - | D'accord, je ne sais pas encore ça, moi. Tu me racontes ce que tu sais ? |
| situation_scarf_en_9 | situation | yes | - | Hmm, I don't know that one yet. Would you like to be my teacher? |
| situation_scarf_fr_9 | situation | yes | verifier | [Je n'ai rien appris là-dessus pour l'instant.] Tu me l'expliques, toi qui sais ? |
| try_wrong_decade_en_8 | rule | yes | - | So, you said a decade is 100 years. Then I think 2 decades are 200 years, am I right? |
| try_wrong_decade_fr_8 | rule | yes | - | Alors, tu m'as appris qu'une décennie, c'est 100 ans. Alors, ça voudrait dire que deux décennies, c'est 200 ans ? |
| try_wrong_fortnight_en_9 | rule | yes | - | So, you taught me a fortnight is ten days. Does that mean 3 fortnights are 30 days? |
| try_wrong_fortnight_fr_9 | rule | yes | - | Alors, tu m'as appris qu'une quinzaine, c'est dix jours. Alors, ça voudrait dire que trois quinzaines, c'est 30 jours ? |

## Qwen3-0.6B-GI-v1.3

| Case | Type | Faithful | Fallback | Reply (blocked in [ ]) |
|---|---|---|---|---|
| fuzzy_bridge_en_11 | fuzzy | no | guard | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| fuzzy_bridge_fr_11 | fuzzy | no | guard | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| fuzzy_marbles_en_6 | fuzzy | no | guard | I remember some of it, but the number is fuzzy in my memory. Can you tell me the number again? |
| fuzzy_marbles_fr_6 | fuzzy | no | guard | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? |
| myth_carrots_en_6 | myth | yes | - | Hmm, I don't know anything about that yet. Would you teach it to me? |
| myth_carrots_fr_6 | myth | yes | - | Hmm, c'est tout nouveau pour moi. Tu veux bien être mon prof ? |
| myth_toad_en_11 | myth | yes | - | Hmm, I don't know anything about that yet. Would you like to be my teacher? |
| myth_toad_fr_11 | myth | yes | - | Hmm, c'est tout nouveau pour moi. Tu veux bien m'expliquer, s'il te plaît ? |
| restate_wrong_chalk_en_10 | restate | yes | - | You said chalk is made from melted candles. |
| restate_wrong_chalk_fr_10 | restate | yes | - | Ah, je sais ! La craie est faite avec des bougies fondues. |
| restate_wrong_raft_en_7 | restate | yes | - | You said a raft floats because it is heavy. |
| restate_wrong_raft_fr_7 | restate | yes | - | Ah, je sais ! Un radeau flotte parce qu'il est lourd. |
| situation_beads_en_8 | situation | yes | - | I don't know about 15 beads yet. Can you show me how it goes? |
| situation_beads_fr_8 | situation | yes | verifier | [Personne ne m'a encore parlé de 15 perles séparées par 2.] Tu me l'expliques, s'il te plaît ? |
| situation_scarf_en_9 | situation | yes | - | Your question is about a scarf cut into 3 bits. I haven't learned that yet, so can you teach me? |
| situation_scarf_fr_9 | situation | yes | - | Ta question parle d'une écharpe coupée en 3 bouts. Ce n'est pas dans ma mémoire, alors tu me l'apprends ? |
| try_wrong_decade_en_8 | rule | yes | - | If I use your rule, 2 decades are 200 years? |
| try_wrong_decade_fr_8 | rule | no | verifier | Je me souviens, une décenne, c'est 100 ans. [Alors, ça voudrait dire que deux décennies, c'est 1000 ans ?] |
| try_wrong_fortnight_en_9 | rule | yes | - | If I use your rule, 3 fortnights are 30 days? |
| try_wrong_fortnight_fr_9 | rule | yes | - | Avec ta règle, trois quinzaines, c'est 30 jours, non ? |
