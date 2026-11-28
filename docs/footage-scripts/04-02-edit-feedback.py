from playwright.sync_api import expect

from capture import JAMES, record


def scene(shot, demo, url):
    run_id, _ = demo.start()
    demo.small(run_id)
    page = shot.page
    shot.go(url, run_id, "sequence", JAMES)
    draft = page.locator(".draft")
    expect(draft).to_contain_text("Would a short scope be useful?")
    shot.hold(1.3)
    shot.click(shot.button("Edit draft"))
    editor = page.get_by_role("textbox", name="Draft", exact=True)
    expect(editor).to_be_visible()
    shot.click(editor)
    await_text = editor.input_value().rsplit("\n\n", 1)
    assert await_text[1] == "Best,"
    editor.press("Control+End")
    editor.press("Control+Shift+ArrowUp")
    editor.press("Control+Shift+ArrowUp")
    editor.press("Backspace")
    editor.fill(await_text[0])
    shot.hold(.7)
    shot.click(shot.button("Save draft"))
    expect(page.get_by_text("Draft and edit diff saved.")).to_be_visible()
    shot.click(shot.button("Feedback & rules"))
    expect(page.get_by_role("heading", name="Feedback & rules")).to_be_visible()
    shot.click(page.get_by_text("Too long", exact=True))
    shot.click(shot.button("Propose rules"))
    candidate = page.locator(".rule-row").filter(has_text="Keep first emails under 90 words.")
    expect(candidate).to_contain_text("pending")
    shot.mark()
    shot.hold(2.8)
    shot.click(page.get_by_text("Saved draft edits", exact=True))
    expect(page.get_by_text("-Best,", exact=False)).to_be_visible()
    shot.hold(1.3)
    shot.click(shot.button("Approve rule"))
    expect(page.get_by_text("Rule approved. Regenerate to use it.")).to_be_visible()
    expect(page.get_by_text("Version 2", exact=True)).to_be_visible()
    shot.hold(2)
    shot.click(shot.button("Outreach"))
    shot.click(page.locator(f"[data-action='open-contact'][data-id='{JAMES}']"))
    shot.click(shot.button("Regenerate"))
    expect(draft).to_contain_text("Open to a short scope?")
    expect(draft).to_contain_text("hiring for COBOL and Java 8")
    assert demo.trace(run_id)["versions"]["rules"] == 2
    shot.hold(3.4)


if __name__ == "__main__":
    record("04-02-edit-feedback", scene)
