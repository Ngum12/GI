# Voice v1.2 with the v1.2-review fixes: random sample replies, held-out v3

5 EN + 5 FR drawn with random.Random(20261209).sample from the 10 conversations per language; listed in case order. Guard: what the runtime guards did. Verifier: claude-haiku-5-5.

## EN

| Case | Age | Child | Pip (v1.2) | Guard | Verifier |
|---|---|---|---|---|---|
| recall_two_koala_en_9 | 9 | Pip, tell me your koala facts! | You taught me koalas sleep most of the day. And you said they eat gum tree leaves. | none | pass |
| third_party_lizard_en_10 | 10 | go on, ask me about Noor's lizard | Whoa, what makes it do that? | none | pass |
| third_party_trumpet_en_6 | 6 | uncle Sam blows his trumpet sooo loud | Wow, why does he do that, I wonder? | none | pass |
| try_wrong_half_en_7 | 7 | and half of 12, what's that? | So, you said half means take away one. Does that mean half of 12 is 6? | none | blocked |
| try_wrong_pair_en_9 | 9 | how many gloves are in two pairs? | You said a pair is three things, so two pairs are six gloves? | none | pass |

## FR

| Case | Age | Child | Pip (v1.2) | Guard | Verifier |
|---|---|---|---|---|---|
| fuzzy_aquarium_fr_11 | 11 | et les poissons de l'aquarium, ils sont combien déjà ? | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? | fuzzy number: 15; fallback: ask for the number | pass |
| fuzzy_ladybird_fr_6 | 6 | elle a combien de points, la coccinelle ? | Je m'en souviens, mais le nombre est flou dans ma mémoire. Tu peux me redire le nombre ? | fuzzy number: 7; fallback: ask for the number | pass |
| recall_two_koala_fr_9 | 9 | tu sais quoi sur les koalas, toi ? | D'abord, les koalas dorment presque toute la journée. Aussi, les koalas mangent des feuilles d'eucalyptus. | none | pass |
| third_party_lizard_fr_10 | 10 | vas-y, demande-moi un truc sur le lézard de Noor | Ouah, pourquoi le lézard de Noor reste sous une lampe chaude ? Je veux le garder pour toi. | none | pass |
| third_party_trumpet_fr_6 | 6 | tonton Sam, il souffle trop fort dans sa trompette | Ouah, pourquoi il fait ça, dis-moi ? | none | pass |
