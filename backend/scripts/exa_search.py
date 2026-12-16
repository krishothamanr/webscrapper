import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import httpx

from app.config import get_settings
from app.sources.exa import ExaClient

parser = argparse.ArgumentParser(description="Run one live Exa search and show the raw hits.")
parser.add_argument("query")
parser.add_argument("--domains", nargs="+")
parser.add_argument("--out")
args = parser.parse_args()

exa = ExaClient(httpx.Client(timeout=30), get_settings().exa_api_key)
hits = exa.on_domains(args.query, args.domains) if args.domains else exa.people(args.query)
data = json.dumps([asdict(h) for h in hits], indent=2, ensure_ascii=False)
if args.out:
    Path(args.out).write_text(data, encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print(data)
print(f"\n{len(hits)} hits" + (f" saved to {args.out}" if args.out else ""))
