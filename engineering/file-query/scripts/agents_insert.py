#!/usr/bin/env python3
"""System-instructions insert tool for the file-query skill.

Probes the machine for the query-first CLI toolset, prints the matching
insert variant, and applies it to a CLAUDE.md / AGENTS.md style file.
Idempotent: a file already carrying the query-first heading is skipped.
Insert text is parsed from references/agents-insert.md (SSOT). Stdlib only.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

HEADING = "## File Access - query-first"
REF = Path(__file__).resolve().parents[1] / "references" / "agents-insert.md"
TOOLS = ["jq", "rg", "yq", "dasel", "mlr", "qsv", "duckdb", "mdq", "mq",
         "ast-grep", "difft", "fselect", "fd", "sd", "choose", "tldr", "jc", "scc"]
INSTALL = {
    "scoop": "scoop install yq dasel gron duckdb miller qsv mdq mq fselect fd sd choose ast-grep poppler mupdf universal-ctags tealdeer jc scc",
    "brew": "brew install yq dasel gron duckdb miller qsv mdq mq fselect fd sd choose poppler mupdf universal-ctags tealdeer jc scc",
    "cargo": "cargo install ast-grep-cli mdq",
}


def load_variants() -> dict[str, str]:
    """Parse the two ```markdown fences out of the reference doc."""
    text = REF.read_text(encoding="utf-8")
    blocks = re.findall(r"```markdown\n(.*?)```", text, re.DOTALL)
    if len(blocks) < 2:
        sys.exit(f"reference file malformed (need 2 fenced variants): {REF}")
    return {"full": blocks[0].rstrip() + "\n", "compact": blocks[1].rstrip() + "\n"}


def probe() -> dict[str, bool]:
    return {t: shutil.which(t) is not None for t in TOOLS}


def recommend(have: dict[str, bool]) -> str:
    advanced = ["yq", "dasel", "mlr", "qsv", "duckdb", "fselect", "mdq", "ast-grep"]
    return "full" if all(have[t] for t in advanced) else "compact"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="probe tools, recommend variant")
    ap.add_argument("--print", action="store_true", help="print the insert block")
    ap.add_argument("--apply", metavar="FILE", help="idempotent insert into FILE")
    ap.add_argument("--variant", choices=["full", "compact"], default=None)
    args = ap.parse_args()

    variants = load_variants()
    have = probe()
    variant = args.variant or recommend(have)

    if args.check:
        for t, ok in have.items():
            print(f"{'OK ' if ok else '-- '}{t}")
        missing = [t for t, ok in have.items() if not ok]
        print(f"variant: {variant}")
        if not have["yq"] or not have["ast-grep"] or not have["difft"]:
            print("no ast-grep/difft/yq -> tested substitutes: jq, mq, ctags (+ coreutils/rg)")
        print("missing -> install lines:")
        for line in INSTALL.values():
            print(f"  {line}")
        print(f"missing tools degrade to coreutils + rg; nothing here blocks use: {missing}")
        return

    if args.print:
        sys.stdout.write(variants[variant])
        return

    if args.apply:
        target = Path(args.apply)
        current = target.read_text(encoding="utf-8") if target.exists() else ""
        if HEADING in current:
            print(f"already present, no edit: {target}")
            return
        block = variants[variant]
        sep = "" if (not current or current.endswith("\n\n")) else ("\n" if current.endswith("\n") else "\n\n")
        target.write_text(current + sep + block, encoding="utf-8")
        after = target.read_text(encoding="utf-8")
        if after.count(HEADING) != 1 or len(after) <= len(current):
            sys.exit("write failed verification (heading missing or file unchanged)")
        print(f"inserted {variant} variant into {target} ({len(block)} bytes)")
        return

    ap.error("choose one of --check / --print / --apply FILE")


if __name__ == "__main__":
    main()
