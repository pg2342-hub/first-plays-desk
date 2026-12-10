"""Turn one site's raw read into the facts a first-plays read rests on. Code only, no model.

Each fact has an id, a status (have, thin, missing) and a note that names no company. The model
later gets these facts plus short excerpts; the page publishes only the facts.
"""
import re
from urllib.parse import urlparse

from desk.signals import CLAIM, CONTACT_SALES, DEMO, FREE, INDUSTRIES, PRICE, SEGMENTS, SKIP_STORY, STORY_PATH, TEAMS, hits

# What each fact feeds and how much it weighs in content readiness (sums to 100).
WEIGHTS = {"proof": 30, "segments": 20, "compare": 20, "pricing": 15, "roi": 15}
TITLES = {
    "proof": "Customer proof with numbers",
    "segments": "Pages by team, industry or size",
    "compare": "Comparison pages",
    "pricing": "Public pricing",
    "roi": "ROI or business-case material",
    "integrations": "Integrations page",
    "cta": "Demo or trial path",
}
FEEDS = {
    "proof": "business cases, impact reports and case-study one-pagers",
    "segments": "persona and industry versions of every asset",
    "compare": "competitive comparisons for late-stage deals",
    "pricing": "pricing proposals",
    "roi": "ROI reports and business cases",
    "integrations": "technical pre-reads for evaluation-stage buyers",
    "cta": "where a personalized page sends its reader",
}
STOP = {"customers", "customer", "stories", "story", "case", "studies", "study", "success", "how", "with", "the", "and",
        "for", "from", "alternative", "alternatives", "compare", "comparison", "versus", "pricing", "platform", "software",
        "solutions", "solution", "teams", "team", "guide", "best", "top", "why", "switch", "vs", "tool", "tools", "blog"}


def pages(rec, kind):
    return [p for p in rec.get("pages", []) if p.get("kind") == kind and not p.get("error")]


def blob(ps):
    return "\n".join(" ".join(p.get("h1", []) + p.get("h2", []) + p.get("h3", [])) + "\n" + p.get("text", "") for p in ps)


def claims(text, limit=8):
    out = []
    for m in CLAIM.finditer(text or ""):
        s = re.sub(r"\s+", " ", m.group(0)).strip()
        if 20 <= len(s) <= 240 and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def slug_words(path):
    last = [p for p in urlparse(path).path.split("/") if p][-1:] or [""]
    return [w for w in re.split(r"[-_]", last[0].lower()) if len(w) >= 4 and w not in STOP and not w.isdigit()]


def _common(w):
    from wordfreq import zipf_frequency
    return zipf_frequency(w, "en") >= 3.0


def private_names(rec):
    """Words that would identify the site, its customers or its competitors. Plays must not contain them.

    Returns [{"w": word, "cs": case_sensitive}]. The site's own name is always blocked; when it is also an
    everyday word ("close", "front"), only its capitalized form counts. Words taken from customer-story and
    comparison addresses count only when they are not everyday English, so "sales" in /compare/best-sales-tools
    blocks nothing while a competitor's or customer's name does.
    """
    stem = rec["domain"].split(".")[0].lower()
    own = {stem}
    home = (pages(rec, "home") or [{}])[0]
    for part in re.split(r"\s[|\-–—:]\s|\|", home.get("title", "")):
        part = part.strip().lower()
        if 3 <= len(part) <= 30 and (stem in part.replace(" ", "") or part.replace(" ", "") in stem):
            own.add(part)
    others, customers = set(), set()
    for l in rec.get("home_links", []) + rec.get("customer_links", []):
        path = urlparse(l["href"]).path
        if STORY_PATH.search(path) and not SKIP_STORY.search(path):
            customers.update(slug_words(path)[:1])
            others.update(slug_words(path)[:2])
        if re.search(r"(/vs[-/]|-vs-|alternative|/compare/)", path, re.I):
            others.update(slug_words(path))
    for p in pages(rec, "story"):
        customers.update(slug_words(p.get("url", ""))[:1])
        others.update(slug_words(p.get("url", ""))[:2])
    out = [{"w": w, "cs": " " not in w and _common(w)} for w in sorted(own) if len(w) >= 3]
    # A word from an address counts as a name only if the site itself writes it as one: title case in the
    # middle of a sentence ("teams at Globex use"), not just at the start of one or in lower case.
    corpus = blob(rec.get("pages", [])) + "\n" + "\n".join(l.get("text", "") for l in rec.get("home_links", []) + rec.get("customer_links", []))
    def named(w):
        t = w[:1].upper() + w[1:]
        return re.search(r"[a-z0-9,;)] +" + re.escape(t) + r"(?![A-Za-z0-9])", corpus) is not None
    out += [{"w": w, "cs": False} for w in sorted(others - own) if len(w) >= 4 and not _common(w) and named(w)]
    out += [{"w": w, "cs": True} for w in sorted((customers & others) - own) if len(w) >= 4 and _common(w) and named(w)]
    return out


def build(rec):
    home = pages(rec, "home")
    reachable = bool(home) and not rec.get("blocked") and not rec.get("error", "").startswith("TimeoutError")
    out = {"reachable": reachable, "facts": [], "excerpts": {}}
    if not reachable:
        out["reason"] = "bot check" if rec.get("blocked") else ("timeout" if "Timeout" in rec.get("error", "") else "error")
        return out
    alltext = blob(rec.get("pages", []))
    story_links = {urlparse(l["href"]).path.rstrip("/") for l in rec.get("customer_links", []) + rec.get("home_links", [])
                   if STORY_PATH.search(urlparse(l["href"]).path) and not SKIP_STORY.search(urlparse(l["href"]).path)}
    stories = pages(rec, "story")
    story_claims = claims(blob(stories))
    cust_claims = claims(blob(pages(rec, "customers")))
    all_claims = story_claims + [c for c in cust_claims if c not in story_claims]

    def fact(fid, status, note, excerpt=None):
        out["facts"].append({"id": fid, "title": TITLES[fid], "status": status, "note": note, "feeds": FEEDS[fid]})
        if excerpt:
            out["excerpts"][fid] = excerpt

    # proof
    n_links = len(story_links)
    if n_links >= 3 and all_claims:
        st = "have"
    elif n_links or all_claims or pages(rec, "customers"):
        st = "thin"
    else:
        st = "missing"
    note = (f"{n_links} customer story link{'s' if n_links != 1 else ''} found, {len(stories)} read, "
            f"{len(all_claims)} result claim{'s' if len(all_claims) != 1 else ''} with a number")
    fact("proof", st, note, {"claims": all_claims[:8],
                             "story_headings": [(p.get("h1") or [p.get("title", "")])[0] for p in stories]})
    # segments
    sol = pages(rec, "solutions")
    seg_text = blob(sol + home)
    teams, segs, inds = hits(TEAMS, seg_text), hits(SEGMENTS, alltext), hits(INDUSTRIES, blob(sol + stories + pages(rec, "customers")))
    if sol and (teams or inds):
        st = "have"
    elif teams or inds:
        st = "thin"
    else:
        st = "missing"
    fact("segments", st, f"{len(sol)} solutions page{'s' if len(sol) != 1 else ''} read; teams named: {', '.join(teams) or 'none'}; "
         f"industries named: {', '.join(inds) or 'none'}; company sizes named: {', '.join(segs) or 'none'}",
         {"teams": teams, "industries": inds, "sizes": segs,
          "solution_headings": [h for p in sol for h in (p.get("h1", []) + p.get("h2", [])[:6])][:14]})
    # compare
    cmp_pages = pages(rec, "compare")
    cmp_links = {urlparse(l["href"]).path for l in rec.get("home_links", [])
                 if re.search(r"(/vs[-/]|-vs-|alternative|/compare/)", urlparse(l["href"]).path, re.I)}
    st = "have" if cmp_pages and len(cmp_links) >= 2 else ("thin" if cmp_pages or cmp_links else "missing")
    fact("compare", st, f"{len(cmp_links)} comparison link{'s' if len(cmp_links) != 1 else ''} on the homepage, {len(cmp_pages)} read",
         {"headings": [h for p in cmp_pages for h in (p.get("h1", []) + p.get("h2", [])[:6])][:12]})
    # pricing
    pr = pages(rec, "pricing")
    ptext = blob(pr)
    if pr and PRICE.search(ptext):
        st, note = "have", "pricing page shows per-seat or per-month prices"
    elif pr:
        st, note = "thin", "pricing page found, prices not shown" + (" (contact sales)" if CONTACT_SALES.search(ptext) else "")
    else:
        st, note = "missing", "no pricing page linked from the homepage"
    if FREE.search(ptext + blob(home)):
        note += "; a free plan or trial is offered"
    fact("pricing", st, note, {"headings": [h for p in pr for h in p.get("h2", [])[:10]]})
    # roi
    roi = pages(rec, "roi")
    roi_claims = [c for c in all_claims if re.search(r"%|\$|x\b|×|hours?|days?", c)]
    if roi:
        st, note = "have", "an ROI, savings or calculator page exists"
    elif len(roi_claims) >= 2:
        st, note = "thin", f"no ROI page, but {len(roi_claims)} customer claims put a number on the result"
    else:
        st, note = "missing", "no ROI page and fewer than two numeric customer results"
    fact("roi", st, note, {"headings": [h for p in roi for h in (p.get("h1", []) + p.get("h2", [])[:6])]})
    # integrations
    integ = pages(rec, "integrations")
    fact("integrations", "have" if integ else "missing", "integrations page found" if integ else "no integrations page linked from the homepage",
         {"headings": [h for p in integ for h in p.get("h2", [])[:10]]})
    # call to action
    cta_links = [l for l in rec.get("home_links", []) if DEMO.search(l["text"] or "")]
    free = bool(FREE.search(blob(home)))
    st = "have" if cta_links or free else "missing"
    fact("cta", st, ("demo or sales link on the homepage" if cta_links else "no demo link on the homepage")
         + ("; free sign-up offered" if free else ""))
    score = sum(WEIGHTS[f["id"]] * {"have": 1, "thin": 0.5, "missing": 0}[f["status"]] for f in out["facts"] if f["id"] in WEIGHTS)
    out["score"] = round(score)
    out["tier"] = "Ready for week one" if score >= 70 else ("Ready with one gap to fill" if score >= 45 else "Thin, start in discovery")
    out["home"] = {"h1": home[0].get("h1", [])[:2], "h2": home[0].get("h2", [])[:10], "meta": home[0].get("meta", "")}
    out["names"] = private_names(rec)
    out["platform_already_live"] = bool(rec.get("platform_script_seen"))
    return out
