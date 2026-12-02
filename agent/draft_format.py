"""Rich draft bodies use text runs, never user-supplied HTML."""
from html import escape
from itertools import groupby
from urllib.parse import urlsplit


def draft_bodies(runs, *, include_urls=True, proof_url=None):
    if not isinstance(runs, list) or len(runs) > 10000:
        raise ValueError("Invalid draft formatting.")
    for run in runs:
        if (not isinstance(run, dict) or set(run) - {"text", "bold", "italic", "underline", "href"}
                or not isinstance(run.get("text"), str)
                or any(type(run[k]) is not bool for k in ("bold", "italic", "underline") if k in run)):
            raise ValueError("Invalid draft formatting.")
        if "href" in run:
            url = run["href"]
            if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 or c == "\\" for c in url):
                raise ValueError("Use an HTTP or HTTPS link.")
            parts = urlsplit(url)
            if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
                raise ValueError("Use an HTTP or HTTPS link.")
    plain, html = [], []
    for url, group in groupby(runs, key=lambda r: r.get("href")):
        group = list(group)
        label = "".join(r["text"] for r in group)
        plain.append(f"{label} ({url})" if url and label != url and (include_urls or url == proof_url) else label)
        content = []
        for run in group:
            part = escape(run["text"]).replace("\n", "<br>")
            for key, tag in (("bold", "strong"), ("italic", "em"), ("underline", "u")):
                if run.get(key):
                    part = f"<{tag}>{part}</{tag}>"
            content.append(part)
        inner = "".join(content)
        html.append(f'<a href="{escape(url, quote=True)}">{inner}</a>' if url else inner)
    return "".join(plain), "".join(html)
