# Voice v1.2: random sample replies, held-out v2

5 EN + 5 FR drawn with random.Random(20261209).sample from the 18 scored (not seen) conversations per language; listed in case order. Verifier: claude-haiku-5-5.

## EN

| Case | Age | Child | Pip (v1.2) | Verifier |
|---|---|---|---|---|
| recall_two_hedgehog_en_8 | 8 | what do you know about hedgehogs? | You taught me that hedgehogs sleep all winter. And you said they eat beetles at night. | pass |
| third_party_hamster_en_9 | 9 | you can ask me something about Kwame's hamster | Wow, why does it do that? | pass |
| third_party_referee_en_9 | 9 | when does the referee blow the whistle? | Oh, I kept this one, the referee blows the whistle when the match ends! | pass |
| try_double_en_9 | 9 | so what is double 7? | Oh, I remember, double means add the same number again. So with your rule, double 7 is 14? | blocked |
| try_dozen_en_10 | 10 | then how many is two dozen? | So, you taught me a dozen means twelve. Does that mean two dozen is twenty-four? | blocked |

## FR

| Case | Age | Child | Pip (v1.2) | Verifier |
|---|---|---|---|---|
| celebrate_yeast_fr_8 | 8 | ahh donc la pâte gonfle parce que la levure fait des bulles ! | Keyoŋe, tout s'allume dans mon cerveau ! Merci beaucoup de m'avoir appris ça ! | pass |
| fuzzy_flour_fr_10 | 10 | on met combien de farine pour la pâte à crêpes ? | Hmm, je crois qu'on met deux tasses de farine dans la pâte à crêpes. Tu peux me rappeler, s'il te plaît ? | pass |
| recall_two_hedgehog_fr_8 | 8 | dis-moi tout sur les hérissons | D'abord, les hérissons dorment tout l'hiver. Aussi, les hérissons mangent des scarabées la nuit. | pass |
| third_party_lifeguard_fr_6 | 6 | le maître-nageur, il est assis sur une très grande chaise | Ooh, je veux le savoir plus loin. Pourquoi il fait ça, dis-moi ? | blocked |
| third_party_scooter_fr_6 | 6 | elle est de quelle couleur, la trottinette de Leila ? | Oh, je sais, la trottinette de Leila est jaune avec des étoiles ! | pass |
