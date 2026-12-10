"""What a page is, from its address and link text, and the words that mark segments, teams and proof.

Rules only, no model: a page kind or a team name is counted only when it shows up in a URL
path, a link's text, a heading or the page's own text.
"""
import re

# Page kinds a first-plays read looks for. Order matters: first match wins.
KIND_RULES = [
    ("pricing", re.compile(r"/(pricing|plans)(/|$|\?)", re.I), re.compile(r"^(pricing|plans( (and|&) pricing)?)$", re.I)),
    ("roi", re.compile(r"(roi|calculator|business-case|savings)", re.I), re.compile(r"\b(roi|calculator|business case|savings)\b", re.I)),
    ("compare", re.compile(r"(/vs[-/]|-vs-|/compare|alternative|/competitor|/why-[a-z0-9-]+-over|/switch)", re.I),
     re.compile(r"(\bvs\.?\b|compare|alternative|switch from|why .+ over)", re.I)),
    ("customers", re.compile(r"/(customers|customer-stories|case-studies|case-study|success-stories|stories)(/|$|\?)", re.I),
     re.compile(r"^(customers|customer stories|case studies|success stories|our customers)$", re.I)),
    ("solutions", re.compile(r"/(solutions|use-cases|industries|teams|for)(/|-)", re.I), None),
    ("integrations", re.compile(r"/(integrations|marketplace|apps|partners/integrations)(/|$|\?)", re.I),
     re.compile(r"^(integrations|all integrations|app marketplace)$", re.I)),
]

STORY_PATH = re.compile(r"/(customers|customer-stories|case-studies|case-study|success-stories|stories)/[a-z0-9][a-z0-9-]{2,}", re.I)
SKIP_STORY = re.compile(r"/(page|category|tag|industry|filter|all|search)(/|$)", re.I)

TEAMS = {
    "sales": r"\bsales (teams?|reps?|leaders?|org(anization)?s?)\b|\baccount executives?\b|\bSDRs?\b|\bBDRs?\b",
    "marketing": r"\bmarketing( teams?| leaders?)?\b|\bmarketers?\b|\bdemand gen",
    "revenue operations": r"\brev ?ops\b|\brevenue operations\b|\bsales ops\b",
    "customer success": r"\bcustomer success\b|\bCSMs?\b|\baccount managers?\b",
    "support": r"\bsupport teams?\b|\bcustomer support\b|\bcustomer service\b|\bhelp ?desk\b",
    "HR": r"\bHR\b|\b[Pp]eople teams?\b|\b[Hh]uman [Rr]esources\b|\b[Pp]eople [Oo]ps\b",
    "recruiting": r"\brecruit(ing|ers?)\b|\btalent acquisition\b",
    "finance": r"\bfinance teams?\b|\bCFOs?\b|\baccounting teams?\b|\bcontrollers?\b|\bFP&A\b",
    "IT": r"\bIT (teams?|admins?|leaders?)\b|\bCIOs?\b",
    "security": r"\bsecurity teams?\b|\bCISOs?\b|\bGRC\b|\bcompliance teams?\b",
    "engineering": r"\bengineering teams?\b|\bdevelopers?\b|\bengineers?\b|\bDevOps\b|\bplatform teams?\b",
    "data": r"\bdata teams?\b|\bdata engineers?\b|\banalysts?\b|\bdata scientists?\b",
    "product": r"\bproduct teams?\b|\bproduct managers?\b|\bPMs\b",
    "legal": r"\blegal teams?\b|\bgeneral counsel\b|\blawyers?\b",
    "executives": r"\bexecutives?\b|\bCEOs?\b|\bC-suite\b|\bleadership teams?\b",
}
SEGMENTS = {
    "enterprise": r"\benterprises?\b",
    "mid-market": r"\bmid-?market\b",
    "small business": r"\bsmall business(es)?\b|\bSMBs?\b",
    "startups": r"\bstartups?\b",
}
INDUSTRIES = {
    "healthcare": r"\bhealth ?care\b|\bhospitals?\b|\bclinics?\b|\bpharma",
    "financial services": r"\bfinancial services\b|\bbank(s|ing)\b|\bfintech\b|\binsurance\b",
    "retail and ecommerce": r"\bretail\b|\be-?commerce\b",
    "manufacturing": r"\bmanufactur",
    "education": r"\beducation\b|\buniversit(y|ies)\b|\bschools?\b|\bedtech\b",
    "government": r"\bgovernment\b|\bpublic sector\b|\bfederal\b",
    "technology and software": r"\bSaaS\b|\bsoftware companies\b|\btech companies\b",
    "media": r"\bmedia\b|\bpublishers?\b",
    "logistics": r"\blogistics\b|\bsupply chain\b|\btransportation\b",
    "hospitality": r"\bhospitality\b|\brestaurants?\b|\bhotels?\b",
    "nonprofit": r"\bnon-?profits?\b",
    "professional services": r"\bprofessional services\b|\bagenc(y|ies)\b|\bconsult",
}
# A result claim: a number with a unit of change, inside one sentence.
CLAIM = re.compile(r"[^.!?\n]{0,120}?(\b\d[\d,.]*\s?(%|x\b|×|percent|hours?|days?|weeks?|minutes?)|\$\s?\d[\d,.]*\s?(k|m|million|b)?\b)[^.!?\n]{0,120}[.!?]?", re.I)
PRICE = re.compile(r"\$\s?\d[\d,]*(\.\d\d)?\s*(/|per)\s*(user|seat|month|mo|year|yr|editor|member)", re.I)
CONTACT_SALES = re.compile(r"contact sales|talk to sales|custom pricing|get a quote|request (a )?quote", re.I)
FREE = re.compile(r"\bfree (plan|forever|trial|tier)\b|\bstart (for )?free\b|\btry (it )?free\b|\$0\b", re.I)
DEMO = re.compile(r"(book|get|request|schedule|see)( a)? (demo|live demo)|talk to sales|contact sales", re.I)
MUTINY = re.compile(r"mutinycdn\.com|mutinyhq\.(com|io)", re.I)


def kind_of(path, text):
    for kind, path_re, text_re in KIND_RULES:
        if path_re.search(path or "") or (text_re is not None and text_re.search((text or "").strip())):
            return kind
    return ""


CASE_SENSITIVE = {"HR", "IT"}  # "it" and "hr" are ordinary words in lower case


def hits(table, text):
    return sorted(k for k, rx in table.items()
                  if re.search(rx, text or "", 0 if k in CASE_SENSITIVE else re.I))
