import argparse

from app.main import get_sources
from app.models import LookupRequest
from app.pipeline import build_profile, find_candidates

parser = argparse.ArgumentParser(description="Run one real lookup against Exa, GitHub and the LLM.")
parser.add_argument("--name", required=True)
parser.add_argument("--company")
parser.add_argument("--city")
parser.add_argument("--github")
args = parser.parse_args()

req = LookupRequest(name=args.name, company=args.company, city=args.city, github_url=args.github)
sources = get_sources()
candidates = find_candidates(req, sources)
print(f"{len(candidates)} candidate(s)")
for c in candidates:
    print(" ", c.model_dump_json(exclude_none=True))
if not candidates:
    raise SystemExit("No one found.")

profile = build_profile(candidates[0], req, None, sources, lambda st: print(f"[{st.state}] {st.label}" + (f" - {st.note}" if st.note else "")))
print(profile.model_dump_json(indent=2, exclude_none=True))
