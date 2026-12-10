from desk.facts import build
from desk.plays import check
from tests.test_facts import rec


def site():
    b = build(rec())
    return {"facts": b["facts"], "names": b["names"]}


def play(**kw):
    p = {"asset": "business case", "buyer": "CFO", "stage": "business case", "why": "Stories carry numbers.",
         "draws_on": ["proof"], "gap": "none", "first_week_signal": "5 reps send one"}
    p.update(kw)
    return p


def test_good_plays_kept():
    kept, dropped, _ = check(site(), {"plays": [play(), play(asset="competitive comparison", draws_on=["compare"])]})
    assert len(kept) == 2 and not dropped


def test_missing_fact_dropped():
    kept, dropped, _ = check(site(), {"plays": [play(asset="deal room", draws_on=["integrations"])]})
    assert not kept and "integrations" in dropped[0]["dropped_because"][0]


def test_asset_needs_material_or_gap():
    s = site()
    for f in s["facts"]:
        if f["id"] == "compare":
            f["status"] = "missing"
    kept, dropped, _ = check(s, {"plays": [play(asset="competitive comparison", draws_on=["segments"])]})
    assert not kept
    kept, _, _ = check(s, {"plays": [play(asset="competitive comparison", draws_on=["segments"],
                                          gap="Ask reps which two rivals show up most in lost deals")]})
    assert kept


def test_names_and_repeats_dropped():
    kept, dropped, _ = check(site(), {"plays": [play(why="Globex numbers make it easy."), play(), play()]})
    assert len(kept) == 1 and len(dropped) == 2
    assert "names a company" in dropped[0]["dropped_because"]
    assert "repeats an asset type" in dropped[1]["dropped_because"]


def test_question_leaks_found():
    _, _, q = check(site(), {"plays": [], "questions": ["Can we use the Rivalsoft page?", "Who owns CRM?"], "summary": "ok"})
    assert q == ["Can we use the Rivalsoft page?"]


def test_lowercase_generic_word_is_not_a_name():
    from desk.plays import leaks
    names = [{"w": "composable", "cs": False}, {"w": "globex", "cs": False}]
    assert leaks("frames the category as composable versus traditional", names) == []
    assert leaks("teams at Globex", names) == ["globex"]


def test_leaks_catches_camel_case_names():
    from desk.plays import leaks
    names = [{"w": "launchdarkly", "cs": False}, {"w": "bamboohr", "cs": False}, {"w": "composable", "cs": False}]
    assert leaks("Teams at LaunchDarkly and BambooHR", names) == ["launchdarkly", "bamboohr"]
    assert leaks("a composable stack", names) == []
