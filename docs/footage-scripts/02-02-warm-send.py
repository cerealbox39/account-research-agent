from playwright.sync_api import expect

from capture import LINH, record


def scene(shot, demo, url):
    run_id, _ = demo.start()
    page = shot.page
    shot.go(url, run_id, "sequence", LINH)
    expect(page.locator(".draft")).to_contain_text("Would you feel comfortable introducing me to Linh Tran?")
    expect(page.locator(".draft")).to_contain_text("--- Forwardable blurb ---")
    expect(page.locator(".draft")).to_contain_text("--- End forwardable blurb ---")
    shot.hold(2.3)
    shot.click(shot.button("Send step 1 (dry run)"))
    expect(page.get_by_role("heading", name="Review & approve")).to_be_visible()
    warning = page.locator(".warning-row input").first
    expect(warning).to_be_visible()
    shot.click(page.get_by_text("Pre-send checks · Recipient details", exact=True))
    expect(page.get_by_text("Every claim has a source", exact=True)).to_be_visible()
    shot.hold(1.8)
    shot.click(page.get_by_text("Pre-send checks · Recipient details", exact=True))
    shot.scroll(warning)
    shot.click(warning)
    expect(warning).to_be_checked()
    shot.click(page.get_by_text("I reviewed the selected drafts.", exact=True))
    expect(shot.button("Send (dry run)")).to_be_enabled()
    shot.click(shot.button("Send (dry run)"))
    expect(page.get_by_text("Dry run saved. Nothing was delivered.")).to_be_visible()
    log = page.get_by_role("heading", name="After-send log")
    shot.scroll(log)
    shot.hold(2.4)
    paths = demo.python(
        "import sys\nfrom pathlib import Path\n"
        "r = sys.argv[1]\no = sorted(p for p in Path(f'outbox/{r}').rglob('*') if p.is_file())\n"
        "log = Path(f'runs/{r}/sent-log.yml')\n"
        "assert {p.suffix for p in o} >= {'.md', '.csv'} and log.is_file()\n"
        "print(*o, log, sep='\\n')", run_id,
    )
    shot.terminal("Dry run saved locally", [(f"ls outbox/{run_id}/*/* runs/{run_id}/sent-log.yml", paths)])
    shot.mark()
    shot.hold(3)


if __name__ == "__main__":
    record("02-02-warm-send", scene)
