#!/usr/bin/env python3
"""User-authored voice rules contract tests (issue #247, humanizer 1.19.0).

Run: python3 tests/humanizer/test_user_rules.py
Exit 0 = every contract gate green.

Sections:

A. The authoring contract (learn/voice_rule.py; add -> confirm -> save)
   1. Preview writes nothing: valid rule + no --confirm = the rule line,
      the cost line, the dry-run line, and NO rules.yaml.
   2. Confirm saves: --confirm writes rules.yaml (schema fields + the
      recorded cost_ms + the source words), prints the saved line.
   3. A duplicate id is rejected with one line (exit 2).
   4. Invalid rules are rejected with one line each (exit 2, nothing
      written): bad effect, bad scope, bad level, non-compiling pattern,
      empty message, two-line message, rate_max without max, rate_max
      max 0, require + allowlist, unknown key, non-JSON --add.
   5. The 32-rule board cap: rule #33 is rejected with the board-full
      line.
   6. The cost guard: a catastrophic pattern is measured inside the 2 s
      window and rejected with the one ms/budget line; a cheap rule
      records a sub-budget cost_ms.
   7. --list shows id + the user's own words only (never the pattern or
      the machinery); empty board = one plain line.
   8. --remove removes; an unknown id is rejected with one line.
   9. A corrupt rules.yaml refuses the write (fail-closed at authoring).
  10. Usage: zero or several commands = exit 2.

B. Enforcement (hooks/gate.py + hooks/user_rules.py)
   1. No rules file: the gate rows carry no user keys - the no-rules
      fail JSON key set is the pre-1.19.0 set; an empty rules map reads
      byte-identical to no file at all.
   2. require-pass: every unit matching contributes no finding; the pass
      row carries tokens_to_model 0 (the zero-per-scan-token proof).
   3. require-miss: one block line (count + named unit), family_counts
      "user rule", hit_count 1, exit 4, and the rules.yaml digest rides
      the instrument stamp (a rule change voids the paired improvement
      report).
   4. avoid: one finding with the near context, exit 4.
   5. rate_max: a breach is one finding; under max, no finding.
   6. line_item scope + when.profile=resume: fires under --profile
      resume, silent without the flag.
   7. when.situation=chat: fires on --surface chat --situation chat,
      silent on the public surface.
   8. advise never gates: exit 0 status pass, the additive
      user_rules_advise rows present, no instruction.
   9. Bad-rule fail-open: a broken pattern next to a good rule = the
      good rule still fires, the broken one is skipped with a logged
      user_rule_skip event, the gate never crashes.
  10. The five-line cap: seven matching avoid rules = five block lines
      plus exactly one "+2 more (see /voice rule list)" overflow line.
  11. Skip mode counts user findings honestly (status skip, no
      instruction, hit_count includes the user rule).
  12. File exceptions can suppress the user-rule family ("user rule" is
      a registered family: no config error), and a fail whose every
      finding is suppressed reads as the visible suppressed pass.
  13. Determinism: the same run twice = byte-identical stdout.
  14. Precedence, adapter level: HUMANIZER_HOOKS=off / the OFF file stop
      everything incl. user rules (silent, ledger untouched); mute lets
      the scan run and the ledger record while a user-rule deny becomes
      a bare allow. The env key itself is adapter-level: a direct gate
      call with HUMANIZER_HOOKS=off still fails on a firing rule.

C. Shape laws
   1. hooks/user_rules.py and learn/voice_rule.py are stdlib-only at
      module level (PyYAML lazy-imports only inside functions, so the
      -I contract-suite posture keeps the layer importable).
   2. No rules.yaml anywhere in the repository tree (the rules file is
      user data; it never ships, never commits).

D. Doc pins
   1. HOOKS.md carries the user-rules section (storage, effects, the
      five-line cap, the overflow line, the 32-rule cap, the 3.0 ms
      cost budget, fail-open, precedence).
   2. commands/voice.md carries /voice rule add|list|remove: ONE
      authoring model pass, the y/N confirm, the zero-per-scan law.
   3. SKILL.md carries the /voice rule surface bullet at 1.19.0.
   4. plugin.yaml lists learn/voice_rule.py and carries version 1.19.0.
   5. README.md and CHANGELOG.md name the feature at 1.19.0.

Spawn posture: the gate and the authoring CLI run WITHOUT -I here, on
purpose - PyYAML installs into the user site-packages, which -I hides,
and the rules layer (like the daneel layer) reads YAML through the lazy
PyYAML import. The suite file itself stays stdlib-only so verify.py can
run it under -I unchanged.
"""
import ast
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/
GATE = PLUGIN_DIR / "hooks" / "gate.py"
URULES = PLUGIN_DIR / "hooks" / "user_rules.py"
CLI = PLUGIN_DIR / "learn" / "voice_rule.py"
ADAPTER = PLUGIN_DIR / "hooks" / "claude_code_adapter.py"
HOOKS_MD = PLUGIN_DIR / "hooks" / "HOOKS.md"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
README = REPO_ROOT / "README.md"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def eol(text):
    return text.replace("\r\n", "\n")


def env_for(learned, extra=None):
    e = {k: v for k, v in os.environ.items()
         if k not in ("VOICE_LEARNED_DIR", "VOICE_GATE_LOG",
                      "VOICE_GATE_MODE", "VOICE_GATE_EXCEPTIONS",
                      "HUMANIZER_HOOKS", "DANEEL_RULES_YAML",
                      "CLAUDE_PLUGIN_DATA", "VOICE_RULES_STATE")}
    e["VOICE_LEARNED_DIR"] = str(learned)
    e["VOICE_GATE_LOG"] = str(learned / "gate-events.log")
    e.update(extra or {})
    return e


def run_gate(args, text, learned, extra_env=None):
    return subprocess.run([sys.executable, str(GATE)] + args,
                          input=text, capture_output=True, text=True,
                          env=env_for(learned, extra_env), timeout=60)


def run_cli(args, learned, extra_env=None, timeout=90):
    return subprocess.run([sys.executable, str(CLI)] + args,
                          capture_output=True, text=True,
                          env=env_for(learned, extra_env), timeout=timeout)


def write_rules(learned, body):
    learned = pathlib.Path(learned)
    learned.mkdir(parents=True, exist_ok=True)
    p = learned / "rules.yaml"
    p.write_text(body, encoding="utf-8")
    return p


def user_lines(row):
    """The user-rule lines of a fail JSON's instruction (the '- ' lines
    whose text names the user rules family)."""
    return [l for l in row.get("instruction", "").splitlines()
            if l.startswith("- user rule") or l.startswith("- user rules")]


RULE_JSON = ('{"id":"power-verb","effect":"require","pattern":'
             '"^(?:Led|Built|Drove|Drafted)\\\\b","scope":"line_item",'
             '"level":"block","message":"start every line item with a '
             'power verb","when":{"profile":"resume"}}')

REQUIRE_RULE = """rules:
  power-verb:
    message: start every line item with a power verb
    effect: require
    pattern: '^(?:Led|Built|Drove|Drafted)\\b'
    scope: line_item
    level: block
    when:
      profile: resume
    cost_ms: 0.01
    added: '2026-12-17'
    source: a power verb to start every line item in a resume
"""

AVOID_RULE = """rules:
  no-utilize:
    message: avoid the word utilize
    effect: avoid
    pattern: utilize
    scope: document
    level: block
    cost_ms: 0.01
    added: '2026-12-17'
"""

RATE_RULE = """rules:
  amazing-cap:
    message: at most one amazing per paragraph
    effect: rate_max
    pattern: amazing
    scope: paragraph
    level: block
    max: 1
    cost_ms: 0.01
    added: '2026-12-17'
"""

ADVISE_RULE = """rules:
  soft-thing:
    message: name the concrete thing instead of qqxyz
    effect: avoid
    pattern: qqxyz
    scope: document
    level: advise
    cost_ms: 0.01
    added: '2026-12-17'
"""

# the resume bullets: clean text under --profile resume, the only finding
# being the user rule's own line
MISS_TEXT = "- Led the study\n- Was responsible for the deck\n"
PASS_TEXT = "- Led the study\n- Built the deck\n"
AVOID_TEXT = "Please utilize the dashboard for the rollout."
RATE_TEXT = ("The rollout was amazing for the team. The plan reads amazing "
             "again in the summary.")
RATE_OK_TEXT = "The rollout was amazing for the team and the plan held."
ADVISE_TEXT = "The report covers qqxyz and the numbers held."
CHAT_TEXT = "The qqxyz rides along with the plan."


# ---------------------------------------------------------------- A ----

def section_a(tmp):
    print("-- A. authoring contract (add -> confirm -> save)")
    learned = tmp / "learned-a"
    r = run_cli(["--add", RULE_JSON, "--source",
                 "a power verb to start every line item in a resume"],
                learned)
    ck(r.returncode == 0 and "dry run: nothing saved" in r.stdout,
       "A1 preview: dry-run line, exit 0", f"rc={r.returncode} {r.stdout[:200]}")
    ck("cost" in r.stdout and "budget 3.0 ms" in r.stdout,
       "A1 preview: the cost line names the measured ms + budget",
       r.stdout[:200])
    ck(not (learned / "rules.yaml").is_file(),
       "A1 preview: nothing written")

    r2 = run_cli(["--add", RULE_JSON, "--source",
                  "a power verb to start every line item in a resume",
                  "--confirm"], learned)
    ck(r2.returncode == 0 and "saved: power-verb" in r2.stdout,
       "A2 confirm: saved line, exit 0", f"rc={r2.returncode} {r2.stdout[:200]}")
    body = (learned / "rules.yaml").read_text(encoding="utf-8")
    for needle in ("effect: require", "scope: line_item", "level: block",
                   "when:", "profile: resume", "cost_ms:", "added:",
                   "source: a power verb to start every line item",
                   "pattern:"):
        ck(needle in body, f"A2 confirm: rules.yaml carries {needle!r}")

    r3 = run_cli(["--add", RULE_JSON, "--confirm"], learned)
    ck(r3.returncode == 2 and "already exists" in r3.stdout,
       "A3 duplicate id rejected with one line", f"rc={r3.returncode}")

    bad_cases = [
        ("bad effect", '{"id":"x","effect":"enforce","pattern":"a","scope":'
         '"document","level":"block","message":"m"}', "effect must be"),
        ("bad scope", '{"id":"x","effect":"avoid","pattern":"a","scope":'
         '"line","level":"block","message":"m"}', "scope must be"),
        ("bad level", '{"id":"x","effect":"avoid","pattern":"a","scope":'
         '"document","level":"gate","message":"m"}', "level must be"),
        ("non-compiling pattern", '{"id":"x","effect":"avoid","pattern":'
         '"(unclosed","scope":"document","level":"block","message":"m"}',
         "does not compile"),
        ("empty message", '{"id":"x","effect":"avoid","pattern":"a",'
         '"scope":"document","level":"block","message":"  "}', "message"),
        ("two-line message", '{"id":"x","effect":"avoid","pattern":"a",'
         '"scope":"document","level":"block","message":"one\\ntwo"}',
         "message"),
        ("rate_max without max", '{"id":"x","effect":"rate_max",'
         '"pattern":"a","scope":"paragraph","level":"block","message":"m"}',
         "rate_max needs an integer max"),
        ("rate_max max 0", '{"id":"x","effect":"rate_max","pattern":"a",'
         '"scope":"paragraph","level":"block","message":"m","max":0}',
         "max >= 1"),
        ("require + allowlist", '{"id":"x","effect":"require",'
         '"pattern":"a","scope":"document","level":"block","message":"m",'
         '"allowlist":["a"]}', "allowlist applies to avoid and rate_max"),
        ("unknown key", '{"id":"x","effect":"avoid","pattern":"a",'
         '"scope":"document","level":"block","message":"m","priority":1}',
         "unknown rule key"),
        ("when key", '{"id":"x","effect":"avoid","pattern":"a","scope":'
         '"document","level":"block","message":"m","when":{"domain":"x"}}',
         "when keys are profile and situation"),
    ]
    ok_all = True
    detail = ""
    for name, payload, needle in bad_cases:
        rb = run_cli(["--add", payload, "--confirm"], learned)
        if rb.returncode != 2 or "rejected:" not in rb.stdout \
                or needle not in rb.stdout:
            ok_all = False
            detail = f"{name}: rc={rb.returncode} {rb.stdout[:120]}"
            break
    ck(ok_all, "A4 eleven invalid rules rejected with one line each", detail)
    ck((learned / "rules.yaml").read_text(encoding="utf-8").count("  x:")
       == 0, "A4 rejections wrote nothing")
    rb = run_cli(["--add", "not json", "--confirm"], learned)
    ck(rb.returncode == 2 and "not valid JSON" in rb.stdout,
       "A4 non-JSON --add rejected")

    n_rules = 32
    cap_body = "rules:\n" + "".join(
        f"  r{i:03d}:\n    message: avoid filler {i}\n    effect: avoid\n"
        f"    pattern: zzz{i}\n    scope: document\n    level: block\n"
        for i in range(n_rules))
    cap_learned = tmp / "learned-cap"
    write_rules(cap_learned, cap_body)
    rc = run_cli(["--add", '{"id":"one-more","effect":"avoid","pattern":'
                 '"zzzz","scope":"document","level":"block",'
                 '"message":"m"}', "--confirm"], cap_learned)
    ck(rc.returncode == 2 and "board is full (32 of 32)" in rc.stdout,
       "A5 rule #33 rejected with the board-full line",
       f"rc={rc.returncode} {rc.stdout[:200]}")

    guard_learned = tmp / "learned-guard"
    rg = run_cli(["--add", '{"id":"catastrophic","effect":"avoid",'
                 '"pattern":"(?:.*){500}z","scope":"document",'
                 '"level":"block","message":"pathological"}', "--confirm"],
                 guard_learned, timeout=90)
    ck(rg.returncode == 2 and "rejected: the rule costs" in rg.stdout
       and "tighten the pattern" in rg.stdout,
       "A6 catastrophic pattern rejected with the cost line",
       f"rc={rg.returncode} {rg.stdout[:200]}")
    ck(not (guard_learned / "rules.yaml").is_file(),
       "A6 rejection wrote nothing")
    r_ok = run_cli(["--add", '{"id":"cheap","effect":"avoid",'
                   '"pattern":"utilize","scope":"document","level":"block",'
                   '"message":"avoid utilize"}', "--confirm"], guard_learned)
    body = (guard_learned / "rules.yaml").read_text(encoding="utf-8")
    ck(r_ok.returncode == 0 and "cost_ms:" in body,
       "A6 cheap rule records cost_ms at save", f"rc={r_ok.returncode}")

    rl = run_cli(["--list"], learned)
    listed = rl.stdout.strip()
    ck(rl.returncode == 0 and listed.startswith("power-verb: a power verb"),
       "A7 list shows id + the user's own words", repr(listed[:120]))
    ck("pattern" not in listed and "require" not in listed,
       "A7 list carries no rule machinery", repr(listed[:200]))
    rle = run_cli(["--list"], tmp / "learned-empty-list")
    ck(rle.returncode == 0 and rle.stdout.strip() == "no user rules",
       "A7 empty board reads one plain line")

    rr = run_cli(["--remove", "power-verb"], learned)
    ck(rr.returncode == 0 and "removed: power-verb" in rr.stdout,
       "A8 remove prints the removed line")
    rrx = run_cli(["--remove", "power-verb"], learned)
    ck(rrx.returncode == 2 and "no rule named" in rrx.stdout,
       "A8 unknown id rejected with one line")

    corrupt = tmp / "learned-corrupt"
    corrupt.mkdir(parents=True, exist_ok=True)
    (corrupt / "rules.yaml").write_text("rules: [oops\n", encoding="utf-8")
    rc2 = run_cli(["--add", '{"id":"x","effect":"avoid","pattern":"a",'
                  '"scope":"document","level":"block","message":"m"}',
                  "--confirm"], corrupt)
    ck(rc2.returncode == 2 and "unreadable" in rc2.stdout,
       "A9 corrupt rules.yaml refuses the write (fail-closed)",
       f"rc={rc2.returncode} {rc2.stdout[:150]}")

    r0 = run_cli([], learned)
    ck(r0.returncode == 2 and "usage" in (r0.stdout + r0.stderr).lower(),
       "A10 zero commands = usage exit 2")
    r2c = run_cli(["--list", "--remove", "x"], learned)
    ck(r2c.returncode == 2, "A10 two commands = usage exit 2")


# ---------------------------------------------------------------- B ----

def section_b(tmp):
    print("-- B. enforcement (gate + user_rules)")
    clean_learned = tmp / "learned-b-norules"
    r = run_gate(["--surface", "public"], MISS_TEXT, clean_learned)
    ck(r.returncode == 0 and "user_rules_advise" not in r.stdout,
       "B1 no rules file: clean pass carries no user keys")
    telling = ("This journey was not just about the tool; it was about the "
               "seamless experience. We should utilize this.")
    r_fail = run_gate(["--surface", "public"], telling, clean_learned)
    row = json.loads(r_fail.stdout)
    expected_keys = {"status", "surface", "hit_count", "reported",
                     "instruction_char_budget", "instruction", "instrument",
                     "words", "family_counts", "measures", "findings"}
    ck(set(row.keys()) == expected_keys,
       "B1 no-rules fail JSON keeps the pre-1.19.0 key set",
       f"got {sorted(row.keys())}")

    empty_learned = tmp / "learned-b-empty"
    write_rules(empty_learned, "rules: {}\n")
    r_empty = run_gate(["--surface", "public"], telling, empty_learned)
    if r_empty.returncode == r_fail.returncode:
        e_row, f_row = json.loads(r_empty.stdout), json.loads(r_fail.stdout)
        dig_e = e_row.get("instrument", {}).pop("learned_digests", None)
        dig_f = f_row.get("instrument", {}).pop("learned_digests", None)
        dig_e = dig_e if isinstance(dig_e, dict) else {}
        dig_f = dig_f if isinstance(dig_f, dict) else {}
        ck(e_row == f_row and set(dig_e) - set(dig_f) == {"rules.yaml"},
           "B1 empty rules map: the only delta is the rules.yaml digest",
           f"rows equal={e_row == f_row} digests e={list(dig_e)} "
           f"f={list(dig_f)}")
    else:
        ck(False, "B1 empty rules map: the only delta is the rules.yaml digest",
           f"rc {r_empty.returncode} vs {r_fail.returncode}")

    learned = tmp / "learned-b-require"
    write_rules(learned, REQUIRE_RULE)
    r_pass = run_gate(["--surface", "public", "--profile", "resume"],
                      PASS_TEXT, learned)
    ck(r_pass.returncode == 0, "B2 require-pass: exit 0")
    pass_row = json.loads(r_pass.stdout)
    ck(pass_row.get("tokens_to_model") == 0,
       "B2 require-pass: tokens_to_model 0 (zero per-scan tokens)")
    ck("user rule" not in r_pass.stdout,
       "B2 require-pass: no user finding lines")

    r_miss = run_gate(["--surface", "public", "--profile", "resume"],
                      MISS_TEXT, learned)
    ck(r_miss.returncode == 4, "B3 require-miss: exit 4")
    miss_row = json.loads(r_miss.stdout)
    ulines = user_lines(miss_row)
    ck(len(ulines) == 1 and "1 of 2 line items missing" in ulines[0]
       and "Was responsible for the deck" in ulines[0],
       "B3 require-miss: one block line (count + named unit)",
       repr(ulines))
    ck(miss_row.get("family_counts", {}).get("user rule") == 1,
       "B3 require-miss: family user rule count 1",
       repr(miss_row.get("family_counts")))
    ck(miss_row.get("hit_count") == 1, "B3 require-miss: hit_count 1")
    ck("rules.yaml" in miss_row.get("instrument", {}).get("learned_digests", {}),
       "B3 the rules.yaml digest rides the instrument stamp")

    a_learned = tmp / "learned-b-avoid"
    write_rules(a_learned, AVOID_RULE)
    r_av = run_gate(["--surface", "public"], AVOID_TEXT, a_learned)
    ck(r_av.returncode == 4, "B4 avoid: exit 4")
    av_row = json.loads(r_av.stdout)
    alines = user_lines(av_row)
    ck(len(alines) == 1 and "(near:" in alines[0]
       and "avoid the word utilize" in alines[0],
       "B4 avoid: one finding with the near context", repr(alines))

    r_learned = tmp / "learned-b-rate"
    write_rules(r_learned, RATE_RULE)
    r_br = run_gate(["--surface", "public"], RATE_TEXT, r_learned)
    br_row = json.loads(r_br.stdout) if r_br.returncode == 4 else {}
    blines = user_lines(br_row)
    ck(r_br.returncode == 4 and len(blines) == 1
       and "2 in one paragraph, max 1" in blines[0],
       "B5 rate_max breach: one finding naming count + max", repr(blines))
    r_okr = run_gate(["--surface", "public"], RATE_OK_TEXT, r_learned)
    ok_row = json.loads(r_okr.stdout)
    ck(r_okr.returncode == 0
       and "user rule" not in json.dumps(ok_row),
       "B5 under max: no user finding")

    r_fire = run_gate(["--surface", "public", "--profile", "resume"],
                      MISS_TEXT, learned)
    r_quiet = run_gate(["--surface", "public"], MISS_TEXT, learned)
    ck(r_fire.returncode == 4 and r_quiet.returncode == 0,
       "B6 when.profile=resume fires only under --profile resume",
       f"fire={r_fire.returncode} quiet={r_quiet.returncode}")

    c_learned = tmp / "learned-b-chat"
    write_rules(c_learned, """rules:
  chat-only:
    message: avoid qqxyz in chat
    effect: avoid
    pattern: qqxyz
    scope: document
    level: block
    when:
      situation: chat
    cost_ms: 0.01
    added: '2026-12-17'
""")
    r_chat = run_gate(["--surface", "chat", "--situation", "chat"],
                      CHAT_TEXT, c_learned)
    r_pub = run_gate(["--surface", "public"], CHAT_TEXT, c_learned)
    ck(r_chat.returncode == 4 and r_pub.returncode == 0,
       "B7 when.situation=chat fires on the chat scan, silent on public",
       f"chat={r_chat.returncode} pub={r_pub.returncode}")

    adv_learned = tmp / "learned-b-advise"
    write_rules(adv_learned, ADVISE_RULE)
    r_adv = run_gate(["--surface", "public"], ADVISE_TEXT, adv_learned)
    adv_row = json.loads(r_adv.stdout) if r_adv.returncode == 0 else {}
    ck(r_adv.returncode == 0 and adv_row.get("status") == "pass",
       "B8 advise never gates: exit 0 status pass")
    ck(isinstance(adv_row.get("user_rules_advise"), list)
       and len(adv_row["user_rules_advise"]) == 1
       and "qqxyz" in adv_row["user_rules_advise"][0],
       "B8 advise rows ride user_rules_advise", repr(adv_row.get("user_rules_advise")))
    ck("instruction" not in adv_row,
       "B8 advise never enters an instruction")

    mixed = """rules:
  broken:
    message: broken
    effect: avoid
    pattern: '(unclosed'
    scope: document
    level: block
  good:
    message: avoid qqxyz
    effect: avoid
    pattern: qqxyz
    scope: document
    level: block
"""
    mx_learned = tmp / "learned-b-failopen"
    write_rules(mx_learned, mixed)
    r_mx = run_gate(["--surface", "public"], ADVISE_TEXT, mx_learned)
    mx_row = json.loads(r_mx.stdout) if r_mx.returncode == 4 else {}
    mxlines = user_lines(mx_row)
    ck(r_mx.returncode == 4 and len(mxlines) == 1
       and "good" not in mxlines[0] and "avoid qqxyz" in mxlines[0],
       "B9 broken rule skipped, good rule still fires, no crash",
       repr(mxlines))
    log_path = mx_learned / "gate-events.log"
    log_txt = log_path.read_text(encoding="utf-8") if log_path.is_file() else ""
    ck("user_rule_skip" in log_txt and "does not compile" in log_txt,
       "B9 the skip is logged as a user_rule_skip event")

    over_body = "rules:\n" + "".join(
        f"  ov{i}:\n    message: avoid filler line {i}\n    effect: avoid\n"
        f"    pattern: qqxyz\n    scope: document\n    level: block\n"
        for i in range(7))
    ov_learned = tmp / "learned-b-overflow"
    write_rules(ov_learned, over_body)
    r_ov = run_gate(["--surface", "public"], ADVISE_TEXT, ov_learned)
    ov_row = json.loads(r_ov.stdout) if r_ov.returncode == 4 else {}
    ovlines = user_lines(ov_row)
    overflow = [l for l in ovlines if l.startswith("- user rules: +2 more")]
    ck(r_ov.returncode == 4 and len(ovlines) == 6 and len(overflow) == 1
       and "(see /voice rule list)" in overflow[0]
       and sum(1 for l in ovlines if l.startswith("- user rule:")) == 5,
       "B10 seven rules = five named lines + one +2 more overflow line",
       repr(ovlines))

    sk_learned = tmp / "learned-b-skip"
    write_rules(sk_learned, AVOID_RULE)
    r_sk = run_gate(["--surface", "public"], AVOID_TEXT, sk_learned,
                    {"VOICE_GATE_MODE": "skip"})
    sk_row = json.loads(r_sk.stdout) if r_sk.returncode == 0 else {}
    ck(r_sk.returncode == 0 and sk_row.get("status") == "skip"
       and sk_row.get("hit_count", 0) >= 1 and "instruction" not in sk_row,
       "B11 skip counts user findings honestly",
       repr(r_sk.stdout[:200]))

    ex_learned = tmp / "learned-b-exc"
    ex_note = ex_learned / "note.md"
    ex_note.parent.mkdir(parents=True, exist_ok=True)
    ex_note.write_text(AVOID_TEXT, encoding="utf-8")
    write_rules(ex_learned, AVOID_RULE)
    exc_file = ex_learned / "exc.json"
    exc_file.write_text(json.dumps({"user rule": ["**/note.md"]}),
                        encoding="utf-8")
    r_exc = run_gate(["--surface", "public", "--file", str(ex_note)],
                     AVOID_TEXT, ex_learned,
                     {"VOICE_GATE_EXCEPTIONS": str(exc_file)})
    exc_row = json.loads(r_exc.stdout) if r_exc.returncode in (0, 4) else {}
    ck(r_exc.returncode == 0 and exc_row.get("status") == "pass"
       and exc_row.get("suppressed_count") == 1,
       "B12 the user rule family is suppressible via file exceptions",
       repr(r_exc.stdout[:220]))

    r_d1 = run_gate(["--surface", "public"], AVOID_TEXT, a_learned)
    r_d2 = run_gate(["--surface", "public"], AVOID_TEXT, a_learned)
    ck(r_d1.stdout == r_d2.stdout and r_d1.returncode == r_d2.returncode,
       "B13 determinism: byte-identical runs")

    # adapter-level precedence (the #244 semantics over user rules)
    data = tmp / "adapter-data"
    data.mkdir(parents=True, exist_ok=True)
    ad_learned = tmp / "learned-b-adapter"
    write_rules(ad_learned, AVOID_RULE)
    ADAPTER_TEXT = "Fresh update. We should utilize the dashboard fully today."
    ledger = ad_learned / "deliveries.log"

    def ledger_lines():
        return (len(ledger.read_text(encoding="utf-8").splitlines())
                if ledger.is_file() else 0)

    def adapter_spawn(hook_env, text, fresh=True):
        if fresh:
            for f in data.glob("*.json"):
                f.unlink()
        e = env_for(ad_learned, {"CLAUDE_PLUGIN_DATA": str(data)})
        e.update(hook_env or {})
        return subprocess.run([sys.executable, str(ADAPTER)],
                              input=json.dumps({
                                  "hook_event_name": "PreToolUse",
                                  "tool_name": "mcp__x__notion-update-page",
                                  "tool_input": {"content": text}}),
                              capture_output=True, text=True, env=e,
                              timeout=60)

    def verdict(out):
        out = out.strip()
        if not out:
            return "silent"
        h = json.loads(out)
        s = h.get("hookSpecificOutput", {})
        return s.get("permissionDecision") or h.get("decision", "?")

    r_deny = adapter_spawn({}, ADAPTER_TEXT)
    ck(verdict(r_deny.stdout) == "deny",
       "B14 a firing user rule denies through the adapter",
       repr(r_deny.stdout[:160]))
    n0 = ledger_lines()
    r_mute = adapter_spawn({"HUMANIZER_HOOKS": "mute"}, ADAPTER_TEXT)
    ledger_grew = ledger_lines() == n0 + 1
    ck(verdict(r_mute.stdout) == "allow" and ledger_grew,
       "B14 mute: a user-rule deny becomes a bare allow, ledger records",
       f"verdict={verdict(r_mute.stdout)} ledger+1={ledger_grew}")
    n1 = ledger_lines()
    (data / "OFF").write_text("", encoding="utf-8")
    r_off = adapter_spawn({"HUMANIZER_HOOKS": "mute"}, ADAPTER_TEXT,
                          fresh=False)
    (data / "OFF").unlink()
    ck(verdict(r_off.stdout) == "silent" and ledger_lines() == n1,
       "B14 OFF stops everything incl. user rules (ledger untouched)",
       f"verdict={verdict(r_off.stdout)} ledger={ledger_lines()} n={n1}")
    r_env = run_gate(["--surface", "public"], AVOID_TEXT, a_learned,
                     {"HUMANIZER_HOOKS": "off"})
    ck(r_env.returncode == 4,
       "B14 HUMANIZER_HOOKS is adapter-level: the bare gate still scans")


# ---------------------------------------------------------------- C ----

def section_c():
    print("-- C. shape laws")
    for rel in ("hooks/user_rules.py", "learn/voice_rule.py"):
        path = PLUGIN_DIR / rel
        tree = ast.parse(eol(path.read_text(encoding="utf-8")))
        bad = []
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) \
                    else [node.module or ""]
                for n in names:
                    if n.split(".")[0] not in ("__future__", "json", "os",
                                               "re", "sys", "time",
                                               "argparse", "ast",
                                               "datetime", "hashlib",
                                               "importlib", "pathlib",
                                               "subprocess"):
                        bad.append(f"{rel}: module-level import {n}")
        ck(not bad, f"C1 {rel} is stdlib-only at module level (yaml lazy)",
           "; ".join(bad))
    strays = [str(p) for p in REPO_ROOT.rglob("rules.yaml")]
    ck(not strays, "C2 no rules.yaml anywhere in the repository tree",
       str(strays[:5]))


# ---------------------------------------------------------------- D ----

def section_d():
    print("-- D. doc pins")
    hooks = eol(HOOKS_MD.read_text(encoding="utf-8")) \
        if HOOKS_MD.is_file() else ""
    for needle in ("## User-authored voice rules", "zero per-scan",
                   "+N more (see /voice rule list)", "32", "3.0 ms",
                   "fail-open", "HUMANIZER_HOOKS=off"):
        ck(needle in hooks, f"D1 HOOKS.md carries {needle!r}")
    voice = eol(VOICE_MD.read_text(encoding="utf-8")) \
        if VOICE_MD.is_file() else ""
    for needle in ("/voice rule add", "/voice rule list", "/voice rule remove",
                   "ONE model pass", "y/N", "--confirm", "zero per-scan"):
        ck(needle in voice, f"D2 voice.md carries {needle!r}")
    skill = eol(SKILL_MD.read_text(encoding="utf-8")) \
        if SKILL_MD.is_file() else ""
    ck("/voice rule" in skill and "version: 1.24.0" in skill,
       "D3 SKILL.md carries the /voice rule bullet at 1.24.0")
    py = eol(PLUGIN_YAML.read_text(encoding="utf-8")) \
        if PLUGIN_YAML.is_file() else ""
    ck("learn/voice_rule.py" in py and "version: 1.24.0" in py,
       "D4 plugin.yaml lists the authoring CLI at 1.24.0")
    readme = eol(README.read_text(encoding="utf-8")) if README.is_file() else ""
    ck("/voice rule" in readme, "D5 README plugin row names /voice rule")
    chlog = eol(CHANGELOG.read_text(encoding="utf-8")) \
        if CHANGELOG.is_file() else ""
    ck("[1.19.0]" in chlog and "user" in chlog.lower(),
       "D5 CHANGELOG carries the 1.19.0 entry")


def main():
    with tempfile.TemporaryDirectory(
            prefix="user-rules-contract-") as td:
        tmp = pathlib.Path(td)
        section_a(tmp)
        section_b(tmp)
    section_c()
    section_d()
    print(f"\nuser rules contract: {len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
