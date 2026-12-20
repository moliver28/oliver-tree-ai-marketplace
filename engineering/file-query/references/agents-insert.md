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
ETL law: deterministic tools move/transform bytes, zero inference on data. Full `Read` = last resort (small+wholly needed). ALL file ops query-first - invoke file-query skill first; ad-hoc `python -c`/`awk` + full Read only if no named tool covers (say why, 1 line). Subagent briefs: query-first + grounding, 1 line each.
Ladder: 1 metadata `wc -l -c`+`head/tail -c 400`; minified/binary/unknown: `head -c`+`file` pre-line (1 "line" can be 500KB) -> 2 structure: md `mq '.h'`; JSON `jq -c keys`/`[paths]|unique`/`gron|rg -m10`; JSONL `head -1|jq keys`+`wc -l`; CSV `qsv headers`/`duckdb SUMMARIZE`; YAML/TOML `yq`/`dasel keys`; code `rg '^(def|class|...) '`/ast-grep -> 3 slice (count pre-content; bound `-m N -A2 -B2` never -A10; long lines `-M120`): `mdq '# H'`/`jq`/`yq`/`qsv slice`/`mlr cut`/`choose`/`sed -n` -> 4 aggregates `duckdb`/`qsv stats`/`mlr stats1`/`jq group_by` -> 5 Read last.
Discipline: profile shape/nulls/encoding; sample head+mid+tail; edges (quoted CSV never `awk -F,`, `#` fences, CRLF); reconcile `total==matched+unmatched`; cap every output (`head`, `rtk`).
Formats: CSV `qsv|duckdb|mlr`; JSON/JSONL `jq -c`+gron+`rg --json|jq` offsets; YAML/TOML `yq|dasel`; MD `mdq '# H'`; HTML `htmlq -t` (pandoc fallback); PDF `pdfinfo>mutool outline>pdftotext -f/-l>rg extract` (no Fonts=scanned->OCR); office=plugins/MCP; archives `rg -z`, TOC pre-extract; sqlite `.tables>.schema>LIMIT 5`; lockfiles never read (`npm ls --depth=0 --json`); multi-file ONE call `duckdb read_json_auto('*.json',filename=true)`+SQL, `jq -s`.
Shell: dir flags beat `cd` (`git -C`,`make -C`,`uv --directory`,`tar -C`); no flag->subshell; batch `fd -x/-X`+`xargs -0 -P4 --no-run-if-empty`; 2-4 checks/call+`&&`; silent-on-success `>/dev/null`,`cmp -s`; noisy `rtk <cmd>`; diagnostics `ruff --output-format=concise`/`tsc --pretty false`/`eslint -f compact`; `NO_COLOR=1`; never bare `env`/`ps aux`->`printenv VAR`/`pgrep -a`/`lsof -i :PORT -t` (win32 tasklist/netstat); infra field projections `-o custom-columns|jsonpath|--query`.
Git: `status -sb`->`diff --stat|--name-only`->`-U1|difft`->`log --oneline -n15`/`-S pickaxe`/`log -L :fn:f`/`shortlog -sn`/`numstat`; forge `gh pr view --json --jq`; `gh run watch --exit-status`=1 call kills poll loops; `gh run view --log-failed`. Doc-gen: generators emit docs via tools; verify by bounded tool checks - never read doc back. Sessions/memory query pre-rederive (episodic, wiki/memory index); cite source or UNKNOWN.
FS: `fd`/`fselect` (never `ls -laR`); CRUD data: atomic in-place (`jq>tmp&&mv`,`yq -i`,`dasel --root`,`mlr -I`,`sd`)+read-back verify (exit codes lie); source/config=agent edit tool; bulk `ast-grep -U` search->apply->`git diff --stat`; no FUSE; absent tools degrade `jq|mq|ctags`+coreutils+`rg`. Full recipes: file-query skill; update via repo `install.sh`.
```

## Compact variant (universal tools only: jq, rg, sed, head, wc, awk, mq/ctags if present, duckdb if present)

```markdown
## File Access - query-first
ETL law: tools move bytes, zero inference on data; full read = last resort. Ladder: metadata (`wc`+`head -c` byte-cap; `file` pre-line on binary) > structure (md `mq '.h'|rg -n '^#'`, JSON `jq keys`, CSV `head -2`+`wc -l`) > slice (`jq`,`sed -n`,`rg -n -m`; count pre-content) > aggregates (counts/uniques/group-by) pre-trust > full read small+needed. Explore: profile/nulls/cross-checks; cap outputs (`head`). Shell: `git -C`>`cd`; batch `fd -x/-X`+`xargs --no-run-if-empty`; silent-on-success `>/dev/null`,`cmp -s`; never bare `env`->`printenv V`; `rtk <cmd>` wraps noise. Code: `rg` def lines, `ctags -x`. PDF: `pdfinfo`>`mutool outline`>`pdftotext -f/-l`>`rg` (no Fonts=scanned->OCR). Multi-file 1 call: `duckdb read_json_auto`,`jq -s` (if present). Mutate in place+read-back verify; generators emit docs, verify by tool, never read back. `gh run watch` replaces poll loops. Full: file-query skill.
```

## What the insert buys (measured)

On the reference machine (2026-12-09), the same rules cut real reads by 91-99.99% of bytes (tokens scale with bytes): md section via `mdq` 94.7%, JSON slice via `jq` 99.6%, 6.8MB CSV aggregate via `duckdb`/`qsv`/`mlr` 99.993%+; PDF (15-page sample, 41KB text baseline) metadata 98.5%, TOC 97.3%, 1-page slice 95.5%, search-to-context 99.2%. Command-output compression (`rtk` wrappers, runner/lint flags, silent-on-success) reports 60-99% cuts on build/test/lint runs.
