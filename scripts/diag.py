"""Pack a debugging view of one run (domains, blocked words, dropped plays) for the builder only.

The file is encrypted to the public key in .github/diag_pub.pem before it leaves the runner, so the
workflow artifact is unreadable without the builder's private key. Nothing here is committed.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    inp = json.loads((ROOT / "runs/private/inputs.json").read_text())
    raw = json.loads((ROOT / "runs/private/plays_raw.json").read_text()) if (ROOT / "runs/private/plays_raw.json").exists() else {}
    sites = json.loads((ROOT / "data/sites.json").read_text())["sites"]
    import hashlib, os
    k = hashlib.sha256(("first-plays-desk:" + (os.environ.get("ID_SALT") or "")).encode()).hexdigest()
    order = sorted(sites, key=lambda s: hashlib.sha256((k + s[0]).encode()).hexdigest())
    ids = {f"S{i:02d}": d for i, (d, _) in enumerate(order, 1)}
    out = {sid: {"domain": ids.get(sid), "names": v.get("names"), "excerpts": v.get("excerpts"),
                 "raw": {c: r for c, r in raw.get("raw", {}).items() if c.startswith(sid + "-")}} for sid, v in inp.items()}
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
