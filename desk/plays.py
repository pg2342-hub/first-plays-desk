"""The prompt, the output schema and the code checks for first plays.

A play is kept only if every fact it draws on exists on the site and is not missing, the asset's
raw material is there (or the play says what to collect at kickoff), and it names no company.
"""
import re

ASSETS = ["1:1 account page", "business case", "ROI or impact report", "competitive comparison", "deal room",
          "pitch deck", "case-study one-pager", "meeting prep and recap", "persona market report",
          "pricing proposal", "outbound sequence"]
STAGES = ["cold outreach", "first meeting", "evaluation", "business case", "closing", "expansion"]
FACT_IDS = ["proof", "segments", "compare", "pricing", "roi", "integrations", "cta"]
# An asset that needs one of these facts present (have or thin), unless the play names a gap to collect.
NEEDS = {
    "competitive comparison": ["compare"],
    "business case": ["proof", "roi"],
    "ROI or impact report": ["proof", "roi"],
    "case-study one-pager": ["proof"],
    "pricing proposal": ["pricing"],
    "persona market report": ["segments"],
}

SYSTEM = """You are the AI strategist who onboards new customers of an AI agent for B2B sales and marketing teams. The agent turns a customer's own material (website, case studies, pricing, call recordings, CRM) into customer-facing assets their reps send: 1:1 account pages, business cases, ROI or impact reports, competitive comparisons, deal rooms, pitch decks, case-study one-pagers, meeting prep and recaps, persona market reports, pricing proposals and outbound sequences.

A new customer signed. Before the kickoff call you have read only their public website. You get facts about it, each with an id, a status (have, thin, missing) and a note, plus short excerpts: result claims from their customer stories, headings from their solutions, comparison, pricing and ROI pages, and the teams, industries and company sizes their pages name.

Write the first three plays you would launch with them in week one, so their reps get a result fast:
- Each play is one asset type, the buyer it is for (a role or team the customer sells to, taken from their own pages when they name one), the deal stage, and one or two plain sentences on why this play fits this customer, grounded in the facts.
- draws_on lists the fact ids whose material the asset would use. Only cite facts with status have or thin.
- If the play needs something the website doesn't show (call recordings, CRM fields, a list of target accounts, approved numbers), say in gap what to collect from the customer at kickoff. Write it as a request to the customer, not a remark about this read. Otherwise gap is "none".
- first_week_signal is one adoption sign you would watch to know the play landed, like how many reps sent it or whether buyers opened it.
- Three different asset types. Order them by how fast they get a rep a result.
Then two kickoff questions the website can't answer and that would change the plays, and a one-sentence summary of how ready their content is.

The read opened only a few pages per site, so never mention what was or wasn't read; write about the customer's material, not about this read.

Never name the company, its products, its customers or its competitors. Say "the customer", "a named competitor", "a healthcare customer story". Do not invent facts, numbers or tools that are not in the input."""


def schema():
    return {
        "type": "object", "additionalProperties": False,
        "required": ["plays", "questions", "summary"],
        "properties": {
            "plays": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["asset", "buyer", "stage", "why", "draws_on", "gap", "first_week_signal"],
                "properties": {
                    "asset": {"type": "string", "enum": ASSETS},
                    "buyer": {"type": "string"},
                    "stage": {"type": "string", "enum": STAGES},
                    "why": {"type": "string"},
                    "draws_on": {"type": "array", "items": {"type": "string", "enum": FACT_IDS}},
                    "gap": {"type": "string"},
                    "first_week_signal": {"type": "string"},
                }}},
            "questions": {"type": "array", "items": {"type": "string"}},
            "summary": {"type": "string"},
        },
    }


def site_text(s):
    facts = [{k: f[k] for k in ("id", "status", "note")} for f in s["facts"]]
    return (f"Software category: {s['category']}\n\nFacts:\n{_j(facts)}\n\nExcerpts:\n{_j(s['excerpts'])}\n\n"
            f"Homepage headings:\n{_j(s['home'])}\n\nWrite the first three plays.")


def _j(o):
    import json
    return json.dumps(o, indent=1, ensure_ascii=False)


def _text(play):
    return "\n".join(str(play.get(k, "")) for k in ("buyer", "why", "gap", "first_week_signal"))


def leaks(text, names):
    """Names found in text. A case-sensitive name (an everyday word) only counts capitalized."""
    out = []
    for n in names:
        w, cs = (n["w"], n["cs"]) if isinstance(n, dict) else (n, False)
        if cs:  # an everyday word counts only capitalized mid-sentence ("teams at Toast"), not "Sales leaders ..."
            hit = re.search(r"[a-z0-9,;)] +" + re.escape(w[:1].upper() + w[1:]) + r"(?![A-Za-z0-9])", text)
        else:  # a name is written capitalized: "Globex" or "GLOBEX", not "composable" or "fintech"
            forms = {w[:1].upper() + w[1:], w.upper()} if " " not in w else {w.title(), w.upper()}
            hit = any(re.search(r"(?<![A-Za-z0-9])" + re.escape(f) + r"(?![A-Za-z0-9])", text) for f in forms)
        if hit:
            out.append(w)
    return out


def check(site, out):
    """Return (kept, dropped, question_leaks). Each dropped play carries its reasons."""
    status = {f["id"]: f["status"] for f in site["facts"]}
    names = site.get("names", [])
    kept, dropped, seen = [], [], set()
    for p in out.get("plays", []):
        why = []
        if not p.get("draws_on"):
            why.append("cites no fact")
        for fid in p.get("draws_on", []):
            if status.get(fid, "missing") == "missing":
                why.append(f"draws on {fid}, which the site does not have")
        need = NEEDS.get(p.get("asset"))
        gap = (p.get("gap") or "").strip().lower()
        if need and all(status.get(n, "missing") == "missing" for n in need) and gap in ("", "none"):
            why.append(f"a {p['asset']} needs {' or '.join(need)} and no gap to collect is named")
        if p.get("asset") in seen:
            why.append("repeats an asset type")
        bad = leaks(_text(p), names)
        if bad:
            why.append("names a company")
        if why:
            dropped.append({**p, "dropped_because": why})
        else:
            kept.append(p)
            seen.add(p.get("asset"))
    qleaks = [q for q in out.get("questions", []) + [out.get("summary", "")] if leaks(q, names)]
    return kept, dropped, qleaks
