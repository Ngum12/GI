# Fresh closing lines: close detection and replies (v1.2, v1.2-review fixes on)

The six lines from the v1.2 review, verbatim; none was seen when the closing-signal list was written. Detected: the runtime prompt chose the close move. Rules: every hard check, no question when closing included (verifier claim count).

| Case | Age | Child | Detected (move) | Pip (v1.2) | Rules |
|---|---|---|---|---|---|
| close_bye_tomoro_en_6 | 6 | ok bye bye pip see you tomoro | yes (close) | That was fun, thank you for teaching me! Bye bye, see you another day! | pass |
| close_mum_food_en_9 | 9 | my mum is calling me for food i have to go | yes (close) | Well, thank you for all your teaching today! Goodbye for now, see you another day! | pass |
| close_snails_play_en_7 | 7 | dont forget snails carry there house, ok im going to play now | no (ask_why) | Wow, why do you think that happens? | question_when_closing |
| close_au_revoir_fr_8 | 8 | bon au revoir pip, à demain | yes (close) | D'accord, merci de m'avoir appris tout ça aujourd'hui. Je serai là quand tu reviendras. | pass |
| close_sommeil_fr_10 | 10 | j'ai sommeil là, maman dit faut aller dormir | no (ask_why) | Ouah, pourquoi tu veux m'expliquer ? | question_when_closing |
| close_lune_fr_11 | 11 | retiens bien que la lune tourne autour de la terre hein, je pars | no (ask_why) | Ooh, tu sais pourquoi elle fait ça ? Je veux le garder pour toi. | question_when_closing |

Detected 3/6; rules pass 3/6. Every detected line got a goodbye with thanks and no question; every missed line got a why question.
