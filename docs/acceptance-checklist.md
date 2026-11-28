# Account Research Agent — Master Acceptance Checklist

Extracted verbatim from the official brief (`GTM Engineering Take Home.pdf`), expanded with the pack's hard rules.
Every dispatched task must state which of these it satisfies. COS (this session) audits all of them before submission. Due: Thu 3 Dec 2026 SGT.

## A. Agent capabilities

- [ ] **A1 — Company research.** What they build, how their engineering org works, what they're under pressure to do right now. Includes a non-obvious hook a rep wouldn't find in 20 minutes. Every claim has a source URL + event date; unsourced claims dropped. Includes a "what we don't know" box.
- [ ] **A2 — Buying centres / target contacts.** Key people in a Devin procurement decision, plus predicted direct reports. **No enrichment** (no email/phone lookup). Each person confirmed (link) or predicted (reason). No emails/phones in data model or output.
- [ ] **A3 — Evidence they could use Devin today.** Meaningful, ranked evidence + related contacts. Multiple pieces when they exist; weak/generic intel dropped ("dropped, and why"), never padded. "Top" only when 2+ independent sources agree.
- [ ] **A4 — Message drafting: email + LinkedIn** formats per contact, using company research and intent signals.
- [ ] **A5 — Devin positioning in drafts.** Positioning/use-cases/customer usage incorporated; mechanism to stay current (versioned `positioning.md`, human-approved diffs). Positioning: cracked engineer for mundane recurring work + migrations; security never headlines.
- [ ] **A6 — Learn from feedback.** Tags/edits/outcomes → candidate rules → human approval → versioned rules applied on next runs; improve over time.
- [ ] **A7 — Full loop, end to end.** Rep asks to send → research → contacts → evidence → routing → drafts → 6 pre-send checks → send → outcome log → feedback, running independently.
- [ ] **A8 — Each piece independently deliverable** (research, contacts, evidence, drafts usable standalone, e.g. `--view ae|sdr|abm`).

## B. Hard constraints (build must never break these)

- [ ] **B1 — No enrichment, no LinkedIn scraping** (title+URL only, labelled predicted).
- [ ] **B2 — Never invent** numbers, quotes, customers, metrics. Metrics labelled "example — verify before use" unless from linked official page.
- [ ] **B3 — Deterministic RULES vs AI at temperature 0** (scoring/routing/checks/ranking in code+config; LLM only extracts facts and drafts).
- [ ] **B4 — `--offline` reproducibility:** byte-stable RULES sections of trace.json across runs; cached model responses by hash; fails loudly if a snapshot is missing.
- [ ] **B5 — send_mode defaults to `dry_run`** (writes outbox + sent log, delivers nothing); live email optional, human review required before live send.
- [ ] **B6 — WhatsApp only for warm contacts; partners only from public sources.**
- [ ] **B7 — Routing by expected deal size, not 2x2;** thresholds labelled placeholders.

## C. Meridian Bank offline fixture (fictional demo)

- [ ] **C1** Research, contacts (Priya confirmed CIO, James predicted Head of Platform, Maya connector Likely 72, Linh confirmed Core Modernisation Lead, 2 missing roles), evidence (2 top signals: legacy-stack hiring + named core-ledger migration; mid: missing role; Java 8 EOL), route (large, warm path via Maya), drafts (Linh warm/migration, James direct/hiring), dry-run send, simulated reply — all from `--offline` with no API keys.

## D. Real public account

- [ ] **D1** One real public company run live once, cached with PII stripped, replayable offline. No invented contacts or metrics.

## E. Tests

- [ ] **E1** Unit tests green: routing table, connector strength bands, decay, keyword matching, all six pre-send checks, Meridian fixture graph, draft-regeneration hard-rule test.

## F. Deliverables

- [ ] **F1 — Code:** git repo/zip reviewers can run locally and get the same results (`pip install` + one command offline; live needs EXA_API_KEY + LLM key).
- [ ] **F2 — Agent output:** visible results for research, buying centres, evidence, drafts (CLI + thin local web UI matching latest screens in `02-screens/INDEX.md`).
- [ ] **F3 — Implementation write-up:** 2–3 paragraphs — what mattered, what was considered and left out (enrichment, LinkedIn scraping, BuiltWith default-off, CRM, sequencing push), how it rolls out to reps (start dry-run + human review).
- [ ] **F4 — Loom 5–10 min:** approach → agent in action → build walkthrough. 3 scenarios: (1) large account with path (warm intro + dry-run send), (2) large account no path (find-a-path, partner-to-recruit, cold fallback), (3) smaller account + edit + feedback + approve rule + regenerate + `--offline`. Human records it; bots produce footage, script, and voiceover assets.
