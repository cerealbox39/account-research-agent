from playwright.sync_api import expect

from capture import ACCOUNT, record


def scene(shot, _demo, url):
    page = shot.page
    shot.go(url)
    field = page.get_by_role("textbox", name="Company name or domain")
    shot.hold(1)
    shot.click(field)
    field.press_sequentially(ACCOUNT, delay=75)
    shot.click(shot.button("Search"))
    shot.click(page.locator(".candidate").filter(has_text=ACCOUNT))
    expect(page.get_by_role("heading", name="Meridian Bank Fictional demo")).to_be_visible()
    expect(page.get_by_label("Account details")).to_contain_text("Banking")
    expect(page.get_by_text("The way in", exact=True)).to_be_visible()
    shot.mark()
    shot.hold(4)


if __name__ == "__main__":
    record("01-01-search-research", scene)
