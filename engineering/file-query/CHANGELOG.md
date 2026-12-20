# Changelog

## [0.2.3] - 2026-12-19

ETL restructure + doc-generation recipe (#261). Skill content compressed to fit the 12,288B cap.

### Changed
- SKILL.md reframed around the ETL perspective — every file task is an extract→transform→load pipeline; cheapest pipeline = deterministic CLI tools on every leg, zero model inference on the data; context treated as the expensive medium. Data-science discipline (profile, sample, cross-check counts, escalate deliberately) promoted to its own top section. Secondary sections (batch exec, sessions, recovery, multi-hop) compressed; every recipe preserved.

### Added
- "Doc generation from sources (out-of-context)" section: generators emit docs from sources via tools (duckdb/jq/mlr/pandoc), format by tool output, verify by bounded tool checks (row counts, spot slices, count cross-checks) — never by reading the generated doc back into context. Measured on the 11 register JSON tables (66,005B in → 525B doc, 0 source bytes in context); evidence in `references/tool-verification.md` (0.2.3 section).

## [0.2.2] - 2026-12-17

Packaging release; skill content unchanged from the 0.2.2 published on main (#233).

### Added
- `.claude-plugin/plugin.json` manifest so the skill ships as an installable marketplace plugin (name `file-query`, version `0.2.2`, MIT, author Michael Oliver) and appears for end users on the marketplace's Discover tab; `.claude-plugin/marketplace.json` gains the matching `./engineering/file-query` entry. Root `SKILL.md` auto-discovery, house idiom of the single-skill plugins (humanizer-voice, decision-advisor).
