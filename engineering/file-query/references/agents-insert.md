# System-instructions insert (reference)

The query-first rule pays off only if every future session starts with it. This reference holds the exact insert text for the agent's standing instructions file (CLAUDE.md, AGENTS.md, or equivalent), plus the law for applying it. `scripts/agents_insert.py` embeds the same text; prefer the script for probe/idempotency/verify, use this file when editing by hand.

## Law

1. **Probe before inserting**: run the probe first; the variant depends on what is installed. Missing tools are fine (the skill degrades to coreutils + rg), but the insert should name only tools the machine actually has (or the universal set: jq, rg, sed, fd). Machines without ast-grep, difft or yq are fine: the tested substitute set is `jq`, `mq`, `ctags` + coreutils (2026-12-11).
2. **Idempotent**: apply at most once per file. Detect an existing insert by the heading `## File Access - query-first`; if present, stop (exit 0, no edit).
3. **Own section**: insert as a standalone `##` section, never merged into an existing section, never inside a list.
4. **Verify after write**: re-read the file and confirm the heading is present exactly once; a silent no-op write is a failure.
5. **Keep it under the file's budget**: consumer instruction files often carry hard size caps (ours caps at 10KB); keep the compact variant (under 900 bytes) when the host file is near its cap.

## Full variant (advanced tools present: yq, dasel, mlr, qsv, duckdb, fd, fselect, mdq/mq, ast-grep)

```markdown
## File Access - query-first (file-query skill)
Full `Read` = last resort (small + wholly needed). Primary route for ALL files = minimum-token query ops.
Ladder: 1) metadata (`wc`, `head`/`tail`) -> 2) structure map (md TOC `mq '.h'`, JSON `jq keys`/`gron`, CSV `qsv headers`/`duckdb SUMMARIZE`, YAML/TOML `yq`/`dasel`, code `rg`/`ast-grep`) -> 3) targeted slice (`mdq '# H'`, `jq`, `yq`, `qsv slice`, `mlr`, `choose`, `sed -n`, `rg -n -m`) -> 4) aggregates (`duckdb`, `qsv stats`, `mlr stats1`, `jq group_by`) -> 5) `Read` last.
Explore like a data scientist: profile shape/nulls/encoding first, sample head+mid+tail, check edge cases (quoted CSV, `#` in fences, CRLF/case), cross-check `total == matched + unmatched`; cap output (`head`, rtk if available).
CRUD: file-edit tool for source/config; atomic in-place CLI (`jq>tmp&&mv`, `yq -i`, `dasel --root`, `mlr -I`, `sd`) + narrow read-back verify for data files. Never whole-file rewrite for one field.
FS queries: `fd` / `fselect` (never `ls -laR`). Code maps: `rg` def/class lines; `ctags -x` (cd in-dir) adds methods; `scc` stats, `tldr` usage, `jc -q` classic-cmd JSON when installed. PDF: CLI ladder (`pdfinfo` -> `mutool show outline` -> `pdftotext -f/-l` page slice -> pipe extract through `rg`; empty text + no `Fonts` in `mutool info` = scanned -> OCR). docx/xlsx/pptx: document plugins/MCP. No FUSE/WinFsp mounts (direct CLI beats kernel round-trips on speed & tokens). Missing ast-grep/difft/yq -> `jq`/`mq`/`ctags` + coreutils (YAML/TOML: python `yaml`/`tomllib`; diffing: `git diff`). Full recipes: the file-query skill.
```

## Compact variant (universal tools only: jq, rg, sed, head, wc, awk, mq/ctags if present, duckdb if present)

```markdown
## File Access - query-first
Full read = last resort. Ladder: metadata (`wc`, head) > structure map (md TOC `mq '.h'` or `rg -n '^#'`, JSON `jq keys`, CSV `head -2`+`wc -l`) > targeted slice (`jq`, `sed -n`, `rg -n -m`) > aggregates (counts, uniques, min/max, group-by) before trusting > full read only if small and wholly needed. Explore: profile, nulls/cardinality, distributions, count cross-checks, edge checks; cap outputs (`head`). Code maps: `rg` def/class lines, `ctags -x` when installed. PDFs (poppler/mupdf present): `pdfinfo` > `mutool show outline` > `pdftotext -f/-l` page slice > pipe extract through `rg`; empty text + no Fonts in `mutool info` = scanned -> OCR. Mutate data files in place (`jq>tmp&&mv`, `sed -i`) with a read-back verify; never whole-file rewrite for one field. Full recipes: the file-query skill.
```

## What the insert buys (measured)

On the reference machine (2026-12-09), the same rules cut real reads by 91-99.99% of bytes (tokens scale with bytes): md section via `mdq` 94.7%, JSON slice via `jq` 99.6%, 6.8MB CSV aggregate via `duckdb`/`qsv`/`mlr` 99.993%+; PDF (15-page sample, 41KB text baseline) metadata 98.5%, TOC 97.3%, 1-page slice 95.5%, search-to-context 99.2%.
