#!/usr/bin/env python3
"""Linguist advisory rows contract tests (issue #249, 1.20.0).

Run: python3 tests/humanizer/test_linguist_advisory.py
Exit 0 = every contract gate green.

Sections:

A. Band fire/hold per measure (synthetic drafts): each of the eight rows
   fires on a crafted firing text (the row's concept name leads the line)
   and holds on its crafted hold text (no row with that concept).
B. Floors: rhythm under 8 sentences, monotony under 3 openers, rate
   measures under 50 words, tricolon under 30 words - below floor = no row.
C. Direction: rhythm fires BELOW its band (varied lengths hold); of-rate
   and hedge rate fire ABOVE (low rates hold).
D. Band law: learned per-situation bands supersede the embedded constants;
   the coordinator row answers to a learned per-situation band ONLY (never
   the pooled constant, never a bare band).
E. Advisory-never-gates: a text that fires advisory rows but no register
   hit exits 0 with status pass, carries the rows, and carries no
   instruction and no findings; a text firing nothing carries no
   advisory_measures key at all (byte-identity).
F. Timing pins: every measure's own slice stays under 2 ms on a 5 KB
   sample (min of 60 reps, the bench discipline) and the whole block stays
   inside the 20 ms advisory budget.
G. Union law surfaced: the module documents it and the two opener rows
   fire independently (either band breach alone yields its own row).
"""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from time import perf_counter

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GATE = ROOT / "humanizer" / "hooks" / "gate.py"

spec = importlib.util.spec_from_file_location("gm_ling", ROOT / "humanizer" / "hooks" / "gate_measures.py")
gm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gm)

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)


def rows_for(text, situation="public", bands=None):
    return gm.linguist_scan(text=text, bands=bands or {}, situation=situation)


def has_row(rows, prefix):
    return any(r.startswith(prefix) for r in rows)


# ---- A. band fire/hold per measure ----------------------------------------
POINTER_FIRE = ("This approach works well. It scales with demand. There is a catch though. "
                "This approach works well. It scales with demand. There is a catch though. "
                "This approach works well. It scales with demand. There is a catch.")
POINTER_HOLD = "The team shipped the slice on Thursday. Two customers wrote in about billing. We fixed the retry bug by Friday."
check("A pointer openers fire (rate above 33.3 with a 3+ run)",
      has_row(rows_for(POINTER_FIRE), "Pointer openers:"))
check("A pointer openers hold (rate below band)",
      not has_row(rows_for(POINTER_HOLD), "Pointer openers:"))

MONO_FIRE = ("The plan held. The plan held again. The plan held a third time. "
             "The plan held a fourth time. The plan held a fifth time.")
MONO_HOLD = ("The plan held. This plan held again. The plan held a third time. "
             "Our plan held once more.")
check("A opener monotony fires (run over 4)", has_row(rows_for(MONO_FIRE), "Opener monotony:"))
check("A opener monotony holds (run of 3 stays under the > 4 band)",
      not has_row(rows_for(MONO_HOLD), "Opener monotony:"))

STOCK_FIRE = ("We mapped the flow of the report. The flow of the report drove the fixes. "
              "Again the flow of the report drove the fixes. The flow of the report drove the fixes once more. "
              "We mapped the risks of the launch. The risks of the launch drove the plan. "
              "The risks of the launch drove the schedule. Both lists lived in one doc. "
              "The doc stayed short and plain. Everyone read it and agreed.")
check("A stock-phrase reuse fires (tripled 4-grams above 22.8/1000w)",
      has_row(rows_for(STOCK_FIRE), "Stock phrases:"))
check("A stock-phrase reuse holds (no tripled gram)",
      not has_row(rows_for(POINTER_HOLD), "Stock phrases:"))

TRI_FIRE = ("We need speed, we need scale, and we need story. "
            "The audit of the deployment, the audit of the payment, and the audit of the shipment all passed. "
            "The plan was clear, the budget was fixed, and the review was kind. "
            "A record of the moment, a record of the measure, and a record of the movement survives. "
            "One team wrote the report, one team wrote the annex, and one team wrote the memo. "
            "The work moved fast.")
check("A guarded tricolon fires (above 2.98/1000w)",
      has_row(rows_for(TRI_FIRE), "Tricolon:"))
check("A guarded tricolon holds (unguarded lists never fire)",
      not has_row(rows_for(POINTER_HOLD), "Tricolon:"))

RHYTHM_FIRE = ("The group met and shared the plan of the season. "
               "The board read the first half of the memo of March. "
               "The team sent the draft of the note to the client. "
               "The pair wrote the text of the page for the launch. "
               "The lead ran the review of the copy with the pair. "
               "The desk kept the log of the change for the year. "
               "The room chose the name of the line for the release. "
               "The band set the price of the plan for the fall. "
               "The crew took the poll of the day for the vote.")
check("A sentence rhythm fires below B = -0.636 (near-equal lengths)",
      has_row(rows_for(RHYTHM_FIRE), "Sentence rhythm flat:"))
RHYTHM_HOLD = ("Short. The team shipped the entire first slice of the rollout on Thursday afternoon. "
               "Fine. Two customers wrote in about billing exports on the same day. "
               "Done. We fixed the retry bug and closed the ticket thread by Friday noon. "
               "Next. The migration notes go out with the changelog link in one post. "
               "Wait. Archived workspaces still point at the old storage bucket right now. "
               "Go. The storage team confirms the move, then the cleanup script runs Monday.")
check("A sentence rhythm holds (varied lengths, B above band)",
      not has_row(rows_for(RHYTHM_HOLD), "Sentence rhythm flat:"))

HEDGE_FIRE = ("The team may ship the report in March. The numbers seem plausible and could shift, "
              "though the trend appears likely to hold under most assumptions we might test. "
              "Perhaps the clients would accept a later date; they might prefer a smaller release. "
              "It seems possible the board would agree, and the plan may still change substantially. "
              "The budget appears roughly right and likely stays about the same, which may help. "
              "Results could vary, and the team might revise the figures if the audit suggests caution.")
check("A modal hedging fires (epistemic rate above 3.96/100w)",
      has_row(rows_for(HEDGE_FIRE), "Modal hedging:"))
check("A modal hedging holds (rate below band)",
      not has_row(rows_for(POINTER_HOLD), "Modal hedging:"))

OF_FIRE = ("The plan of the team of the client of the agency of the partner of the council held. "
           "The plan of the team of the client of the agency of the partner of the council held again. "
           "The plan of the team of the client of the agency of the partner of the council held twice. "
           "The plan of the team of the client of the agency of the partner of the council held three times. "
           "The plan of the team of the client of the agency of the partner of the council held four times. "
           "The plan of the team of the client of the agency of the partner of the council held five times. "
           "The plan of the team of the client of the agency of the partner of the council held six times. "
           "The plan of the team of the client of the agency of the partner of the council held seven times.")
check("A possessive of-rate fires (above 7.41/100w)",
      has_row(rows_for(OF_FIRE), "Of-phrasing:"))
check("A possessive of-rate holds (rate below band)",
      not has_row(rows_for(MONO_FIRE.replace("The plan", "Our roadmap").replace("held", "won")), "Of-phrasing:"))

# ---- B. floors -------------------------------------------------------------
SEVEN = "The group met and shared the plan. The board read the memo. The team sent the draft to the client. The pair wrote the page for the launch. The lead ran the review of the copy. The desk kept the log of the change. The room chose the name of the line."
check("B rhythm floor: 7 near-equal sentences fire nothing",
      not has_row(rows_for(SEVEN), "Sentence rhythm flat:"))
check("B monotony floor: a 2-run fires nothing",
      not has_row(rows_for("The plan held. The plan held again."), "Opener monotony:"))
SHORT_STOCK = ("We mapped the flow of the report. The flow of the report drove the fixes. "
               "Again the flow of the report drove the fixes. The end came fast.")
check("B stock floor: tripled grams under 50 words fire nothing",
      not has_row(rows_for(SHORT_STOCK), "Stock phrases:"))
check("B rate floor: hedges under 50 words fire nothing",
      not has_row(rows_for("The team may ship. It might slip. Perhaps it seems likely."), "Modal hedging:"))
check("B rate floor: of-rate under 50 words fires nothing",
      not has_row(rows_for("The plan of the team of the client of the agency held. The plan of the team held."), "Of-phrasing:"))

# ---- C. direction ----------------------------------------------------------
check("C rhythm direction: fire-below (varied text holds, flat text fires)",
      has_row(rows_for(RHYTHM_FIRE), "Sentence rhythm flat:")
      and not has_row(rows_for(RHYTHM_HOLD), "Sentence rhythm flat:"))
check("C of-rate direction: fire-above",
      has_row(rows_for(OF_FIRE), "Of-phrasing:")
      and not has_row(rows_for(RHYTHM_HOLD), "Of-phrasing:"))
b_flat = gm._ling_rhythm_b(gm.linguist_parse(RHYTHM_FIRE)[0])
b_varied = gm._ling_rhythm_b(gm.linguist_parse(RHYTHM_HOLD)[0])
check("C burstiness B math: flat text reads lower B than varied text",
      b_flat is not None and b_varied is not None and b_flat < b_varied,
      f"flat={b_flat} varied={b_varied}")

# ---- D. band law -----------------------------------------------------------
sup = rows_for(POINTER_FIRE, bands={"pointer_openers": {"fire_above": 150}})
check("D learned bare band supersedes the embedded constant (rate 100 < 150 holds)",
      not has_row(sup, "Pointer openers:"))
sup2 = rows_for(POINTER_FIRE, situation="chat", bands={"pointer_openers": {"fire_above": 150}})
check("D bare learned band outranks @situation absence (chat request, bare band present)",
      not has_row(sup2, "Pointer openers:"))
sup3 = rows_for(POINTER_FIRE, situation="chat",
                bands={"pointer_openers@chat": {"fire_above": 90}})
check("D learned per-situation band wins over both (rate 100 > 90 fires)",
      has_row(sup3, "Pointer openers:"))
CO = "And the plan held. But the budget moved. So the team shipped anyway. Or the client paused the launch."
check("D coordinator row answers to a learned per-situation band only (pooled request: silent)",
      not has_row(rows_for(CO), "Coordinator openers:"))
check("D coordinator row: bare learned band never fires it",
      not has_row(rows_for(CO, bands={"coordinator_openers": {"fire_above": 10}}), "Coordinator openers:"))
check("D coordinator row fires on the learned @situation band",
      has_row(rows_for(CO, situation="chat",
                       bands={"coordinator_openers@chat": {"fire_above": 10}}),
              "Coordinator openers:"))

# ---- E. advisory-never-gates -----------------------------------------------
# No register hits: plain words, 18-word sentences, paragraphs of at most
# 3 sentences (S2 keeps its law), so ONLY the advisory rows fire.
_parts = [s.strip() for s in OF_FIRE.split(".") if s.strip()]
CLEAN_FIRE = "\n\n".join(". ".join(_parts[i:i + 3]) + "."
                         for i in range(0, len(_parts), 3))
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = {**os.environ, "HERMES_HOME": str(tdp / "home"),
           "VOICE_LEARNED_DIR": str(tdp / "learned"),
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_GATE_VECTOR": "off"}
    r = subprocess.run([sys.executable, "-I", str(GATE), "--surface", "public"],
                       input=CLEAN_FIRE, capture_output=True, text=True, env=env)
    row = json.loads(r.stdout)
    check("E advisory rows never gate: firing rows, status pass, exit 0",
          r.returncode == 0 and row["status"] == "pass"
          and "advisory_measures" in row, f"exit={r.returncode}")
    check("E advisory rows never enter instruction/findings",
          "instruction" not in row and "findings" not in row
          and "hit_count" not in row)
    check("E the fired rows are user-words lines (concept-led, one line each)",
          all(isinstance(x, str) and len(x.splitlines()) == 1
              for x in row.get("advisory_measures", [])))
    r2 = subprocess.run([sys.executable, "-I", str(GATE), "--surface", "public"],
                        input=POINTER_HOLD, capture_output=True, text=True, env=env)
    row2 = json.loads(r2.stdout)
    check("E nothing fires = no advisory_measures key (additive-only law)",
          "advisory_measures" not in row2 and row2["status"] == "pass")
    # a fail row carries the key beside the instruction, never inside it
    r3 = subprocess.run([sys.executable, "-I", str(GATE), "--surface", "public"],
                        input=(POINTER_FIRE + " This is not just a feature, it is a paradigm shift "
                               "that will revolutionize how we deliver value at the end of the day."),
                        capture_output=True, text=True, env=env)
    row3 = json.loads(r3.stdout)
    check("E fail row: exit 4, rows beside the block, glossary-named concepts only in JSON",
          r3.returncode == 4 and row3["status"] == "fail"
          and "advisory_measures" in row3
          and all("advisory" not in ln for ln in row3["instruction"].splitlines()))

# ---- F. timing pins --------------------------------------------------------
# A representative 5 KB draft (the latency-baseline fixture: real-shape
# prose, some commas, some and/or), not an adversarial all-comma text; the
# adversarial tricolon case measures about 2 ms per 898 words and is
# disclosed in COVERAGE.md.
text5k = ("The team reviewed the rollout plan and the numbers held. "
          "We shipped the first slice on Thursday and the error rate fell by a third. "
          "Support wrote that tickets dropped after the retry fix landed. "
          "The next slice covers billing exports, which a few customers asked for. "
          "I will post the migration notes on Friday and link them from the changelog. "
          "One open question: the archived workspaces still point at the old bucket. "
          "If the storage team confirms the move, the cleanup script can run Monday. "
          "Otherwise we keep both buckets warm for another cycle and revisit.") * 12
text5k = text5k[:5200]
sents, tokens, nw = gm.linguist_parse(text5k)
check("F fixture is a 5 KB sample", abs(len(text5k) - 5200) <= 200, f"{len(text5k)} chars")


def best_ms(fn, reps=60):
    best = float("inf")
    for _ in range(reps):
        t0 = perf_counter()
        fn()
        best = min(best, (perf_counter() - t0) * 1000.0)
    return best


for label, fn in [
        ("parse (shared)", lambda: gm.linguist_parse(text5k)),
        ("pointer openers", lambda: gm._ling_pointer(sents)),
        ("opener monotony", lambda: gm._ling_monotony(sents)),
        ("stock-phrase reuse", lambda: gm._ling_stock(tokens, nw)),
        ("tricolon (guarded)", lambda: gm._ling_tricolon(sents, nw)),
        ("rhythm B", lambda: gm._ling_rhythm_b(sents)),
        ("epistemic hedge rate", lambda: gm._ling_hedge_epistemic(tokens, nw)),
        ("of-rate", lambda: gm._ling_of_rate(tokens, nw)),
        ("coordinator rate", lambda: gm._ling_coord_rate(sents))]:
    ms = best_ms(fn)
    check(f"F timing: {label} stays under 2 ms on the 5 KB sample", ms < 2.0,
          f"{ms:.3f} ms")
ms_block = best_ms(lambda: gm.linguist_scan(text=text5k))
check("F timing: the whole block stays inside the 20 ms advisory budget",
      ms_block < gm.BUDGET_MS, f"{ms_block:.3f} ms")

# ---- G. union law surfaced -------------------------------------------------
doc = (ROOT / "humanizer" / "hooks" / "gate_measures.py").read_text(encoding="utf-8")
check("G the module documents the union law (any-signal, never conjunctions)",
      "UNION" in doc and "never a conjunction" in doc)
both = rows_for(POINTER_FIRE + " " + MONO_FIRE)
check("G opener rows fire independently (each breach yields its own row)",
      has_row(both, "Pointer openers:") and has_row(both, "Opener monotony:"))
one = rows_for(MONO_FIRE)
check("G a monotony breach alone yields the monotony row (union, not conjunction)",
      has_row(one, "Opener monotony:"))

print()
if fails:
    print(f"FAILED ({len(fails)}): " + "; ".join(fails))
    sys.exit(1)
print("linguist advisory rows: all contract gates green")
sys.exit(0)
