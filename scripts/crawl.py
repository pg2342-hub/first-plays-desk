"""Read each site's public pages the way a first-time buyer would, and save what they say.

    python scripts/crawl.py                 # all sites in data/sites.json -> runs/crawl/<domain>.json
    python scripts/crawl.py --only gong.io  # one site

For each site: load the homepage, collect its links, then open the pages a strategist reads
before a kickoff: pricing, the customers index and two customer stories, up to two comparison
pages, up to two solutions pages, an ROI page and the integrations page, when the site has them.
Each page keeps its title, headings and the first part of its text. Requests are watched only to
see whether the AI GTM platform's own script already runs on the site.
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desk.signals import MUTINY, SKIP_STORY, STORY_PATH, kind_of  # noqa: E402

OUT = ROOT / "runs/crawl"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
SETTLE = 3
TEXT_CHARS = 4000
LIMITS = {"pricing": 1, "customers": 1, "story": 2, "compare": 2, "solutions": 2, "roi": 1, "integrations": 1}
BLOCK_TITLES = re.compile(r"just a moment|access denied|attention required|are you a robot|verify you are human|security checkpoint|^\d{3}:|web server is returning", re.I)

LINKS_JS = """() => Array.from(document.querySelectorAll('a[href]')).map(a => ({
  href: a.href.split('#')[0], text: (a.innerText || a.getAttribute('aria-label') || '').trim().replace(/\\s+/g,' ').slice(0, 80)}))"""
PAGE_JS = """() => {
  const q = s => Array.from(document.querySelectorAll(s)).map(e => (e.innerText||'').trim().replace(/\\s+/g,' ')).filter(Boolean);
  const main = document.querySelector('main') || document.body;
  const md = document.querySelector('meta[name="description"]');
  return {h1: q('h1').slice(0,3), h2: q('h2').slice(0,20), h3: q('h3').slice(0,30),
          meta: md ? (md.content||'').slice(0,300) : '',
          text: (main.innerText||'').replace(/\\n{2,}/g,'\\n').slice(0, %d)};
}""" % TEXT_CHARS


def same_site(url, domain):
    host = urlparse(url).netloc.lower()
    return host == domain or host.endswith("." + domain)


def pick_pages(links, domain):
    """Choose which linked pages to open, by kind, within LIMITS."""
    seen, chosen = set(), {k: [] for k in LIMITS}
    for l in links:
        href = l["href"]
        if not href.startswith("http") or not same_site(href, domain):
            continue
        path = urlparse(href).path.rstrip("/") or "/"
        if path in seen or path == "/":
            continue
        seen.add(path)
        if STORY_PATH.search(path) and not SKIP_STORY.search(path):
            kind = "story"
        else:
            kind = kind_of(path, l["text"])
        if kind and len(chosen[kind]) < LIMITS[kind]:
            chosen[kind].append({"href": href, "text": l["text"]})
    return chosen


async def read(page, url):
    resp = await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(SETTLE * 1000)
    d = await page.evaluate(PAGE_JS)
    d["status"] = resp.status if resp else None
    d["url"] = page.url
    d["title"] = (await page.title())[:150]
    return d


async def visit(browser, domain):
    rec = {"domain": domain, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pages": [], "error": ""}
    ctx = await browser.new_context(user_agent=UA, viewport={"width": 1440, "height": 900}, locale="en-US")
    page = await ctx.new_page()
    reqs = []
    page.on("request", lambda r: reqs.append(r.url[:300]))
    try:
        try:
            home = await read(page, f"https://www.{domain}/")
        except Exception:
            home = await read(page, f"https://{domain}/")
        home["kind"] = "home"
        rec["blocked"] = bool(BLOCK_TITLES.search(home["title"] or "")) or (home["status"] or 0) >= 400
        rec["pages"].append(home)
        final = urlparse(page.url).netloc.lower().removeprefix("www.") or domain
        links = await page.evaluate(LINKS_JS)
        rec["home_links"] = [l for l in links if l["href"].startswith("http")][:400]
        chosen = pick_pages(links, final)
        # the customers index usually lists the stories; read it first and pick stories from it
        for kind in ["customers", "pricing", "compare", "solutions", "roi", "integrations", "story"]:
            if kind == "story" and len(chosen["story"]) < LIMITS["story"] and rec.get("customer_links"):
                extra = pick_pages(rec["customer_links"], final)["story"]
                have = {c["href"] for c in chosen["story"]}
                chosen["story"] += [c for c in extra if c["href"] not in have][: LIMITS["story"] - len(chosen["story"])]
            for c in chosen[kind]:
                try:
                    d = await read(page, c["href"])
                except Exception as e:
                    rec["pages"].append({"kind": kind, "url": c["href"], "link_text": c["text"], "error": type(e).__name__})
                    continue
                d["kind"], d["link_text"] = kind, c["text"]
                rec["pages"].append(d)
                if kind == "customers":
                    cl = await page.evaluate(LINKS_JS)
                    rec["customer_links"] = [l for l in cl if same_site(l["href"], final)][:400]
    except Exception as e:  # keep what we have
        rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        await ctx.close()
    rec["platform_script_seen"] = sorted({u.split("/")[2] for u in reqs if MUTINY.search(u)})
    return rec


async def main(only, workers, resume=False):
    sites = json.loads((ROOT / "data/sites.json").read_text())["sites"]
    if only:
        sites = [s for s in sites if s[0] in only]
    OUT.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(workers)
    done = []
    todo = [s[0] for s in sites if not (resume and (OUT / f"{s[0]}.json").exists())]
    async with async_playwright() as p:
        browser = await p.chromium.launch()

        async def one(domain):
            async with sem:
                try:
                    rec = await asyncio.wait_for(visit(browser, domain), timeout=240)
                except asyncio.TimeoutError:
                    rec = {"domain": domain, "pages": [], "error": "TimeoutError: site read took over 240 s"}
                (OUT / f"{domain}.json").write_text(json.dumps(rec, indent=1))
                done.append(domain)
                print(f"{len(done)} of {len(todo)} sites read", flush=True)  # no names in public logs

        await asyncio.gather(*(one(d) for d in todo))
        await browser.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--resume", action="store_true", help="skip sites already on disk")
    a = ap.parse_args()
    asyncio.run(main(a.only, a.workers, a.resume))
