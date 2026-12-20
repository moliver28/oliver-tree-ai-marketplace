# System-instructions insert (reference)

The query-first rule pays off only if every future session starts with it. This reference holds the exact insert text for the agent's standing instructions file (CLAUDE.md, AGENTS.md, or equivalent), plus the law for applying it. `scripts/agents_insert.py` parses this file (SSOT); prefer the script for probe/idempotency/verify, edit here by hand.

## Notation law (wave-final v2, battery 2026-12-19)

1. **TSV positional rows**: `key<TAB>name<TAB>content` - the name column is the retrieval key; content is free text. Rows only where content decomposes; arguments (the ETL rationale) stay prose. Prose rows keep their connectives.
2. **Operators, all 1-byte ASCII, self-evident, no legend**: `;` rule, `|` alternatives, `->` order, `?` suffix = condition (Q-code flip), `!` suffix = prohibition, `[]` aside (Jefferson), `{n,m}`/`+` counted repeat (regex/ABNF), `&` and (prose rows), `~` approx.
3. **No backticks** (measured -10% bytes, zero parse cost for the model). **No multi-byte symbols ever** (logical symbols measured +6% bytes and re-trigger the win32 hook decode-crash class).
4. **Tricks only on clause collapse** (measured +-0% on dense rows): a symbol earns its bytes only when it deletes a whole clause.
5. **Parity anchors**: `;;` starts a comment to end-of-line (ABNF habit; `;;` never appears in emitted text). Every TSV row carries `;; src: <SKILL.md heading>` - the row's SKILL.md source section. `agents_insert.py` strips comments before emit and audits: every row anchored, every anchor's heading must exist in SKILL.md. Insert ⊆ skill, mechanically enforced; `--check` exits nonzero on breach.

## Law

1. **Probe before inserting**: run the probe first; the variant depends on what is installed. Missing tools are fine (the skill degrades to coreutils + rg), but the insert should name only tools the machine actually has (or the universal set: jq, rg, sed, fd). Machines without ast-grep, difft or yq are fine: the tested substitute set is `jq`, `mq`, `ctags` + coreutils (2026-12-11).
2. **Idempotent**: apply at most once per file. Detect an existing insert by the heading `## File Access - query-first`; legacy hyphen/em-dash/en-dash variants count as present (the script matches `^## File Access [-—–] query-first`). If found, stop (exit 0, no edit).
3. **Own section**: insert as a standalone `##` section, never merged into an existing section, never inside a list.
4. **Verify after write**: re-read the file and confirm the heading matches exactly once; a silent no-op write is a failure.
5. **Size caps (owner ruling 2026-12-15)**: the full variant must stay ≤ 3,072 bytes and the compact variant under 1,024 bytes - measured on the EMITTED text (parity-anchor comments stripped). `scripts/agents_insert.py --check` prints both sizes and exits nonzero when a cap is exceeded or the parity audit fails.

## Full variant (advanced tools present: yq, dasel, mlr, qsv, duckdb, fd, fselect, mdq/mq, ast-grep)

```markdown
## File Access - query-first (file-query skill)
ETL law: deterministic tools move/transform bytes, zero inference on data. Context is the expensive medium; full Read = last resort (small+needed). ALL file ops query-first - invoke the file-query skill first; ad-hoc python -c/awk + full Read only if no named tool covers (say why, 1 line). Subagent briefs: query-first+grounding, 1 line each.
L1M	meta	wc -l -c + head/tail -c400 ; bin? head-c+file first [1 line can be 500KB]	;; src: Access ladder
L2S	map	md mq '.h' ; json jq keys|[paths]|gron ; jsonl head-1|jq keys+wc -l ; csv qsv headers|duckdb SUMMARIZE ; yml/toml yq|dasel ; code rg defs|ast-grep	;; src: Access ladder
L3C	slice	count first ; bound -m -A2 -B2 [-A10!] ; long -M120 ; mdq '# H'|jq|qsv slice|mlr cut|sed -n	;; src: Access ladder
L4A	agg	pre row-dump: duckdb SUMMARIZE|qsv stats|mlr stats1|jq group_by	;; src: Access ladder
L5R	read	full ? small+needed only	;; src: Access ladder
disc	law	profile shape/nulls/encoding ; sample head+mid+tail ; quoted-csv!awk -F, ; #!fences ; CRLF ; total==matched+unmatched	;; src: Data-science discipline
fmt	csv	qsv|duckdb globs|mlr -I in-place	;; src: Format routing
fmt	json	jq -c ; gron|rg -m10 ; rg --json|jq offsets ; multi-file ONE call: duckdb read_json_auto('*.json',filename=true)+SQL, jq -s	;; src: Format routing
fmt	yml	yq -p -oy -i ; dasel stdin ; xml xmllint text() ; absent? python yaml/tomllib	;; src: Format routing
fmt	html	htmlq -t ; absent? pandoc -f html -t plain	;; src: Format routing
fmt	pdf	pdfinfo>mutool outline>pdftotext -f/-l>rg extract ; no Fonts? scanned->OCR/plugin	;; src: Format routing
fmt	office	docx/xlsx/pptx plugins/MCP only	;; src: Format routing
fmt	arc	rg -z no-extract ; tar -tzf|unzip -l TOC first	;; src: Format routing
fmt	sqlite	.tables>.schema>LIMIT 5	;; src: Format routing
fmt	lock	never read ; npm ls --depth=0 --json	;; src: Format routing
fmt	log	rg -n -m N -A2 -B2 ; sort|uniq -c|sort -rn|head	;; src: Format routing
fs	law	fd|fselect ; ls -laR! ; dir flags beat cd (git -C, make -C, tar -C, uv --directory) ; no flag? subshell ; no FUSE	;; src: Format routing + Batch exec
shell	batch	fd -x/-X ; xargs -0 -P4 --no-run-if-empty ; 2-4 checks/call ; && ; silent-on-success >/dev/null|cmp -s	;; src: Command output + Batch exec
shell	noise	rtk <cmd> ; ruff --output-format=concise ; tsc --pretty false ; eslint -f compact ; NO_COLOR=1	;; src: Command output
shell	env	bare env/ps aux! ; printenv VAR|pgrep -a|lsof -i :PORT -t (win32 tasklist/netstat) ; infra: -o custom-columns|jsonpath|--query	;; src: Command output
git	ladder	status -sb>diff --stat|--name-only>-U1|difft>log --oneline -n15|-S pickaxe|log -L :fn:f|shortlog -sn|numstat	;; src: Git + Extended capability
git	forge	gh pr view --json --jq ; gh run watch --exit-status (1 call kills poll loops) ; gh run view --log-failed	;; src: Git + Extended capability
docgen	law	generators emit docs via tools (duckdb markdown|mlr|pandoc) ; verify by bounded tool checks - never read the doc back ; prose from tool-verified numbers only	;; src: Doc generation from sources
mem	rederive	sessions ListSessions/ReadSession|episodic MCP|memory index ; cite source or UNKNOWN ; memories age	;; src: Sessions & memory
crud	data	atomic in-place (jq>tmp&&mv ; yq -i ; dasel --root ; mlr -I ; sd)+read-back verify (exit codes lie)	;; src: In-place CRUD
crud	source	agent edit tool ; bulk ast-grep -U search>apply>git diff --stat gate	;; src: In-place CRUD
dgr	absent	jq|mq|ctags+coreutils+rg ; probe command -v first	;; src: Every step degrades + Tool install
setup	law	install.sh [dest] idempotent, repo = source of truth ; agents_insert.py --check|--print|--apply CLAUDE.md ; full variant <= 3072B	;; src: Setup and updates
```

## Compact variant (universal tools only: jq, rg, sed, head, wc, awk, mq/ctags if present, duckdb if present)

```markdown
## File Access - query-first
ETL law: tools move bytes, zero inference on data; full read = last resort (small+needed).
L1M	meta	wc+head -c400 ; bin? file first	;; src: Access ladder
L2S	map	md mq '.h'|rg '^#' ; json jq keys ; csv head-2+wc -l	;; src: Access ladder
L3C	slice	jq|sed -n|rg -n -m ; count first	;; src: Access ladder
L4A	agg	counts|uniques|group-by pre-trust	;; src: Access ladder
shell	git -C>cd ; fd -x/-X ; xargs --no-run-if-empty ; >/dev/null+cmp -s ; env! printenv V ; rtk noise	;; src: Command output + Batch exec
pdf	pdfinfo>mutool outline>pdftotext -f/-l>rg ; no Fonts? OCR	;; src: Format routing
multi	ONE call: duckdb read_json_auto|jq -s ; gh run watch kills poll loops	;; src: Extended capability
crud	in-place+read-back verify (exit codes lie) ; generators emit docs, verify by tool, never read back	;; src: In-place CRUD + Doc generation
fs	fd ; ls -laR!	;; src: Format routing
full	file-query skill	;; src: Setup and updates
```

## What the insert buys (measured)

On the reference machine (2026-12-09), the same rules cut real reads by 91-99.99% of bytes (tokens scale with bytes): md section via `mdq` 94.7%, JSON slice via `jq` 99.6%, 6.8MB CSV aggregate via `duckdb`/`qsv`/`mlr` 99.993%+; PDF (15-page sample, 41KB text baseline) metadata 98.5%, TOC 97.3%, 1-page slice 95.5%, search-to-context 99.2%. Command-output compression (`rtk` wrappers, runner/lint flags, silent-on-success) reports 60-99% cuts on build/test/lint runs. Notation battery 2026-12-19 (`references/tool-verification.md` 0.2.4 section): TSV rows -34% vs prose on identical law; backtick removal -10%; typed-separator tricks +-0% on dense rows; logical symbols +6% bytes (rejected); markdown table +6% (rejected).
