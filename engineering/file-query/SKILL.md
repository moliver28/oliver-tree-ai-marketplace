---
name: file-query
description: "Query-first file access: extracts the needed slice (md, JSON, CSV, YAML/TOML, PDF, HTML) via CLI query tools; in-place CRUD; command-output compression (git, logs, lint); session queries. Use when the user says: 'pull that section', 'query this JSON', 'profile this CSV', 'pull page 3 of this PDF'."
version: 0.2.3
author: Michael Oliver (moliver28)
license: MIT
metadata:
  tags: [files, cli, query, tokens, data]
---

# file-query: query-first file access

**Every task is an ETL pipeline.** Extract the needed slice; transform = filter/aggregate/reformat; load = write the file or the answer. Cheapest pipeline: deterministic CLI tools run every leg, **zero model inference on the data** — tools move bytes; inference touches only the final small result. Context is the expensive medium — the token-cheapest route moves the least source through it. Think like a data scientist: profile, sample, cross-check counts. Read the least bytes that answer the question; full reads last resort (files AND command output).

## Data-science discipline

1. **Profile first**: rows/bytes, schema/keys, encoding (BOM, CRLF), null rate — shape before content.
2. **Sample head+mid+tail**: boundary and trailing partial rows carry bugs.
3. **Edge cases**: quoted CSV (never naive `awk -F,`), `#` in fences, case, dup keys/headers.
4. **Cross-check counts**: `total == matched + unmatched`, raw vs unique (`sort -u | wc -l`); discrepancy = missed rows — diagnose before answering.
5. **Escalate deliberately**: widen the query (case-insensitive, alternation, full schema) before declaring absence.

## Access ladder (cheapest sufficient step wins)

1. **Metadata + byte-cap**: `wc -l -c f` + `head -c 400` + `tail -c 400`. Minified/binary/unknown: `head -c 400` + `file f` BEFORE line-based access — one "line" can be 500KB.
2. **Structure map** (shape without content):
   - md: `mq '.h' f.md` or `rg -n '^#{1,6} ' f.md`
   - JSON: `jq -c 'keys'` then `jq -c '[paths] | unique | .[0:40]'` (or `gron f | rg -m10 pat`)
   - JSONL: `head -1 f.jsonl | jq -c 'keys'` + `wc -l` (never cat; sample mid-lines: `sed -n 'Np'`)
   - CSV/TSV: `qsv headers` + `qsv stats --select col`, or `duckdb SUMMARIZE`
   - YAML/TOML/XML: `yq 'keys'`, `yq -p toml -oy 'keys'`, `dasel -i toml 'keys()' < f.toml`
   - code: `rg -n '^(def |class |function |pub fn |export )'` or `ast-grep`
3. **Targeted slice** (count before content; bound: `-m N`, `-M120`/`-o '.{0,30}pat.{0,30}'` long lines, `-A2 -B2` never `-A10`):
   `mdq '# H'`, `jq '<filter>'`, `yq -p toml`, `qsv slice`, `mlr cut`, `choose`, `sed -n`, `rg -m5`.
4. **Aggregates before row dumps**: `duckdb SUMMARIZE`, `qsv stats`, `mlr stats1`, `jq group_by`, `sort | uniq -c | sort -rn | head`.
5. **Full read**: last resort, small AND wholly needed.

Every step degrades: coreutils + `rg` cover steps 1-4 (quoted CSV: `qsv`/`mlr`/`duckdb`, not `awk -F,`); no ast-grep/difft/yq → `jq`/`mq`/`ctags` + coreutils (probe first).

## Format routing

- **md**: section `mdq '# Heading' f.md`; TOC `mq '.h' f.md`; plain text `pandoc -t plain f.md`.
- **JSON / NDJSON**: `jq -c`; path discovery `gron | rg -m10`; multi-file SQL `duckdb`; match offsets `rg --json pat dir | jq -c 'select(.type=="match")|{f:.data.path.text,n:.data.line_number}'`.
- **CSV / TSV / Parquet**: `duckdb` (SQL over globs), `qsv` (headers/stats/frequency/slice), `mlr` (streaming cut/put/stats1, `-I` in-place).
- **YAML / TOML / XML**: `yq` v4 (`-p <fmt> -oy`, `-i`); `dasel` v3 stdin form (`dasel -i toml 'path' < f`); XML `xmllint --xpath '//name/text()'`; absent: `python -c` with `yaml`/`tomllib`.
- **HTML**: never raw markup. `htmlq -t 'sel'` (`-a href` links); absent → `pandoc -f html -t plain`; else sed-slice between unique markers.
- **archives / compressed**: gzipped logs `rg -z pat f.gz` (gzip/bzip2/xz/lzma, no extract); TOC before extract `tar -tzf a.tgz | head -20` / `unzip -l | head -20`; mixed corpora `rga` when installed, else per-type routing.
- **sqlite**: schema-first ladder `.tables` → `.schema tbl` → `SELECT ... LIMIT 5`; aggregates before row dumps.
- **lockfiles**: never read (tens of KB each). `npm ls --depth=0 --json`; `cargo metadata --no-deps --format-version=1 | jq -c '[.packages[]|{n:.name,v:.version}]'`; `uv pip list --format=json`.
- **pdf**: CLI ladder: `pdfinfo f.pdf` → `mutool show f.pdf outline` → `pdftotext -f N -l M f.pdf -` → search `pdftotext f.pdf - | rg -n -m5 pat` → full extract last. Scanned detect: ~1-byte text slice + no `Fonts` in `mutool info` → OCR/document-plugin.
- **docx / xlsx / pptx**: the agent CLI's document plugins/MCP, not raw CLI.
- **txt / log**: `rg -n -m N -A2 -B2`, `sed -n`, frequency `sort | uniq -c | sort -rn | head`; live commands: command-output section.
- **fs-as-DB**: `fselect 'name, size from <dir> where ext = py order by size desc limit 10'`; path listing `fd` (never `ls -laR`); never mount to query (FUSE/WinFsp round-trips lose).

## Git (ladder before any patch/log read)

- **Scope**: `git status -sb` + `git diff --stat` before any patch read; `git diff --name-only` picks per-file follow-ups — review per file, never one giant raw diff.
- **Diff**: `git diff -U1` (default -U3 buries signal); reformatted code → `difft` (tree-sitter, ignores reformat noise); prose changes `git diff --word-diff`.
- **History**: `git log --oneline -n 15`; symbol history `git log -S <sym> --oneline` (pickaxe); `git blame -L A,B -- file` for one region.
- **Forge**: `gh pr view N --json title,files,reviews --jq '...'` (project exact fields); `gh run view ID --log-failed` (failed steps only); `gh api <path> --jq '...'`.

## Command output (the other token sink)

- **Wrap**: noisy commands through `rtk <cmd>` (pytest/cargo/npm/git; diffs too); absent → native flags below.
- **Runner flags**: `pytest -q --tb=short --no-header -x`; `cargo test --quiet`; `vitest run --reporter=dot`.
- **Lint/typecheck**: single-line `file:line:col: code msg`: `ruff check --output-format=concise`; `tsc --pretty false`; `eslint -f compact` (or `-f json`).
- **Chrome**: `NO_COLOR=1` (+`TERM=dumb`). Saved logs still carry ANSI → strip before slicing: `LC_ALL=C sed 's/\x1B\[[0-9;]*[A-Za-z]//g' log` (BSD/macOS: `gsed`).
- **Silent-on-success**: exit code is the answer → `cmd >/dev/null` (stderr survives); compare files `cmp -s a b` / `diff -q`.
- **env/process**: never bare `env` or `ps aux` (leak + rows): `printenv VAR1 VAR2`, `pgrep -a <pat>`, `lsof -i :PORT -t` (win32: `tasklist`/`netstat -ano`).
- **Infra (probe first)**: `kubectl get pods -o custom-columns=NAME:.metadata.name,IP:.status.podIP` or `-o jsonpath='{...}'`; `docker ps --format '{{.Names}}\t{{.Status}}'`; `docker logs --tail 50 --since 5m c`; `docker inspect --format '{{...}}'`; `aws --query '<JMESPath>' --output text`. Absent → probe `command -v`.
- **Verbose success**: `pip install -q`; builds `2>&1 | tail -5`.

## Batch exec (one call replaces an agent loop)

- **Dir flags beat `cd`**: `git -C`, `make -C`, `tar -C`, `npm --prefix`, `uv --directory`, `cargo --manifest-path <dir>/Cargo.toml` — shell cwd never moves. No flag → subshell `(cd a && cmd1); (cd b && cmd2)`.
- **Per-file loops → fd**: `fd -e py . src/ -x <cmd>` (parallel per-file) or `fd -e json . data/ -X jq -c 'keys'` (all files into ONE invocation). Spaces-safe parallel: `fd -0 | xargs -0 -P4 -n1 cmd`. Multi-dir: `parallel -k --tag '<cmd> {}' ::: d1 d2 d3` (absent → subshell sequence).
- **Orient in one call**: group 2-4 read-only checks with short delimiters (`printf '--- x ---\n'`); chain dependent steps with `&&`.

## Sessions & memory (query before re-derive)

Query before re-deriving prior work: agent CLI session tools (zcode: `ListSessions`/`ReadSession` via ToolSearch) beat disk greps; episodic-memory MCP `search` before re-investigating; memory/wiki index before re-derivation. Cite the source or mark UNKNOWN — memories reflect when written; verify against current state.

## Doc generation from sources (out-of-context)

Generating docs from sources is the pipeline's LOAD leg — same law: zero inference on the data.

- **Extract + transform out of context**: a generator script (`duckdb`/`jq`/`mlr`/`qsv`/`pandoc`) reads sources and emits the doc file directly — the model authors the transform, never the data; source bytes in context: zero.
- **Load via tool**: the script's output IS the doc (md tables: `duckdb` markdown, `mlr`, `pandoc`; text: `sed`/`printf`) — format by tool, never retype tool output.
- **Verify by tool, not by reading**: bounded checks only — `wc -l`, `rg -c`, spot slice `rg -m3`, `cmp`/`sha256sum`, count cross-check vs source; reading the doc back is the leak this rule stops. Prose: narrative from the tool-verified numbers, never the raw sources.

## In-place CRUD

- **Source/config files**: the agent CLI's file-edit tool (many CLIs security-scan those writes).
- **Data files**: atomic in-place ops + narrow read-back verify:
  - JSON: `jq --arg v "$V" '.a.b = $v' f.json > f.tmp && mv f.tmp f.json` (delete: `jq 'del(.a.b)'`)
  - YAML: `yq -i '.a.b = "x"' f.yml`; TOML/XML via `dasel` root assignment
  - CSV: `mlr -I --csv put '...'` or `duckdb COPY (SELECT ...) TO 'f.tmp' (HEADER)` + `mv`
  - plain text: `sd 'old' 'new' f.txt`
- **Bulk structural rewrite**: `ast-grep run -p '<pat>' -r '<repl>' -U src/` — search first (`ast-grep run -p '<pat>' src/`), apply, verify `git diff --stat` + spot slices. Sanctioned exception to per-file edit tools (diff review is the gate). Atomic temp-file swap; never overwrite on nonzero exit; never whole-file rewrite for one field.

## Setup and updates (end users)

- **Install/update**: `engineering/file-query/install.sh [dest]` (default `~/.zcode/skills/file-query`), idempotent, repo = source of truth. **System-insert**: `agents_insert.py --check|--print|--apply CLAUDE.md`. Law: `references/agents-insert.md` (full variant ≤ 3,072B).

## Tool install (probe first)

Probe `command -v <tool>` first. Core set (scoop on Windows, brew on macOS): `yq dasel gron duckdb miller qsv mdq mq fselect fd sd choose ast-grep poppler mupdf universal-ctags tealdeer jc scc`; Rust: `cargo install ast-grep-cli mdq`; optional extras: `difftastic htmlq ripgrep-all parallel`; page-number PDF search: `pip install pymupdf`.

Reference machine verified 2026-12-09/15; absent (substitutes in evidence doc): difft, htmlq, pup, rga, parallel, kubectl, docker, aws. Measured cuts per recipe: `references/tool-verification.md`.

## Tool-error recovery

- **Read-before-edit gates**: Bash `cat`/`grep` output doesn't satisfy the gate (partial views don't either) — plan edits from a bounded Read slice; if refused, re-Read the exact target region only.
- **old_string misses / false "unexpectedly modified"**: verify exact bytes with one bounded slice (`rg -n`, `sed -n`) — whitespace, indentation, EOL; CRLF/LF mismatch trips it on win32/mixed-EOL: `git diff`/`file f`, never full-file rewrites.
- **Size refusals**: read-cap errors are the ladder's cue, never a loop — no offset/limit Read chains, no `cat|head|tail` fallback; one bounded slice answers.
- **Silent no-ops**: `sed -i`/`sd` exit 0 with zero matches (measured 2026-12-16) — read-back verify (`rg -c 'new' f`) every in-place edit; never trust exit codes alone.
- **Retry + scope law**: an identical (tool, args) retry = zero new info; 2 failures → change tool/query or web search. Scope every call to the narrowest path/limit — unscoped broad calls inject rediscovery-tax noise.

## Multi-hop combinations (cheap bounded hops)

Chain bounded hops (code graphs, LSP, forge, session memory count too) — 2-3 hops per call, `&&`-joined; each hop bounded (`-m`, `head`):

- **where used + lately changed**: `rg -l pat` → `git log --oneline -5 -- <files>` → `git diff -U1 <sha> -- file`
- **def + refs**: code graph/LSP first when present (zcode: `graphify query`, serena) → `rg -n` strays
- **why CI failed**: `gh run view <id> --log-failed` → `rg -m5 <err>` → `git log -S <sym> --oneline`
- **dataset profile**: `wc -c` → `duckdb SUMMARIZE` → `qsv frequency` → count cross-check
