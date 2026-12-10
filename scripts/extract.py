"""Turn every site's raw read into facts: runs/crawl/*.json -> runs/facts.json (public) + runs/private/inputs.json

    python scripts/extract.py

runs/facts.json names no site: each one gets a number from a secret-keyed shuffle. The model's
inputs (excerpts and the words that would identify a site) stay in runs/private, which is never
committed.
"""
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desk.facts import FEEDS, TITLES, WEIGHTS, build  # noqa: E402


def salt():
    key = os.environ.get("ID_SALT") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit("set ID_SALT (any secret string) so site numbers can't be matched to data/sites.json")
    return hashlib.sha256(("first-plays-desk:" + key).encode()).hexdigest()


def main():
    sites = json.loads((ROOT / "data/sites.json").read_text())["sites"]
    k = salt()
    order = sorted(sites, key=lambda s: hashlib.sha256((k + s[0]).encode()).hexdigest())
    pub, priv, dates = [], {}, []
    for i, (domain, cat) in enumerate(order, 1):
        p = ROOT / "runs/crawl" / f"{domain}.json"
        if not p.exists():
            continue
        sid = f"S{i:02d}"
        r = json.loads(p.read_text())
        dates.append(r.get("started", "")[:10])
        b = build(r)
        b["site_id"], b["category"] = sid, cat
        priv[sid] = {"category": cat, **{x: b.get(x) for x in ("facts", "excerpts", "home", "names", "score", "tier")}}
        pub.append({x: b[x] for x in ("site_id", "category", "reachable", "facts", "score", "tier", "reason", "platform_already_live") if x in b})
    pub.sort(key=lambda a: a["site_id"])
    ok = [a for a in pub if a["reachable"]]
    tally = {fid: dict(Counter(next(f["status"] for f in a["facts"] if f["id"] == fid) for a in ok)) for fid in TITLES}
    summary = {"read_on": max(dates, default=""), "sites": len(pub), "reachable": len(ok), "already_live": sum(1 for a in ok if a.get("platform_already_live")),
               "tiers": dict(Counter(a["tier"] for a in ok if not a.get("platform_already_live"))),
               "median_score": sorted(a["score"] for a in ok)[len(ok) // 2] if ok else None,
               "facts": tally, "titles": TITLES, "feeds": FEEDS, "weights": WEIGHTS}
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs/facts.json").write_text(json.dumps({"summary": summary, "sites": pub}, indent=1))
    (ROOT / "runs/private").mkdir(exist_ok=True)
    (ROOT / "runs/private/inputs.json").write_text(json.dumps(priv, indent=1))
    print(json.dumps(summary["tiers"]), "median", summary["median_score"], "reachable", len(ok), "/", len(pub),
          "already live", summary["already_live"])
    for fid, c in tally.items():
        print(f"  {fid:13} {c}")


if __name__ == "__main__":
    main()
