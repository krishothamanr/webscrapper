# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
An internal team at GUVI, using it in day-to-day work for two jobs in equal measure: checking a lead's professional background (current role, education, skills) before reaching out about courses, and sizing up developers and tech candidates (GitHub, projects, coding-site profiles). Users sit at a desk browser, look up one person at a time, and often share the result as a PDF.

## Product Purpose
You type a person's name plus a few details, pick the right person from a short list of matches, and get a sourced professional profile: LinkedIn link and headline (full history only from the person's own uploaded LinkedIn "Save to PDF"), GitHub stats and top projects, portfolio, coding-site profiles, and a short LLM-written summary. It downloads as a resume-style PDF. Success means the team trusts the profile enough to act on it without re-checking each fact by hand.

## Positioning
Every fact links the page it came from, and nothing is invented: URLs the LLM did not see are dropped, contact details are kept only when the person published them on their own pages, and extra links count only when self-linked or matched on name plus a clue. Where a source is missing, the profile says so instead of guessing.

## Operating Context
- Access is one shared team access code, typed once per browser session. No user accounts.
- Hosted on Vercel (frontend) and Render's free plan (backend), which sleeps after 15 idle minutes and takes about a minute to wake.
- Flow: access code, search form, a short wait while candidates are found, a scrollable list of up to 10 matches with a filter box, live build steps, then the profile page and PDF.
- A profile build takes tens of seconds; steps report live (Reading GitHub, Reading LinkedIn, Reading portfolio, Finding coding profiles, Writing summary).

## Capabilities and Constraints
- Professional information only. Extra link sites are limited to LeetCode, HackerRank, Codeforces, CodeChef, Kaggle and Stack Overflow.
- No LinkedIn scraping and no logged-in automation; LinkedIn history comes only from the user-uploaded PDF (max 5 MB).
- Free tiers only: Exa search (2 calls per lookup), Groq LLM, GitHub REST. When a free limit is hit, that step is skipped with a note and the rest carries on.
- Nothing is stored: no database, profiles are dropped 30 minutes after they finish.
- Candidate list holds up to 10 people.

## Brand Commitments
Standalone product named Profile Scout. Not GUVI-branded: no GUVI logo or colours. The user named a binding visual reference: a dark hero with a deep navy-to-electric-blue gradient glow (the beew studio hero on Collect UI).

## Evidence on Hand
No logos, testimonials, customers or usage figures exist. Do not fabricate any.

## Product Principles
- Every fact shows where it came from.
- Say "not found" plainly rather than filling gaps.
- Fail gently: a missing source or spent free limit never blanks the whole profile.
- One person at a time, fast to scan, easy to share as a PDF.
