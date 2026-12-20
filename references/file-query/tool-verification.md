# Tool-effectiveness verification (repo-side evidence; NOT shipped to end users)

Owner ruling 2026-12-15: recipe changes merge into develop only with measured effectiveness. This doc is the measurement record for SKILL.md 0.2.0. Method: generated fixtures (md/json/jsonl/csv/yml/toml/xml/html/py/log/gz/tgz/sqlite/pdf/git repo) in a temp dir, ran each recipe, counted bytes out vs the naive full-dump baseline. Fixtures: 1.0KB md, 8.4KB json, 3.5KB jsonl, 10.2KB quoted CSV (200 rows), 18.4KB ANSI log, 10KB gz log, tiny 3-line py, 1,078B PDF. Run 2026-12-15, Git Bash on win32.

## Measured results

| Recipe | RAW | OUT | Cut |
|---|---|---|---|
| `mq '.h'` md TOC | 1,072 | 67 | 93% |
| `mdq '# Security'` md section | 1,072 | 124 | 88% |
| `rg -n -m5 '^#{1,6} '` md heads | 1,072 | 94 | 91% |
| `jq -c 'keys'` | 8,438 | 18 | 99% |
| `jq -c '[paths]\|unique\|.[0:40]'` | 8,438 | 808 | 90% |
| `rg --json \| jq` match projection | 3,495 | 490 | 85% |
| `head -1 \| jq keys` jsonl keys | 3,595 | 27 | 99% |
| `qsv headers` | 10,150 | 35 | 99% |
| `qsv stats --select score` | 10,150 | 391 | 96% |
| `duckdb SUMMARIZE` | 10,150 | 3,309 | 67% |
| `qsv slice --len 3` | 10,150 | 160 | 98% |
| `mlr head+cut` | 10,150 | 33 | 99% |
| `choose -f , 0 2` | 10,150 | 2,789 | 73% |
| `yq 'keys'` yaml | 1072→n/a | 8 | fixture fix |
| `yq -p toml '.project.name'` | 100 | 7 | 93% |
| `dasel -i toml` | 100 | 9 | 91% |
| `xmllint --xpath '//name/text()'` | 60 | 13 | 78% |
| `pandoc -f html -t plain` | 735 | 617 | 16% |
| `tar -tzf` TOC | 60 | 21 | 65% |
| `tar -xzOf` member | 60 | 42 | 30% |
| `rg -z -m5` over gz | 10,030 | 244 | 97% |
| sqlite `.tables` | 200 | 7 | 96% |
| sqlite `.schema users` | 200 | 44 | 78% |
| sqlite `LIMIT 2` | 200 | 21 | 90% |
| `rg '^(def\|class...)'` defs | 118 | 27 | 77% |
| `ctags -x` map | 118 | 70 | 41% |
| `scc -f csv` on real dir | ~30,000 | 156 | 99% |
| `fd -e py` listing | 118 | 27 | 77% |
| `fd -X wc -l` batch | 118 | 45 | 61% |
| ANSI strip sed | 18,380 | 15,380 | 16% |
| `rg -m5` on ANSI log | 18,380 | 58 | 99% |
| git one-call orientation (status+diff --stat+-U1+log -n3+pickaxe) | ~10,150-tree | 86 | 99% |
| `rtk git log -n 3` | 10,150 | 28 | 99% |
| pytest default `-q` | 943 | 943 | baseline |
| pytest `-q --tb=short --no-header -x` | 943 | 456 | 52% |
| `ruff check --output-format=concise` | 103 | 103 | (clean file) |
| `cmp -s` / `diff -q` / `printenv V` | 100 | 0-5 | ~95-100% |
| `npm ls --depth=0 --json` (unmet dep) | 2,000 | 427 | 78% |
| `tldr tar` (cache present) | 16,672 | 353 | 97% |
| pdf `pdftotext` full text | 1,078 | 98 | 91% |
| pdf search `... \| rg -m1` | 98 | 40 | 58% |
| pdf `mutool info` Fonts detect | - | 1 | yes/no answer |

## Corrections found by the battery

1. `choose` v1.3.7 multi-index syntax is space-separated (`choose -f , 0 2`), not `0,2` (parse error). SKILL.md's single-index form is valid.
2. `xmllint --xpath '//name'` returns "XPath set is empty"; use `//name/text()` for text output.
3. `jc -q --tasklist` fails on this build ("Unrecognized option(s)"): parser availability varies by jc build/platform — probe `jc -h` for the parser list before relying on a parser.
4. Scale caveats (fixtures too small to show savings, not tool failures): bare `gron` inflates bytes on small JSON (-38%) — always bound it (`gron f \| rg -m10 pat`); `ast-grep --json=compact` JSON overhead dwarfs single small files (human output 86B vs 1,235B JSON) — use `--json` only in multi-file jq pipelines; `scc` is a multi-file dir tool (single file = negative); `pandoc` html→plain saves only 16% on small pages; PDF ladder savings show on multi-page docs (prior measurement: metadata 98.5%, TOC 97.3%, page slice 95.5%); `tldr` needs one `tldr -u` cache refresh first.
5. `yq` v4.54 emits a deprecation WARN about `-p` defaults; `-p toml` recipes still parse correctly.
6. `rtk` prints a "no hook installed" banner (run `rtk init -g` for automatic wrapping) — output compression itself works (28B for `git log -n 3`).
7. Absent on this machine (substitutes verified instead): difft, htmlq, pup, rga, parallel, kubectl, docker, aws, pgrep, lsof (win32: `tasklist`/`netstat -ano`); npm recipe verified structurally (ELSPROBLEMS json emitted, 78% under baseline).

## Multi-hop chain measurements (0.2.1, 2026-12-16)

Chains from SKILL.md "Multi-hop combinations", realistic 50-file/30KB python fixture (plus toy-scale caveat: below ~1KB of input the fixed per-hop overhead loses — chains win when inputs are big):

| Chain | Baseline (full read) | Chain output | Cut |
|---|---|---|---|
| where-used + what-changed (`rg -l` → `git log` → `git diff -U1`) | 30,117B | 201B | 99.3% |
| biggest-code + what-it-does (`scc` sort → `ctags -x` → `sed -n`) | 30,117B | 125B | 99.6% |
| config-value + writer (`yq` slice → `rg -n key`) | 150B | 20B | 87% |
| dataset profile (`wc -c` → `duckdb SUMMARIZE` → `qsv frequency`) | 10,150B | 3,326B | 67% |
| CI-failure triage (`rg -m5` error class → `git log -S`) | 10,030B | 289B | 97% |

Session-memory chains (memory index → episodic search → session slice) route through harness MCP tools — not CLI-measurable here; recorded as routing, not a byte measurement.

## 0.2.2 tool-error recovery additions (2026-12-16)

New "Tool-error recovery" section in SKILL.md — loop-prevention rules (read-before-edit gates, old_string byte-verify + CRLF false-modified, size-refusal→ladder, identical-retry ban, scope-every-call). Anti-pattern/routing lines: no byte measurement applies; they prevent retry-loop and rediscovery-tax bloat, not slice output. The one recipe-level claim was measured on a temp fixture (Git Bash, win32, 2026-12-16):

| Check | Result |
|---|---|
| `sed -i 's/zzz/yyy/' f` no-match | exit 0, file untouched — silent no-op confirmed |
| `sd zzz yyy f` no-match | exit 0 — sd is NOT fail-loud either; read-back verify required for both |
| `sd beta BBB f` match | exit 0, applied (`alpha BBB`) — behavior correct, exit code still not a discriminator |
| narrow read-back (`rg -c 'new' f`) | exit codes cannot discriminate success from no-op; the bounded read-back is the only reliable gate |

0.2.2 also compressed existing SKILL.md lines (facts and recipes preserved) to stay under the 12,288B SKILL.md cap (verify.py pin, owner ruling 2026-12-15); repo and installed copies verified byte-identical (`cmp`).

## 0.2.3 ETL restructure + doc-generation recipe (2026-12-19)

SKILL.md restructured around the ETL perspective (extract/transform/load; zero model inference on the data; context is the expensive medium) with the data-science discipline promoted to a top section. All recipes preserved; prior measured cuts above stand. Compression pass landed SKILL.md at 12,279B ≤ 12,288B cap.

New "Doc generation from sources (out-of-context)" recipe measured on a real input (owner ruling 2026-12-15 gate), Git Bash win32, 2026-12-19: generator script (`gen.sh`: bash + `wc -c` + `jq`) read the 11 real register JSON tables (`humanizer/data/register/`, 66,005B source bytes) and emitted a 525B md coverage doc directly — source bytes entering model context: 0; only verification outputs (~250B) surfaced. Cross-checks passed: md row count == `fd` source-file count; TOTAL bytes row == `wc -c` over sources; spot key counts == direct `jq keys|length` (chat-conventions 4, taxonomy-coverage 10).

Correction found by the run: jq `.keys|length` (field access) silently returns 0 where `keys|length` (function) is meant — the count cross-check caught it on the first pass; in any doc generator, verify with an independent recount, never the same filter re-run.

## 0.2.4 extended-capability battery (2026-12-19)

Tier A/B audit recipes measured on real inputs (11 register JSON tables 66,005B; real research PDF `uxr-scratch/humanizer-papers/P89-zanotto-2025/paper.pdf`; repo git history; the 0.2.3 doc-gen output), Git Bash win32:

| Recipe | Real input | Out | Verdict |
|---|---|---|---|
| `duckdb read_json_auto('*.json', filename=true)` + SQL + markdown | 66,005B / 11 files | 832B (99%) | VERIFIED — one call replaces an 11-call bash+jq loop (supersedes the 0.2.3 doc-gen loop pattern) |
| `duckdb read_json_auto` totals one-liner | same | 54B | VERIFIED |
| `jq -s` slurp aggregate over 11 files | 66,005B | 4B | VERIFIED — one call vs 11 |
| `gh run watch <id> --exit-status` | live CI run 50588456573 | 74B final line | VERIFIED — ONE blocking call replaces ~10 poll-loop calls |
| `git log -L :func:file` function history | agents_insert.py `probe` | 439B | VERIFIED — one call |
| `git shortlog -sn --no-merges HEAD` | repo history | 22B | VERIFIED |
| `git diff --numstat` release diff | 494326c..855c3d0 | 973B | VERIFIED (proportional; churn at a glance) |
| `fd --format '{.name}'` row emission | register dir | 24B | VERIFIED — LOAD-leg emission without a loop |
| `qsv search` filtered rows | chat-conventions→CSV | 78B | VERIFIED |
| `qsv tojsonl` CSV→JSONL bridge | same | 6,721B | VERIFIED (proportional — format bridge, not a cut) |
| `mlr split -n 2 --prefix part` | same CSV | works | VERIFIED — fan-out to files; emits into CWD (cd first or clean up) |
| `ctags --output-format=json -R` | scripts dir | 2,241B | VERIFIED — jq-filterable map (`-J` shorthand invalid on this build) |
| `xargs --no-run-if-empty` | empty stdin | no exec | VERIFIED — guard against empty-input command fires |
| `pdftotext -layout` | real PDF pages 1-2 | 11,624B vs 9,468B plain | VERIFIED as fidelity (+23% bytes) — doc-gen table preservation ONLY, not a token cut |
| `rg --pre 'pdftotext {} -'` | real PDF | — | NOT AVAILABLE on win32: rg cannot resolve the pre-processor exe ("could not find executable in PATH"); PDF ladder stays |
| `pandoc -t csv` | md table | — | NOT AVAILABLE: pandoc has no CSV writer; md tables regenerate from source data via duckdb (0.2.3 law) |
| `gron --json` round-trip | scratch JSON | — | BROKEN on this build ("failed to form statements"); jq in-place CRUD stays |
| `scc --format csv-json` → `read_json_auto` | dir | — | NOT VERIFIED: format mismatch with duckdb JSON reader; `scc -f csv` (99%) stays |
| `pandoc docx -t json` | — | — | UNVERIFIED — no docx on machine |
| `rtk init -g` | — | — | NOT RUN — enablement flagged for a separate session (changes global config; needs its own before/after measurement) |

Session self-audit costs measured into the battery design: 3 CI poll loops (~10 calls) → `gh run watch` (1 call); 11-call bash+jq doc-gen loop → one `read_json_auto` call; chunked Writes below ~30 lines adopted after two full-Write corruptions.

Insert-variant notation battery (same run, presentation-only — no recipe claims, 0.2.2 precedent), 2026-12-19, content-matched fragments: prose 534B; dense arrows 572B (516B without backticks — backticks are a ~10% tax); S-expr 474B; markdown table 566B (rejected — pipe/alignment overhead); TSV positional **350B (-34%, winner)**; FEN/METAR-style codes 217B (rejected — legend-dependent); typed-separator hybrid on dense rows **350B = +-0%** (tricks only pay on clause collapse); logical symbols (logical symbols measured 122 chars but 143 bytes vs 135 ASCII — **+6% bytes, chars -9.6%**: multi-byte UTF-8 symbols lose to 1-byte ASCII operators and re-trigger the win32 hook decode-crash class — rejected). Shipped wave-final v2: TSV rows + 1-byte ASCII operators + no backticks + no legend + `;;` ABNF parity anchors stripped at emit; full 2,991B / compact 691B emitted (caps 3,072/1,024); parity audit in agents_insert.py --check wired into verify.py. Caps via `agents_insert.py --check`.

Notation candidates EVALUATED but not measured (analysis-only rejections, recorded 2026-12-19 to prevent retries): grammar-notation encodings (BNF/ABNF/PEG/regex) as payload — derivation-notation tax: `<non-terminal>` angle brackets multi-token, `::=` 3B vs our 1B `->`, legend/grammar definition must ship in context and never amortizes over 38 one-shot rules (same legend-tax class as the measured FEN rejection); ABNF survives only as the `;;` anchor comment style and a generator-side spec. TSV+S-expr hybrid (flat cols TSV, recursive trees S-expr, lazy parse) — payload has zero recursion (all rows flat key⇥name⇥content), so the S-expr column is pure overhead; battery-priced adjacent: S-expr content +35% vs TSV, lazy parsing buys nothing when a model reads the whole insert, escape rules unneeded (operators collide with no tab/newline). Line-merge (fewer lines, same info) — newline bytes ~1.4% of 2,991B, breaks the rows==anchors parity audit, typed-sep measured +-0% on merged dense rows. ASCII drawn graphs (box-drawing trees/DAGs) — multi-byte box chars = measured logical-symbols class (+6% bytes, hook-crash risk); pure-ASCII variant whitespace-bound (indent bytes per edge, ~2.4x TSV on a sample row); edge semantics already shipped as the 1B `->` operator inside rows. Escalation path if a future insert gains genuinely recursive/tree-shaped rows: TSV+S-expr hybrid, or a small ASCII DAG as an `[]` aside — each needs its own measured battery row first.
