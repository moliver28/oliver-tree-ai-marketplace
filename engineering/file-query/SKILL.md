---
name: file-query
description: "Query-first file access: extracts the needed slice (md, JSON, CSV, YAML/TOML, PDF, HTML) via CLI query tools; in-place CRUD; command-output compression (git, logs, lint); session queries. Use when the user says: 'pull that section', 'query this JSON', 'profile this CSV', 'pull page 3 of this PDF'."
version: 0.2.1
author: Michael Oliver (moliver28)
license: MIT
metadata:
  tags: [files, cli, query, tokens, data]
---

# file-query: query-first file access

Read the least bytes that answer the question — files AND command output. Every access starts as a query; full reads and raw dumps are the last resort. Explore like a data scientist: profile before querying; no conclusion until counts cross-check.

## Access ladder (cheapest sufficient step wins)

1. **Metadata + byte-cap**: `wc -l -c f` + `head -c 400 f` + `tail -c 400 f`. On minified/binary/unknown files, `head -c 400` + `file f` BEFORE line-based access — byte-caps before line slices: one "line" can be 500KB.
2. **Structure map** (shape without content):
   - md: `mq '.h' f.md` or `rg -n '^#{1,6} ' f.md`
   - JSON: `jq -c 'keys'` then `jq -c '[paths] | unique | .[0:40]'` (or `gron f | rg -m10 pat`)
   - JSONL: `head -1 f.jsonl | jq -c 'keys'` + `wc -l` (never cat; sample mid-lines too: `sed -n 'Np'`)
   - CSV/TSV: `qsv headers` + `qsv stats --select col`, or `duckdb -c "SUMMARIZE SELECT * FROM 'f.csv'"`
   - YAML/TOML/XML: `yq 'keys'`, `yq -p toml -oy 'keys'`, `dasel -i toml 'keys()' < f.toml`
   - code: `rg -n '^(def |class |function |pub fn |export )'` or `ast-grep`
3. **Targeted slice** (class first: count `-c`/`wc -l` before content `-n`; bound everything: `-m N`, `-M120` or `-o '.{0,30}pat.{0,30}'` long lines, `-A2 -B2` never `-A10`):
   `mdq '# Heading'`, `jq '<filter>'`, `yq -p toml '.path'`, `qsv slice --start N --len M`, `mlr cut`, `choose -f , 0`, `sed -n 'A,Bp'`, `rg -m5 pat`.
4. **Aggregates before row dumps**: `duckdb SUMMARIZE`, `qsv stats`, `mlr stats1`, `jq group_by`, `sort | uniq -c | sort -rn | head`.
5. **Full read**: last resort, small AND wholly needed.

Every step degrades: no advanced tool = coreutils + `rg` cover steps 1-4 (quoted CSV breaks `awk -F,`; use `qsv`/`mlr`/`duckdb`). No ast-grep/difft/yq: `jq`/`mq`/`ctags` + coreutils run the ladder (probe first; `--help` for syntax).

## Format routing

- **md**: section `mdq '# Heading' f.md`; TOC `mq '.h' f.md`; plain text `pandoc -t plain f.md`.
- **JSON / NDJSON**: `jq -c`; path discovery `gron | rg -m10`; multi-file SQL `duckdb`; structured match offsets `rg --json pat dir | jq -c 'select(.type=="match")|{f:.data.path.text,n:.data.line_number}'`.
- **CSV / TSV / Parquet**: `duckdb` (SQL over globs), `qsv` (headers/stats/frequency/slice), `mlr` (streaming cut/put/stats1, `-I` in-place).
- **YAML / TOML / XML**: `yq` v4 (`-p <fmt> -oy`, `-i`); `dasel` v3 stdin form (`dasel -i toml 'path' < f`); XML `xmllint --xpath '//name/text()'`; absent: `python -c` with `yaml`/`tomllib`.
- **HTML**: never raw markup in context. `htmlq -t 'sel'` (text-only; `-a href` links); absent → `pandoc -f html -t plain`; else sed-slice between unique markers.
- **archives / compressed**: gzipped logs `rg -z pat f.gz` (gzip/bzip2/xz/lzma, no extract); TOC before extract `tar -tzf a.tgz | head -20` / `unzip -l | head -20`; mixed corpora (pdf/docx/sqlite/tgz) `rga` when installed, else per-type routing.
- **sqlite**: schema-first ladder `.tables` → `.schema tbl` → `SELECT ... LIMIT 5`; aggregates before row dumps; CSV out `.mode csv`.
- **lockfiles**: never read the file (tens of KB each). `npm ls --depth=0 --json`; `cargo metadata --no-deps --format-version=1 | jq -c '[.packages[]|{n:.name,v:.version}]'`; `uv pip list --format=json`.
- **pdf**: CLI ladder: `pdfinfo f.pdf` → `mutool show f.pdf outline` → `pdftotext -f N -l M f.pdf -` → search `pdftotext f.pdf - | rg -n -m5 pat` → full extract last. Scanned detect: ~1-byte text slice + no `Fonts` in `mutool info` → OCR/document-plugin.
- **docx / xlsx / pptx**: the agent CLI's document plugins/MCP, not raw CLI.
- **txt / log**: `rg -n -m N -A2 -B2`, `sed -n`, frequency `sort | uniq -c | sort -rn | head`; live-command logs: command-output section.
- **fs-as-DB**: `fselect 'name, size from <dir> where ext = py order by size desc limit 10'`; path listing `fd` (never `ls -laR`); never mount to query — FUSE/WinFsp kernel round-trips lose to one-shot CLI projection.

## Git (ladder before any patch/log read)

- **Scope**: `git status -sb` + `git diff --stat` before any patch read; `git diff --name-only` picks per-file follow-ups. Review diffs per file, never one giant raw diff.
- **Diff**: `git diff -U1` (default -U3 buries signal in context lines); reformatted code → `difft` (tree-sitter, ignores reformat noise); prose changes `git diff --word-diff`.
- **History**: `git log --oneline -n 15`; symbol history `git log -S <sym> --oneline` (pickaxe); `git blame -L A,B -- file` for one region only.
- **Forge**: `gh pr view N --json title,files,reviews --jq '...'` (project exact fields); `gh run view ID --log-failed` (failed steps only, never full CI logs); `gh api <path> --jq '...'`.

## Command output (the other token sink)

- **Wrap**: noisy commands through an output compressor (`rtk <cmd>`: pytest/cargo/npm/git; `-U1`-style diffs too) — measured 60-99% cut; absent → native flags below.
- **Runner flags**: `pytest -q --tb=short --no-header -x`; `cargo test --quiet`; `vitest run --reporter=dot`. Goal: first failure + short traceback, nothing else.
- **Lint/typecheck**: single-line `file:line:col: code msg`: `ruff check --output-format=concise`; `tsc --pretty false`; `eslint -f compact` (or `-f json`).
- **Chrome**: set `NO_COLOR=1` (+`TERM=dumb`) in agent shells. Saved logs still carry ANSI → strip before slicing (GNU sed; BSD/macOS: `gsed` or `perl -pe 's/\e\[[0-9;]*m//g'`): `LC_ALL=C sed 's/\x1B\[[0-9;]*[A-Za-z]//g' log`.
- **Silent-on-success**: exit code is the answer → `cmd >/dev/null` (stderr survives); compare files `cmp -s a b` / `diff -q`.
- **env/process**: never bare `env` or `ps aux` (leak + rows): `printenv VAR1 VAR2`, `pgrep -a <pat>`, `lsof -i :PORT -t` (probe first; win32: `tasklist`/`netstat -ano`).
- **Infra (probe first)**: `kubectl get pods -o custom-columns=NAME:.metadata.name,IP:.status.podIP` or `-o jsonpath='{...}'`; `docker ps --format '{{.Names}}\t{{.Status}}'`; `docker logs --tail 50 --since 5m c`; `docker inspect --format '{{...}}'`; `aws --query '<JMESPath>' --output text`. Absent → probe `command -v`; routing applies when present.
- **Verbose success**: `pip install -q`; builds `2>&1 | tail -5`; `cp -v` only when the list IS the answer.

## Batch exec (one call replaces an agent loop)

Each tool call replays context; batching saves one replay per call.

- **Dir flags beat `cd`**: `git -C <dir>`, `make -C <dir>`, `tar -C <dir>`, `npm --prefix <dir>`, `uv --directory <dir>`, `cargo --manifest-path <dir>/Cargo.toml` — shell cwd never moves.
- **Subshell isolation** when no flag exists: `(cd a && cmd1); (cd b && cmd2)`.
- **Per-file loops → fd**: `fd -e py . src/ -x <cmd>` (parallel per-file) or `fd -e json . data/ -X jq -c 'keys'` (all files into ONE jq invocation). Pipes: `fd -0 ... | xargs -0 -P4 -n1 cmd` (spaces-safe, parallel).
- **Multi-dir**: `parallel -k --tag '<cmd> {}' ::: d1 d2 d3` when installed; absent → subshell sequence.
- **Orient in one call**: group 2-4 read-only checks with short delimiters: `printf '--- status ---\n'; git status -sb; printf '--- diff ---\n'; git diff --stat`; chain dependent steps with `&&`.

## Harness sessions & memory (query before re-derive)

Before re-deriving prior work, query the harness — cheapest bytes first:

- **Sessions**: your agent CLI's session list/read tools (zcode: `ListSessions`, `ReadSession` — load via ToolSearch when deferred) beat grepping session files on disk.
- **Episodic memory MCP** (`search`/`read`): what happened, failed, or was ruled — search before re-investigating.
- **Distilled facts**: wiki/memory index query before re-derivation; memory index before greps.
- **Discipline**: cite the source or mark UNKNOWN; a memory reflects when it was written — verify against current state.

## Data-scientist protocol (miss nothing)

1. **Profile first**: rows/bytes, schema/keys, encoding (BOM, CRLF), null rate.
2. **Sample head+mid+tail**: boundary and trailing partial rows carry bugs.
3. **Edge cases**: quoted CSV (never naive `awk -F,`), `#` in fences, case, dup keys/headers.
4. **Cross-check counts**: `total == matched + unmatched`; raw vs unique (`sort -u | wc -l`). Discrepancy = missed rows or malformed input; diagnose before answering.
5. **Escalate deliberately**: widen the query (case-insensitive, alternation, full schema) before declaring absence.

## In-place CRUD

- **Source/config files**: the agent CLI's file-edit tool (many CLIs security-scan those writes).
- **Data files**: atomic in-place ops + narrow read-back verify:
  - JSON: `jq --arg v "$V" '.a.b = $v' f.json > f.tmp && mv f.tmp f.json` (delete: `jq 'del(.a.b)'`)
  - YAML: `yq -i '.a.b = "x"' f.yml`; TOML/XML via `dasel` root assignment
  - CSV: `mlr -I --csv put '...'` or `duckdb COPY (SELECT ...) TO 'f.tmp' (HEADER)` + `mv`
  - plain text: `sd 'old' 'new' f.txt`
- **Bulk structural rewrite**: `ast-grep run -p '<pattern>' -r '<replacement>' -U src/` — search first (`ast-grep run -p '<pattern>' src/`), apply, verify with `git diff --stat` + spot slices. Sanctioned exception to per-file edit tools: per-file edits don't scale to multi-file refactors; the diff review is the gate. Atomic temp-file swap; never overwrite on nonzero exit; never whole-file rewrite for one field.

## Setup and updates (end users)

- **Install or update the skill**: run `engineering/file-query/install.sh [dest]` from the repo (default dest `~/.zcode/skills/file-query`; arg overrides). Idempotent copy; re-run any time to update (repo = source of truth).
- **One-time system-instructions insert**: `python3 <skill-dir>/scripts/agents_insert.py --check` (probe, recommend, sizes vs caps), `--print` preview, `--apply CLAUDE.md` idempotent insert (legacy hyphen/en-dash/em-dash headings all count as present). Law + exact text: `references/agents-insert.md` (ruling: full variant ≤ 3,072B; system-instruction additions capped).

## Tool install (probe first)

Check `command -v <tool>` before installing. Core set (scoop on Windows, brew on macOS): `yq dasel gron duckdb miller qsv mdq mq fselect fd sd choose ast-grep poppler mupdf universal-ctags tealdeer jc scc`; Rust: `cargo install ast-grep-cli mdq`; optional extras: `difftastic htmlq ripgrep-all parallel` (difft semantic diff; htmlq HTML query; rga archive/doc search; parallel batch exec); page-number PDF search: `pip install pymupdf`.

Reference machine: core set verified 2026-12-09; absent-with-substitutes verified 2026-12-15 (difft, htmlq, pup, rga, parallel, kubectl, docker, aws). Measured cuts 60-99.99% per recipe: repo-side `references/tool-verification.md`.

## Multi-hop combinations (chain cheap hops, one call where possible)

Chain bounded hops across multiple tools — including tools outside this skill (code graphs, LSP, forge, session memory) — instead of any single big read; 2-3 hops per call, `&&`-joined:

- **where used + lately changed**: `rg -l pat` → `git log --oneline -5 -- <files>` → `git diff -U1 <sha> -- file`
- **biggest code + what it does**: `scc -f csv <dir> | sort -t, -k4 -rn | head` → `ctags -x` → `sed -n` slice
- **def + refs**: code graph/LSP first when present (zcode: `graphify query`, serena) → `rg -n` for strays
- **why CI failed**: `gh run view <id> --log-failed` → `rg -m5 <err>` → `git log -S <sym> --oneline`
- **config value + writer**: `yq`/`jq` slice → `rg -n 'key'` repo-wide → `ast-grep` projection
- **past sessions**: memory index → episodic search → session slice (Harness section)
- **dataset profile**: `wc -c` → `duckdb SUMMARIZE` → `qsv frequency` → count cross-check

Chains win when inputs are big; each hop bounded (`-m`, `head`).
