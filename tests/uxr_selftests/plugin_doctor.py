from _harness import bind

bind("scripts.plugin_doctor", globals())


def _selftest() -> int:
    """Cover the doctor: front matter parsing, the module table, a clean
    check on the full tree, the repo-clone refusal, and a sandboxed apply."""
    import io
    import json
    import tempfile
    from contextlib import redirect_stdout
    from pathlib import Path

    import scripts.plugin_doctor as doctor

    failures = []

    def check(name, condition, detail=""):
        print("  [%s] %s" % ("ok" if condition else "FAIL", name))
        if not condition:
            failures.append(name)

    print("scripts/plugin_doctor.py selftest")

    # front matter parser
    check(
        "front matter parses",
        front_matter('---\ndescription: "x"\nargument-hint: "[all]"\n---\nbody')
        == {"description": "x", "argument-hint": "[all]"},
    )
    check("front matter missing block", front_matter("no block") is None)
    check("front matter malformed", front_matter("---\nno colon here\n---\n") is None)

    # module table and pure helpers
    check("modules declared", set(MODULES) == {"mcp", "scripting"})
    check(
        "module paths resolve in repo",
        all((PLUGIN_ROOT / rel).exists() for rel in all_module_paths(["mcp", "scripting"])),
    )
    check("prune_path on missing path", prune_path(PLUGIN_ROOT / "no-such-path") is None)
    # clean check on the full tree (the repo clone carries no state file)
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = run_check()
    check("run_check green on full tree", code == 0 and "0 problem(s)" in buf.getvalue(), buf.getvalue()[:160])
    check("no state file in the repo tree", load_state() is None)

    # apply runs only against a sandboxed install: the live tree is never
    # written. A .git entry above the install root (a dir, or the file a
    # linked worktree carries) must refuse before any write.
    with tempfile.TemporaryDirectory() as td:
        install = Path(td) / "uxr-plugin"
        (install / ".claude-plugin").mkdir(parents=True)
        (install / ".claude-plugin" / "plugin.json").write_text('{"version": "0.0.0"}')
        (install / "commands").mkdir()
        (install / "commands" / "one.md").write_text("---\n---\n")
        for rel in all_module_paths(["scripting"]):
            path = install / rel
            if path.suffix:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# script\n", encoding="utf-8")
            else:
                path.mkdir(parents=True)
                (path / "SKILL.md").write_text("---\n---\n", encoding="utf-8")
        saved = (doctor.PLUGIN_ROOT, doctor.STATE)
        doctor.PLUGIN_ROOT, doctor.STATE = install, install / ".profile.json"
        try:
            (Path(td) / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
            check("apply refuses under a .git entry (worktree form)",
                  apply_profile("scripting") == 3)
            check("refusal writes no state file", not doctor.STATE.exists())
            (Path(td) / ".git").unlink()
            check("apply prunes the sandboxed install", apply_profile("scripting") == 0)
            state = json.loads(doctor.STATE.read_text(encoding="utf-8"))
            check("sandboxed state records the prune",
                  state.get("pruned") == ["scripting"], str(state))
            check("sandboxed module paths are gone",
                  all(not (install / rel).exists()
                      for rel in all_module_paths(["scripting"])))
            check("unknown profile exits 2", apply_profile("no-such") == 2)
        finally:
            doctor.PLUGIN_ROOT, doctor.STATE = saved

    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(_selftest())
