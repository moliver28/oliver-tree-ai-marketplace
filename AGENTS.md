# AGENTS.md

Guidance for any agent (zcode, claude-code, codex, hermes-style, or other) working in this repository.

- Read [CONTRIBUTING.md](CONTRIBUTING.md) before making any change. It defines the contribution bar, the origin gate, the directory layout, and the submission checklist that every artifact must pass.
- One-way-door decisions — repository architecture, migrations, permission models, licensing changes — are not yours to make. Ask the owner and wait for an answer before proceeding.
- Never put personal data in commits: no usernames, real-name home paths, tokens, keys, private hostnames, or identifiers belonging to any individual.
- zcode is the primary engineering agent for this repository. Keep changes minimal, verifiable, and consistent with existing conventions.

## Marketplace layout (2026-12-19)

- 21 packaged plugins / 22 skills total: humanizer-voice 1.25.3, decision-advisor 0.1.0, file-query 0.2.4, spawn-cost 0.1.0, uxr-plugin 0.8.4 (+4 skills), and 16 newly packaged bare skills (business/engineering/hobby/research) at 0.1.0. Every skill installs from the Discover tab; `file-query/install.sh` remains the update path for that skill.
- Repo-side-only material lives in `references/` (root) — evidence docs and measurements deliberately excluded from all payloads; marketplace installs ship plugin dirs wholesale, so nothing end users must not receive may sit inside a plugin dir. file-query's evidence doc: `references/file-query/tool-verification.md` (cited in PR bodies per the gate below).

## Reference corpora (all plugins; details + rules in [REFERENCE-CORPUS.md](REFERENCE-CORPUS.md))

- Default human voice source (owner: NOT optional, 2026-12-10): originally `C:/Users/moliv/Downloads/Writing Style References/` — 38 PDFs (Op Eds 9, Professional Long Form 29); that Downloads dir is GONE as of 2026-12-19 and bench PDFs now live under `C:/Users/moliv/uxr-scratch/humanizer-papers/` (NAS archive law in memory). The humanizer's shipped default style derives from aggregate statistics over this corpus only.
- Extracted pool text (scratch): `C:/Users/moliv/uxr-scratch/voice-beta-out/texts/doc-1.txt` … `doc-4.txt` (5,664 words). Read-only; text never copied into tests, payloads, or commits.
- LinkedIn short-form corpus: `C:/Users/moliv/uxr-scratch/li-corpus/` — 916 screened real public posts (Bright Data 1,000-post sample + 10 practitioner collections; screen provenance `out/provenance.json`, run 2026-11-28). Analysis + aggregate stats only; see REFERENCE-CORPUS.md before any new scraping.
- Candidate public source lists (added 2026-12-16): `C:/Users/moliv/uxr-scratch/source-lists/` — `portfolio-resume-corpus.md` (resumes/JDs/ATS + portfolios), `ux-interview-corpus.md` (UX interview transcripts), `dms-reddit-corpus.md` (informal chat/DMs + Reddit proxies). Pointer lists, not ingested corpora: each register needs screening (license + PII + provenance) before ingest; derived tables from them need an owner per-table ruling. Register-measurement issues were filed 2026-12-16; details in [REFERENCE-CORPUS.md](REFERENCE-CORPUS.md).
- Derived data tables: reuse approved for the Brysbaert concreteness norms as a derived table with provenance (owner ruling 2026-12-10). Other tables still need an owner per-table ruling.
- Latency law for analysis features: the gate path must run nearly or at the perception threshold (~100 ms); measured latency decides how deep an analysis feature goes (owner ruling 2026-12-10, clarified 2026-12-10: the budget applies to the APPLY path — measuring/rewriting a user's draft at runtime. DERIVING the style — corpus extraction, derived-table and centroid/pool builds, offline reference vectors — is one-time dev-side work; report it as build cost, never against the threshold).

## Tool-effectiveness evidence gate (owner ruling 2026-12-15)

Skill changes that add or change a tool recipe do not merge into develop without measured effectiveness: run each recipe on a real input on the reference machine, record bytes in vs bytes out (percent cut) in the repo-side evidence doc under `references/<plugin>/`, and cite the doc in the PR body. Absent tools are listed absent with the verified substitute. Evidence docs are NEVER part of the end-user-installed payload (repo ships them under root `references/`, outside every plugin dir). Evidence doc for file-query: `references/file-query/tool-verification.md`.

## Agent latency and parallelism law (owner ruling 2026-12-15)

- Every agent-side capability in this repo (hook, gate, scan, analysis feature) declares a latency budget up front. Measured latency decides placement: within budget runs inline; over budget moves off the hot path (background task, off-peak schedule, async hook). A capability with no measured budget must not run on the hot path — it never slows the harness down.
- Models working in this repo issue independent tool calls in parallel (batched reads, parallel subagents, single-call orientation chains) and reserve sequential calls for true dependencies.
