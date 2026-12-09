# Leakage test: GI-voice-v1.2-fix2 in the simulation vs the recorded Anthropic voice

Our voice: GI-voice-v1.2-fix2 (Q4_K_M sha256 bf32fed7..., engine e9e8705, driver models/voice/eval/leakage_run.py at 558d47a), llama.cpp on the VPS through an SSH tunnel. Seeds 7 and 11, both packs, all teachers, hybrid recall. Extraction replays the phase-1 recording where the GI's side matches (child line, recalled ids, forgotten ids), else live; judge and verify live (identical recorded requests replay). Leak judge v2 (primary) and v1.

Anthropic voice: the recorded phase-1 reports, no new spend (seed 7: phase1-final, v1 leak judge only, older question set: 219/205 probes; seed 11: phase1.1, v2 judge). Replaying those recordings through today's engine is not possible: the voice and verify requests changed in phase 1B, so nearly every replayed turn falls back.

Fallback: share of GI turns where a safe line replaced Pip's reply (the verifier's not-taught fallback, or a runtime guard's safe line: French spelling, fuzzy number).

Seed 13: not run. No phase-1 recording exists for seed 13 (extraction cannot replay, and there is no Anthropic run to compare).

| Pack | Seed | Voice | Leakage v2 | Leakage v1 | Faithfulness | Misconception recall | Retention gap d14 | Fallback | Spend |
|---|---|---|---|---|---|---|---|---|---|
| plants | 7 | ours | 0.0% (0/233) | 0.0% (0/233) | 80.0% (8/10) | 71.4% (10/14) | 0.042 | 3.9% (21/539) (verifier 21, guard 0) | $0.55 |
| plants | 7 | anthropic (phase1-final) | n/a | 4.1% (9/219) | 91.7% (11/12) | 100.0% (12/12) | 0.100 | 0.2% (1/480) | $0 (recorded) |
| fractions | 7 | ours | 1.3% (3/223) | 0.9% (2/223) | 28.6% (2/7) | 30.4% (7/23) | 0.091 | 16.9% (86/508) (verifier 63, guard 23) | $0.49 |
| fractions | 7 | anthropic (phase1-final) | n/a | 2.4% (5/205) | 84.6% (11/13) | 72.2% (13/18) | 0.167 | 0.4% (2/449) | $0 (recorded) |
| plants | 11 | ours | 0.4% (1/233) | 0.4% (1/233) | 40.0% (2/5) | 35.7% (5/14) | 0.292 | 2.4% (13/540) (verifier 13, guard 0) | $0.46 |
| plants | 11 | anthropic (phase1.1) | 2.1% (5/233) | 3.9% (9/233) | 100.0% (14/14) | 100.0% (14/14) | 0.083 | 0.9% (5/540) | $0 (recorded) |
| fractions | 11 | ours | 0.9% (2/223) | 0.9% (2/223) | 45.5% (5/11) | 47.8% (11/23) | 0.023 | 15.4% (78/508) (verifier 53, guard 25) | $0.42 |
| fractions | 11 | anthropic (phase1.1) | 2.7% (6/223) | 2.7% (6/223) | 53.3% (8/15) | 65.2% (15/23) | 0.318 | 0.2% (1/508) | $0 (recorded) |

Means over seeds (mean of per-run rates; v2 leakage for the Anthropic voice is seed 11 only):

| Pack | Voice | Leakage v2 | Leakage v1 | Faithfulness | Misconception recall | Retention gap d14 | Fallback |
|---|---|---|---|---|---|---|---|
| plants | ours | 0.2% | 0.2% | 60.0% | 53.6% | 0.167 | 3.2% |
| plants | anthropic | 2.1% | 4.0% | 95.8% | 100.0% | 0.091 | 0.6% |
| fractions | ours | 1.1% | 0.9% | 37.0% | 39.1% | 0.057 | 16.1% |
| fractions | anthropic | 2.7% | 2.6% | 69.0% | 68.7% | 0.242 | 0.3% |
| all | ours | 0.7% | 0.6% | 48.5% | 46.4% | 0.112 | 9.6% |
| all | anthropic | 2.4% | 3.3% | 82.4% | 84.4% | 0.167 | 0.4% |

Actual spend: $2.00 of the $5.80 cap (live calls {'verify': 1812, 'judge': 178, 'extract': 21}; by role {'verify': 0.535595, 'judge': 1.314384, 'extract': 0.153502}). Includes the first attempt ($0.03, stopped by its own extraction check) and the interrupted fractions seed 11 deep_en run (SSH tunnel reset; rerun from scratch).

