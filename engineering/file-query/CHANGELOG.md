# Changelog

## [0.2.4] - 2026-12-19

Extended-capability battery: tier A+B tool surface audited, every verified recipe measured on real inputs and landed; every win32-broken recipe documented with its substitute (#263).

### Added
- "Extended capability" section: `duckdb read_json_auto('*.json')` multi-file SQL (one call replaces per-file jq loops), `jq -s` slurp, `gh run watch --exit-status` (one call replaces CI poll loops), `git log -L` function history / `shortlog -sn` / `diff --numstat`, `qsv search`/`tojsonl`, `ctags --output-format=json`, `fd --format` row emission, `mlr split` fan-out, `xargs --no-run-if-empty` guard, `pdftotext -layout` fidelity caveat, and the win32-absent list (`rg --pre`, `pandoc -t csv`, `gron --json`, `scc csv-json`→duckdb) with substitutes.
- Insert variants rewritten in wave-final v2 notation (TSV positional rows, 1-byte ASCII operators, no backticks, no legend; multi-byte symbols measured and rejected) with **instruction-parity enforcement**: every row carries an ABNF-style `;; src:` anchor to its SKILL.md section; `agents_insert.py` strips anchors on emit and `--check` fails on unanchored rows or anchors whose SKILL.md heading doesn't exist — wired into verify.py as a gate. Full 2,991B ≤ 3,072B, compact 691B < 1,024B (compact −26% vs prose form).

### Measured
- Battery in `references/tool-verification.md` (0.2.4 section): duckdb read_json_auto 66,005B→832B md (99%, one call); jq -s 4B; gh run watch 74B (1 call vs ~10 polls); git log -L 439B; shortlog 22B; fd --format 24B; qsv search 78B; ctags JSON 2,241B; pdftotext -layout +23% (fidelity only). Session self-audit costs folded into battery design.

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
