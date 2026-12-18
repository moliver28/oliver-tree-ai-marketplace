#!/usr/bin/env python3
"""Authoring CLI for user-authored voice rules (issue #247, 1.19.0).

The /voice rule add flow runs ONE model pass that translates the user's
sentence into the structured rule JSON, prints the rule, asks y/N, and
saves through this tool. The tool itself is deterministic: validation,
the 32-rule board cap, the save-time cost guard (the rule's measured
scan cost on the 5 KB sample must stay inside the 3.0 ms per-rule
budget), and an atomic write to the user's rules.yaml. It spends zero
model tokens; enforcement at scan time is this module's sibling
hooks/user_rules.py reading the same file.

Usage:
    python3 learn/voice_rule.py --add '<rule-json>' [--source WORDS] [--confirm]
    python3 learn/voice_rule.py --list
    python3 learn/voice_rule.py --remove ID

The rule JSON fields: id, effect (require|avoid|rate_max), pattern
(regex, the daneel semantics), scope (line_item|sentence|paragraph|
document), level (block|advise), message (one line), max (integer >= 1,
required for rate_max), when (optional {profile, situation}), allowlist
(optional list; avoid/rate_max only).

Preview (no --confirm) validates, measures, prints the rule and the
cost line, and writes NOTHING. --confirm re-validates, re-measures, and
saves. Every rejection prints exactly one ``rejected: ...`` line and
exits 2 (fail-open for the flow: the authoring pass ends, the rules
file is unchanged). Exit codes: 0 = ok, 2 = usage or rejection.
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent       # learn/
_PLUGIN_DIR = _HERE.parent                    # <plugin>/
_HOOKS = _PLUGIN_DIR / "hooks"


def _load_sibling(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_tells = _load_sibling("voice_tells_rule_cli", _HOOKS / "voice_tells.py")
urules = _load_sibling("user_rules_rule_cli", _HOOKS / "user_rules.py")

LEARNED_DIR = _tells.learned_dir()            # the shared learned-state chain

_RULE_KEYS = ("id", "effect", "pattern", "scope", "level", "message",
              "max", "when", "allowlist")
_RECORD_KEYS = ("message", "effect", "pattern", "scope", "level", "max",
                "when", "allowlist", "cost_ms", "added", "source")


def _reject(msg):
    print(f"rejected: {msg}")
    return 2


def _yaml_or_reject():
    """The PyYAML module, or None after one rejected: line. The scan side
    treats the library as optional (fail-open, the daneel layer's
    posture); authoring needs it to read + write the rules file, so the
    refusal is honest and one line."""
    try:
        import yaml
        return yaml
    except ImportError:
        print("rejected: PyYAML is required for the rules file "
              "(install it: pip install pyyaml)")
        return None


def _read_doc():
    """The parsed rules doc, or None. A corrupt file refuses the write
    (fail-closed at authoring: the scan side fails open, the save side
    never destroys user data)."""
    yaml = _yaml_or_reject()
    if yaml is None:
        return None
    path = urules.rules_path(LEARNED_DIR)
    if not path.is_file():
        return {"rules": {}}
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"rejected: rules.yaml is unreadable ({e.__class__.__name__}); "
              "fix or remove it before changing rules")
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("rules"), dict):
        print("rejected: rules.yaml carries no rules map; fix or remove it "
              "before changing rules")
        return None
    return doc


def _write_doc(doc):
    yaml = _yaml_or_reject()
    if yaml is None:
        return False
    path = urules.rules_path(LEARNED_DIR)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True,
                                  default_flow_style=False),
                   encoding="utf-8")
    os.replace(tmp, path)
    return True


def cmd_add(args):
    try:
        rule = json.loads(args.add)
    except Exception as e:
        return _reject(f"the --add argument is not valid JSON ({e})")
    if not isinstance(rule, dict):
        return _reject("the --add argument must be a JSON object")
    unknown = [k for k in rule if k not in _RULE_KEYS]
    if unknown:
        return _reject(f"unknown rule key(s): {', '.join(sorted(unknown))}")
    rid = rule.get("id")
    normalized, err = urules.validate_rule(rid, rule)
    if err:
        return _reject(err)
    doc = _read_doc()
    if doc is None:
        return 2
    rules = doc["rules"]
    if rid in rules:
        return _reject(f"a rule named '{rid}' already exists")
    if len(rules) >= urules.MAX_RULES:
        return _reject(f"the rule board is full ({urules.MAX_RULES} of "
                       f"{urules.MAX_RULES}); remove one with "
                       "/voice rule remove <id>")
    cost_ms = urules.measure_rule_cost(normalized)
    if cost_ms > urules.COST_BUDGET_MS:
        return _reject(f"the rule costs {cost_ms:.1f} ms per scan on the "
                       f"{urules.SAMPLE_BYTES // 1024} KB sample (budget "
                       f"{urules.COST_BUDGET_MS:.1f} ms); tighten the pattern")
    record = {"message": normalized["message"], "effect": normalized["effect"],
              "pattern": rule["pattern"], "scope": normalized["scope"],
              "level": normalized["level"]}
    if normalized["max"] is not None:
        record["max"] = normalized["max"]
    if normalized["when"]:
        record["when"] = normalized["when"]
    if normalized["allowlist"]:
        record["allowlist"] = normalized["allowlist"]
    record["cost_ms"] = round(cost_ms, 3)
    record["added"] = datetime.datetime.now(datetime.timezone.utc) \
        .date().isoformat()
    if args.source:
        record["source"] = args.source.strip()
    when = normalized.get("when") or {}
    head = (f"rule {rid} [{record['level']}] effect={record['effect']} "
            f"scope={record['scope']}"
            + (f" max={record['max']}" if "max" in record else "")
            + (f" when(profile={when['profile']})" if "profile" in when else "")
            + (f" when(situation={when['situation']})" if "situation" in when else ""))
    print(head)
    print(f"pattern: {record['pattern']}")
    print(f"message: {record['message']}")
    print(f"cost {cost_ms:.2f} ms per scan on the 5 KB sample "
          f"(budget {urules.COST_BUDGET_MS:.1f} ms)")
    if not args.confirm:
        print("dry run: nothing saved; re-run with --confirm to save")
        return 0
    rules[rid] = record
    if not _write_doc(doc):
        return 2
    print(f"saved: {rid} (cost {cost_ms:.2f} ms per scan; "
          f"{len(rules)} rule{'s' if len(rules) != 1 else ''} on the board)")
    return 0


def cmd_list(_args):
    doc = _read_doc()
    if doc is None:
        return 2
    rules = doc["rules"]
    if not rules:
        print("no user rules")
        return 0
    for rid, rule in rules.items():
        # Privacy law: the user's own words only - id + source (or the
        # message when hand-added); never the compiled machinery.
        words = rule.get("source") or rule.get("message") or rid
        print(f"{rid}: {words}")
    return 0


def cmd_remove(args):
    if not args.remove:
        return _reject("--remove needs a rule id")
    doc = _read_doc()
    if doc is None:
        return 2
    rules = doc["rules"]
    if args.remove not in rules:
        return _reject(f"no rule named '{args.remove}'")
    del rules[args.remove]
    if not _write_doc(doc):
        return 2
    print(f"removed: {args.remove} ({len(rules)} rule"
          f"{'s' if len(rules) != 1 else ''} remain)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True, description=__doc__)
    ap.add_argument("--add", metavar="JSON", help="the structured rule (one JSON object)")
    ap.add_argument("--source", metavar="WORDS", default="",
                    help="the user's original sentence, stored for /voice rule list")
    ap.add_argument("--confirm", action="store_true",
                    help="write the rule (without the flag: preview only)")
    ap.add_argument("--list", action="store_true", help="list ids + the user's own words")
    ap.add_argument("--remove", metavar="ID", help="remove one rule by id")
    args = ap.parse_args(argv)
    chosen = [f for f, v in (("--add", args.add), ("--list", args.list),
                             ("--remove", args.remove)) if v]
    if len(chosen) != 1:
        print("usage: exactly one of --add JSON | --list | --remove ID")
        return 2
    if args.add:
        return cmd_add(args)
    if args.list:
        return cmd_list(args)
    return cmd_remove(args)


if __name__ == "__main__":
    sys.exit(main())
