# first-plays-desk

Demo page: https://pranavgudise.dev/first-plays-desk/

When a new customer signs for an AI agent that builds their sales and marketing assets, the first week decides whether reps keep using it. The fastest "aha" comes from an asset built on material the customer already has: customer stories with numbers for a business case, comparison pages for a competitive one-pager, solutions pages for persona versions. This build reads a new customer's public website before kickoff, works out which of that material exists, and writes the first three plays to launch in week one.

1. **Read.** Headless Chromium opens the homepage like a first-time buyer, then the pages a strategist reads before kickoff when the site has them: pricing, the customers index and two customer stories, up to two comparison pages, up to two solutions pages, an ROI page and the integrations page. Each page keeps its title, headings and the first part of its text.
2. **Facts.** Code rules (no model) turn the read into seven facts with a status (have, thin, missing): customer proof with numbers, pages by team, industry or size, comparison pages, public pricing, ROI material, integrations, and the demo or trial path. Five of them make a 0 to 100 content readiness score.
3. **Plays.** Claude Opus 5.5 reads one site's facts and short excerpts (never its name or address) and writes three plays: the asset, the buyer, the deal stage, why it fits, which facts it draws on, what to collect at kickoff, and the week-one adoption signal. A code check drops any play that draws on a fact the site doesn't have, picks an asset whose raw material is missing without naming what to collect, repeats an asset type, or names a company. The final pass runs every site three times and reports how stable the picks are.

## Run

```
pip install -r requirements.txt
playwright install chromium
python scripts/crawl.py              # runs/crawl/<domain>.json (not committed)
python scripts/extract.py            # runs/facts.json + runs/private/ (not committed)
python scripts/plays.py --runs 3     # runs/plays.json, Message Batches API (ANTHROPIC_API_KEY)
python scripts/build_demo.py         # docs/index.html
pytest -q
```

The `record` workflow runs it in GitHub Actions and commits the results. Raw page reads stay in the Actions cache.

## Notes

- The 60 sites in `data/sites.json` are public B2B SaaS websites picked by software category, not by how good their content looked. Site numbers come from a secret-keyed shuffle, so published results can't be matched back to the list, and no published text names a company.
- A site that already runs an AI GTM platform's own script is set aside as an existing account.
- A site that stops the automated browser at a bot check, times out, or errors is reported and not scored.
- Adoption signals on the page are what a strategist would watch, not measured results.
