"""Counts what the kept run-1 plays ask the customer for at kickoff (runs/plays.json)."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = {
    "approval of numbers, prices or customer names": r"approv|sign-?off|cleared|permission|allowed to (use|send|cite)",
    "call recordings or CRM fields": r"call recording|recordings|\bCRM\b|Gong|Salesforce|HubSpot|pipeline data|open deals",
    "a target account list": r"target account|account list|named accounts|ICP list|list of (target|priority) accounts",
    "the competitors reps meet most": r"competitor|rival|win/loss|loss notes",
}

def main():
    P = json.loads((ROOT / "runs/plays.json").read_text())
    plays = [p for runs in P["sites"].values() for p in (runs[0] if runs else {}).get("plays", [])]
    gaps = [p.get("gap") or "" for p in plays]
    asks = [g for g in gaps if g.strip().lower() not in ("", "none")]
    print(f"{len(asks)} of {len(plays)} plays name a kickoff ask")
    for k, rx in KINDS.items():
        print(f"{sum(1 for g in asks if re.search(rx, g, re.I))}\t{k}")

if __name__ == "__main__":
    main()
