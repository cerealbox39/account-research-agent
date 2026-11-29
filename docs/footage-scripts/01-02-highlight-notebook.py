from html import escape

from playwright.sync_api import expect

from capture import record


def scene(shot, demo, url):
    run_id, _ = demo.start()
    page = shot.page
    shot.go(url, run_id)
    hook = page.locator(".hook[data-commentable]")
    expect(hook).to_be_visible()
    shot.hold(1)
    points = hook.evaluate("""el => {
      const text = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      const node = text.nextNode();
      const range = document.createRange();
      range.setStart(node, 0);
      range.setEnd(node, node.length);
      const box = range.getBoundingClientRect();
      return [box.left + 1, box.right - 1, box.top + box.height / 2];
    }""")
    shot.move(points[0], points[2])
    page.mouse.down()
    shot.move(points[1], points[2])
    page.mouse.up()
    expect(shot.button("Add note")).to_be_visible()
    expect(shot.button("Send feedback")).to_be_visible()
    shot.hold(2.3)
    shot.click(shot.button("Send feedback"))
    expect(page.get_by_role("heading", name="Feedback & rules")).to_be_visible()
    expect(page.get_by_role("combobox", name="Feedback type")).to_have_value("research")
    shot.hold(2.1)
    mobile_url = escape(f"{url}/#screen=research&run={run_id}")
    document = f"""<!doctype html><style>
      body{{margin:0;background:#e8eef3;color:#18344a;font:25px system-ui}}
      main{{display:flex;justify-content:center;align-items:center;gap:100px;height:100vh}}
      h1{{font-size:49px;line-height:1.02;letter-spacing:-.05em}}
      small{{letter-spacing:.18em;font-weight:650}}p{{width:370px;line-height:1.45}}
      iframe{{width:440px;height:940px;border:4px solid #fff;border-radius:28px;box-shadow:0 20px 65px #18344a35}}
      </style><main><div><small>ACCOUNT CRACKER · MOBILE</small><h1>My notes</h1>
      <p>The same research view, with the notebook in a bottom sheet.</p></div>
      <iframe title="Account Cracker mobile" src="{mobile_url}"></iframe></main>"""
    stage = f"{url}/capture-mobile"
    page.route(stage, lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=document))
    page.goto(stage)
    frame = page.frame_locator("iframe")
    shot.hold(1.1)
    shot.click(frame.get_by_role("button", name="Open My notes"))
    expect(frame.get_by_role("heading", name="My notes")).to_be_visible()
    shot.mark()
    shot.hold(3)


if __name__ == "__main__":
    record("01-02-highlight-notebook", scene)
