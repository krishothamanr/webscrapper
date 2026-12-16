# Profile Scout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A hosted web app where you type a person's name plus a few details, pick the right person from a short list, and get a sourced professional profile (LinkedIn, GitHub, portfolio, coding-site links, LLM summary) that downloads as a PDF.

**Architecture:** React frontend on Vercel; Python FastAPI backend on Render's free plan; Vercel forwards `/api/*` to Render with a shared secret (same setup as `D:\Projects\internship task` / PollingTool). The backend searches with Exa's API, reads GitHub through its REST API, reads portfolio pages through agent-reach, and uses a free LLM (Groq by default) to group search results into candidates, pull facts out of page text, and write the summary. The PDF is built in the browser.

**Tech Stack:** Python 3.13 (uv), FastAPI, httpx, pydantic v2, pydantic-settings, openai SDK (OpenAI-compatible, pointed at Groq), pypdf, agent-reach v1.6.2; React 19 + Vite 8 + TypeScript 7 + Tailwind 4 (versions as in PollingTool), @react-pdf/renderer, vitest.

**Spec:** the **Design** section of this file (agreed in the brainstorming session, 2026-12-15).

## Global Constraints

- Working name **profile-scout**; backend Render service `profile-scout-api`, region `singapore`, plan `free`.
- Python 3.13 (already installed by uv on this machine). Backend deps managed with `uv`; `uv.lock` committed.
- agent-reach is installed from the pinned wheel `https://github.com/Panniantong/Agent-Reach/releases/download/v1.6.2/agent_reach-1.6.2-py3-none-any.whl`. Never from PyPI (the PyPI `agent-reach` is a different project). Never run `agent-reach setup` or any `login` command.
- Frontend versions copy `D:\Projects\internship task\frontend\package.json` (react ^19.3.1, vite ^8.4.0, typescript ~7.0.2, tailwindcss + @tailwindcss/vite ^4.3.5, vitest ^5.1.2, oxlint).
- Env vars (backend): `EXA_API_KEY`, `LLM_API_KEY`, `LLM_BASE_URL` (default `https://api.groq.com/openai/v1`), `LLM_MODEL` (default `openai/gpt-oss-120b`), `GITHUB_TOKEN` (optional), `ACCESS_CODE`, `ORIGIN_SECRET` (optional locally, required on Render). Local values live in `backend/.env`, which is git-ignored; `backend/.env.example` lists the names with empty values.
- Professional info only. The only extra link sites are: `leetcode.com` LeetCode, `hackerrank.com` HackerRank, `codeforces.com` Codeforces, `codechef.com` CodeChef, `kaggle.com` Kaggle, `stackoverflow.com` Stack Overflow. No social, design, writing or video sites, even if the person links them.
- No invented facts: every profile item carries the URL (or `uploaded LinkedIn PDF`) it came from. Any URL in LLM output that was not in the LLM's input is dropped. Email and phone are kept only if the exact string appears in the person's own LinkedIn PDF, portfolio page or GitHub profile, and are never searched for elsewhere.
- Extra links count only when confirmed: either linked from the person's own GitHub / portfolio / LinkedIn PDF (`self-linked`), or a search hit whose page shows the person's name plus at least one clue (company or college, city, GitHub username, portfolio host) (`search-match`). No same-username guessing.
- GitHub comes first (amended 2026-12-16). Order of proof: a link you typed (`you-provided`); a `github.com/<login>` link on the person's portfolio or LinkedIn PDF, with or without `https://` (`self-linked`; several → most public repos is main, the rest go in `also`); an account whose website or bio links to their portfolio or LinkedIn (`self-linked`); a `github.com/<login>` in the Exa text of their LinkedIn result (About section; kept on the candidate as `linkedin_github`) also counts as `self-linked`; an account whose public email appears on their own pages, or whose GitHub name matches the typed or LinkedIn name plus company or city (`search-match`). If two or more accounts pass only the name check, none is shown: "Several GitHub accounts match this name. Add their GitHub link or upload their LinkedIn PDF." The search-suggested account and GitHub name search (no city filter) are only candidates for these checks; the LLM never confirms a GitHub. Nothing passes → none shown, with "Upload their LinkedIn PDF to check for a linked GitHub." when no PDF was given. `GITHUB_TOKEN` is required in deploy.
- Candidate list: at most 10 (raised from 5 on 2026-12-16 for the filterable list). Top projects: at most 6, own repos only (no forks), sorted by stars descending, then last push descending.
- Exa calls per lookup: 1 at the candidate stage (`people`), 1 at the profile stage (coding-site domains). Nothing else spends Exa credits.
- Nothing is stored: no database, no files written. An uploaded PDF lives in memory for its job only. Finished jobs are dropped 30 minutes after they finish.
- LinkedIn PDF upload: `application/pdf`, at most 5 MB.
- At most 2 profile jobs run at once; a third gets HTTP 429 `Busy — try again in a minute`.
- `/api/health` is open. Every other `/api/*` route needs `x-access-code` = `ACCESS_CODE` (else 401), and, when `ORIGIN_SECRET` is set, `x-origin-secret` = `ORIGIN_SECRET` (else 403). Compare with `hmac.compare_digest`.

## Review Focus

1. **Nobody found** (Exa and GitHub both return nothing): the candidate step returns an empty list and the page says "No one found. Add a company, college, city or a link." It does not show an error. Tests: Task 8 `test_find_candidates_empty`, Task 12 `CandidateList` empty-state check.
2. **Person with no GitHub, no portfolio and no PDF:** the profile still completes. Those steps show as skipped with a note, empty sections are hidden, and the PDF still downloads. Tests: Task 8 `test_build_profile_minimal`, Task 13 `test_pdf_renders_minimal_profile`.
3. **A free limit hit mid-lookup** (Exa, GitHub or the LLM returns 429): that step is skipped with the note "`<Service>` free limit reached" and the rest carries on. Test: Task 8 `test_build_profile_survives_limits`.
4. **Names with accents or initials** ("José Núñez" vs "Jose Nunez", "A. Kumar" vs "Arun Kumar") still confirm the right links, while a different person who shares only the surname does not. Tests: Task 3 `test_search_hit_matches_*`.
5. **Unreadable upload** (scanned image PDF, not a PDF, over 5 MB): a clear message, and the lookup carries on without it. Tests: Task 6 `test_pdf_text_scanned_returns_none`, Task 9 `test_profiles_rejects_non_pdf` / `test_profiles_rejects_large_pdf`.

---

## Design

### What it is and why
An internal tool for the company, built during the internship and used by the team in its day-to-day work. You enter a person's details and it finds their professional presence online (LinkedIn, GitHub, the projects they've built, their portfolio, and coding-site profiles), shows it as a structured profile, and lets you download it as a PDF to share. It's for sizing up developers and tech candidates, so GitHub and projects get the most space.

Because colleagues will rely on it, not just watch a demo:
- It must be hosted and stay usable for the team.
- Its output must be trustworthy, so every fact links its source and nothing is invented.
- It has to fail gently when a free limit runs out.

Budget: 4–5 days for the first version.

### Flow
1. **Access code** screen (once per browser session), then the **form**: Name (required), Company or college, City, Role or keywords, GitHub link, LinkedIn link, Portfolio link, LinkedIn PDF upload (all optional).
2. When the page opens, it pings `/api/health` and shows "Starting server…" until the backend answers (Render's free plan sleeps after 15 idle minutes and takes about a minute to wake).
3. **Candidates:** up to 10 cards in a scrollable list with a filter box (name, headline, location, links found, one line on why it matches), plus a "None of these, refine" button that returns to the filled-in form. If the user gave a GitHub or LinkedIn link, the list is skipped.
4. **Building:** live steps (Finding GitHub → Reading LinkedIn → Reading portfolio → Finding coding profiles → Writing summary), polled every 2 s.
5. **Profile page:** header (name, headline, location, plus email and phone only if published on the person's own sources), summary, links, experience, education, skills, GitHub stats, top projects, coding-site links, sources, notes. Each item links its source. Empty sections are hidden. A **Download PDF** button produces a resume-style 1–2 page PDF with the sources at the end.

### LinkedIn
Without login, LinkedIn gives only the profile link and the headline (from search). Full history comes from LinkedIn's own **Save to PDF** (profile → More → Save to PDF), which the user uploads. No LinkedIn scraping and no logged-in automation.

### The LLM's three jobs
Group search results into distinct people and rank them against the given details; pull facts out of LinkedIn PDF and portfolio text; write a 3–4 line summary plus the strengths & gaps analysis from the assembled profile only. It uses facts from the text only, and its output is checked (unknown URLs are dropped; email and phone must appear verbatim in the source).

### Approaches considered
| Decision | Options | Picked and why |
|---|---|---|
| Web search | Playwright on Google/Bing (CAPTCHAs); agent-reach `web search` (calls Exa's free keyless endpoint, which can't take an API key and rate-limited on the first test); Exa API with a free key | **Exa API with key**: reliable, has a `people` category for LinkedIn profiles, and has domain filtering for coding sites |
| Page reading | Playwright; agent-reach `read` (Jina Reader with Exa fallback) | **agent-reach `read`**: you asked for agent-reach, and this is the part of it that fits. Pages it can't read are shown as links |
| GitHub | agent-reach `github` (repos and READMEs only, no user profiles); GitHub REST | **GitHub REST** with an optional token (60 requests/hour without, 5,000 with) |
| LinkedIn history | Link + headline only; logged-in scraping (breaks LinkedIn's terms, can get the account restricted); user-uploaded Save to PDF | **Link + headline, plus the optional PDF upload** |
| Frontend | Plain HTML served by FastAPI; Streamlit; React | **React + Vite + TS + Tailwind**: you know it from PollingTool, and it fits Vercel |
| PDF | Playwright on the server (too heavy for Render free: 512 MB RAM, 0.1 CPU); browser print dialog; @react-pdf/renderer | **@react-pdf/renderer** in the browser: one click, selectable text, no server load |
| LLM | Groq free; Gemini free; Claude (paid) | **Groq** (no card, fast); provider is env config, so Gemini works by changing `LLM_BASE_URL` / `LLM_MODEL` |
| Hosting | All on Vercel (Python functions can't fit agent-reach comfortably); Vercel + Render | **Vercel (frontend) + Render (backend)**, PollingTool's setup |

### Strengths & gaps (amendment 2026-12-16)
Why: leads come in bulk from YouTube and college tie-ups; sales needs to know what each person is good at and where they fall short, so they can pitch the matching course. Profile Scout produces the analysis; the pitch is sales' job.
- The summary step makes one structured LLM call that returns the summary plus an analysis: a **level** (Beginner, Intermediate or Advanced) with a one-line reason, up to 5 **strengths**, up to 4 **gaps**, the areas with **not enough data**, and up to 3 **pitch areas** (plain skill areas such as "Backend development"; no GUVI course list yet).
- The summary text names the level and the main gaps.
- Every strength and gap carries its evidence and a `source_url`; code drops any point whose `source_url` is not one the profile already holds. A gap is a missing skill the evidence shows ("all 6 repos are front-end"), never "no data".
- When the profile has no projects, experience or skills, no analysis is shown, with the note "Not enough data to judge strengths and gaps. Upload their LinkedIn PDF."
- Shown under the summary on the profile page and in the PDF.
- Hugging Face models were considered and dropped: Render's free 512 MB can't hold a useful model, and the Groq model already in use is stronger and free.

### Non-goals (v1)
Scoring against a job description; same-username guessing on other sites; editing results before download; saving lookup history; user accounts; social, design, writing or video sites.

### Left to the builder
Visual styling of the pages and the PDF (clean, readable, consistent with Tailwind defaults), exact copy of step labels beyond those listed, and LLM prompt wording within the rules above.

---

## File Structure

```
WebScrapper/
  plan.md  README.md  render.yaml  .gitignore
  backend/
    pyproject.toml  uv.lock  .python-version  .env.example
    app/
      main.py          FastAPI app, routes, auth dependency
      config.py        Settings (pydantic-settings, reads .env)
      models.py        All request/response/profile models
      jobs.py          In-memory job store + 2-worker thread pool
      links.py         Platform list, URL helpers, link harvesting, match rule
      llm.py           LLM client: 3 jobs + output guards
      pipeline.py      find_candidates(), build_profile()
      sources/
        errors.py      SourceLimitError, SourceUnavailable
        exa.py         Exa search client
        github.py      GitHub REST client + summarize()
        reader.py      agent-reach read wrapper
        linkedin_pdf.py  PDF → text
    tests/  (fixtures/ + one test file per module)
    scripts/smoke.py   Manual live check with real keys
  frontend/
    package.json  vite.config.ts  vercel.json  index.html
    src/
      main.tsx  App.tsx  index.css
      types.ts  api.ts  lib.ts
      components/ AccessGate.tsx WakeBanner.tsx SearchForm.tsx CandidateList.tsx ProgressSteps.tsx ProfileView.tsx
      pdf/ProfilePdf.tsx
      *.test.ts(x)
```

---

## Tasks

Suggested pacing: Day 1 → Tasks 0–5, Day 2 → 6–9, Day 3 → 10–12, Day 4 → 13–14, Day 5 → 15 + buffer.

### Task 0: Repo, backend skeleton, health route

**Files:**
- Create: `.gitignore`, `backend/pyproject.toml`, `backend/.python-version`, `backend/.env.example`, `backend/app/__init__.py`, `backend/app/main.py`, `backend/app/config.py`, `backend/tests/test_health.py`

**Interfaces:**
- Produces: `app.main.app` (FastAPI); `app.config.Settings` with fields `exa_api_key: str = ""`, `llm_api_key: str = ""`, `llm_base_url: str = "https://api.groq.com/openai/v1"`, `llm_model: str = "openai/gpt-oss-120b"`, `github_token: str | None = None`, `access_code: str = ""`, `origin_secret: str | None = None`; `app.config.get_settings() -> Settings` (cached).

- [ ] **Step 1:** `git init`. `.gitignore` covers `.env`, `.venv/`, `__pycache__/`, `node_modules/`, `dist/`. Commit `plan.md`.
- [ ] **Step 2:** In `backend/`: `uv init --app --python 3.13`, then `uv add fastapi "uvicorn[standard]" httpx pydantic-settings openai pypdf python-multipart "agent-reach @ https://github.com/Panniantong/Agent-Reach/releases/download/v1.6.2/agent_reach-1.6.2-py3-none-any.whl"` and `uv add --dev pytest fpdf2`.
- [ ] **Step 3:** Run `uv run agent-reach read https://example.com`. Expected: one JSON object with `"ok": true` and an item whose `text` mentions "Example Domain". If it returns `NEED_SETUP`, stop and report to the user; don't run `setup`.
- [ ] **Step 4: Write the failing test** `test_health_ok`: `TestClient(app).get("/api/health")` → status 200, JSON `{"ok": True}`.
- [ ] **Step 5:** Run `uv run pytest tests/test_health.py -v`. Expected: FAIL (no app).
- [ ] **Step 6:** Implement `config.py` and `main.py` with `GET /api/health`.
- [ ] **Step 7:** Run the test. Expected: PASS.
- [ ] **Step 8:** Commit: `git add -A && git commit -m "backend skeleton with health route"`.

### Task 1: Auth guard

**Files:**
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_auth.py`

**Interfaces:**
- Consumes: `get_settings()` (Task 0).
- Produces: dependency `require_access(request) -> None`, used by every route except `/api/health`; route `GET /api/check` → 204.

- [ ] **Step 1: Write failing tests** (override `get_settings` with `access_code="letmein"`, `origin_secret="s3cret"`):
  - `test_check_ok`: both headers correct → 204.
  - `test_check_wrong_code` → 401.
  - `test_check_missing_origin_secret` (code correct, no `x-origin-secret`) → 403.
  - `test_check_no_origin_secret_configured` (`origin_secret=None`, code correct, no secret header) → 204.
  - `test_health_needs_nothing` → 200 with no headers.
- [ ] **Step 2:** Run `uv run pytest tests/test_auth.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `require_access` with `hmac.compare_digest`, checking the origin secret first, then the code.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"access code and origin secret guard"`.

### Task 2: Models

**Files:**
- Create: `backend/app/models.py`
- Test: `backend/tests/test_models.py`

**Interfaces:**
- Produces (pydantic v2):
  - `LookupRequest(name: str, company: str|None, city: str|None, role: str|None, github_url: str|None, linkedin_url: str|None, portfolio_url: str|None)`. `name` is stripped, 2–100 chars; empty optional strings become `None`.
  - `Candidate(id: str, name: str, headline: str|None, location: str|None, linkedin_url: str|None, github_url: str|None, portfolio_url: str|None, why: str, pinned: bool = False)`
  - `CandidatesResponse(candidates: list[Candidate])`
  - `Sourced(value: str, source_url: str)`
  - `Experience(title: str, company: str, start: str|None, end: str|None, description: str|None, source_url: str)`
  - `Education(school: str, degree: str|None, start: str|None, end: str|None, source_url: str)`
  - `GitHubStats(username: str, url: str, public_repos: int, followers: int, total_stars: int, top_languages: list[str])`
  - `Project(name: str, description: str|None, languages: list[str], stars: int, url: str, updated_at: str)`
  - `OtherLink(platform: str, url: str, confirmed_by: Literal["self-linked", "search-match"], source_url: str)`
  - `Profile(name: str, headline: Sourced|None, location: Sourced|None, email: Sourced|None, phone: Sourced|None, summary: str|None, linkedin_url: str|None, github_url: str|None, portfolio_url: str|None, experience: list[Experience], education: list[Education], skills: list[Sourced], github: GitHubStats|None, projects: list[Project], other_links: list[OtherLink], sources: list[str], notes: list[str])`. Every list defaults to `[]` and every optional field to `None`.
  - `StepKey = Literal["github", "linkedin", "portfolio", "links", "summary"]`; `Step(key: StepKey, label: str, state: Literal["pending", "running", "done", "skipped"], note: str|None = None)`
  - `Job(id: str, status: Literal["running", "done", "error"], steps: list[Step], profile: Profile|None = None, error: str|None = None)`
  - `STEP_LABELS: dict[StepKey, str] = {"github": "Finding GitHub", "linkedin": "Reading LinkedIn", "portfolio": "Reading portfolio", "links": "Finding coding profiles", "summary": "Writing summary"}`

- [ ] **Step 1: Write failing tests:** `test_name_required_and_stripped` (`"  Ada  "` → `"Ada"`; `""` → ValidationError); `test_blank_optionals_become_none` (`company=""` → `None`); `test_profile_defaults_empty` (`Profile(name="A")` has `projects == []` and `email is None`).
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement `models.py`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"data models"`.

### Task 3: Link rules

**Files:**
- Create: `backend/app/links.py`
- Test: `backend/tests/test_links.py`

**Interfaces:**
- Produces:
  - `ALLOWED_PLATFORMS: dict[str, str]`, exactly the six hosts in Global Constraints mapped to their display names.
  - `normalize_url(url: str) -> str`: adds `https://` if missing, lowercases the host, drops `www.`, the query, the fragment and any trailing `/`.
  - `platform_of(url: str) -> str | None`: display name if the host is an allowed platform or a subdomain of one.
  - `harvest_links(text: str) -> list[str]`: every http(s) URL in the text (bare or markdown), normalized, de-duplicated, in first-seen order.
  - `normalize_name(name: str) -> str`: casefold, strip accents (`unicodedata` NFKD), remove `.`, collapse whitespace.
  - `@dataclass PersonClues(name: str, company: str|None, city: str|None, github_username: str|None, portfolio_host: str|None)`
  - `search_hit_matches(clues: PersonClues, title: str, text: str) -> bool`

- [ ] **Step 1: Write failing tests:**
  - `test_normalize_url`: `"HTTPS://www.LeetCode.com/u/ada/?tab=1#x"` → `"https://leetcode.com/u/ada"`.
  - `test_platform_of`: `"https://in.hackerrank.com/ada"` → `"HackerRank"`; `"https://x.com/ada"` → `None`.
  - `test_harvest_links`: `"see [LC](https://leetcode.com/u/ada) and https://kaggle.com/ada."` → both URLs, normalized, with no trailing `.`.
  - `test_search_hit_matches_name_and_clue`: clues `Ada Lovelace`, company `Infosys` + hit text "Ada Lovelace · Engineer at Infosys" → True.
  - `test_search_hit_matches_needs_a_clue`: same name, no clue in the text → False.
  - `test_search_hit_matches_accents`: clues `José Núñez`, city `Madrid` + text "Jose Nunez, Madrid" → True.
  - `test_search_hit_matches_initials`: clues `A. Kumar`, company `TCS` + text "Arun Kumar - TCS" → True.
  - `test_search_hit_matches_surname_only`: clues `Arun Kumar`, company `TCS` + text "Vijay Kumar - TCS" → False.
  - `test_search_hit_matches_no_clues_given`: clues with only a name → False.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement. Match rule: every name token of 2+ letters appears as a word in `normalize_name(title + " " + text)`; a 1-letter token matches any word starting with that letter; and at least one non-empty clue (company, city, GitHub username, portfolio host), normalized the same way, appears as a substring.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"link rules"`.

### Task 4: GitHub source

**Files:**
- Create: `backend/app/sources/__init__.py`, `backend/app/sources/errors.py`, `backend/app/sources/github.py`, `backend/tests/fixtures/github_user.json`, `backend/tests/fixtures/github_repos.json`
- Test: `backend/tests/test_github.py`

**Interfaces:**
- Produces:
  - `errors.SourceLimitError(service: str)` and `errors.SourceUnavailable(service: str, detail: str)`, both subclassing `Exception` and exposing `.service`.
  - `username_from_url(url: str) -> str | None` (`https://github.com/ada/` → `"ada"`; repo URLs → the owner; non-GitHub → None).
  - `class GitHubClient(http: httpx.Client, token: str|None = None)` with:
    - `user(username) -> dict | None` (`GET /users/{u}`; 404 → None)
    - `repos(username) -> list[dict]` (`GET /users/{u}/repos?per_page=100&type=owner&sort=pushed`)
    - `profile_readme(username) -> str | None` (`GET /repos/{u}/{u}/readme` with `Accept: application/vnd.github.raw+json`; 404 → None)
    - `search_users(name, limit=5) -> list[dict]` (`GET /search/users?q=<name>`, then `user()` for each login)
    - Base URL `https://api.github.com`; `Authorization: Bearer <token>` when a token is set. 403/429 with `x-ratelimit-remaining: 0` → `SourceLimitError("GitHub")`; other 5xx → `SourceUnavailable("GitHub", ...)`.
  - `summarize(user: dict, repos: list[dict]) -> tuple[GitHubStats, list[Project]]`

- [ ] **Step 1: Write failing tests** (httpx `MockTransport` serving the fixtures; the repos fixture has 8 repos including 2 forks):
  - `test_summarize_excludes_forks_and_ranks`: 6 projects, no forks, order by stars desc then `pushed_at` desc; `total_stars` = sum over non-fork repos.
  - `test_summarize_top_languages`: at most 5, by repo count, ties alphabetical, `None` languages ignored.
  - `test_user_404_returns_none`.
  - `test_rate_limit_raises`: 403 with `x-ratelimit-remaining: 0` → `SourceLimitError` with `.service == "GitHub"`.
  - `test_token_header_sent`: client built with a token → request carries `Authorization: Bearer t`.
  - `test_username_from_url` cases listed above.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"github source"`.

### Task 5: Exa source

**Files:**
- Create: `backend/app/sources/exa.py`
- Test: `backend/tests/test_exa.py`

**Interfaces:**
- Produces: `@dataclass SearchHit(url: str, title: str, text: str)`; `class ExaClient(http: httpx.Client, api_key: str)` with:
  - `people(query: str, limit: int = 10) -> list[SearchHit]`: POST `https://api.exa.ai/search`, header `x-api-key`, body `{"query": query, "category": "people", "numResults": limit, "contents": {"text": {"maxCharacters": 1500}}}`
  - `on_domains(query: str, domains: list[str], limit: int = 10) -> list[SearchHit]`: same endpoint, body `{"query": query, "includeDomains": domains, "numResults": limit, "contents": {"text": {"maxCharacters": 1500}}}`
  - 429 → `SourceLimitError("Exa")`; 401/403 or 5xx → `SourceUnavailable("Exa", ...)`; missing `title` or `text` → `""`.

- [ ] **Step 1: Write failing tests** (MockTransport capturing the request): `test_people_request_shape` (URL, header, body exactly as above); `test_on_domains_request_shape`; `test_parses_results` (fixture JSON with `results: [{url, title, text}]` → `SearchHit`s); `test_429_raises_limit`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"exa source"`.

### Task 6: Page reader and LinkedIn PDF text

**Files:**
- Create: `backend/app/sources/reader.py`, `backend/app/sources/linkedin_pdf.py`
- Test: `backend/tests/test_reader.py`, `backend/tests/test_linkedin_pdf.py`

**Interfaces:**
- Produces:
  - `read_page(url: str, run: Callable = subprocess.run, timeout: float = 60) -> str | None`: runs `["agent-reach", "read", url]` with `capture_output=True, text=True, encoding="utf-8"`. Parses stdout as JSON: `ok` true → `items[0]["text"]`; `ok` false, invalid JSON, non-zero exit or `TimeoutExpired` → `None`.
  - `pdf_text(data: bytes) -> str | None`: text of all pages via `pypdf.PdfReader(io.BytesIO(data))`. Returns `None` if pypdf raises or there are fewer than 50 non-space characters.

- [ ] **Step 1: Write failing tests:** `test_read_page_ok` (fake `run` returning `{"ok": true, "items": [{"text": "Hello"}]}` → `"Hello"`); `test_read_page_error_json` → None; `test_read_page_timeout` (fake raises `TimeoutExpired`) → None; `test_pdf_text_reads_generated_pdf` (build a PDF with fpdf2 containing "Experience Software Engineer at Infosys" repeated past 50 characters → result contains "Infosys"); `test_pdf_text_scanned_returns_none` (fpdf2 PDF with no text) → None; `test_pdf_text_garbage_returns_none` (`b"not a pdf"`) → None.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement both.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"page reader and pdf text"`.

### Task 7: LLM client and guards

**Files:**
- Create: `backend/app/llm.py`
- Test: `backend/tests/test_llm.py`

**Interfaces:**
- Consumes: models (Task 2), `SearchHit` (Task 5), errors (Task 4).
- Produces:
  - `ExperienceFact(title: str, company: str, start: str|None, end: str|None, description: str|None)` and `EducationFact(school: str, degree: str|None, start: str|None, end: str|None)`: same as `Experience` / `Education` without `source_url`, which the pipeline adds.
  - `LinkedInFacts(headline: str|None, location: str|None, email: str|None, phone: str|None, website: str|None, experience: list[ExperienceFact], education: list[EducationFact], skills: list[str])`
  - `PortfolioFacts(headline: str|None, email: str|None, phone: str|None, skills: list[str])`
  - `class LLM(client: openai.OpenAI, model: str)` with:
    - `group_candidates(req: LookupRequest, hits: list[SearchHit], gh_users: list[dict]) -> list[Candidate]`
    - `extract_linkedin(text: str) -> LinkedInFacts`
    - `extract_portfolio(text: str) -> PortfolioFacts`
    - `write_summary(profile: Profile) -> str`
  - Guards (module-level, pure): `keep_known_urls(candidates: list[Candidate], known: set[str]) -> list[Candidate]` (each URL field not in `known`, after `normalize_url`, is set to None; candidates left with no URL are dropped; result capped at 5 with ids re-numbered `c1`…); `verbatim_or_none(value: str|None, source_text: str) -> str|None` (emails: case-insensitive substring; phones: the digits-only form must appear in the digits-only source).
- Calls use `client.chat.completions.create(model=..., temperature=0, response_format={"type": "json_schema", "json_schema": {"name": <model name>, "schema": <Model>.model_json_schema()}})` and validate with `Model.model_validate_json`. One retry on validation failure, then `SourceUnavailable("LLM", ...)`. `openai.RateLimitError` → `SourceLimitError("LLM")`; other `openai.APIError` → `SourceUnavailable("LLM", ...)`.
- System prompt rules (every call): use only facts present in the given text; use null when something isn't stated; never guess or add outside knowledge. `group_candidates` additionally: merge results that are the same person, rank by how well they match the given details, at most 5, and `why` is one short sentence citing the matching detail.

- [ ] **Step 1: Write failing tests** (fake client object whose `chat.completions.create` returns canned JSON):
  - `test_keep_known_urls_drops_invented`: a candidate with an unknown GitHub URL and a known LinkedIn URL keeps only the LinkedIn URL; a candidate with only invented URLs is dropped.
  - `test_keep_known_urls_caps_at_five`.
  - `test_verbatim_email`: `"ada@x.dev"` kept when the source contains `ADA@X.DEV`; dropped when absent.
  - `test_verbatim_phone`: `"+91 98765 43210"` kept when the source has `9876543210`.
  - `test_extract_retries_once_then_raises`: two invalid JSON replies → `SourceUnavailable`.
  - `test_rate_limit_maps_to_source_limit`.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"llm client and guards"`.

### Task 8: Pipeline

**Files:**
- Create: `backend/app/pipeline.py`
- Test: `backend/tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything from Tasks 2–7.
- Produces:
  - `@dataclass Sources(exa: ExaClient, github: GitHubClient, read_page: Callable[[str], str|None], llm: LLM)` (tests pass duck-typed fakes)
  - `find_candidates(req: LookupRequest, s: Sources) -> list[Candidate]`
  - `build_profile(c: Candidate, req: LookupRequest, linkedin_pdf: bytes|None, s: Sources, on_step: Callable[[Step], None]) -> Profile`

Behavior the tests pin:
- `find_candidates`: if `req.github_url` or `req.linkedin_url` is set → exactly one `Candidate(id="c1", pinned=True, why="Link you provided", ...)` built from the request, with no Exa or LLM call. Otherwise: `s.exa.people(" ".join(non-empty name, role, company, city))` and `s.github.search_users(name)`. If both are empty → `[]` with no LLM call. Else `s.llm.group_candidates` → `keep_known_urls` over every URL present in the hits and GitHub users.
- `build_profile` runs the steps in order: github, linkedin, portfolio, links, summary. It calls `on_step` with `running` and then `done` or `skipped` (+ note) for each.
  - **github:** username via `username_from_url(c.github_url)`; none → skipped "No GitHub account found". Otherwise `user`, `repos`, `profile_readme` → `summarize`. Harvest links from bio, blog and README.
  - **linkedin:** if there's a PDF and `pdf_text` returns text → `extract_linkedin`; facts get source `c.linkedin_url or "uploaded LinkedIn PDF"`. If the PDF is unreadable → skipped "Couldn't read text from the uploaded PDF". If there's no PDF → done with headline `c.headline` (source `c.linkedin_url`) and the note "Headline only. Upload the LinkedIn PDF for full history."
  - **portfolio:** URL = `req.portfolio_url` or `c.portfolio_url` or the GitHub `blog` (if http and not an allowed platform) or `LinkedInFacts.website`. None → skipped. `read_page` None → skipped "Portfolio couldn't be read; shown as a link", with `portfolio_url` still set. Else `extract_portfolio` + harvest links.
  - **links:** clues = `PersonClues(name=c.name, company=req.company, city=req.city or c.location, github_username=<from github step>, portfolio_host=<host of the portfolio URL>)`. Self-linked = harvested URLs where `platform_of` is set (source = the page they came from). Then one `s.exa.on_domains(name + company + city, list(ALLOWED_PLATFORMS), 10)`: hits whose platform isn't found yet and that pass `search_hit_matches` → `search-match`. One link per platform, self-linked first.
  - **Email and phone:** first of LinkedIn facts, portfolio facts, GitHub `user["email"]`, each passed through `verbatim_or_none` against its own source text.
  - **summary:** `s.llm.write_summary(profile)`.
  - Any `SourceLimitError` in a step → skipped "`<service>` free limit reached"; `SourceUnavailable` → skipped "`<service>` unavailable right now". The profile still returns. Notes collect every skip note. `sources` = sorted unique source URLs (http only).

- [ ] **Step 1: Write failing tests** with fake sources:
  - `test_find_candidates_pinned_skips_search` (fake Exa asserts it's not called).
  - `test_find_candidates_empty` (both sources empty → `[]`, fake LLM asserts it's not called).
  - `test_find_candidates_drops_invented_urls`.
  - `test_build_profile_full`: GitHub + PDF + portfolio + one self-linked LeetCode in the README + one search-match Kaggle hit + one non-matching Codeforces hit → expected profile fields; step order equals `["github", "linkedin", "portfolio", "links", "summary"]`.
  - `test_build_profile_minimal`: no GitHub, no PDF, no portfolio → completes, `github is None`, notes contain the three skip notes.
  - `test_build_profile_survives_limits`: GitHub raises `SourceLimitError("GitHub")` and Exa raises `SourceLimitError("Exa")` → steps skipped with "GitHub free limit reached" / "Exa free limit reached"; summary still written.
  - `test_email_only_from_own_sources`: the LLM returns an email that isn't in the PDF text → `profile.email is None`.
  - `test_social_links_ignored`: a README with x.com and medium.com links → no `other_links` for them.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"lookup pipeline"`.

### Task 9: Jobs and API routes

**Files:**
- Create: `backend/app/jobs.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `find_candidates`, `build_profile`, `Sources` (Task 8); `require_access` (Task 1).
- Produces:
  - `class JobStore(max_running: int = 2, ttl_seconds: int = 1800)`: `start(fn: Callable[[Callable[[Step], None]], Profile]) -> str` (raises `BusyError` when 2 are running; runs on a 2-worker `ThreadPoolExecutor`; drops finished jobs older than the TTL on each `start`) and `get(job_id) -> Job | None`.
  - `get_sources() -> Sources` dependency, built from settings: httpx clients with a 20 s timeout, `openai.OpenAI(api_key=..., base_url=...)`.
  - Routes: `POST /api/candidates` (JSON `LookupRequest`) → `CandidatesResponse`. `POST /api/profiles` (multipart: `request` = LookupRequest JSON string, `candidate` = Candidate JSON string, optional file `linkedin_pdf`) → 202 `{"job_id": str}`; non-PDF → 400 "LinkedIn upload must be a PDF"; over 5 MB → 413 "PDF must be 5 MB or smaller"; busy → 429 "Busy — try again in a minute". `GET /api/profiles/{job_id}` → `Job`, or 404.
  - On an uncaught exception, the job gets `status="error"` with `error="Something went wrong building this profile. Try again."` (the details go to the server log only).

- [ ] **Step 1: Write failing tests** (TestClient; override `get_sources` with fakes and `get_settings` with test values):
  - `test_candidates_returns_list`
  - `test_candidates_requires_code` → 401
  - `test_profile_job_completes` (poll `GET` until `done`; profile name matches)
  - `test_profiles_rejects_non_pdf` → 400
  - `test_profiles_rejects_large_pdf` (5 MB + 1 byte) → 413
  - `test_third_job_gets_429` (fake `build_profile` blocks on an Event)
  - `test_unknown_job_404`
  - `test_job_error_message_is_generic`
- [ ] **Step 2:** Run `uv run pytest -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `uv run pytest -v`. Expected: all PASS.
- [ ] **Step 5:** Commit `"jobs and api routes"`.

### Task 10: Live smoke check and Render config

**Files:**
- Create: `backend/scripts/smoke.py`, `render.yaml` (Render reads `backend/.python-version`, which `uv init` wrote in Task 0; check that the deploy log shows Python 3.13)

**Interfaces:**
- Consumes: `get_sources()`, `find_candidates`, `build_profile`.

- [ ] **Step 1:** The user creates free keys (Exa dashboard, Groq console, optionally a GitHub fine-grained token with public read only) and puts them in `backend/.env`. Never paste keys into chat.
- [ ] **Step 2:** `smoke.py` takes `--name` and optional `--company`, `--city` and `--github`, runs `find_candidates`, picks the first candidate, runs `build_profile`, and prints the step states and the profile JSON.
- [ ] **Step 3:** Run `uv run python scripts/smoke.py --name "<the user's own name>" --github https://github.com/krishothaman`. Expected: steps end `done` or `skipped` with notes, GitHub stats are filled, and there's no traceback. If Exa rejects the `people` body (its docs conflict on this category), fix `ExaClient.people` to what the API accepts and update its test.
- [ ] **Step 4:** Run once without `--github` to check that the people search returns candidates.
- [ ] **Step 5:** Write `render.yaml`: one `web` service, `name: profile-scout-api`, `runtime: python`, `plan: free`, `region: singapore`, `rootDir: backend`, `buildCommand: pip install uv && uv sync --frozen --no-dev`, `startCommand: uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /api/health`. Env vars `EXA_API_KEY`, `LLM_API_KEY`, `GITHUB_TOKEN`, `ACCESS_CODE` and `ORIGIN_SECRET` all use `sync: false`; `LLM_BASE_URL` and `LLM_MODEL` take the defaults' values.
- [ ] **Step 6:** Commit `"smoke script and render config"`.

### Task 11: Frontend scaffold, API client, gate and wake-up

**Files:**
- Create: `frontend/` (Vite React TS template, Tailwind 4 via `@tailwindcss/vite`, oxlint, vitest), `frontend/vite.config.ts` (dev proxy `/api` → `http://localhost:8000`), `frontend/src/types.ts`, `frontend/src/api.ts`, `frontend/src/lib.ts`, `frontend/src/components/AccessGate.tsx`, `frontend/src/components/WakeBanner.tsx`, `frontend/src/App.tsx`
- Test: `frontend/src/api.test.ts`, `frontend/src/lib.test.ts`

**Interfaces:**
- Produces:
  - `types.ts`: TypeScript mirrors of the Task 2 models (same field names, snake_case).
  - `api.ts`: `wake(onWaiting: () => void): Promise<void>` (GET `/api/health` every 3 s, up to 90 s, then throws); `checkCode(code: string): Promise<boolean>`; `findCandidates(req: LookupRequest): Promise<Candidate[]>`; `startProfile(req: LookupRequest, c: Candidate, pdf: File | null): Promise<string>`; `pollProfile(jobId: string, onUpdate: (j: Job) => void): Promise<Job>` (every 2 s until `done` or `error`). All except `wake` send `x-access-code` from `sessionStorage["accessCode"]`; a 401 throws `AuthError`; 429 and other errors throw `ApiError(message)` using the server's `detail`.
  - `lib.ts`: `shouldAutoBuild(cs: Candidate[]): boolean` (exactly one, and it's pinned); `slug(name: string): string` (lowercase, accents stripped, non-alphanumerics → `-`, trimmed).
  - `App.tsx` state machine: `gate → form → candidates → building → profile` (later tasks fill in the screens).

- [ ] **Step 1:** Scaffold with `npm create vite@latest frontend -- --template react-ts`, then align versions to PollingTool's `package.json`.
- [ ] **Step 2: Write failing tests:** `test sends access code header`; `test 401 throws AuthError`; `test pollProfile stops at done` (fake timers); `test wake retries until ok`; `test shouldAutoBuild` cases; `test slug("José Núñez") === "jose-nunez"`.
- [ ] **Step 3:** Run `npm test`. Expected: FAIL.
- [ ] **Step 4:** Implement `types.ts`, `api.ts`, `lib.ts`, `AccessGate` (code input → `checkCode` → store in sessionStorage) and `WakeBanner` ("Starting server… this can take up to a minute").
- [ ] **Step 5:** Run `npm test` and `npm run build`. Expected: PASS, and the build succeeds.
- [ ] **Step 6:** Commit `"frontend scaffold, api client, gate"`.

### Task 12: Form, candidates, progress, profile view

**Files:**
- Create: `frontend/src/components/SearchForm.tsx`, `CandidateList.tsx`, `ProgressSteps.tsx`, `ProfileView.tsx`
- Modify: `frontend/src/App.tsx`
- Test: `frontend/src/components/CandidateList.test.tsx`, `frontend/src/components/ProfileView.test.tsx` (add `@testing-library/react` + `jsdom` as dev deps)

**Interfaces:**
- Consumes: `api.ts`, `lib.ts`, `types.ts` (Task 11).

- [ ] **Step 1: Write failing tests:** CandidateList with `[]` shows "No one found. Add a company, college, city or a link." and a refine button; with 2 candidates it renders 2 cards and calls `onPick` with the clicked one. ProfileView with a minimal profile (name only) shows no "Experience" / "Top projects" headings; with projects it shows the project names and their source links.
- [ ] **Step 2:** Run `npm test`. Expected: FAIL.
- [ ] **Step 3:** Implement:
  - **SearchForm:** fields per the Design flow, and the PDF input accepts `application/pdf`. It warns before submit if the file is over 5 MB.
  - **CandidateList:** cards plus "None of these, refine", which returns to the form with its values kept.
  - **ProgressSteps:** the 5 steps with state icons and notes.
  - **ProfileView:** sections in the Design order, empty ones hidden, every item with a small "source" link, and the notes shown at the bottom.
  - **App:** wires `shouldAutoBuild` to skip straight to building.
- [ ] **Step 4:** Run `npm test` and `npm run build`. Expected: PASS.
- [ ] **Step 5:** Manual check: backend `uv run uvicorn app.main:app --reload` + `npm run dev`; run one lookup end to end in the browser.
- [ ] **Step 6:** Commit `"search, candidates, progress and profile screens"`.

### Task 13: PDF download

**Files:**
- Create: `frontend/src/pdf/ProfilePdf.tsx`
- Modify: `frontend/src/components/ProfileView.tsx` (Download PDF button)
- Test: `frontend/src/pdf/ProfilePdf.test.tsx`

**Interfaces:**
- Consumes: `Profile` type, `slug()`.
- Produces: `ProfilePdf({ profile }: { profile: Profile })` (a @react-pdf/renderer `<Document>`); `downloadProfilePdf(profile: Profile): Promise<void>` (`pdf(<ProfilePdf/>).toBlob()` → download as `${slug(name)}-profile.pdf`).

- [ ] **Step 1:** `npm i @react-pdf/renderer`.
- [ ] **Step 2: Write failing tests:** `test_pdf_renders_minimal_profile` (`pdf(<ProfilePdf profile={{name: "Ada", ...empty}}/>).toBlob()` resolves to a Blob with size > 0); `test_pdf_renders_full_profile` (fixture profile with every section).
- [ ] **Step 3:** Run `npm test`. Expected: FAIL.
- [ ] **Step 4:** Implement a resume-style layout: header, summary, experience, education, skills, GitHub stats, projects, coding profiles, and the sources list last. Sections are skipped when empty. Use the built-in Helvetica (no font downloads).
- [ ] **Step 5:** Run `npm test`. Expected: PASS. Manual check: download a PDF from a real lookup and confirm it opens and is 1–2 pages for a typical profile.
- [ ] **Step 6:** Commit `"pdf download"`.

### Task 14: Strengths & gaps

**Files:**
- Modify: `backend/app/models.py`, `backend/app/llm.py`, `backend/app/pipeline.py`
- Modify: `frontend/src/types.ts`, `frontend/src/components/ProfileView.tsx`, `frontend/src/pdf/ProfilePdf.tsx`
- Test: `backend/tests/test_llm.py`, `backend/tests/test_pipeline.py`, `frontend/src/components/ProfileView.test.tsx`, `frontend/src/pdf/ProfilePdf.test.tsx`

**Interfaces:**
- Produces: `Point(text: str, evidence: str, source_url: str)`; `Analysis(level: Literal["Beginner", "Intermediate", "Advanced"], level_reason: str, strengths: list[Point], gaps: list[Point], unclear: list[str], pitch_areas: list[str])`; `Profile.analysis: Analysis | None = None`; `LLM.write_summary(profile) -> tuple[str, Analysis]` (one `_ask` with schema `SummaryReply(summary: str, analysis: Analysis)`; points whose `source_url` is not in `profile_sources(profile)` are dropped; lists capped 5/4/3); `STEP_LABELS["summary"] = "Writing summary and analysis"`.

- [ ] **Step 1: Write failing tests:** `test_write_summary_returns_summary_and_analysis`; `test_write_summary_drops_unsourced_points`; `test_build_profile_sets_analysis`; `test_build_profile_thin_data_has_no_analysis` (note "Not enough data to judge strengths and gaps. Upload their LinkedIn PDF."); frontend: the profile page shows the level, strengths and gaps; the PDF with an analysis is larger than without.
- [ ] **Step 2:** Run `uv run pytest` and `npm test`. Expected: FAIL.
- [ ] **Step 3:** Implement per the Strengths & gaps design.
- [ ] **Step 4:** Run `uv run pytest`, `npm test`, `npm run build`, `npm run lint`. Expected: PASS. Manual check: one live lookup shows a level, sourced strengths and gaps.
- [ ] **Step 5:** Commit `"strengths and gaps analysis"`.

### Task 15: Deploy

**Files:**
- Create: `frontend/vercel.json`

- [ ] **Step 1:** `vercel.json`, copied from PollingTool's: security headers; CSP with `connect-src 'self'`, `img-src 'self' data: blob:`, and `script-src 'self' 'wasm-unsafe-eval'` (react-pdf's layout engine uses WebAssembly; remove it if the console shows it isn't needed); `/api/(.*)` → `https://profile-scout-api.onrender.com/api/$1` with the `x-origin-secret` transform from env `ORIGIN_SECRET`; SPA fallback to `/index.html`.
- [ ] **Step 2:** The user creates a GitHub repo and pushes. In Render: New → Blueprint → this repo, then fill in the `sync: false` env vars (the same `ORIGIN_SECRET` goes to Vercel; the `ACCESS_CODE` is shared with the team). In Vercel: import the repo with root `frontend` and set `ORIGIN_SECRET`.
- [ ] **Step 3:** Verify:
  - `curl https://profile-scout-api.onrender.com/api/health` → `{"ok":true}`.
  - `curl https://profile-scout-api.onrender.com/api/check -H "x-access-code: <code>"` (no origin secret) → 403.
  - The live Vercel site: wake banner → gate → a full lookup → the PDF downloads. The browser console shows no CSP errors.
- [ ] **Step 4:** Commit `"deploy config"` and push.

### Task 16: README

**Files:**
- Create: `README.md`

- [ ] **Step 1:** The README covers:
  - What the tool does and the live URL
  - How it works, with the flow diagram in text
  - Local setup (uv, `.env`, `npm run dev`)
  - Env vars table
  - The rules: professional info only, confirmed links only, no storage
  - Known limits (Render wake-up, free-tier quotas, LinkedIn is headline-only without the PDF)
  - Screenshots of the form, the candidates, the profile and the PDF
- [ ] **Step 2:** Run `uv run pytest` and `npm test` one last time. Expected: all pass.
- [ ] **Step 3:** Commit `"readme"` and push.
