from playwright.sync_api import expect

from capture import PILOT_FEEDBACK, PILOT_QUESTION, TERNWHEEL, pilot_question_first, record


def scene(shot, demo, url):
    run_id, _ = demo.start(TERNWHEEL)
    initial = demo.trace(run_id)
    contact, = initial["contacts"]
    email, linkedin = initial["drafts"]
    page = shot.page
    shot.go(url, run_id, "sequence", contact["id"])
    draft = page.locator(".draft")
    expect(draft).to_contain_text(PILOT_QUESTION)
    shot.hold(1.3)
    shot.click(shot.button("Edit draft"))
    editor = page.get_by_role("textbox", name="Draft", exact=True)
    expect(editor).to_be_visible()
    shot.click(editor)
    edited = pilot_question_first(editor.input_value())
    editor.fill(edited)
    shot.hold(.7)
    shot.click(shot.button("Save draft"))
    expect(page.get_by_text("Draft and edit diff saved.")).to_be_visible()
    shot.click(shot.button("Feedback & rules"))
    expect(page.get_by_role("heading", name="Feedback & rules")).to_be_visible()
    feedback = page.get_by_role("textbox", name="Your feedback")
    shot.click(feedback)
    feedback.fill(PILOT_FEEDBACK)
    shot.click(shot.button("Propose rules"))
    candidate = page.locator(".rule-row").filter(has_text=PILOT_FEEDBACK)
    expect(candidate).to_contain_text("pending")
    shot.mark()
    shot.hold(2.8)
    shot.click(page.get_by_text("Saved draft edits", exact=True))
    expect(page.locator("details").filter(has_text="Saved draft edits").locator("pre")).to_contain_text(PILOT_QUESTION)
    shot.hold(1.3)
    shot.click(shot.button("Approve rule"))
    expect(page.get_by_text("Rule approved. Regenerate to use it.")).to_be_visible()
    expect(page.get_by_text("Version 2", exact=True)).to_be_visible()
    shot.hold(2)
    shot.click(shot.button("Outreach"))
    shot.click(page.locator(f"[data-action='open-contact'][data-id='{contact['id']}']"))
    shot.click(shot.button("Regenerate"))
    expect(page.get_by_text("Draft regenerated.", exact=True)).to_be_visible()
    expect(draft).to_have_text(edited)
    final = demo.trace(run_id)
    regenerated, regenerated_linkedin = final["drafts"]
    assert final["versions"]["rules"] == 2
    assert regenerated["model_response_key"] != email["model_response_key"]
    assert regenerated["facts_used"] == email["facts_used"]
    assert regenerated_linkedin["text"] == linkedin["text"]
    shot.hold(3.4)


if __name__ == "__main__":
    record("04-02-edit-feedback", scene)
