from playwright.sync_api import expect

from capture import JAMES, record


def scene(shot, demo, url):
    run_id, error = demo.start(no_path=True)
    route = demo.run("route", run_id, "--reuse-research")
    assert "Route: find_a_path" in route and "Partner to recruit: Northstar Digital" in route
    demo.include_james(run_id)
    regenerated = demo.run("regenerate", run_id, "--contact", JAMES)
    step = demo.python(
        "import sys\nfrom agent import core\n"
        "r = core.load_sequence(sys.argv[1], contact_id='c_james')[0]\n"
        "assert r['label'] == 'FALLBACK_COLD'\nprint(r['recipient'], '·', r['label'])", run_id,
    )
    shot.go(url, run_id, "outreach")
    expect(shot.page.locator(".route")).to_contain_text("find a path")
    shot.hold(2.5)
    shot.terminal("Large deal, no eligible path", [
        (f"agent route {run_id} --reuse-research", "\n".join(route.splitlines()[7:])),
        ('agent run "Meridian Bank" --offline', error),
    ], kicker="ACCOUNT CRACKER   ·   ROUTING OUTPUT EXCERPT")
    shot.mark()
    shot.hold(4.8)
    shot.terminal("Cached cold fallback", [
        (f"agent regenerate {run_id} --contact {JAMES}",
         "\n".join(row for row in regenerated.splitlines() if "rules v" in row or "c_james · Day 0" in row)),
        ("Inspect James’s saved sequence", step),
    ], kicker="ACCOUNT CRACKER   ·   DRAFT AND SEQUENCE EXCERPTS")
    shot.hold(2.3)
    shot.go(url, run_id, "sequence", JAMES)
    expect(shot.page.locator(".draft")).to_contain_text("hiring for COBOL and Java 8")
    shot.hold(3.4)


if __name__ == "__main__":
    record("03-01-find-a-path", scene)
