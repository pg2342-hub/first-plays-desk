from desk.facts import build, private_names
from desk.signals import TEAMS, hits, kind_of


def page(kind, url, h1=(), h2=(), text=""):
    return {"kind": kind, "url": url, "title": (h1 or ["x"])[0] + " | Acmeflow", "h1": list(h1), "h2": list(h2),
            "h3": [], "meta": "", "text": text, "status": 200}


def rec(**over):
    r = {"domain": "acmeflow.com", "blocked": False, "error": "",
         "home_links": [{"href": "https://acmeflow.com/customers/globex-corp", "text": "Globex"},
                        {"href": "https://acmeflow.com/customers/initech", "text": "Initech"},
                        {"href": "https://acmeflow.com/customers/umbrella", "text": "Umbrella"},
                        {"href": "https://acmeflow.com/vs/rivalsoft", "text": "Acmeflow vs Rivalsoft"},
                        {"href": "https://acmeflow.com/compare/otherco-alternative", "text": "OtherCo alternative"},
                        {"href": "https://acmeflow.com/demo", "text": "Book a demo"}],
         "pages": [page("home", "https://acmeflow.com/", ["Workflows for finance teams"], ["Built for enterprise"]),
                   page("pricing", "https://acmeflow.com/pricing", ["Pricing"], ["Pro"], "Pro $49 per user per month. Free plan."),
                   page("customers", "https://acmeflow.com/customers", ["Customers"], [], "Healthcare and fintech teams. Used by Globex, Initech, Umbrella and more; often compared with Rivalsoft and Otherco."),
                   page("story", "https://acmeflow.com/customers/globex-corp", ["Globex closes books 5 days faster"], [],
                        "Globex cut close time by 43% in two quarters. The team saved 120 hours a month."),
                   page("compare", "https://acmeflow.com/vs/rivalsoft", ["Acmeflow vs Rivalsoft"], ["Why switch"]),
                   page("solutions", "https://acmeflow.com/solutions/finance", ["For finance teams and CFOs"], ["For IT admins"])]}
    r.update(over)
    return r


def test_kinds_and_teams():
    assert kind_of("/pricing", "") == "pricing"
    assert kind_of("/vs/x", "") == "compare"
    assert kind_of("/about", "Customers") == "customers"
    assert hits(TEAMS, "it teams and hr") == []
    assert hits(TEAMS, "Built for IT teams and HR") == ["HR", "IT"]


def test_build_reads_facts():
    b = build(rec())
    st = {f["id"]: f["status"] for f in b["facts"]}
    assert st["proof"] == "have" and st["pricing"] == "have" and st["compare"] == "have"
    assert st["segments"] == "have" and st["roi"] == "thin" and st["integrations"] == "missing"
    assert b["score"] == 30 + 20 + 20 + 15 + 7.5 or b["score"] == 92
    assert any("43%" in c for c in b["excerpts"]["proof"]["claims"])


def test_private_names_cover_site_customers_and_competitors():
    n = {x["w"] for x in private_names(rec())}
    assert {"acmeflow", "globex", "initech", "umbrella", "rivalsoft", "otherco"} <= n


def test_everyday_words_not_blocked():
    r = rec(domain="close.com")
    r["home_links"].append({"href": "https://close.com/compare/best-sales-engagement-tools", "text": "Best tools"})
    n = {x["w"]: x["cs"] for x in private_names(r)}
    assert n.get("close") is True and "sales" not in n and "engagement" not in n
    from desk.plays import leaks
    names = private_names(r)
    assert leaks("Built on Close data", names) == ["close"]
    assert leaks("Close the loop with reps", names) == []
    assert leaks("Helps reps close deals with sales pages", names) == []


def test_generic_slug_words_not_blocked():
    r = rec()
    r["home_links"].append({"href": "https://acmeflow.com/customers/anonymized-fintech-story", "text": "Read story"})
    n = {x["w"] for x in private_names(r)}
    assert "anonymized" not in n and "fintech" not in n


def test_blocked_site_not_scored():
    b = build(rec(blocked=True))
    assert not b["reachable"] and b["reason"] == "bot check"


def test_no_company_names_in_public_notes():
    b = build(rec())
    pub = " ".join(f["note"] for f in b["facts"]).lower()
    assert not any(n["w"] in pub for n in b["names"])
