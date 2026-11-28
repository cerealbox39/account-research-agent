from playwright.sync_api import expect

from capture import JAMES, REASON, record


def scene(shot, demo, url):
    run_id, _ = demo.start()
    route, _ = demo.small(run_id)
    shot.terminal("Small band, direct first", [
        (f'agent route {run_id} --reuse-research --band small --reason "{REASON}"', route),
    ])
    shot.hold(4)
    shot.go(url, run_id, "outreach")
    expect(shot.page.locator(".route")).to_contain_text("band=small; direct first")
    shot.hold(2.3)
    shot.click(shot.page.locator(f"[data-action='open-contact'][data-id='{JAMES}']"))
    draft = shot.page.locator(".draft")
    expect(draft).to_contain_text("hiring for COBOL and Java 8")
    shot.mark()
    shot.hold(3)
    shot.step("linkedin", 3)
    expect(draft).to_contain_text("core ledger migration")
    shot.hold(3.3)


if __name__ == "__main__":
    record("04-01-small-direct", scene)
