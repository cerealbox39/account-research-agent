"""Record one Account Cracker shot from isolated offline fixture data."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

import yaml
from playwright.sync_api import expect, sync_playwright


ROOT = (
    Path(os.environ["ACCOUNT_CRACKER_ROOT"]).resolve()
    if "ACCOUNT_CRACKER_ROOT" in os.environ
    else Path(__file__).resolve().parents[2]
)
OUT = Path(os.environ.get("FOOTAGE_DIR", Path.home() / "work" / "footage")).resolve()
SIZE = {"width": 1920, "height": 1080}
ACCOUNT = "Meridian Bank"
REASON = "Demo only: show how the smaller-band routing policy works"
JAMES = "c_james"
LINH = "c_linh"

CURSOR = """(() => {
  const show = e => {
    if (!document.body) return;
    let dot = document.querySelector('#capture-cursor');
    if (!dot) {
      dot = document.createElement('i');
      dot.id = 'capture-cursor';
      dot.style.cssText = 'position:fixed;z-index:2147483647;width:14px;height:14px;'
        + 'border:2px solid white;background:#1559a7;box-shadow:0 0 0 1px #1559a7;'
        + 'border-radius:50%;pointer-events:none;margin:-7px 0 0 -7px;';
      document.body.append(dot);
    }
    dot.style.left = e.clientX + 'px';
    dot.style.top = e.clientY + 'px';
  };
  window.addEventListener('mousemove', show, true);
})()"""


class Demo:
    def __init__(self, root):
        self.root = root
        self.env = {**os.environ, "PYTHONPATH": str(root), "PYTHONUTF8": "1"}
        for key in ("EXA_API_KEY", "OPENAI_API_KEY"):
            self.env.pop(key, None)

    def run(self, *args, code=0):
        command = [str(Path(sys.executable).with_name("agent")), *args]
        result = subprocess.run(command, cwd=self.root, env=self.env, text=True, capture_output=True, timeout=20)
        assert result.returncode == code, result.stdout + result.stderr
        return result.stdout + result.stderr

    def python(self, code, *args):
        result = subprocess.run(
            [sys.executable, "-c", code, *args],
            cwd=self.root, env=self.env, text=True, capture_output=True, timeout=20,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    def start(self, *, no_path=False):
        if no_path:
            path = self.root / "config/connectors.yml"
            config = yaml.safe_load(path.read_text())
            config["connectors"] = []
            path.write_text(yaml.safe_dump(config))
        output = self.run("run", ACCOUNT, "--offline", code=int(no_path))
        if no_path:
            assert "Missing offline snapshot for model" in output, output
        match = re.search(r"run_id: (\w+)|failed \((\w+)\):", output)
        assert match, output
        return next(value for value in match.groups() if value), output

    def include_james(self, run_id):
        self.python(
            "import sys\nfrom agent import core\n"
            "trace = core.load_trace(sys.argv[1])\n"
            "core.set_included(trace, 'c_james', True)\ncore.save_trace(trace)", run_id,
        )

    def small(self, run_id):
        route = self.run("route", run_id, "--reuse-research", "--band", "small", "--reason", REASON)
        assert "Route: direct — band=small; direct first" in route, route
        self.include_james(run_id)
        regenerated = self.run("regenerate", run_id, "--contact", JAMES)
        return route, regenerated

    def trace(self, run_id):
        return json.loads((self.root / "runs" / run_id / "trace.json").read_text())

    def first_email(self, run_id):
        return next(row for row in self.trace(run_id)["drafts"] if row["id"] == "d_c_james_01")

    def edit_first_email(self, run_id):
        self.python(
            "import sys\nfrom agent import core\n"
            "r = sys.argv[1]\nd = next(x for x in core.load_trace(r)['drafts'] if x['id']=='d_c_james_01')\n"
            "core.edit_draft(r,'c_james','email',1,text=d['text'].rsplit('\\n\\n',1)[0])", run_id,
        )

    @contextmanager
    def serve(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        with (self.root / "server.log").open("w+") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "agent.cli", "serve", "--offline", "--port", str(port)],
                cwd=self.root, env=self.env, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(60):
                    try:
                        with urlopen(url, timeout=1):
                            break
                    except URLError:
                        if process.poll() is not None:
                            break
                        time.sleep(.1)
                else:
                    raise RuntimeError("Timed out starting the offline web app")
                if process.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read())
                yield url
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)


class Shot:
    def __init__(self, page):
        self.page = page
        self.x, self.y = 25, 25
        self.started = time.monotonic()
        self.frame_at = None

    def hold(self, seconds):
        self.page.wait_for_timeout(seconds * 1000)

    def mark(self):
        self.frame_at = time.monotonic() - self.started + .5

    def move(self, x, y):
        start_x, start_y = self.x, self.y
        for step in range(1, 17):
            t = step / 16
            eased = t * t * (3 - 2 * t)
            self.page.mouse.move(start_x + (x - start_x) * eased, start_y + (y - start_y) * eased)
            self.page.wait_for_timeout(14)
        self.x, self.y = x, y

    def scroll(self, locator, block="center"):
        locator.evaluate("(el, block) => el.scrollIntoView({behavior:'smooth',block})", block)
        self.hold(.65)

    def click(self, locator):
        expect(locator).to_be_visible()
        bounds = locator.bounding_box()
        if bounds["y"] < 0 or bounds["y"] + bounds["height"] > 1010:
            self.scroll(locator)
            bounds = locator.bounding_box()
        self.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2)
        self.page.mouse.click(self.x, self.y)

    def go(self, url, run_id=None, screen="research", contact=None):
        target = f"{url}/"
        if run_id:
            target += f"#screen={screen}&run={run_id}"
            if contact:
                target += f"&contact={contact}"
        self.page.goto(target, wait_until="domcontentloaded")
        expect(self.page.get_by_role("button", name="Account Cracker, new search")).to_be_visible()
        self.page.evaluate("document.fonts.ready")

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def step(self, channel, day):
        self.click(self.page.locator(f".step[data-channel='{channel}']").filter(has_text=f"Day {day}").first)

    def terminal(self, title, sections, *, kicker="ACCOUNT CRACKER   ·   LOCAL TERMINAL"):
        blocks = "".join(
            f'<section><div class="command">$ {escape(cmd)}</div><pre>{escape(output.strip())}</pre></section>'
            for cmd, output in sections
        )
        document = f"""<!doctype html><meta charset="utf-8">
        <style>
        *{{box-sizing:border-box}}body{{margin:0;background:#e8eef3;color:#152b3b;font:24px system-ui}}
        header{{max-width:1480px;margin:50px auto 30px}}small{{letter-spacing:.19em;color:#3a5970;font-weight:650}}
        h1{{font-size:52px;margin:8px 0 0;letter-spacing:-.04em}}
        main{{max-width:1480px;margin:auto;background:#122637;color:#e1edf3;border-radius:22px;
        padding:25px 38px;box-shadow:0 26px 68px #152b3b35;font:22px/1.42 monospace}}
        section+section{{border-top:1px solid #385061;margin-top:20px;padding-top:20px}}
        .command{{color:#9be3e4;white-space:pre-wrap;overflow-wrap:anywhere}}pre{{margin:7px 0 0;white-space:pre-wrap}}
        </style><header><small>{escape(kicker)}</small><h1>{escape(title)}</h1></header><main>{blocks}</main>"""
        self.page.goto("data:text/html;charset=utf-8," + quote(document))
        self.move(1680, 149)


def record(name, scene, *, prepare=None):
    if OUT.is_relative_to(ROOT):
        raise SystemExit(f"FOOTAGE_DIR must be outside the Account Cracker checkout: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    frames = OUT / "frames"
    frames.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix=f"{name}-", dir=OUT) as directory:
        scratch = Path(directory)
        sandbox = scratch / "repo"
        sandbox.mkdir()
        for folder in ("agent", "config", "data", "knowledge", "rules"):
            shutil.copytree(ROOT / folder, sandbox / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (sandbox / "snapshots").symlink_to(ROOT / "snapshots", target_is_directory=True)
        demo = Demo(sandbox)
        prepared = prepare(demo) if prepare else ()
        with sync_playwright() as playwright, demo.serve() as url:
            browser = playwright.chromium.launch()
            context = browser.new_context(viewport=SIZE, record_video_size=SIZE, record_video_dir=scratch)
            context.route(re.compile(r"^https?://(?!127\.0\.0\.1:)"), lambda route: route.abort())
            context.add_init_script(CURSOR)
            page = context.new_page()
            shot = Shot(page)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            try:
                scene(shot, demo, url, *prepared)
                assert not errors, errors
                assert shot.frame_at is not None
            finally:
                video = page.video
                context.close()
                raw = video.path()
                browser.close()
        clip = OUT / f"{name}.mp4"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw),
            "-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(clip),
        ], check=True)
        frame = frames / f"{name}.png"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(shot.frame_at),
            "-i", str(clip), "-frames:v", "1", "-threads", "1", str(frame),
        ], check=True)
        assert frame.is_file(), f"No frame at {shot.frame_at:.2f}s in {clip}"
        print(clip)
