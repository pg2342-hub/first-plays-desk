"""Write each site's first three plays from its facts, then check every play in code.

    python scripts/plays.py            # 1 run per site (fix loop)
    python scripts/plays.py --runs 3   # final pass: 3 runs per site, published run = run 1
    python scripts/plays.py --only S04 S17 --runs 1

All requests go through the Message Batches API with the playbook in a cached system prompt.
The model sees a site's facts and short excerpts, never its name or address. Code then drops any
play that draws on a fact the site doesn't have, lacks the raw material its asset needs, repeats
an asset type, or names a company. runs/plays.json is public; raw replies stay in runs/private.
"""
import argparse
import hashlib
import itertools
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desk.plays import SYSTEM, check, schema, site_text  # noqa: E402

OUT = ROOT / "runs/plays.json"
RAW = ROOT / "runs/private/plays_raw.json"
MODEL, EFFORT = "claude-opus-5-5", "medium"
PRICE_IN, PRICE_OUT, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 4.0, 20.0, 0.20, 5.0  # $/M list
BATCH_DISCOUNT = 0.5


def prompt_hash():
    return hashlib.sha256((SYSTEM + json.dumps(schema()) + MODEL + EFFORT).encode()).hexdigest()[:12]


def run_batch(jobs):
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    client = anthropic.Anthropic()
    reqs = [Request(custom_id=cid, params=MessageCreateParamsNonStreaming(
        model=MODEL, max_tokens=4000,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": schema()}},
        messages=[{"role": "user", "content": text}])) for cid, text in jobs]
    b = client.messages.batches.create(requests=reqs)
    print(f"batch {b.id}: {len(reqs)} requests", flush=True)
    t0 = time.time()
    while client.messages.batches.retrieve(b.id).processing_status != "ended":
        if time.time() - t0 > 3 * 3600:
            sys.exit("batch still running after 3 hours")
        time.sleep(30)
    out = {}
    usage = dict.fromkeys(["input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"], 0)
    for r in client.messages.batches.results(b.id):
        if r.result.type != "succeeded":
            out[r.custom_id] = {"error": r.result.type}
            continue
        msg = r.result.message
        for k in usage:
            usage[k] += getattr(msg.usage, k, 0) or 0
        text = next((x.text for x in msg.content if x.type == "text"), "")
        try:
            out[r.custom_id] = json.loads(text)
        except json.JSONDecodeError:
            out[r.custom_id] = {"error": "bad json"}
    cost = BATCH_DISCOUNT * (usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT
                             + usage["cache_read_input_tokens"] * PRICE_CACHE_READ
                             + usage["cache_creation_input_tokens"] * PRICE_CACHE_WRITE) / 1e6
    return out, usage, round(cost, 4)


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def main(runs, only, recheck=False):
    inputs = json.loads((ROOT / "runs/private/inputs.json").read_text())
    facts = json.loads((ROOT / "runs/facts.json").read_text())
    live = {s["site_id"] for s in facts["sites"] if s.get("platform_already_live")}
    sites = {sid: s for sid, s in inputs.items() if s.get("facts") and sid not in live and (not only or sid in only)}
    if not sites:
        sys.exit("no site inputs: run scripts/crawl.py and scripts/extract.py first")
    jobs = [(f"{sid}-r{r}", site_text(s)) for sid, s in sorted(sites.items()) for r in range(1, runs + 1)]
    if recheck:  # re-apply the code checks to the last replies, no model calls
        prev = json.loads(OUT.read_text())
        raw, usage, cost = json.loads(RAW.read_text())["raw"], prev["usage"], prev["cost_usd"]
        runs = prev["runs"]
        jobs = [(f"{sid}-r{r}", "") for sid in sorted(sites) for r in range(1, runs + 1)]
    else:
        raw, usage, cost = run_batch(jobs)
        RAW.write_text(json.dumps({"prompt": prompt_hash(), "raw": raw}, indent=1, ensure_ascii=False))
    per_site, kept_n, drop_n, total, reasons, qleak_n = {}, 0, 0, 0, {}, 0
    for sid, s in sorted(sites.items()):
        rows = []
        for r in range(1, runs + 1):
            o = raw.get(f"{sid}-r{r}", {"error": "missing"})
            if "error" in o:
                rows.append({"run": r, "error": o["error"]})
                continue
            kept, dropped, qleaks = check(s, o)
            kept_n += len(kept); drop_n += len(dropped); total += len(o.get("plays", [])); qleak_n += len(qleaks)
            for d in dropped:
                for w in d["dropped_because"]:
                    key = w.split(",")[0] if w.startswith("draws on") else w
                    key = "draws on a fact the site does not have" if key.startswith("draws on") else key
                    key = "asset's raw material missing, no gap named" if key.startswith("a ") and "needs" in key else key
                    reasons[key] = reasons.get(key, 0) + 1
            rows.append({"run": r, "plays": kept,
                         "dropped": [{"asset": d.get("asset"), "dropped_because": d["dropped_because"]} for d in dropped],
                         "questions": [q for q in o.get("questions", []) if q not in qleaks],
                         "summary": o.get("summary", "") if o.get("summary", "") not in qleaks else ""})
        per_site[sid] = rows
    # stability across runs: same asset types picked?
    stab = None
    if runs > 1:
        js, same_first = [], 0
        for sid, rows in per_site.items():
            sets = [{p["asset"] for p in r.get("plays", [])} for r in rows if "plays" in r]
            firsts = [r["plays"][0]["asset"] for r in rows if r.get("plays")]
            js += [jaccard(a, b) for a, b in itertools.combinations(sets, 2)]
            same_first += len(firsts) == runs and len(set(firsts)) == 1
        stab = {"mean_pairwise_jaccard": round(sum(js) / len(js), 3) if js else None,
                "first_play_same_all_runs": same_first, "sites": len(per_site)}
    OUT.write_text(json.dumps({"prompt": prompt_hash(), "model": MODEL, "effort": EFFORT, "runs": runs,
                               "usage": usage, "cost_usd": cost, "plays_written": total, "plays_kept": kept_n,
                               "plays_dropped": drop_n, "drop_reasons": reasons, "question_leaks_removed": qleak_n,
                               "stability": stab, "sites": per_site}, indent=1, ensure_ascii=False))
    print(f"{len(per_site)} sites x {runs} runs, {total} plays written, {kept_n} kept, {drop_n} dropped {reasons}, "
          f"{qleak_n} leaky questions removed, ${cost:.2f}, stability {stab}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--recheck", action="store_true", help="re-run the code checks on the last replies")
    a = ap.parse_args()
    main(a.runs, set(a.only or []), a.recheck)
