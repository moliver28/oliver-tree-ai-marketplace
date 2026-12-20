# System-instructions insert (reference)

The query-first rule pays off only if every future session starts with it. This reference holds the exact insert text for the agent's standing instructions file (CLAUDE.md, AGENTS.md, or equivalent), plus the law for applying it. `scripts/agents_insert.py` parses this file (SSOT); prefer the script for probe/idempotency/verify, edit here by hand.

## Law

1. **Probe before inserting**: run the probe first; the variant depends on what is installed. Missing tools are fine (the skill degrades to coreutils + rg), but the insert should name only tools the machine actually has (or the universal set: jq, rg, sed, fd). Machines without ast-grep, difft or yq are fine: the tested substitute set is `jq`, `mq`, `ctags` + coreutils (2026-12-11).
2. **Idempotent**: apply at most once per file. Detect an existing insert by the heading `## File Access - query-first`; legacy hyphen/em-dash/en-dash variants count as present (the script matches `^## File Access [-—–] query-first`). If found, stop (exit 0, no edit).
3. **Own section**: insert as a standalone `##` section, never merged into an existing section, never inside a list.
4. **Verify after write**: re-read the file and confirm the heading matches exactly once; a silent no-op write is a failure.
5. **Size caps (owner ruling 2026-12-15)**: the full variant must stay ≤ 3,072 bytes — additions to standing system instructions are capped at 3KB; keep the compact variant under 1KB for host files near their own cap. `scripts/agents_insert.py --check` prints both sizes and exits nonzero when a cap is exceeded.

## Full variant (advanced tools present: yq, dasel, mlr, qsv, duckdb, fd, fselect, mdq/mq, ast-grep)

```markdown
## File Access - query-first (file-query skill)
ETL perspective: deterministic tools move/transform bytes, zero inference on the data; full `Read` = last resort (small + wholly needed). ALL files route through minimum-token query ops - invoke the file-query skill before any file exploration/extraction/CRUD batch; ad-hoc `python -c`/`awk` and full `Read` only when no named tool covers the job (say why, one line). Subagent briefs: pass query-first + grounding, one line each.
Ladder: 1) metadata (`wc`, `head -c`/`tail -c`; byte-cap + `file` before line-based access on minified/binary/unknown - one "line" can be 500KB) -> 2) structure map (md `mq '.h'`, JSON `jq keys`/`gron`, JSONL `head -1|jq keys`+`wc -l`, CSV `qsv headers`/`duckdb SUMMARIZE`, YAML/TOML `yq`/`dasel`, code `rg`/`ast-grep`) -> 3) slice (`mdq '# H'`, `jq`, `yq`, `qsv slice`, `mlr`, `choose`, `sed -n`, `rg -n -m`; class first: count before content) -> 4) aggregates (`duckdb`, `qsv stats`, `mlr stats1`, `jq group_by`) -> 5) `Read` last.
Discipline: profile shape/nulls/encoding, sample head+mid+tail, edge cases (quoted CSV, `#` in fences, CRLF), reconcile `total == matched + unmatched`, cap every output (`head`, `rtk` wrap).
Formats: CSV `qsv`/`duckdb`/`mlr`; JSON/JSONL `jq -c` (+`gron` discovery, `rg --json | jq` offsets); YAML/TOML `yq`/`dasel`; MD `mdq` section; HTML `htmlq -t 'sel'` (pandoc fallback); PDF ladder `pdfinfo` -> `mutool show outline` -> `pdftotext -f/-l` -> `rg` over extract (empty text + no `Fonts` = scanned -> OCR); office docs: plugins/MCP; archives `rg -z`, TOC before extract; sqlite `.tables` -> `.schema t` -> `LIMIT 5`; lockfiles never read - `npm ls --depth=0 --json`.
Shell/meta: dir flags beat `cd` (`git -C`, `make -C`, `uv --directory`, `tar -C`); subshell `(cd d && cmd)`; batch exec `fd -x/-X`, `xargs -0 -P`; group 2-4 read-only checks per call; chain `&&`; silent-on-success `>/dev/null`, `cmp -s`/`diff -q`; noisy commands `rtk <cmd>`; compact diagnostics `ruff --output-format=concise`, `tsc --pretty false`, `eslint -f compact`; `NO_COLOR=1`; never bare `env`/`ps aux` (probe first) - `printenv VAR`, `pgrep -a`, `lsof -i :PORT -t`; infra (probe first): field projections `-o custom-columns`/`jsonpath`/`--query`.
Git: `status -sb` -> `diff --stat`/`--name-only` -> `diff -U1`/`difft` -> `log --oneline -n 15`/`-S pickaxe`; forge `gh pr view --json --jq`, `gh run watch --exit-status` (one call replaces poll loops), `gh run view --log-failed`. Doc-gen: generators emit docs via tools, verify by bounded tool checks - never read the doc back. Multi-file in ONE call: `duckdb read_json_auto`, `jq -s`. Before re-deriving prior work: session/memory tools first (episodic-memory search, memory index).
FS: `fd`/`fselect` (never `ls -laR`). CRUD data files: atomic in-place (`jq>tmp&&mv`, `yq -i`, `dasel --root`, `mlr -I`, `sd`) + narrow read-back; source/config = agent edit tool. No FUSE/WinFsp. Missing tools degrade to `jq`/`mq`/`ctags` + coreutils + `rg`. Full recipes: file-query skill; update via repo `install.sh`.
```

## Compact variant (universal tools only: jq, rg, sed, head, wc, awk, mq/ctags if present, duckdb if present)

```markdown
## File Access - query-first
Full read = last resort. Ladder: metadata (`wc`, `head -c` byte-cap first on minified/binary) > structure map (md TOC `mq '.h'` or `rg -n '^#'`, JSON `jq keys`, CSV `head -2`+`wc -l`) > targeted slice (`jq`, `sed -n`, `rg -n -m`) > aggregates (counts, uniques, min/max, group-by) before trusting > full read only if small and wholly needed. Explore: profile, nulls/cardinality, count cross-checks, edge checks; cap outputs (`head`). Shell: `git -C`/`make -C` beat `cd`; batch `fd -x/-X`; silent-on-success `>/dev/null`, `cmp -s`; never bare `env` (use `printenv VAR`); `rtk <cmd>` wraps noisy output. Code maps: `rg` def/class lines, `ctags -x` when installed. PDFs: `pdfinfo` > `mutool show outline` > `pdftotext -f/-l` page slice > pipe extract through `rg`; no Fonts = scanned -> OCR. Mutate data files in place (`jq>tmp&&mv`, `sed -i`) + read-back verify; never whole-file rewrite for one field. Generators emit docs; verify by tool, never read back. Full recipes: the file-query skill.
```

## What the insert buys (measured)

On the reference machine (2026-12-09), the same rules cut real reads by 91-99.99% of bytes (tokens scale with bytes): md section via `mdq` 94.7%, JSON slice via `jq` 99.6%, 6.8MB CSV aggregate via `duckdb`/`qsv`/`mlr` 99.993%+; PDF (15-page sample, 41KB text baseline) metadata 98.5%, TOC 97.3%, 1-page slice 95.5%, search-to-context 99.2%. Command-output compression (`rtk` wrappers, runner/lint flags, silent-on-success) reports 60-99% cuts on build/test/lint runs.
