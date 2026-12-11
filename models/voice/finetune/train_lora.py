"""LoRA fine-tune of the words layer on CPU (VPS: 4 cores, memory kept under 5 GB).

Loss is on the reply tokens only. A checkpoint is saved every CHECKPOINT_EVERY steps and the
run resumes from the latest one. After SAMPLE_AT steps, 10 val replies are generated and
written to the log, so learning can be checked early.
Usage (on the VPS, in tmux):
python train_lora.py --base ~/voice/models/Qwen3-0.6B/hf --train train.jsonl --val val.jsonl
  --out ~/voice/work/lora-qwen3-0.6b
Then: python train_lora.py --merge --base ... --out ... (writes <out>/merged for GGUF).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import resource
import sys
import time
from pathlib import Path

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

SEED = 11
EPOCHS = 2
BATCH = 2
LR = 2e-4
WARMUP = 50
LORA_R = 16
LORA_ALPHA = 32
LORA_DROPOUT = 0.05
TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
CHECKPOINT_EVERY = 200
SAMPLE_AT = 300
SAMPLES = 10
MAX_NEW_TOKENS = 60
LOG_EVERY = 10
MAX_RSS_GB = 4.7  # stop cleanly before the 5 GB limit
IGNORE = -100


def rss_gb() -> float:
    with open("/proc/self/statm") as f:
        return int(f.read().split()[1]) * 4096 / 1e9


def log(path: Path, msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def encode(tok, messages: list[dict]) -> tuple[list[int], list[int]]:
    """Token ids and labels; only the assistant reply (and its end token) is learned."""
    prompt = tok.apply_chat_template(
        messages[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    full = tok.apply_chat_template(messages, tokenize=False, enable_thinking=False)
    p_ids = tok(prompt, add_special_tokens=False).input_ids
    f_ids = tok(full, add_special_tokens=False).input_ids
    labels = [IGNORE] * len(p_ids) + f_ids[len(p_ids) :]
    return f_ids, labels


def batches(rows: list, rng: random.Random, size: int) -> list[list]:
    order = rows[:]
    rng.shuffle(order)
    return [order[i : i + size] for i in range(0, len(order), size)]


def collate(tok, items: list[tuple[list[int], list[int]]]) -> dict:
    n = max(len(i) for i, _ in items)
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    ids = [i + [pad] * (n - len(i)) for i, _ in items]
    lab = [lb + [IGNORE] * (n - len(lb)) for _, lb in items]
    att = [[1] * len(i) + [0] * (n - len(i)) for i, _ in items]
    return {
        "input_ids": torch.tensor(ids),
        "labels": torch.tensor(lab),
        "attention_mask": torch.tensor(att),
    }


@torch.no_grad()
def sample_replies(model, tok, val: list[dict], logf: Path, step: int) -> None:
    model.eval()
    for row in val[:SAMPLES]:
        msgs = row["messages"]
        prompt = tok.apply_chat_template(
            msgs[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        enc = tok(prompt, return_tensors="pt", add_special_tokens=False)
        out = model.generate(**enc, max_new_tokens=MAX_NEW_TOKENS, do_sample=False)
        reply = tok.decode(out[0][enc.input_ids.shape[1] :], skip_special_tokens=True).strip()
        log(logf, f"SAMPLE step {step} [{row['lang']} {row['move']}] child: {row['child']}")
        log(logf, f"  model: {reply}")
        log(logf, f"  data:  {msgs[-1]['content']}")
    model.train()


def train(args: argparse.Namespace) -> None:
    torch.manual_seed(SEED)
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    logf = out / "train.log"
    tok = AutoTokenizer.from_pretrained(args.base)
    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=torch.float32)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    ckpts = sorted(out.glob("step-*"), key=lambda p: int(p.name.split("-")[1]))
    if ckpts:
        model = PeftModel.from_pretrained(model, ckpts[-1], is_trainable=True)
        start = int(ckpts[-1].name.split("-")[1])
    else:
        cfg = LoraConfig(
            r=LORA_R,
            lora_alpha=LORA_ALPHA,
            lora_dropout=LORA_DROPOUT,
            target_modules=TARGETS,
            task_type="CAUSAL_LM",
        )
        model = get_peft_model(model, cfg)
        start = 0
    train_rows = [json.loads(x) for x in Path(args.train).read_text("utf-8").splitlines()]
    val = [json.loads(x) for x in Path(args.val).read_text("utf-8").splitlines()]
    data = [encode(tok, r["messages"]) for r in train_rows]
    rng = random.Random(SEED)
    plan = [b for _ in range(EPOCHS) for b in batches(data, rng, BATCH)]
    total = len(plan)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=LR)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt,
        lambda s: (
            min(1.0, (s + 1) / WARMUP) * 0.5 * (1 + math.cos(math.pi * min(s, total) / total))
        ),
    )
    for _ in range(start):
        sched.step()
    log(logf, f"start step {start}/{total} train={len(data)} val={len(val)} rss={rss_gb():.2f}GB")
    model.train()
    t0, losses = time.time(), []
    end = min(total, args.max_steps) if args.max_steps else total
    for step in range(start, end):
        loss = model(**collate(tok, plan[step])).loss
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        sched.step()
        opt.zero_grad()
        losses.append(loss.item())
        done = step + 1
        if rss_gb() > MAX_RSS_GB:
            model.save_pretrained(out / f"step-{done}")
            log(logf, f"STOP memory {rss_gb():.2f}GB at step {done}; checkpoint saved")
            sys.exit(3)
        if done % LOG_EVERY == 0:
            rate = (time.time() - t0) / (done - start)
            log(
                logf,
                f"step {done}/{total} loss {sum(losses) / len(losses):.3f} "
                f"lr {sched.get_last_lr()[0]:.2e} rss {rss_gb():.2f}GB "
                f"eta {rate * (total - done) / 3600:.2f}h",
            )
            losses = []
        if done % args.checkpoint_every == 0:
            model.save_pretrained(out / f"step-{done}")
        if done == args.sample_at:
            sample_replies(model, tok, val[: args.samples], logf, done)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    if end < total:
        log(logf, f"STOPPED at --max-steps {end}; peak rss {peak:.2f}GB")
        return
    log(logf, f"trained {total} steps; peak rss {peak:.2f}GB")
    model.save_pretrained(out / "final")
    val_loss = evaluate(model, tok, val)
    log(logf, f"DONE val_loss {val_loss:.3f}")
    sample_replies(model, tok, val, logf, total)


@torch.no_grad()
def evaluate(model, tok, val: list[dict]) -> float:
    model.eval()
    losses = [model(**collate(tok, [encode(tok, r["messages"])])).loss.item() for r in val]
    model.train()
    return sum(losses) / len(losses)


def merge(args: argparse.Namespace) -> None:
    out = Path(args.out).expanduser()
    tok = AutoTokenizer.from_pretrained(args.base)
    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=torch.float32)
    model = PeftModel.from_pretrained(model, out / "final").merge_and_unload()
    model.save_pretrained(out / "merged")
    tok.save_pretrained(out / "merged")
    print("merged", out / "merged")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--train")
    ap.add_argument("--val")
    ap.add_argument("--out", required=True)
    ap.add_argument("--merge", action="store_true")
    # smoke-test knobs; the defaults are the real training settings
    ap.add_argument("--max-steps", type=int, default=0, help="stop after this step (0: all)")
    ap.add_argument("--checkpoint-every", type=int, default=CHECKPOINT_EVERY)
    ap.add_argument("--sample-at", type=int, default=SAMPLE_AT)
    ap.add_argument("--samples", type=int, default=SAMPLES)
    args = ap.parse_args()
    merge(args) if args.merge else train(args)


if __name__ == "__main__":
    main()
