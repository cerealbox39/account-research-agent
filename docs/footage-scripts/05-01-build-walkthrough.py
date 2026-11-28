from capture import record


def scene(shot, demo, _url):
    run_id, output = demo.start()
    trace = demo.trace(run_id)
    fields = demo.python(
        "import sys, json\n"
        "from pathlib import Path\n"
        "t = json.loads(Path(sys.argv[1]).read_text())\n"
        "for k in ('mode','versions','route','rules_hash'):\n"
        " print(f'{k}: {json.dumps(t[k], ensure_ascii=False)}')", f"runs/{run_id}/trace.json",
    )
    configs = demo.python(
        "from pathlib import Path\n"
        "paths = ('agent/core.py','config/signals.yml','config/routing.yml','config/run.yml',"
        "'rules/rep-rules.md','knowledge/positioning.md','snapshots/model')\n"
        "assert all(Path(p).exists() for p in paths)\n"
        "for p in paths: print(f'{p:<26}', Path(p).open().readline().strip() if Path(p).is_file() else '(cached model responses)')"
    )
    assert trace["mode"] == "offline"
    shot.terminal("Follow the decision in the trace", [
        ('agent run "Meridian Bank" --offline', "\n".join(output.splitlines()[:3])),
        (f"agent show {run_id} --step route", demo.run("show", run_id, "--step", "route")),
    ])
    shot.hold(5)
    shot.terminal("Rules, knowledge, and cached work", [
        (f"Inspect runs/{run_id}/trace.json", fields),
        ("Inspect local configuration and snapshots", configs),
    ], kicker="ACCOUNT CRACKER   ·   FILE EXCERPTS")
    shot.mark()
    shot.hold(6)


if __name__ == "__main__":
    record("05-01-build-walkthrough", scene)
