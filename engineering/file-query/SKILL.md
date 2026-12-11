---
name: file-query
description: "Query-first file access: extracts the needed slice (md, JSON, CSV, YAML/TOML, PDF) via CLI query tools instead of full reads; in-place CRUD for data files. Use when the user says: 'pull that section', 'query this JSON', 'profile this CSV', 'pull page 3 of this PDF'."
version: 0.1.0
author: Michael Oliver (moliver28)
license: MIT
metadata:
  tags: [files, cli, query, tokens, data]
---

# file-query: query-first file access

Read the least file that answers the question. Every access starts as a query that returns just enough tokens to act; a full read is the last resort, used only when the file is small and wholly needed. Explore like a data scientist: profile before querying; no conclusion until counts cross-check.

## Access ladder (cheapest sufficient step wins)

1. **Metadata**: `wc -l -c f` + `head -c 400 f` (sniff encoding/delimiter) + `tail -c 400 f`.
2. **Structure map** (shape without content):
   - md: `mq '.h' f.md` or `rg -n '^#{1,6} ' f.md`
   - JSON: `jq -c 'keys' f` then `jq -c '[paths] | unique | .[0:40]' f` (or `gron f | rg -m10 pat`)
   - CSV/TSV: `qsv headers f` + `qsv stats --select col f`, or `duckdb -c "SUMMARIZE SELECT * FROM 'f.csv'"`
   - YAML/TOML/XML: `yq 'keys' f.yml`, `yq -p toml 'keys' f.toml`, `dasel -i toml 'keys()' < f.toml`
   - code: `rg -n '^(def |class |function |pub fn |export )' f` or `ast-grep` patterns
3. **Targeted slice**: `mdq '# Heading' f.md`, `jq '<filter>'`, `yq -p toml '.path'`, `qsv slice --start N --len M`, `mlr --csv head -n N then cut -f col`, `sed -n 'A,Bp'`, `rg -n -A2 -B2 -m5 pat`, `choose -f , 0`.
4. **Aggregates**: `duckdb -c "SELECT count(*), min(x), max(x) FROM 'f.csv'"`, `qsv stats`, `mlr --csv stats1`, `jq 'group_by(.k) | map({k:.[0].k, n:length})'`, `sort | uniq -c | sort -rn | head`.
5. **Full read**: only when small AND wholly needed. If your agent CLI outlines big files, drop to `sed -n 'A,Bp'` slices.

Every ladder step degrades gracefully: if an advanced tool is missing, coreutils + `rg` cover steps 1-4 (with one caveat: quoted CSV breaks naive `awk -F,`; prefer `qsv`/`mlr`/`duckdb` for real CSV). Machines without ast-grep, difft or yq still run the ladder: on a reported machine (2026-12-11), the working substitute set was `ast`, `jq`, `mq` and `ctags` plus coreutils + `rg`: md `mq`, JSON `jq`, code structure `ast`/`ctags -x`, YAML/TOML python `yaml`/`tomllib`, diffing `git diff` (probe `command -v` first; read the tool's `--help` for exact syntax).

## Format routing (syntax verified on the reference machine, 2026-12-09)

- **md**: `mdq '# Heading' f.md` (section extract); TOC `mq '.h' f.md` or `rg -n '^#{1,6} ' f.md` + `sed -n 'A,Bp'`; fences only `awk '/^```/{f=!f;next} f' f.md`; plain text `pandoc -t plain f.md`.
- **JSON / NDJSON**: `jq` (`-c` compact saves tokens); path discovery `gron f.json | rg -m10 pat`; multi-file SQL/joins `duckdb -c "SELECT ... FROM 'a.json'"`.
- **CSV / TSV / Parquet**: `duckdb` (zero-import SQL + `SUMMARIZE` over globs), `qsv` (`headers`, `stats`, `frequency`, `slice --start S --len L`), `mlr` (streaming filter/cut/put/stats1, `-I` in-place), `choose -f , 0` (quick picks on unquoted lines), persistent DB `sqlite3` (`.mode csv`, `.import`).
- **YAML / TOML / XML**: `yq` v4 (mikefarah; `-p <fmt>`, `-i` in-place); `dasel` v3 reads stdin (`dasel -i toml 'path' < f`) and mutates via root assignment (`dasel -i toml -o toml --root 'path = val' < f > out`); XML XPath `xmllint --xpath`; no `yq`/`dasel`: `python -c` one-liners with `yaml`/`tomllib`.
- **txt / log**: `rg -n -m N -A2 -B2`, `sed -n`, `awk`, `choose`, frequency `sort | uniq -c | sort -rn | head`; wrap bulky outputs with an output compressor such as `rtk` when available.
- **code**: `rg` + `sed -n`; full structure map incl. methods: `cd <dir> && ctags -x --_xformat='%{input}:%{line} %{kind} %{name}' -R --languages=Python --python-kinds=cfm .` (measured 82ms/2.5KB on a 12-file package; cd inside the dir: `-R` on long root paths = 0.54s on Windows); structural AST search `ast-grep run -p 'return $X' -l python <path> --json=compact | jq` (no ast-grep: `ast` if present, or `ctags -x` + `rg`); typed defs need the return annotation in the pattern (`def $F($$$) -> $R`) or an inline rule (`kind: function_definition`); use your agent CLI's LSP/architecture-graph tools when present.
- **fs-as-DB**: `fselect 'name, size from <dir> where ext = py order by size desc limit 10'`; path listing `fd -e py . <dir>` (never `ls -laR`).
- **pdf**: CLI-first ladder (poppler + mupdf; verified 2026-12-09): 1) metadata `pdfinfo f.pdf` -> 2) TOC `mutool show f.pdf outline` -> 3) slice `pdftotext -f N -l M f.pdf -` (`-layout` keeps columns) -> 4) search `pdftotext f.pdf - | rg -n -m5 pat` (only matches reach context; page numbers via a `pymupdf` `search_for` one-liner when installed) -> 5) full `pdftotext f.pdf -` last. Scanned detect: slice ~1 byte + no `Fonts` section in `mutool info f.pdf` -> OCR/document-plugin route, stop using text tools. `mutool draw/convert` banners go to stderr -> `2>/dev/null`.
- **docx / xlsx / pptx**: the agent CLI's document plugins/MCP (`search_document`/`read_document`), not raw CLI.

## Verified recipes

- **md section**: `mdq '# Security' f.md` (no false `#` hits inside code fences)
- **JSON schema + key slice**: `jq -c '{type:type, keys:(keys? // null), len:length}' f.json`
- **JSON path discovery**: `gron f.json | rg -m10 'needle'`
- **TOML/YAML slice**: `yq -p toml '.project.dependencies' pyproject.toml` | `dasel -i toml 'project.name' < pyproject.toml`
- **CSV profile (safe on quoted commas/newlines)**: `qsv stats --select col f.csv` or `duckdb -c "SUMMARIZE SELECT * FROM read_csv_auto('f.csv')"`
- **CSV slice**: `qsv slice --start 0 --len 5 f.csv` or `mlr --csv head -n 5 then cut -f col1,col2 f.csv`
- **pdf page slice**: `pdftotext -f 3 -l 3 f.pdf -` (form-feed page anchors; `-layout` keeps columns)
- **pdf TOC**: `mutool show f.pdf outline`
- **pdf search**: `pdftotext f.pdf - | rg -n -m5 -i pat` (only match lines reach context)
- **Code AST projection**: `ast-grep run -p 'return $X' -l python src/ --json=compact | jq -c '[.[] | {f:.file, l:.range.start.line, t:.text}]'`

## Data-scientist exploration protocol (miss nothing)

1. **Profile before querying**: rows/lines/bytes, schema/keys, encoding (BOM, CRLF), null rate.
2. **Sample head + middle + tail**: boundary rows and trailing partial rows carry bugs.
3. **Edge cases**: quoted CSV (never naive `awk -F,`), `#` inside code fences (false md headings; `mdq` handles these), case sensitivity, duplicate keys/headers.
4. **Cross-check counts**: `total == matched + unmatched`; raw vs unique counts (`sort -u | wc -l` vs `wc -l`). A discrepancy means missed rows or malformed input; diagnose before answering.
5. **Escalate deliberately**: widen the query (case-insensitive, alternation, full schema dump) before declaring absence.

## In-place CRUD

- **Source and config files**: use the agent CLI's file-edit tool (many CLIs scan source/config writes for security).
- **Data files**: atomic in-place ops, then a narrow read-back verify:
  - JSON: `jq --arg v "$V" '.a.b = $v' f.json > f.tmp && mv f.tmp f.json` (delete: `jq 'del(.a.b)'`)
  - YAML: `yq -i '.a.b = "x"' f.yml`; TOML/XML via the dasel root-assignment form above
  - CSV: `mlr -I --csv put 'if ($id == 2) { $val = 99 }' f.csv` or `duckdb -c "COPY (SELECT ...) TO 'f.tmp' (HEADER)"` + `mv`
  - plain text: `sd 'old' 'new' f.txt` (or `sed -i`)
- Never a whole-file rewrite for one field. Verify with a read-back query (`jq '.a.b' f.json`) or `git diff --stat`. Atomic temp-file swap only; never overwrite on nonzero exit.

## One-time setup: system-instructions insert

The query-first rule pays off only if every future session starts with it, so the rule belongs in the agent's standing instructions (CLAUDE.md, AGENTS.md, or equivalent). The skill ships a ready-made section plus a helper:

1. Probe: `python3 scripts/agents_insert.py --check` (prints installed tools, the recommended variant, install lines for missing tools).
2. Preview: `python3 scripts/agents_insert.py --print` (prints the insert block).
3. Apply: `python3 scripts/agents_insert.py --apply CLAUDE.md` (idempotent: skips when a `query-first` heading already exists; re-reads the file after write to confirm the heading landed).
4. Re-run `--check` any time the toolset changes; re-apply manually after a variant switch.

The exact insert text (full and compact variants) and the law behind it: `references/agents-insert.md`.

## Why not FUSE

FUSE / WinFsp virtual filesystems expose structured files as mounted folders, but pay kernel-to-user-mode round trips per open/stat/read plus mount lifecycle management. Bursty one-shot queries run in tens to hundreds of milliseconds natively with projection and aggregation inside one process; the FUSE route adds translation overhead even on WinFsp (its native API beats its FUSE layer). Verdict: never mount to query; if you want SQL over the filesystem itself, use `fselect` or `osquery`.

## Tool install (probe first)

Check `command -v <tool>` before installing. Missing tools:

- Windows: `scoop install yq dasel gron duckdb miller qsv mdq mq fselect fd sd choose ast-grep poppler mupdf universal-ctags`
- macOS: `brew install yq dasel gron duckdb miller qsv mdq mq fselect fd sd choose poppler mupdf universal-ctags`
- Rust toolchain: `cargo install ast-grep-cli mdq`
- Optional (page-number search): `pip install pymupdf`

Reference-machine versions measured 2026-12-09: jq 1.6, yq v4.54.3, dasel 3.11.2, duckdb v2.0.1, mlr 6.24.0, qsv 30.0.0, mdq 0.10.0, mq 0.11.1, fselect 0.10.5, fd 10.5.2, sd 1.0.0, choose 1.3.7, ast-grep 0.51.3, rg 14.1.1, pdftotext/pdfinfo 26.10.0, mutool 1.28.5, qpdf 12.4.2, ctags 6.1.0, pymupdf 1.28.2. Measured savings vs raw output: md section 94.7%, JSON slice 99.6%, TOML slice 91-99%, 6.8MB CSV aggregates 99.993%+, Python AST projection 99.97%, filesystem queries 99.6%; PDF (15-page sample, 41KB text baseline): metadata 98.5%, TOC 97.3%, 1-page slice 95.5%, search-to-context 99.2%.
