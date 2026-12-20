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
