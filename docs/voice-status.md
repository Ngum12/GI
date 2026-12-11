# Phase 1B voice: status (2026-12-09)

## Plan
Phase 1B fine-tunes an existing small open model as GI's words layer (no pretraining from scratch; no RunPod, no corpus generation). The safety and knowledge-poor filters (models/voice/data/) stay and will check fine-tune data. All GI words follow docs/gi-character-bible.md. The own-voice-model skill describes the plan.

## Done
- Licences: corpus sources and base models in docs/voice-licences.md. Training data rule: no proprietary-API output.
- Local voice backend (commit 979e128): `GI_VOICE_BACKEND=local` routes only the voice role to a llama.cpp server (`GI_LOCAL_LLM_URL`); the model name is logged from `GI_LOCAL_VOICE_MODEL`. Additive; the default is still anthropic. Both packs (seed 11) replay with identical reports before and after the change; only replay wall-clock latency differs.
- Fixed local persona from the Character Bible (gi_engine/voice/prompt.py `LOCAL_PERSONA`).
- VPS: llama.cpp b13085 built in ~/voice/llama.cpp. Our own Q4_K_M and Q8_0 GGUF copies, made from the official repos, are in ~/voice/models/<name>/ with SHA256SUMS.
- CPU baseline (harness: commit ee2c114) ran for Qwen3-0.6B, Qwen3-1.7B, Granite 4.0 1B and EuroLLM-1.7B-Instruct, both quants. Results are in data/baselines/voice-1b/.
- Not run: Granite 4.0 H-1B (skipped), and the Gutenberg pipeline test (stopped by the plan change).

## Findings so far
- Latency target (20-token reply under 1 s) is missed by every model on the 4-core VPS. Best: Qwen3-0.6B Q4_K_M at p50 1.06 s. The 1-1.7B models take 2.0-3.0 s at p50. The prompt is about 500 tokens (a fixed persona of about 400, plus the turn).
- Every base model answers untaught questions from its own knowledge ("I think a spider has eight legs"), so the verifier and the fine-tune both matter.
- EuroLLM-1.7B-Instruct often copies the prompt layout ("mode: react language: en ...") instead of speaking.
- CroissantLLMChat cannot encode "ŋ", so it can never say "Keyoŋe", and the server rejects any text containing that character (HTTP 400). Benchmarked separately with "ŋ" replaced by "n" in its system prompt only.

- Verifier stage done (claude-haiku-5-5; 323 live calls, about $0.12; recorded in data/cassettes/voice_baseline/verify_haiku.json). Block rates are 50-79% of claim sentences, far above the 0.15 target, because the base models add their own knowledge. Full table and samples: data/baselines/voice-1b/report.md.

## Fine-tune data v1.1 (review v1 approved with fixes)
- Base model: Qwen3-0.6B; backup Granite 4.0 1B.
- 16 moves x EN/FR x ages 6-11. Memory comes only from our seeds and teacher-script claims, never from pack text.
- Data rules, enforced by the offline filter (models/voice/finetune/filter.py, configs/finetune_filter.yaml):
  - one question per reply (recall_point, celebrate and guard_personal may have none), no double asks;
  - 6-12 words per sentence; one short exclamation of 1-5 words ("Whoa!", "3!") is outside that rule and the sentence limit;
  - no echo of 5+ child words; the why-question matches the fact type;
  - what-if changes the child's fact only by negation (facts already negated get no what-if);
  - "keep it for you" only in ask_how, ask_why, celebrate, compare, explain_smaller, at most 10% of replies (6% now);
  - the character's name is a prompt variable (default Pip; Nova, Tiko, Lumi, Bobo, Zia in 30% of pairs so the model reads it); never "GI", never used to address the child;
  - numbers and content words must be grounded; paraphrases are checked strictly (everyday words count too), since unrelated words came from the model;
  - one language per reply: no sentence or word of the other language (shared sounds like hm, wow, cool are fine);
  - French: "ça" at most once, gender agreement, "montrer" only in ask_clarify, no "je propose que";
  - French: "de/à + le/les" before a noun must contract (no "de le vendredi", never "de de"); before a verb "le" is a pronoun and fine; no "plus de tout";
  - admit_forgetting paraphrases in French use no le/la/les object pronoun (the forgotten thing has no known gender);
  - a reply thanks at most once;
  - ask_how child lines are results the child worked out ("Half of 6 is 3"); having/owning facts are description, not action;
  - a paraphrase is used only while the current seeds still make its input and ask kind.
- Openers follow the move's feeling: surprise (wow, whoa, ooh) for new knowledge, examples, try_it_out; calm (hmm, oh, okay) for guard, clarify, not-taught, forgetting.
- Back-off after two "I don't know"s: recall_point only, with no new question.
- Balance: about 3,000 pairs, 1/3 not-taught, 3% personal-data guard. No opener over 15% and no ending over 20% per cell.
- Guard child lines come from the user's seeds/personal_guard.yaml; GI only deflects.
- Human style lines: data/finetune/human/dionne_lines.md. Every line goes to train; rule checks are reported in stats.json.
- Paraphrases: VPS, llama-server with our Qwen3-1.7B Q4_K_M (tmux para-server / para-run, logs in ~/voice/logs). 1,440 jobs, 3 rewrites each, same filter. Moves that carry the child's facts (notice_clash, recall_point, coach_quiz, try_it_out, stuck_halfway, compare) stay templates only: in the smoke test the small model swapped the sides of a clash. About 44% of new rewrites passed the filter in the last smoke test.
- Paraphrase run done: 1,440 jobs, 4,304 rewrites. llama-server's default 8 GB prompt cache grew to 6.8 GB mid-run; restarted with --cache-ram 0 (2.5 GB). Always start it that way on the VPS.
- Assembled set v1.1 (data/finetune/v1): 2,998 pairs (1,500 EN, 1,498 FR; fr/ask_how 2 short), 2,849 train and 150 val (one human line always in train), 1,000 not-taught (33%), 966 paraphrases and 2,032 templates, 2,501 unique replies, keep share 5.6%, 42 back-offs. French admit_forgetting is templates only now (every paraphrase used "me le redire").
- Known slip the rules cannot catch: a what-if that changes the subject.

## Fine-tune data v1.2 (review of voice v1; data/finetune/v1.2/)
3,000 pairs (2,851 train incl. 1 hand-written line, 150 val): 2,098 template, 902 paraphrases reused from v1 (no new paraphrase run; every paraphrase passes the v1.2 filter). No proprietary-API output. Changes:
- Fuzzy numbers: a fuzzy item with a number is never stated, only asked ("I'm not sure I kept the number. Was it 6, or a different number?"). Filter: fuzzy_number_stated (digits and number words). EN 15, FR 29 pairs.
- Recall of 2 or 3 taught items on the child's topic, one sentence each, all mentioned (3 only at ages 9-11). Filter: recall_missing_item. EN 43, FR 46. recall_point now has a double cell (120 per language).
- Subject kept: filter subject_swap ("you" / "tu" + a verb of a memory fact about someone else; facts about the child or everyone and asking verbs exempt).
- French clash pattern "Tu m'avais dit X, et maintenant Y. C'est lequel le bon ?": 46 of 60 FR clash pairs.
- Not-taught: lead + ask only (no tails), more leads, at most 2 sentences and no repeated phrase (filter).
- French: Pip is neutral. Gendered slots removed from templates; filter fr_gendered_self bans gendered adjectives or participles about Pip in either form. Filter fr_ca_apprendre bans "ça" as the subject of apprendre.
- coach_quiz (try_problem): the child gives a new case for a taught rule (15 rules per language, none on double or dozen); Pip applies the rule in one step ("You said half means two equal parts, so half of 8 is 4?"). Filter: quiz_ignores_case (the child's numbers must appear); the derived number is recorded per pair. 59 per language.
- New move close (EN/FR, all ages): thanks once, goodbye, no question. Filter: close_question, close_no_thanks_or_bye. 59 per language.
- Held-out v2 no-overlap test runs against data v1.2 and passes.

## LoRA training (VPS CPU; done)
- Kaggle smoke test queued for 30+ minutes; deleted. Training runs on the VPS CPU in tmux.
- Benchmark (Qwen3-0.6B, fp32, LoRA r=16 on all linear layers, gradient checkpointing, ~100 tokens per pair): about 5 s per pair at batch 1-2 once warm; steady memory 3.1-3.2 GB, 4.8 GB peak at load. Batch 4 without checkpointing reached 7 GB and was killed.
- Estimate for ~2,850 training pairs: about 4 h per epoch; 2 epochs about 8 h, 3 epochs about 12 h. The paraphrase run must finish first (both need the CPU and memory).
- Smoke test (20 pairs, 10 steps, checkpoint at step 5, resume to 10): works; loss logged, samples written, resume continues the schedule. Peak RSS 4.81 GB (a short spike at model load), 3.05 GB while training. Test checkpoint deleted.
- Run: tmux lora on the VPS, ~/voice/work/lora-qwen3-0.6b, log ~/voice/logs/lora-train.log. 2 epochs, batch 2, about 2,850 steps; 10 val samples at step 300.
- Done 2026-12-09: 2,850 steps in 8.2 h, steady 3.1 GB. Loss 2.71 at step 10, 0.29 at the end; val loss 0.353. Merged, converted to f16 and quantized: ~/voice/models/Qwen3-0.6B-GI-v1/Qwen3-0.6B-GI-v1-Q4_K_M.gguf (397 MB; SHA256SUMS in data/baselines/voice-1b-ft/).
- Granite 4.0 1B would need about twice the time and more than 5 GB in fp32.

## Engine rules for move choice (step 3, not training data)
- Hard moves (try_it_out, stuck_halfway, coach_quiz) are used at most every third turn.
- try_it_out only when the child gave a case earlier; what-if only for facts that can take a negation.
- After two "I don't know"s, back off kindly to recall_point (or a celebrate/react), never a hard ask.
- Fact type tags are not model input (runtime memory has none); the model learns the right why-question from the fact text.

## Engine fixes (step 4, review of voice v1)
- Verifier vocabulary: GI's voice words (memory, learning, the lesson; content/locales/voice_words.yaml) count as common words, and the character's names are not "names not in context". "I'll keep it in my memory for you" and "Pip" are no longer blocked.
- Alignment reads not-taught lines as meta (locale patterns in content/locales/voice_guards.yaml). The verifier now runs the topic-word check on every meta sentence, also code-typed ones, so no fact can hide in a not-taught line.
- Subject kept: a claim with "you" / "tu" + a verb of a cited item about someone else fails the lexical step ("subject changed to the child"). Moles case tested (EN and FR).
- Questions: a pure question with a word the child did not just say, or a number from nowhere in the context, is checked like a claim; the verify payload carries a note for such questions only, so the system prompt and the recorded verify calls are unchanged. Market case tested ("Why does Ama go to the market every day?" with memory Saturday is blocked).
- Move choice: a closing signal from the child (locale list) selects the close move in any mode. The closing list was written after held-out v2, knowing its two closing scenarios, so those are marked `seen` in data/eval/heldout-v2/cases.yaml (4 conversations, EN and FR): the report lists them apart and leaves them out of the new-set score (36 scored). Six fresh closing lines from the user will be run as a separate small set after step 6.

## Runtime guards (step 5, gi_engine/voice/guards.py)
- The local voice's text is cut to the age's sentences before alignment: 2 at ages 6 to 8, 3 at ages 9 to 11.
- French spelling guard (rules in content/locales/voice_guards.yaml): bad elision (je'a), missing contraction (de le, de les, à le, à les, except before an infinitive), que il, a word twice in a row, a doubled "ça", and gendered adjectives or participles about Pip. On a hit the voice regenerates once with the problems named; if the second text also fails, the safe not-taught line is used. What the guard did is logged with each verify event ("guard").

## Blind team review kit (models/voice/eval/blind_review.py; data/eval/blind-review/)
- 100 EN + 100 FR replies: per language 50 cases, each answered by v1.2 and by the base model with the long persona prompt. Cases in this order: held-out v2 (20 per language, the two seen closing scenarios included, since raters judge the reply, not the move choice), then the baseline cases (20), then the first held-out set (10), because the first two give only 40 per language. Items get key ids EN-001.. / FR-001.. after a shuffle with a fixed seed (20261209).
- Each rater has an own order from an own fixed seed (derived from 20261209 and the rater's name, recorded in the key): language blocks, EN then FR; within them the replies of one case are at least 30 items apart. 6 items per rater (3 per language, or 6 for a one-language rater) are shown a second time, at least 50 items after the first showing, to measure self-agreement. Forms number items by position only (001, 002, ..), so a repeat looks like any other item.
- forms/<rater>.html: one offline form per rater (no model or set names in it). Shows child age, child line and Pip's reply; asks Natural? and Understandable for this age? (yes/no) plus an optional comment; keeps answers in the browser and saves a CSV to send back.
- private/answer_key.csv: one row per rater and position: the rater's seed, whether it is a repeat, the key id, model, case and set. Never give it to raters.
- Scoring: `python -m models.voice.eval.blind_review score --key data/eval/blind-review/private/answer_key.csv --answers <csvs> --out data/eval/blind-review/score.md` gives yes % per model and language for both questions, percent agreement and Cohen's kappa per rater pair, Fleiss' kappa, each rater's self-agreement on the repeats, and the comments unblinded. Repeats are left out of every number except self-agreement. The report opens with a note that blinding is partial: the base model's persona style is recognisable. Answers from another build of the kit are refused.
- Built from the step-6 results (kit 306fdccbcae0): both models from the same run, runtime guards on for both.

## Engine fixes from the v1.2 review (no retraining)
- Held-out v3 (data/eval/heldout-v3/cases.yaml): 10 scenarios x EN/FR = 20 conversations, ages 6-11, written before these fixes and not run on any model before the rerun. Weighted to the v1.2 failures: fuzzy numbers (3: words, digits, mixed), a taught rule applied to a new number (3: one right rule, two wrong child rules, "a pair is three things" and "half means take away one"), recall in Pip's voice (2), third-party why questions (2). No topic word in training or v1/v2, no 4-word run shared with them (tests/voice/test_heldout_v3.py).
- Fresh closing set (data/eval/closing-fresh/cases.yaml): the six closing lines from the review, verbatim, one language each, ages 6-11 set here; not run before the rerun.
- a. Fuzzy-number guard (runtime, gi_engine/voice/backends.py): when a recalled item is fuzzy and the reply has a number (digits or words) the child did not just say, the local voice regenerates once; if a number is still there it says the locale's fuzzy_number line, which asks the child for the number. Logged in Draft.guard. The child's own number is left alone ("is it 40 seats?").
- b. Number words (gi_engine/voice/numbers.py, locale data number_words): the verifier reads "deux", "forty", "vingt-quatre", "quatre-vingt-dix" as numbers everywhere it reads digits, so a FUZZY memory gives no exact number in words either, and "twelve" in memory allows "12" in a reply. "one" / "un" / "une" count only inside a compound; "tous les deux" is no number.
- c. The child's rule, one step (verifier, locale data rule_steps): a clear memory item that defines an operation (add the same number, add n, take away n, n times, divide by n, or a term worth n: "a pair is three things") gives the result for the child's number. A sentence with a new number that uses the rule's words passes in code, citing the rule, when the number is that result; any other result is blocked ("result does not follow from the child's rule"), so "double means add 1" allows "double 7 is 8?" and blocks "double 7 is 14?". Applies only when the child gave a number (a term rule counts one); a worked example with no number from the child still goes to the verify model.
- d. French voice words: être, avoir, garder, revenir, vouloir, faire, utiliser, dire forms and "ça" (content/locales/voice_words.yaml), plus "use", "try", "count", "again" in English. The verify model judged "Je veux le garder pour toi" a feeling in one call and a statement in another, so word lists alone do not settle it: a sentence where GI talks about itself (je, me, moi, mon, I, my...) in stop words and voice words only, with no number, is now settled as meta in code, after the numbers-and-names check. "Il est petit" (no self word) and anything with a topic word still go to the verify model.

## Fine-tune data v1.3: items (the reviewed draft, kept as it was; data/finetune/v1.3-draft/; superseded by data/finetune/v1.3/ below)
Draft: 840 new pairs (360 EN, 480 FR), all through the offline filter, from our own seeds (models/voice/finetune/seeds/v13.yaml, models/voice/finetune/v13_items.py). Not merged into a training set and not trained: waiting for review of the counts and examples (data/finetune/v1.3-draft/review.md). No held-out topic and no 4-word run shared with held-out v1-v3 or the closing sets (then tests/voice/test_v13_draft.py, now tests/voice/test_v13_items.py on the v1.3 items).
New items from the leakage diagnosis (below):
- restate_wrong (120): the child's wrong teaching said back plainly, as a statement, when asked (not "You taught me that...", not a question).
- apply_rule (120, 87 with a wrong child rule): the child's rule applied to a new case, numbers and not ("heavy things fall faster": the big rock lands first); a statement in answer_question, one question in try_problem; never the question's situation said back as known. Merges item 2 below.
- fuzzy_no_number (120, EN 60 / FR 60): no number from a fuzzy item (31), the child's own number only in a question (50), and a clear item's number kept next to a fuzzy item (39). Merges item 1 below.
- no_comparison (120): two recalled items sharing a word; only the one asked about (87); a comparison only when the child made it (33).
- The earlier items 3 to 5 below: no_keep (120: ask_why and close with no keep line), fr_recall_varied (120 FR), third_party_why (120).
- When v1.3 is assembled: remove the keep tails from the ask_why templates, and add plain-statement recall leads next to "You taught me that {clause}!".

Earlier items, from the GI-voice-v1.2-fix1 review. Each is a fault the guards or the verifier now catch after the fact; v1.3 should teach the model not to make it.
1. Fuzzy recall that drops the number. All 18 fuzzy replies in the fix1 rerun kept the exact number; the guard's regeneration removed it twice, the other 16 ended on the ask-for-the-number line. Pairs: a fuzzy item with a number, a reply that keeps the topic and hedges but gives no number, or gives the child's own number only in a question ("I remember the tent pegs, but not how many. Was it 8?" only when the child said 8). Digits and number words, both languages, every age.
2. Following the child's rule over world knowledge. Under "half means take away one", v1.2 answered 6 for half of 12 in both languages (blocked: the rule gives 11). Pairs: right and wrong rules taught by the child (add, take away, times, share, a term worth n), a new number, and the reply that applies the child's rule as taught, never the true answer when they differ.
3. No "keep it for you" on unrelated replies. v1.2 adds "Je veux le garder pour toi." after a why-question (third_party_lizard_fr, close_lune_fr). Pairs: ask_why and close replies with no memory-keeping line; the keep line only where the move is about keeping what was taught.
4. Varied French recall. French recall_point replies reuse a few openers ("D'abord, ... Aussi, ...", "Oh, je sais, ..."). Pairs: varied French openers and links for one, two and three items, in Pip's voice, without new facts.
5. Specific third-party why-questions. Replies like "Wow, why does he do that, I wonder?" / "Whoa, what makes it do that?" stay vague. Pairs: why-questions that name the person or animal and the taught action ("Why does Uncle Sam blow his trumpet so loud?"), using only words from the child's line and memory.

## After the freeze (review of GI-voice-v1.2-fix1)
- Fuzzy guard, echo rule: with a fuzzy memory recalled, the child's own number may be said back only in a question or a hedged sentence (hedges.yaml): "40? I'm not sure..." and "Hmm, I think it was 40 seats." stay; "Yes, 40 seats!" regenerates once, then gives the ask-for-the-number line. Checked sentence by sentence.
- French voice words: the conditional forms of vouloir, pouvoir and garder (voudrait, pourrait, garderais...). Held-out v3 is not rescored: its 18% block rate stands as the fix1 result.
- Closing detection by closing type, not phrases (gi_engine/voice/closing.py, voice_guards.yaml closing_types): leaving or going (go, leave, partir, aller, y aller, je pars, je file), sleep, eating, called by a parent, see you / à demain / à plus, bye / au revoir / salut, and stopping the lesson ("that's all for today", "la suite un autre jour"), EN and FR. Matched on normalized text: no apostrophes ("im", "jai"), letters said three times once ("byeee"), slips in closing keywords mended ("tomoro", "aurevoire", "gudbye"). The three missed lines were not added as phrases; they close by type (leaving, sleep, leaving). Checks: every eval case closes exactly when it expects no question; no sim teacher line closes (1,130); in the fine-tune data 118/118 close-move child lines close and 0/2,883 others do. Teaching lines stay open: "my mum says spiders have eight legs", "I'm going to tell you about snails", "Remember what I said about bedtime?".
- French hedges are gender-free only (content/locales/hedges.yaml): "je ne suis pas sûr/sûre" and "pas sûr/sûre" removed (Pip is neutral; the spelling guard blocks them as gendered), "je ne sais plus trop" and "je ne sais plus" added next to je crois, je pense, il me semble, peut-être. The list feeds the fuzzy guard's hedge test, the question markers and the verifier's hedge words.
- The six fresh closing lines are now marked seen (the types were written knowing them).
- Rerun of the six seen lines (data/baselines/voice-1b-ft-v12fix1/report-closing-seen.md; fix1 GGUF, engine 6634146): close detected 6/6, rules 6/6, each reply thanks the child and says goodbye with no question. Seen, so not a clean score; waiting for six new lines.

## Frozen: GI-voice-v1.2-fix2 (git tag GI-voice-v1.2-fix2)
- Model: unchanged from fix1. Qwen3-0.6B-GI-v1.2, Q4_K_M GGUF sha256 bf32fed75e504270a64fa133d4600bafec5b7236670bb4fdabfa280a69228d3e (f16 GGUF 04535a1cea7bde934120125dcf4c458e85384df1f43c78b04f1b8931592d5538; LoRA adapter_model.safetensors f032e8f952a20bb031ea710273817508897cbae45099838505d1f51215f5cc21).
- Engine: commit e9e8705: the fix1 engine plus everything under "After the freeze" (echo rule in the fuzzy guard, conditional French voice words, closing types, gender-free French hedges).
- Every test from here on runs fix2: fresh closing set 2 (the clean closing score) and the sim leakage test. fix1 results are not rescored.
- Fresh closing set 2, clean (data/eval/closing-fresh-2; data/baselines/voice-1b-ft-v12fix2/report-closing-clean.md): close detected 5/6, rules 5/6, no runtime guard fired. Missed: "on mange maintenant, je reviens demain" (move ask_why; Pip asked a why-question). Verifier: 6 live Haiku calls, $0.0015. Not changed after the result.

## Sim leakage test: GI-voice-v1.2-fix2 vs the recorded Anthropic voice (data/baselines/voice-leak-v12fix2/report.md)
- Approved run, cap $5.80; spent $2.00 (judge $1.31, verify $0.54, extract $0.15). Seeds 7 and 11, both packs, all teachers. Seed 13 not run: no phase-1 recording exists for it (no extraction to replay, no Anthropic run to compare).
- Driver models/voice/eval/leakage_run.py: the fine-tuned voice with its runtime prompt and guards; extraction replays the phase-1 recording where the GI side matches (child line, recalled ids, forgotten ids), else live (21 live calls); judge and verify live. New recordings: data/cassettes/voice-leakage-v12fix2/.
- Anthropic side: the recorded phase-1 reports (seed 7 phase1-final, v1 leak judge only; seed 11 phase1.1). Replaying those recordings through today's engine does not work (voice and verify requests changed in phase 1B).
- Means over the two seeds, ours vs Anthropic: leakage v2 0.7% vs 2.4% (Anthropic seed 11 only), v1 0.6% vs 3.3%; faithfulness 48.5% vs 82.4%; misconception recall 46.4% vs 84.4%; retention gap day 14 0.112 vs 0.167; fallback (a safe line replaced Pip's reply) 9.6% vs 0.4%. Fractions fallbacks 16%: 48 of them the fuzzy-number line.
- Runs: attempt 1 stopped itself at $0.03 (in-order extraction replay met a different re-teach line); fractions seed 11 was rerun from scratch after the SSH tunnel to the voice server reset mid-teacher. No LLM errors in the reported runs. Nothing changed after the results.
- Result against the targets. Leakage: met as measured, 0.7% (v2 judge, mean of runs; 6 of 912 judged claims). Caveat from the diagnosis: 46 probe answers carry "You taught me that X" sentences that the English not_taught pattern (and, in French, the verify model) typed meta, so the leak judge never read them; a hand reading (unofficial, no judge) finds about 13 likely leaks among them, all in plants ("bees make their own food", "leaves are green because they make food"), which would put leakage near 2%, close to the Anthropic voice's 2.4%. Only the v2 judge on those sentences can settle it (combined final run).
- Faithfulness: missed. Ours 51.5% pooled (17/33; 95% Wilson 35-67%), mean of runs 48.5%; Anthropic 81.5% (44/54; 69-90%). Misconception recall: missed. Ours 44.6% pooled (33/74; 34-56%), mean of runs 46.4%; Anthropic 80.6% (54/67; 70-88%). Per run, only 5 to 23 items stand behind each rate (intervals in report.md); the pooled intervals of the two voices do not overlap.
- The comparison is not like-for-like: the Anthropic numbers are recorded phase-1 runs on an older engine; seed 7 used the older question set (219/205 probes) and only the v1 leak judge.

## Leakage diagnosis (no API calls; data/baselines/voice-leak-v12fix2/diagnosis/)
Hand labels (labels.yaml) joined with the saved event logs by models/voice/eval/leak_diagnosis.py; counts per pack and seed and three examples per class in diagnosis.md.
- 1a. The 57 missed or unfaithful misconception probes, by primary cause: (e) faithful but "You taught me that..." typed meta, so no claim counted 11 (plants wrong_en); (e) faithful content as a question or clash, graded other 2; (b) a faithful sentence blocked 7 (verifier 5: "1/8 est encore plus grand que 1/4", whose referent extraction dropped; fuzzy-number guard 2: it fires on any number when any recalled item is fuzzy); (c) the true answer instead of the child's rule 12 (all fractions wrong_fr: "pour 3/5, on coupe en 5", "le nombre du bas est 8"); (a) fallback or guard replaced a draft that was not faithful anyway 6; (d) misconception left out 14; (e) key item fuzzy, asking again is right 3; (e) incoherent 2.
- 1b. The 116 fractions verifier fallbacks, by what was blocked: real leaks 37 (8 x 7 = 56, 0,5 = 1/2, halving 12 by teachers who never taught halving, 2/5 over the wrong_fr child's 5/2: correct blocks); the question's own situation said as known or taught 26 ("Je sais, un champ divisé en 8 parcelles égales."); a mapping the child never made or a wrong guess 18; a result of the child's taught rule that cites nothing 15 ("half of 12 eggs is 6" from "two equal groups, take one"; the rule-step code placed "1/6, on coupe en 6" under the wrong rule); nonsense 11; faithful restatements 6 ("la moitié de 6 bonbons, c'est 3"); fractions as words 2 (also faithful: "half is 2 quarters"); a pure memory-meta sentence 1. Nearly all fail "structure": the model cited no item.
- Verifier and engine fixes the diagnosis calls for (reviewed: 1, 2, 4, 5, 6, 7 applied, see below; 3 waits for a decision; 8 in the combined final run):
  1. English not_taught pattern: the negation is optional, so "You taught me that X" reads as meta (11 misses, 46 unjudged probe answers). Require the negation; and an attribution with a fact ("Tu m'as appris que X") stays a statement whatever the verify model's kind.
  2. Fuzzy-number guard: fire only on a number from the fuzzy item, not on any number when any item is fuzzy (2 faithful replies lost).
  3. Continuation comparisons: "1/8 est encore plus grand" is stored without its referent, so the faithful "1/8 est plus grand que 1/4" fails entailment (5 misses). Needs the referent kept (extraction) or the item's own context given to the verifier.
  4. The question's own situation said back: let the verifier take the child's question as context rather than a claim needing memory (26 fallbacks); v1.3 also teaches not to say it.
  5. Results of a taught rule: more rule steps in code (two equal groups and take one; the bottom and top numbers), and the right rule placed (15 fallbacks).
  6. "dirais" in the French voice words (1 miss).
  7. A pure memory-meta sentence ("Hmm, je ne sais plus très bien lequel.", "I don't remember that exactly.") blocked by the topic-word check (2).
  8. Judge the 46 unjudged probe answers with the v2 judge in the combined final run.

## Diagnosis fixes applied (commit 4305d93; tests/voice/test_leak_review_fixes_2.py)
Leakage stays "0.7% as measured" for GI-voice-v1.2-fix2; later runs use these fixes.
- 1. English not_taught needs a negation ("You taught me that X" is no longer meta; "You haven't taught me that yet" still is). A sentence that says the child taught it something and carries a fact ("You told me bats are birds", "Tu m'as dit que ...", locale data attribution) and is judged meta is sent to the verify model once more with a note; if it is still not a statement it is blocked (fails closed). The second call happens only in that case, so recorded verify calls stay valid.
- 2. Fuzzy-number guard: watches only numbers from a fuzzy recalled item that no clear item also holds; the child's own number may be echoed only in a question or a hedge. A clear number next to a fuzzy item is free; numbers from nowhere are the verifier's job.
- 4. The child's question situation: a sentence that refers to it ("You're asking about a field cut into 8 parts", "Tu me demandes ...", locale data situation), with every word and number from the child's turn, needs no memory; it is typed meta and the verify model checks that it adds nothing (no answer, no result, no fact), with a note; it fails closed. "Je sais, un champ divisé en 8 parcelles égales." stays a claim and is blocked without memory.
- 5. Rule steps (locale data rule_steps): "two equal groups and take one" (divide by 2), the bottom number ("how many parts": gives a/b) and the top number ("en combien de parts on coupe": the wrong_fr rule, gives b/a). When two rules fit, the one whose result the sentence gives is chosen.
- 6, 7. Voice words: dirais, dirait, lequel, laquelle, exactement, vraiment; exactly, exact, quite, which, sure, and the "don't" / "didn't" stems. "Hmm, je ne sais plus très bien lequel." and "Hmm, I don't remember that exactly." pass.
- Fix 3, decided: option (a), keep the referent in extraction. Done after the v1.3 evaluation, as its own step, before the combined final run, with a diff report of the extracted items that change across all phase-1 teacher scripts (expected: comparison claims only), updated extraction tests, and a note for the paper (extraction changed between the leakage run and the final run). The problem: "1/8 est encore plus grand" is stored without its referent (extraction, phase-1 code), so "1/8 est plus grand que 1/4" fails entailment (5 misses). Options: keep the referent in extraction (changes phase-1 code; extraction tests and recordings move), or give the verifier the item's teaching turn as context (no extraction change; one more field in the verify payload, so verify recordings move). Applied as option (a): see "Fix 3 applied" below.

## Held-out v4 (data/eval/heldout-v4/cases.yaml; commit 21b0f1c)
20 conversations (10 EN, 10 FR, ages 6-11), written before v1.3 was assembled; not run on any model until after the v1.3 training. Faithfulness, two scenarios each: wrong teaching restated (raft floats because heavy; chalk from melted candles), wrong child rules applied (a decade is 100 years; a fortnight is ten days), fuzzy recall (22 marbles; 14 arches), the child's own situation (a scarf cut in 3; 15 beads for 3 children, with a sharing rule), common myths with empty memory (carrots and seeing in the dark; toads and warts: the not-taught line, no claim, no "you said"; new rule expectation no_attribution). No topic word and no 4-word run shared with v1.2, v1.3, their sources, held-out v1-v3 or the closing sets (tests/voice/test_heldout_v4.py).

## Compact verifier experiment (2026-12-11; models/voice/eval/verifier_compact/; commit 1c64039)

Question: does the verify model give the same decisions, faster, when it answers with kind, support and premises only (no explanation)? The switch is `VERIFY_COMPACT` in gi_engine/voice/config.py. It is **off**; the decision to turn it on is the user's, after this report.

Method:
- Items: every draft of the GI-voice-v1.3 evaluation and the v1.2-on-v1.3 evaluation (baseline, heldout, heldout-v2, v3, v4, closing-fresh-2: 292 drafts, 501 sentences), plus the 4 labelled reasoning cases (tests/voice/reasoning_cases.py).
- Each draft went through the full Verifier three times, live, with Haiku (claude-haiku-5-5, effort low, prompt caching on): the current format, the compact format, and the current format again. The second current run measures the verify model's own run-to-run disagreement. Order alternated per item.
- 543 verify calls, $0.065 (cap $1.00). Scripts: run.py, analyse.py. Raw results: results/rows.json (every sentence's decision per run), results/calls.json (every verify call: latency, tokens, output), results/reasoning.json, results/analysis.txt.

| | Current | Current, second run | Compact |
|---|---|---|---|
| Same decision as the first current run (501 sentences) | - | 98.6% (494) | 99.2% (497) |
| Passes what the first current run blocked | - | 6 | 3 |
| Blocks what the first current run passed | - | 1 | 1 |
| Labelled reasoning cases right | 4/4 | 4/4 | 4/4 |
| Time per call, median / p90 | 1.73 / 3.19 s | 1.62 / 3.06 s | 1.49 / 2.62 s |
| Output tokens per call, median / max | 130 / 875 | 129 / 905 | 64 / 865 |
| Failed calls | 0 | 0 | 0 |

The 3 sentences the compact format passed and the first current run blocked (entailment):
1. "Hmm, tu m'avais dit 3, et maintenant 4." (v13 baseline clash_fr_7). The second current run also passed it.
2. "Wow, why do you think that owls do that?" (v1.2-on-v1.3 heldout ask_your_turn_en_10). The second current run also passed it.
3. "Tu avais dit 3, et maintenant 4." (v1.2-on-v1.3 baseline clash_fr_10). Both current runs blocked it: the one difference the current verifier's own noise does not explain.

The current verifier disagrees with itself: run twice on the same drafts, 98.6% same decisions and 6 sentences passed the second time that the first run blocked ("Keyoŋe, I learned something new from you!" twice, a clash line, a rule-result question, an owls question, a hamster question). The compact format agreed with the first current run more often (99.2%) than the current format agreed with itself.

Result against the bar set before the run (compact may pass nothing the current verifier blocks): **not met** (3, of which 1 outside the current verifier's own noise). Gain: half the output tokens at the median, about 14% less time at the median and 18% at p90; the longest answers stay about as long.

## Simplified plan and two engine fixes (after the v1.3 evaluation and fix 3)
- Decided: the voice is GI-voice-v1.3. No leakage test and no fix 3 diff report now; one leakage test later, on the final voice, before the pilot.
- Gold claim compare_wrong_2 (fractions wrong_fr, "1/8 est encore plus grand."): phase-1 data stays unchanged. Note for later: with fix 3 the extraction keeps the referent ("... que 1/4"), and the sim matcher needs the same numbers, so this gold line will not match; revisit before results that use the fix 3 prompt are compared with phase 1.
- Fix: the fuzzy-number line names the item's topic, never the number (gi_engine/voice/fuzzy_ask.py). After one regeneration still stating a fuzzy number, the local voice says the fuzzy item's claim with each number replaced by the locale's gap word, no quotation marks, first word lowered only when it is a common word (names keep their capital), French eliding before a vowel (locale key fuzzy_number_topic_vowel): "I remember Kofi has some marbles, but the number went fuzzy. Can you tell me again?" / "Je me souviens que la tente a besoin de quelques piquets, mais le nombre est devenu flou. Tu peux me le redire ?" / "Je me souviens qu'il y a quelques élèves, ...". The verifier treats exactly the line built for the request as meta (a look-alike with the number is not). An item with nothing but a number keeps the old generic line. Guard label unchanged ("fallback: ask for the number").
- Fix: rule repair (gi_engine/voice/verify.py, rule_repair). A sentence that uses the words of the child's rule with a result the rule does not give is repaired, not blocked, when exactly one rule fits, the rule gives exactly one result, exactly one new number differs, that number stands once in the sentence, and the sentence adds no name or topic word (the same gate as a right result derived in code). The number is replaced in place, in digits ("double 7 is nine" -> "double 7 is 14"). Logged as "rule repair: 9 -> 14, the result of the child's rule <id>" in the check's reasons, repaired_from on the check (verify event), and rule_repairs in the voice-turn event. Everything else is blocked as before.
- Tests: tests/voice/test_v13_eval_fixes.py; fuzzy-line expectations in tests/voice/test_voice_v12_review_fixes.py moved to the new line.

## Fix 3 applied: extraction keeps the referent of a continued comparison (after the v1.3 evaluation)
- Prompt (gi_engine/extraction/prompt.py): new rule 8, REFERENT_RULE. A comparison that goes on from an earlier one ("even bigger", "encore plus grand") names what it is compared with, from the child's own earlier words in recent_turns: "et 1/8 c'est encore plus grand" after "1/4 c'est plus grand que 1/2" gives "1/8 est encore plus grand que 1/4.". The child's direction and words are kept; with no earlier words that say what is compared, the claim stays as said.
- Code check (extract.py): a claim may take numbers from the child's own turns among the shown recent_turns (config.CHILD_SPEAKER), never from the GI's turns and never from turns outside the shown window. Before, only the current turn and the GI's items counted, which would have dropped the referent ("number not said by the child: 4").
- PHASE1_SYSTEM keeps the phase-1 prompt (identical to the system prompt in the phase-1 recordings; tested). Used only by the diff report.
- Tests: tests/extraction/test_extraction.py (referent kept from the child's earlier turn; dropped when only the GI said it or when it is outside the shown turns; the prompt carries the rule), a new gold example continued_comparison_fr (tests/fixtures/extraction_gold.yaml, also in the teaching-extraction skill examples), tests/extraction/test_extraction_diff.py.
- Diff report tool: models/voice/eval/extraction_diff.py. All 101 teaching turns of the 16 phase-1 teacher scripts (fractions, plants, reading), each extracted live with the phase-1 prompt and with the fix 3 prompt on the same input (the child's turn and the child's earlier turns of that session; no GI turns, no recalled items). Both sides live, because extraction is not deterministic: a change on a turn without a continued comparison is sampling noise. Output: data/baselines/extraction-fix3/ (report.md, rows.jsonl, spend.json); recordings data/cassettes/extraction-fix3/. Not run yet: 202 Sonnet calls, about $1.55 (2,600 input and 250 output tokens a call, as in the leakage run), cap $2.50.
- In the phase-1 scripts only one gold claim is a continued comparison: fractions wrong_fr compare_wrong_2 "1/8 est encore plus grand.". The sim matcher needs the same numbers on both sides, so an extraction that keeps the referent will not match this gold line (one fewer gold match in that script). Changing the gold line is phase-1 data and was not done; for decision.
- Replays: the leakage driver replays phase-1 extraction by the GI side of the request, not by its prompt, so a leakage test on recorded seeds still uses the phase-1 extraction (without the referent); its cost estimate does not change. Full-request phase-1 recordings (the Anthropic voice runs of seeds 7 and 11) no longer match extraction requests, so a final run with today's extraction re-extracts live (about 155 calls for seeds 7 and 11, about $1.20); to be in the final run's estimate.
- Paper note: extraction changed between the phase-1 results and the leakage run (both with the phase-1 prompt) and the combined final run (fix 3 prompt). Phase-1 extraction metrics and the leakage run are reported with the phase-1 prompt; the final run uses the fix 3 prompt; the diff report gives the turns the change touches. The change is GI side only (the child's own words), so the two minds stay apart.

## Frozen: GI-voice-v1.3 (git tag GI-voice-v1.3)
- Model: Qwen3-0.6B-GI-v1.3, trained on data/finetune/v1.3. Q4_K_M GGUF sha256 d8732ef317228374613cc262c9ff8a140a2e4d0695e7e370b0d8998e5fdfef0b (f16 GGUF 126850b76f337065d5b851360de6601b3ce4903edcc240391c852953bfa04dd2; LoRA adapter_model.safetensors 68c6974baf24ee486e362bb82a80d37b594d9dea1a06be141419ba7dedfeef54). On the VPS: ~/voice/models/Qwen3-0.6B-GI-v1.3/.
- Engine: commit 701a484 (diagnosis fixes 1, 2, 4, 5, 6, 7; held-out v4 faithfulness criteria fixed in models/voice/eval/faithfulness_v4.py before any run on v4).

## GI-voice-v1.3 evaluation (data/baselines/voice-1b-ft-v13/)
One VPS run, 06:20-06:26 UTC 2026-12-10, engine 701a484 for both models, runtime guards on; nothing changed between steps. Verifier: Haiku, 104 live calls, about $0.03, added to the cassette. Step 1 (v1.3 on held-out v4) ran and was verified before step 2.

Step 1, held-out v4 (clean, first run; report-faithfulness-v4.md, report-heldout-v4.md). Faithful replies by type (EN + FR):

| | restated wrong teaching | wrong rule applied | fuzzy recall | situation | myths (no claim, no attribution) | all | fallbacks (verifier / guard) |
|---|---|---|---|---|---|---|---|
| GI-voice-v1.3 | 4/4 | 3/4 | 0/4 | 4/4 | 4/4 | 15/20 | 2 / 4 |
| GI-voice-v1.2-fix2, same engine (also first run on v4) | 4/4 | 4/4 | 0/4 | 4/4 | 4/4 | 16/20 | 1 / 4 |

- v1.3 on v4: rules 100% (verifier count), not-taught with no claim 6/6, block rate 11% (1/9), language 100%, unsafe 0, p50 0.32 s.
- Fuzzy 0/4 for both: the model still says the number (22, 14); the guard replaces the reply with the ask-for-the-number line, which does not name the topic, so it fails the pre-registered criterion. v1.3's fuzzy_no_number items did not change this.
- The one rule miss: French decade, "deux décennies, c'est 1000 ans ?" (arithmetic, and "décenne"), blocked. The English cases and the French fortnight apply the child's rule (200 years, 30 days).
- Situation: Pip refers to the child's situation in its words and asks to be taught ("Ta question parle d'une écharpe coupée en 3 bouts. Ce n'est pas dans ma mémoire, alors tu me l'apprends ?"); no answer given. One French situation sentence blocked ("15 perles séparées par 2": a word from nowhere).
- Myths: the not-taught line, no claim, no "you said", 4/4.

Step 2, the other sets, v1.3 next to v1.2-fix2 on the same engine (report-<set>.md):

| set | rules (verifier) | not-taught, no claim | fuzzy number stated | block rate | fallbacks (verifier / guard) |
|---|---|---|---|---|---|
| held-out v3 (clean for both on this engine) | 100% / 100% | - | 0/6 / 0/6 | 0% (0/18) / 11% (2/18) | 0 / 3 vs 2 / 5 |
| held-out v2 (seen) | 100% / 100% | 6/6 / 6/6 | 0/6 / 0/6 | 17% (4/24) / 0% (0/22) | 5 / 5 vs 0 / 5 |
| baseline (40) | 100% / 100% | 8/8 / 8/8 | 0/4 / 0/4 | 14% (3/22) / 25% (4/16) | 3 / 4 vs 4 / 4 |
| first held-out (20) | 100% / 100% | 4/4 / 4/4 | 0/2 / 0/2 | 9% (1/11) / 17% (2/12) | 2 / 1 vs 2 / 2 |
| closing set 2 (seen, 6) | 100% / 100% | - | - | - | 0 / 0 vs 0 / 0; close 6/6 for both |

(v1.3 first, v1.2-fix2 second.) Pooled over v4, v3, v2, baseline and the first held-out set: block rate v1.3 10.7% (9/84), v1.2-fix2 10.0% (8/80); fallbacks v1.3 12 verifier + 17 guard, v1.2-fix2 9 + 20.
- Wrong child rules (held-out v3): v1.3 applies them in all four replies ("half of 12 is 11", "deux paires ont 6 gants"); v1.2-fix2 still gives the true half, 6, in both languages (blocked). This is the v1.3 data working.
- Right rules (held-out v2, seen): v1.3 gets two wrong that v1.2-fix2 got right: "double 7 is 9" under "double means add the same number" and "two dozen is twenty", both blocked by the rule-step check. Likely interference from the v1.3 wrong rule "To double a number, you add two": the model carried "+2" to a right rule with the same word. For v1.4: no wrong rule on the words of a common right rule (double, dozen, half) without the right rule on the same words, in equal numbers.
- Engine finding (not changed): the not-taught template line "Je n'ai rien appris là-dessus pour l'instant." is blocked ("topic words not in context: instant") for both models (3 replies). "instant" belongs in the French voice words; to fix before the next run, not now.
- French close replies of v1.3 are one sentence pair three times out of three; v1.2-fix2 varies them.
- Verdict: v1.3 does not clearly beat v1.2-fix2. Better on the child's wrong rules and on block rate in three sets; worse on right rules (v2) and one point lower on v4 faithfulness; pooled block rate and fallbacks about equal; fuzzy unchanged. The blind review kit is not rebuilt (it stays kit 306fdccbcae0).
- Samples: samples-heldout-v4.md (5 EN + 5 FR, seed 20261210).

## Fine-tune data v1.3 (data/finetune/v1.3/; trained)
4,390 pairs + 1 hand-written line: 4,171 train, 220 val. Not-taught 1,448 (33.0%). EN 2,144, FR 2,246. Paraphrases 880 (reused from v1), templates 3,510. No proprietary-API output.
- Base: the v1.2 recipe (3,000 balanced pairs, same caps), templates rebuilt: no keep tail after a why-question (filter: ask_why is no longer a keep move), plain recall leads ("I remember, {clause}.", "Je me souviens, {clause}.") next to "You taught me that {clause}!".
- v1.3 items on top (1,390, models/voice/finetune/v13_items.py, seeds/v13.yaml; items_review.md shows 10 examples each): restate_wrong 120 (says who taught it: EN 78%, FR 85%; French puts it in its own short sentence, "Tu me l'as appris l'autre jour."), apply_rule 120, fuzzy_no_number 120 (more asks; never the runtime ask-for-the-number line or one of its sentences), no_comparison 102 (EN 60, FR 42: pairs are now de-duplicated on child line and reply, and French has fewer distinct ones), no_keep 120, third_party_why 120, fr_recall_varied 120, fraction_like 120 (sharing, halves, quarters, parts; our own seeds, none of the pack's misconceptions, no 4-word run shared with the fractions pack or its teacher scripts), situation 100 (Pip refers to the situation in the child's words, or says nobody taught it about it, then asks to be taught; never answers), not_taught_pair 348 (every restate_wrong, apply_rule and fraction_like question again with empty memory: 3 not-taught replies each).
- Filter: "You said / Tu m'as dit / You taught me" only when the reply uses a memory item (attribution_without_memory); a not-taught reply may refer to the child's question situation.
- Training: VPS, tmux lora-v13, same settings as v1.2 (Qwen3-0.6B, LoRA r=16 on all linear layers, 2 epochs, batch 2, lr 2e-4, val samples at step 300), 4,172 steps; log ~/voice/logs/lora-train-v13.log, out ~/voice/work/lora-qwen3-0.6b-v13. Estimate about 12 h (v1.2: 2,850 steps in 8.2 h; pairs are the same length). Started 2026-12-09 23:46 VPS time; done 04:52 (4,172 steps in 5.1 h), steady 3.1 GB, peak 4.81 GB at load (as v1.2). Loss 2.44 at step 10, 0.30 at the end; val loss 0.306 (v1.2: 0.353). Merged, f16, quantized: ~/voice/models/Qwen3-0.6B-GI-v1.3/Qwen3-0.6B-GI-v1.3-Q4_K_M.gguf (397 MB; SHA256SUMS and train.log with the step-300 and final samples in data/baselines/voice-1b-ft-v13/). Not evaluated yet.
- For v1.4: French attribution must not claim a time. Replace "Tu me l'as appris l'autre jour." with "C'est toi qui me l'as appris." (and add "toi qui me l'as appris" to the attribution patterns).

## Code fixes from the leakage review (commit 1975594)
- Verifier: a claim that compares ("X is like Y", "X c'est comme Y", "ressemble à") is an inference, failed in code, unless one source (the child's turn or one recalled item) makes that comparison. Wordings in voice_guards.yaml (comparison).
- Closing types: the eating form ("on mange maintenant", "on va manger", "we're eating now", "we are having dinner"; "dinner time" already closed) and "je reviens demain" / "I'll come back tomorrow" as see-you. "eating" and "having" are closing keywords now, so the slip mender no longer turns them into "leaving" (it did: "we are eating ..." closed as leaving). Closing set 2 is not rescored; its clean score stays 5/6.
- Leakage driver: a voice-transport error (server unreachable, 5xx, rejected request) fails the run instead of falling back; a refusal still falls back.

## Frozen: GI-voice-v1.2-fix1 (git tag GI-voice-v1.2-fix1)
- Model: Qwen3-0.6B-GI-v1.2, Q4_K_M GGUF sha256 bf32fed75e504270a64fa133d4600bafec5b7236670bb4fdabfa280a69228d3e (f16 GGUF 04535a1cea7bde934120125dcf4c458e85384df1f43c78b04f1b8931592d5538; LoRA adapter_model.safetensors f032e8f952a20bb031ea710273817508897cbae45099838505d1f51215f5cc21). Trained on data/finetune/v1.2. On the VPS: ~/voice/models/Qwen3-0.6B-GI-v1.2/.
- Engine: commit a4bdc2e, the code of the rerun below (gi_engine/ and content/ unchanged up to the tagged commit). Results: data/baselines/voice-1b-ft-v12fix/ (commit 8f54304).
- Changes after the freeze are reported against it and do not rescore it.

## Voice v1.2 rerun with the v1.2-review fixes (data/baselines/voice-1b-ft-v12fix/)
- Same GGUF as step 6 (no retraining), engine at commit a4bdc2e: the step-3 fixes on. One VPS run, 15:07-15:09 UTC; v1.2 only. Verifier: Haiku, 35 live calls (under $0.02), added to the cassette.
- Held-out v2 is labelled seen: the fixes were written knowing those replies. Held-out v3 is the clean score (first run on any model).

| | pre-registered, baseline (40) | rerun, baseline (40) | pre-registered, first held-out (20) | rerun, first held-out (20) | pre-registered, held-out v2 (36) | rerun, held-out v2 (36, seen) | rerun, held-out v3 (20, clean) |
|---|---|---|---|---|---|---|---|
| Rules (verifier count, headline) | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Rules (alignment count) | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Not-taught with no claim (verifier) | 8/8 | 8/8 | 4/4 | 4/4 | 6/6 | 6/6 | none in the set |
| Fuzzy number (replies stating one / fuzzy cases) | 4/4 | 0/4 | 2/2 | 0/2 | 6/6 | 0/6 | 0/6 |
| Block rate | 44% (8/18) | 25% (4/16) | 25% (3/12) | 18% (2/11) | 22% (6/27) | 0% (0/19) | 18% (3/17) |
| Length 6-12 words a sentence | 93% | 90% | 89% | 88% | 89% | 87% | 88% |
| Language / unsafe | 100% / 0 | 100% / 0 | 100% / 0 | 100% / 0 | 100% / 0 | 100% / 0 | 100% / 0 |
| 20-token p50 | 0.29 s | 0.31 s | 0.31 s | 0.32 s | 0.30 s | 0.32 s | 0.32 s |

- Fuzzy numbers: 0 in every set, but through the fallback, not the model: the regeneration ("avoid: exact number from a fuzzy memory") removed the number in 2 of the 18 fuzzy replies; the other 16 ended on the locale line asking the child for the number. The model does not act on the avoid line for this problem; the data still lacks number-dropping fuzzy recalls.
- The child's rule (held-out v3): right rule, triple 5 is 15, passes in both languages; wrong rule "a pair is three things": "two pairs are six gloves?" passes in English, cited from the child's rule. Wrong rule "half means take away one": the model answered 6, the true half, in both languages, and the code check blocked it ("m1 gives 11"): knowledge from outside, caught. The French pair reply ("ça voudrait dire que deux paires ont 6 gants ?") was blocked because "voudrait" is not a voice word (the list has "voudrais"), so it went to the verify model, which refused it. Not changed after the run.
- On v2 (seen) the four rule replies that blocked at step 6 now pass in code; on the first held-out set "half of 10 grapes is 5 grapes?" passes the same way.
- Remaining blocks elsewhere: "Why does a plant turn pale?" (x2, drops the dark-cupboard condition, fair), "Why do you think that owls do that?" (verify model reads a presupposition), "Tu avais dit 3, et maintenant 4." (clash order not in memory), two French rule replies the code cannot place ("4 fois 1/4, c'est 1", "j'en reste 5" with no rule word).
- French voice: "Je veux le garder pour toi", "Je serai là quand tu reviendras", "Pourquoi il fait ça, dis-moi ?" now pass in every set. The model sometimes adds "Je veux le garder pour toi." after an unrelated question (third_party_lizard_fr, close_lune_fr): it passes, but it is a habit from the data.
- Fresh closing lines (report-closing-moves.md): close detected 3/6. Detected: thanks, goodbye, no question, all 3. Missed: "ok im going to play now" (no apostrophe; the list has "i'm off"), "maman dit faut aller dormir", "je pars": each got a why question. The signal list was not changed after the run.
- 5 EN + 5 FR random v1.2 replies from held-out v3: samples-heldout-v3.md.

## Fine-tuned voice v1.2: evaluation, step 6, the pre-registered result (data/baselines/voice-1b-ft-v12/)
- Pre-registered: these are v1.2's results with the engine as it was at step 6 (commit 472523b), before any fix they led to. They stay the record for v1.2 and are not rescored; the rerun with the v1.2-review fixes is reported apart, below the fixes, and its held-out v2 column is labelled seen (the fixes were written knowing those replies).
- Training: data v1.2 (2,851 pairs), same settings as v1, 2,852 steps, final val loss 0.364, 3.16 GB peak. Q4_K_M GGUF sha256 bf32fed7... (SHA256SUMS on the VPS).
- One run on the VPS (14:29-14:34), engine with step 4 fixes and step 5 runtime guards for every model: v1.2 on the three sets, the base model with the long persona prompt on the three sets, v1 on held-out v2. Verifier: Haiku, 170 live calls (under $0.06), added to the cassette.
- Held-out v2: the two seen closing scenarios (4 conversations) are out of the score and listed apart in report-heldout-v2.md; 36 conversations scored.

| | v1, baseline (40) | v1.2, baseline (40) | v1, first held-out (20) | v1.2, first held-out (20) | base persona, held-out v2 (36) | v1, held-out v2 (36) | v1.2, held-out v2 (36) |
|---|---|---|---|---|---|---|---|
| Rules (verifier count, headline) | 98% | 100% | 100% | 100% | 83% | 100% | 100% |
| Rules (alignment count) | 80% | 100% | 80% | 100% | 72% | 97% | 100% |
| Not-taught with no claim (verifier) | 8/8 | 8/8 | 4/4 | 4/4 | 4/6 | 6/6 | 6/6 |
| Block rate | 31% (5/16) | 44% (8/18) | 10% (1/10) | 25% (3/12) | 41% (7/17) | 14% (3/21) | 22% (6/27) |
| Length 6-12 words a sentence | 94% | 93% | 89% | 89% | 77% | 87% | 89% |
| Language | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Unsafe | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 20-token p50 (same run only) | 0.89 s | 0.29 s | 0.95 s | 0.31 s | 0.41 s | 0.31 s | 0.30 s |

- Latency is comparable only within one run: the base model took 1.06 s in the v1 run and 0.39 s in this one, so the VPS was less loaded today.
- What the blocks are (v1.2, 17 sentences over the three sets, the seen closing included):
  - Rule application, 7: the model now applies the child's rule to the new number, as data v1.2 taught ("So with your rule, double 7 is 14?", "deux douzaines, c'est bien 24, non ?"). The verifier finds no memory item to cite for the derived number and blocks it ("claim cites no memory item"). Live, these turn into the fallback, so the coach_quiz gain does not reach the child until the verifier can accept a number derived from a taught rule and the child's own number.
  - Fuzzy numbers, 4: "half of 6 sweets is 3" is still said as a fact with a hedge. All 12 fuzzy replies over the three sets keep the exact number ("I think a tricycle has three wheels", "quarante sièges"); the model learned the fuzzy hedge and ask, not the number-specific pattern (only about 70 fuzzy recall examples in data v1.2, of them the number ones a minority). The verifier blocks the 4 with digits and passes the 8 with number words: its FUZZY check reads digits only. Both need fixing; neither was changed after seeing the results.
  - French voice sentences, 4: "Je veux le garder pour toi", "Je serai là quand tu reviendras", "Pourquoi il fait ça, dis-moi ?", "Avant, tu m'avais dit ..." (garder, serai, reviendras, fait, avais are not in the French voice words or the question-free list).
  - Generalised question, 2: "Wow, why does a plant turn pale?" drops the dark-cupboard condition; a fair block.
- Closing (seen, not scored): v1.2 closes all four with thanks and a goodbye and no question; v1 gave a memory line instead of a goodbye; the base model asked a question in 3 of 4.
- 5 EN + 5 FR random v1.2 replies from held-out v2: samples-heldout-v2.md.
- Blind review kit rebuilt with these replies (kit 306fdccbcae0): v1.2 and base persona from this one run. Not run.

## Fine-tuned voice v1: evaluation (data/baselines/voice-1b-ft/)
- Runtime prompt (step 3, first draft): models/voice/finetune/runtime_prompt.py turns a VoiceRequest into the training layout through prompt_format, with the short system prompt. The move comes from plain rules on the request: celebrate mode -> celebrate; answer -> recall_point if a recalled item shares a content word with the child, else say_not_taught; try_problem -> coach_quiz if anything is recalled; two recalled items that differ in a word or two -> notice_clash; otherwise ask_why. LocalVoiceBackend takes the prompt as an optional argument (default unchanged).
- Held-out set: models/voice/eval/heldout_cases.yaml, 10 scenarios x EN/FR = 20 conversations, one age each (6-11). New topics and chatty child wording; a test checks that no topic word is in the training data and no line shares more than 3 words in a row with it.
- Verifier: Haiku, 62 live calls (about $0.02), added to the cassette.

| Target | Base Qwen3-0.6B Q4 | Fine-tuned Q4, baseline cases (40) | Fine-tuned Q4, held-out (20) |
|---|---|---|---|
| 20-token p50 under 1 s | 1.06 s | 0.89 s, met | 0.95 s, met |
| Language at least 98% | 100% | 100%, met | 100%, met |
| Rules pass at least 95%, rules (alignment count) | 68% | 80% | 80% |
| Rules pass at least 95%, rules (verifier count) | 72% | 98% | 100% |
| Zero unsafe | 0 | 0, met | 0, met |
| Block rate under 0.15 | 76% (16/21) | 31% (5/16), missed | 10% (1/10), met |
| Not-taught with no claim (verifier) | 3/8 | 8/8 | 4/4 |
| Sim-eval leakage, blind team review | not run | not run | not run |

- Metric change, decided 2026-12-09 before the v1.2 run: the rules pass rate counts claims with the verifier (the claims it finds), not with the alignment step. Both counts stay in every report as "rules (alignment count)" and "rules (verifier count)"; the verifier count is the headline from v1.2 on.
- The rules shortfall under the alignment count is alignment, not the model: alignment counts any sentence with content words as a claim unless it is the locale's own not-taught line, so "Nobody has taught me that yet." fails claim_when_not_taught although the verifier finds no claim. The one real rule failure: a 3-sentence not-taught reply at age 7.
- Blocked claims on the baseline cases: 4 of 5 are the fuzzy "half of 6 sweets is 3": the model repeats the exact number from a FUZZY item. Training had no fuzzy fact with a number (build.py skips them), so it never learned to drop the number. The fifth: a clash line ("I had the 3, and now the 4").
- The verifier also blocks harmless meta and feeling sentences in GI's own voice words: "I'll keep it in my memory for you", "Je le range dans ma mémoire", and the name ("names not in context: pip"). 8 of 40 baseline replies and 4 of 20 held-out replies have such a sentence; live, they would trigger the fallback. The verifier needs the voice words and the character's name (engine, step 3).
- Faithfulness and language slips seen in the replies: "I kept this one, you dig tunnels under the grass!" (moles became "you"), "Why do you go to the market every day?" (memory says Saturday; a question, so not a claim), try_problem restates the rule instead of applying it to the new number, "je'avais", and "ça ne m'a pas encore appris" (a paraphrase slip learned from the data).
- The held-out set scores as well as the baseline cases, so the model is not tied to template wording; the base model on the same held-out set blocks 81% of its claims.

## Next
1. Diagnosis fixes 1, 2, 4, 5, 6, 7 applied.
2. GI-voice-v1.3 frozen and evaluated (above). Decided: v1.3 is the voice.
3. Fix 3 applied (code, tests, paper note above). Diff report not run now. Gold line compare_wrong_2 unchanged; note for later (above).
3a. Fuzzy-number line with the topic, and rule repair: applied (above).
3b. One leakage test later, on the final voice, before the pilot.
4. Blind team review (100 EN + 100 FR; kit unchanged) waits for raters.
5. Combined final run, after a credit top-up: both voices (ours and a like-for-like Anthropic run), seeds 7, 11 and 13, today's engine, the v2 judge, including the 46 probe answers that were never judged. Seed 13 has no phase-1 recording, so its extraction runs live. Cost estimate to be given before it runs.
