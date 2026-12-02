"""Read named leadership and explicit hierarchy from Imagine.ai profile exports."""
from dataclasses import dataclass, field
from html.parser import HTMLParser
import re
import unicodedata

from .sources import profile_url, public_url, redact, scope


def clean(value):
    return re.sub(r"\s+([,.;:])", r"\1", " ".join(redact(value).split())).strip()


def infer_flag(detail):
    return bool(re.search(r"\binferred\b|\b(?:unpublished|unconfirmed) reporting line\b|\bnot (?:published|disclosed)\b.{0,45}\breport", detail, re.I))


def lint_reporting_person(row):
    """Return the invalid card field, or None for a compact name and title."""
    name = row.get("person") or row.get("name") or ""
    if not isinstance(name, str):
        return "name"
    name = re.sub(r",\s*(?:(?:group |global )?(?:C[A-Z]{1,3}O|chief\b.*))$", "", name, flags=re.I).strip()
    words = name.split()
    if (not 1 <= len(words) <= 8 or not all(
            all(c.isalpha() or unicodedata.category(c).startswith("M") or c in "-’'" for c in word) or
            (len(word) == 2 and word[0].isalpha() and word[1] == ".") for word in words)
            or re.search(r"\b(?:employees?|workforce|committee|staff|teams?|managers|workers|officers|roles)\b", name, re.I)):
        return "name"
    title = row.get("role") or row.get("detail") or ""
    if (not isinstance(title, str) or not title.strip() or len(title) > 120 or len(title.split()) > 16
            or re.search(r"^(?:leads|runs|oversees|manages)\b|https?:|www\.|\]\(|[;%!?]|\b(?:announced|retired|rolled out|had started)\b|"
                         r"\b\w{2,}\.\s+\w|\.$", title, re.I)):
        return "title"
    return None


def lint_profile_outline(outline):
    # Keep descendants of an invalid manager as roots without inventing a reporting line.
    roots = []

    def visit(row, siblings):
        children = row.get("children", [])
        if lint_reporting_person(row):
            for child in children:
                visit(child, roots)
            return
        row = {**row, "children": []}
        siblings.append(row)
        for child in children:
            visit(child, row["children"])

    for row in outline.get("reporting_lines", []):
        visit(row, roots)
    return {**outline, "reporting_lines": roots,
            "leadership_people": [row for row in outline.get("leadership_people", []) if not lint_reporting_person(row)],
            "org_groups": [{**group, "people": [row for row in group.get("people", []) if not lint_reporting_person(row)]}
                           for group in outline.get("org_groups", [])]}



@dataclass
class Element:
    tag: str
    attrs: dict = field(default_factory=dict)
    parts: list = field(default_factory=list)

    def find(self, *, tag=None, slot=None):
        for part in self.parts:
            if isinstance(part, Element):
                if (tag is None or part.tag == tag) and (slot is None or part.attrs.get("data-slot") == slot):
                    yield part
                yield from part.find(tag=tag, slot=slot)

    def direct(self, tag):
        return [part for part in self.parts if isinstance(part, Element) and part.tag == tag]

    def plain(self):
        return clean(" ".join(part.plain() if isinstance(part, Element) else part for part in self.parts))

    def person_url(self):
        for link in self.find(tag="a"):
            if (url := profile_url(link.attrs.get("href"))) and not scope(url, "imagine.ai"):
                return url
        return None


class OutlineHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sections = {}
        self.stack = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.hidden:
            return
        if not self.stack:
            if tag == "section" and attrs.get("id") in {"org", "leadership", "sources"}:
                root = Element(tag, attrs)
                self.sections[attrs["id"]] = root
                self.stack.append(root)
            return
        if tag in {"script", "style", "svg"}:
            self.hidden = tag
            return
        node = Element(tag, attrs)
        self.stack[-1].parts.append(node)
        if tag not in {"br", "hr", "img", "input", "link", "meta", "source", "wbr", "area", "embed", "col", "param", "base", "track"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden:
                self.hidden = None
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.stack and not self.hidden:
            self.stack[-1].parts.append(data)


def report_node(role, person="", detail="", url=None, children=None):
    detail = clean(detail)
    return {"role": clean(role), "person": clean(person), "detail": detail, "url": url,
            "inferred": infer_flag(detail), "children": children or []}


def html_tree(list_node):
    rows = []
    for entry in list_node.direct("li"):
        body = next(iter(entry.direct("div")), entry)
        fields = body.direct("p")
        if not fields:
            continue
        role = fields[0].plain()
        person = fields[1].plain() if len(fields) > 1 else ""
        url = fields[1].person_url() if len(fields) > 1 else None
        detail = " ".join(field.plain() for field in fields[2:])
        children = [child for group in entry.direct("ul") + entry.direct("ol") for child in html_tree(group)]
        rows.append(report_node(role, person, detail, url, children))
    return rows


def html_outline(text):
    parser = OutlineHTML()
    parser.feed(text)
    org = parser.sections.get("org", Element(""))
    leadership = parser.sections.get("leadership", Element(""))
    sources = parser.sections.get("sources", Element(""))
    reporting, groups, people = [], [], []
    for parent in [org, *org.find(tag="div")]:
        for i, part in enumerate(parent.parts):
            if isinstance(part, Element) and part.tag == "h3" and part.plain().casefold() == "reporting lines":
                chart = next((sibling for sibling in parent.parts[i + 1:] if isinstance(sibling, Element)
                              and sibling.tag in {"ul", "ol"}), None)
                if chart:
                    reporting = html_tree(chart)
    for card in org.find(slot="card"):
        title = next(card.find(slot="card-title"), Element("")).plain()
        if not title:
            continue
        context = [node.plain() for node in card.find(slot="card-description")]
        members = []
        for body in card.find(slot="card-content"):
            context.extend(node.plain() for node in body.direct("p"))
            for entry in body.find(tag="li"):
                fields = entry.direct("p")
                label = next(iter(entry.direct("a") + entry.direct("span")), Element(""))
                if name := label.plain():
                    members.append({"name": name, "detail": " ".join(node.plain() for node in fields),
                                    "url": profile_url(label.attrs.get("href"))})
        groups.append({"title": title, "context": " ".join(context), "people": members})
    for card in leadership.find(slot="card"):
        heading = next(card.find(tag="h4"), None)
        if heading is None or not heading.plain():
            continue
        fields = [field.plain() for field in card.find(tag="p")]
        people.append({"name": heading.plain(), "role": next(iter(fields), ""),
                       "detail": " ".join(fields[1:]), "url": heading.person_url()})
    bibliography = [{"label": node.plain(), "url": url} for node in sources.find(tag="a")
                    if (url := public_url(node.attrs.get("href"))) and not scope(url, "imagine.ai")]
    return lint_profile_outline({"reporting_lines": reporting, "org_groups": groups, "leadership_people": people, "original_sources": bibliography})


MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
GROUP_TITLE = re.compile(
    r"^(?:executive sponsors?|group technology|data[, &]+transformation(?: and analytics)?|"
    r"business lines?|risk and people|recent (?:people|appointments|leadership changes)|where the AI workforce sits)$", re.I,
)


def markdown_outline(text):
    lines, groups, people, sources = [], [], [], []
    stack = []
    lane = None
    group = None
    person = None
    for raw in text.splitlines():
        indent = len(raw.expandtabs(4)) - len(raw.expandtabs(4).lstrip())
        item = re.match(r"^\s*(?:[-*+]\s+|\d+\.\s+)", raw)
        chunk = raw[item.end():] if item else raw.strip()
        heading = re.match(r"^(#{1,6})\s+(.+)$", chunk)
        anchors = MARKDOWN_LINK.findall(chunk)
        value = clean(MARKDOWN_LINK.sub(r"\1", (heading[2] if heading else chunk)).replace("**", "").replace("__", ""))
        if not value:
            continue
        lower = value.casefold()
        if heading and len(heading[1]) <= 2:
            lane = {"ai org map": "org", "leadership": "leadership", "sources": "sources"}.get(lower)
            group, person = None, None
        if lower == "reporting lines" and (lane == "org" or heading):
            lane, stack = "chart", []
            continue
        if lane in {"chart", "org"} and lower == "named people" and heading:
            lane, group, person = "group", None, None
            continue
        if (lane in {"chart", "org", "group"} and not item
                and (GROUP_TITLE.fullmatch(value) or (lane == "group" and heading and len(heading[1]) >= 4))):
            lane = "group"
            group = {"title": value, "context": "", "people": []}
            groups.append(group)
            person = None
            continue
        if lane == "chart":
            if heading:
                lane = "org"
                continue
            if item:
                while stack and stack[-1][0] >= indent:
                    stack.pop()
                dest = stack[-1][1]["children"] if stack else lines
                if anchors:
                    name, url = anchors[0]
                    role, _, note = value.partition(name)
                    role, note = role.rstrip(" —–:,("), note.lstrip(" —–:,")
                else:
                    role, *person_parts = re.split(r"\s+[—–]\s+|:\s+", value, maxsplit=1)
                    name, url, note = next(iter(person_parts), ""), None, ""
                node = report_node(role or value, name, note, profile_url(url))
                dest.append(node)
                stack.append((indent, node))
            elif stack:
                node = stack[-1][1]
                if not node["person"]:
                    node["person"] = value
                    node["url"] = profile_url(anchors[0][1]) if anchors else None
                else:
                    node["detail"] = clean(f"{node['detail']} {value}")
                    node["inferred"] = infer_flag(node["detail"])
        elif lane == "group" and group:
            if item:
                name, url = anchors[0] if anchors else (re.split(r"\s+[—–·]\s+", value, maxsplit=1)[0], None)
                person = {"name": name, "url": profile_url(url), "detail": value.removeprefix(name).lstrip(" —–·,")}
                group["people"].append(person)
            elif not heading and person:
                person["detail"] = clean(f"{person['detail']} {value}")
            elif not heading:
                group["context"] = clean(f"{group['context']} {value}")
        elif lane == "leadership":
            if heading and len(heading[1]) >= 4:
                person = {"name": value, "role": "", "detail": "", "url": profile_url(anchors[0][1]) if anchors else None}
                people.append(person)
            elif heading:
                person = None
            elif person and not person["role"]:
                person["role"] = value
            elif person:
                person["detail"] = clean(f"{person['detail']} {value}")
        elif lane == "sources":
            sources.extend({"label": label, "url": url} for label, raw_url in anchors
                           if (url := public_url(raw_url)) and not scope(url, "imagine.ai"))
    return lint_profile_outline({"reporting_lines": lines, "org_groups": groups, "leadership_people": people, "original_sources": sources})
