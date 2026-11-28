from playwright.sync_api import expect

from capture import record


def scene(shot, demo, url):
    run_id, _ = demo.start()
    page = shot.page
    shot.go(url, run_id)
    evidence = page.get_by_role("heading", name="Evidence to act on")
    expect(evidence).to_be_visible()
    shot.hold(.8)
    shot.scroll(evidence, "start")
    migration = page.locator(".evidence-row").filter(has_text="Named migration")
    expect(migration).to_contain_text("posts interest")
    shot.click(migration.locator("summary"))
    shot.scroll(migration)
    shot.mark()
    shot.hold(2.6)
    shot.click(shot.button("Contacts"))
    expect(page.get_by_text("Linh Tran", exact=True).first).to_be_visible()
    expect(page.get_by_text("Maya Chen", exact=True).first).to_be_visible()
    shot.hold(3)


if __name__ == "__main__":
    record("02-01-warm-evidence", scene)
