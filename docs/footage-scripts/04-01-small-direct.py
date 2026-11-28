from playwright.sync_api import expect

from capture import TERNWHEEL, record


def scene(shot, demo, url):
    run_id, output = demo.start(TERNWHEEL)
    trace = demo.trace(run_id)
    band = trace["deal_size"]
    assert (band["band"], band["override"], trace["route"]["name"]) == ("small", None, "direct")
    assert {row["name"]: row["value"] for row in band["inputs"]} == {"employees": 86, "engineers": 18}
    contact, = trace["contacts"]
    assert (contact["name"], contact["role_status"]) == ("Mara Ellis", "confirmed")
    summary = "\n".join(line for line in output.splitlines() if line.startswith((
        "run_id:", "mode:", "- Employee count:", "Expected deal band:", "Route:",
    )))
    shot.terminal("Small band, direct first", [
        (f'agent run "{TERNWHEEL}" --offline', summary),
    ])
    shot.hold(4)
    shot.go(url, run_id, "outreach")
    expect(shot.page.locator(".route")).to_contain_text("band=small; direct first")
    shot.hold(2.3)
    shot.click(shot.page.locator(f"[data-action='open-contact'][data-id='{contact['id']}']"))
    draft = shot.page.locator(".draft")
    expect(draft).to_contain_text("compare invoices from both versions before switching over")
    shot.mark()
    shot.hold(3)
    shot.step("linkedin", 3)
    expect(draft).to_contain_text("test invoices for return shipments")
    shot.hold(3.3)


if __name__ == "__main__":
    record("04-01-small-direct", scene)
