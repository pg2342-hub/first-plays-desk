"""Build docs/index.html from runs/facts.json and runs/plays.json.

    python scripts/build_demo.py
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desk.facts import FEEDS, TITLES, WEIGHTS  # noqa: E402

REPO = "first-plays-desk"
DASH = re.compile("[–—]")


def clean(s):
    s = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 to \2", s or "")
    return DASH.sub(", ", s)


def scrub(o):
    if isinstance(o, str):
        return clean(o)
    if isinstance(o, list):
        return [scrub(x) for x in o]
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items()}
    return o


def main():
    f = json.loads((ROOT / "runs/facts.json").read_text())
    pp = ROOT / "runs/plays.json"
    P = json.loads(pp.read_text()) if pp.exists() else {"sites": {}}
    live = [s for s in f["sites"] if s["reachable"] and s.get("platform_already_live")]
    ok = [s for s in f["sites"] if s["reachable"] and not s.get("platform_already_live")]
    bad = [s for s in f["sites"] if not s["reachable"]]
    sites, firsts, alls = [], Counter(), Counter()
    for s in sorted(ok, key=lambda s: s["site_id"]):
        run1 = next((r for r in P["sites"].get(s["site_id"], []) if r.get("run") == 1 and "plays" in r), {})
        plays = run1.get("plays", [])
        if plays:
            firsts[plays[0]["asset"]] += 1
        for p in plays:
            alls[p["asset"]] += 1
        sites.append({"site_id": s["site_id"], "category": s["category"], "score": s["score"], "tier": s["tier"],
                      "facts": [{**{k: x[k] for k in ("id", "title", "status", "note")}, "weighted": x["id"] in WEIGHTS} for x in s["facts"]],
                      "plays": plays, "dropped": run1.get("dropped", []), "questions": run1.get("questions", []),
                      "summary": run1.get("summary", ""), "first": plays[0]["asset"] if plays else ""})
    n = len(ok)
    st = lambda fid, v: sum(1 for s in ok for x in s["facts"] if x["id"] == fid and x["status"] == v)
    with_plays = sum(1 for s in sites if s["plays"])
    plays_all = [p for s in sites for p in s["plays"]]
    asks = sum(1 for p in plays_all if (p.get("gap") or "").strip().lower() not in ("", "none"))
    proof_first = firsts.get("case-study one-pager", 0)
    headline = f"Customer stories with numbers carried the first play on {proof_first} of {n} sites"
    takeaway = (f"<b>{st('proof', 'have')}</b> of {n} sites publish customer stories with numbered results, so a proof one-pager "
                f"can go out in week one. Comparison pages are the usual gap, and only <b>{st('compare', 'have')}</b> have enough for a "
                f"competitive one-pager without input from kickoff. <b>{asks} of {len(plays_all)}</b> plays name a kickoff ask, "
                "most often approved numbers, call recordings or CRM fields, and target accounts.")
    date = f["summary"].get("read_on", "")
    stab = P.get("stability") or {}
    plstats = [[str(P.get("plays_written", 0)), f"plays written across {P.get('runs', 1)} run{'s' if P.get('runs', 1) != 1 else ''} per site"],
               [str(P.get("plays_kept", 0)), "kept by the code check"],
               [str(P.get("plays_dropped", 0)), "dropped: cited a missing fact, lacked raw material, repeated an asset, or named a company"],
               [f"${P['cost_usd']:.2f}" if P.get("cost_usd") is not None else "n/a", "model cost for every run (Batches API)"]]
    stabnote = ""
    if stab.get("sites"):
        stabnote = (f"Across the three runs, the same first play came back all three times on {stab['first_play_same_all_runs']} of "
                    f"{stab['sites']} sites, and the asset picks overlapped {round(100 * stab['mean_pairwise_jaccard'])}% on average "
                    "(pairwise Jaccard). The page shows run 1.")
    pltext = ("Code reads each site first: which page kinds exist, how many customer stories it links, which result claims carry "
              "a number, which teams, industries and company sizes its pages name, whether prices are public. Claude Opus 5.5 "
              "then gets those facts and short excerpts (never the site's name or address) and writes three plays: the asset, "
              "the buyer, the deal stage, why it fits, what it draws on, what to collect at kickoff, and the week-one signal to "
              "watch. A code check drops any play that draws on a fact the site doesn't have, picks an asset whose raw material "
              "is missing without naming what to collect, repeats an asset type, or names a company.")
    aside = []
    if live:
        aside.append(f"{len(live)} site already runs an AI GTM platform's script, so it was set aside as an existing account."
                     if len(live) == 1 else f"{len(live)} sites already run an AI GTM platform's script and were set aside.")
    if bad:
        c = Counter(s.get("reason", "error") for s in bad)
        aside.append(f"{len(bad)} more could not be read ("
                     + ", ".join(f"{v} stopped the browser at a {k}" if k == "bot check" else f"{v} {k}" for k, v in c.most_common()) + ").")
    data = {
        "cap": f"{len(f['sites'])} public B2B SaaS websites, read {date} as a first-time visitor.",
        "headline": headline, "takeaway": takeaway, "sites": sites, "aside_note": " ".join(aside),
        "picks": [{"asset": a, "total": alls[a], "first": firsts[a]} for a, _ in alls.most_common()],
        "picknote": f"Across {with_plays} sites with plays kept, run 1. Each site gets three different asset types.",
        "checks": [{"id": k, "title": TITLES[k], "feeds": FEEDS[k], "weight": WEIGHTS.get(k)} for k in TITLES],
        "pltext": pltext, "plstats": plstats, "stabnote": stabnote,
        "datanote": (f"Real public websites, {len(f['sites'])} B2B SaaS companies in 8 categories, picked by category, read on "
                     f"{date} by headless Chromium from a GitHub Actions runner in the US (homepage plus up to nine linked pages "
                     "each). Sites are numbered in a secret-keyed shuffle, and no "
                     "page shows a company name. Plays are written by Claude Opus 5.5 from the facts and excerpts. Nothing is "
                     "synthetic. Adoption signals are what a strategist would watch, and none were measured."),
    }
    data = scrub(data)
    desc = clean(f"{headline}: a pre-kickoff read of {n} real B2B SaaS websites, with three first plays for each.")
    page = (ROOT / "docs/template.html").read_text()
    page = page.replace("/*DESC*/", desc).replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out = ROOT / "docs/index.html"
    out.write_text(page)
    subprocess.run([sys.executable, str(ROOT / "scripts/demo_chrome.py"), str(out), "--repo", REPO], check=True)
    print(f"wrote {out} ({headline})")


if __name__ == "__main__":
    main()
