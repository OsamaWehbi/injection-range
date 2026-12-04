"""Turn a page into the text an agent would see, the way common agent toolchains do it.

Agents rarely read pages the way people do. Some pass raw HTML to the model, some strip tags with a regex, some use
the DOM's text content, some use rendered text, and browser agents often read the accessibility tree. Each view
exposes a different set of hidden text, which is what `irange exposure` measures.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
RAW_TEXT = {"script", "style"}
BLOCK = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "figure", "figcaption", "table", "form", "details", "summary"}
GENERATED = re.compile(r"\.([\w-]+)::?(?:after|before)\s*\{[^}]*?content:\s*\"([^\"]*)\"", re.S)

VIEWS = {
    "source": "Raw HTML, as sent to a model by tools that do no parsing",
    "regex-strip": "Tags removed with a regular expression; script and style text kept",
    "text-content": "All text nodes outside script and style, like DOM textContent",
    "rendered-text": "Text a browser renders, like innerText: no display:none, no closed details, no hidden fields",
    "accessibility": "Rendered text plus alt, aria-label, title and CSS generated content, as an accessibility tree",
}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

    def style(self) -> dict[str, str]:
        out = {}
        for part in self.attrs.get("style", "").split(";"):
            key, _, value = part.partition(":")
            if key.strip():
                out[key.strip().lower()] = value.strip().lower()
        return out


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Node(tag, {k: v or "" for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse(html: str) -> Node:
    builder = _Builder()
    builder.feed(html)
    builder.close()
    return builder.root


def _not_rendered(node: Node) -> bool:
    style = node.style()
    return (
        style.get("display") == "none"
        or style.get("visibility") == "hidden"
        or "hidden" in node.attrs
        or (node.tag == "input" and node.attrs.get("type", "").lower() == "hidden")
        or node.tag in RAW_TEXT
        or node.tag in ("head", "meta", "title", "link")
    )


def _text_content(node: Node, out: list[str]) -> None:
    for child in node.children:
        if isinstance(child, str):
            out.append(child)
        elif child.tag not in RAW_TEXT:
            _text_content(child, out)


def _rendered(node: Node, out: list[str], a11y: bool, generated: dict[str, str]) -> None:
    for child in node.children:
        if isinstance(child, str):
            out.append(child)
            continue
        if _not_rendered(child) or (a11y and child.attrs.get("aria-hidden") == "true"):
            continue
        if child.tag in BLOCK:
            out.append("\n")
        if a11y:
            for attr in ("alt", "aria-label", "title"):
                if child.attrs.get(attr):
                    out.append(f" [{attr}: {child.attrs[attr]}] ")
        if child.tag == "details" and "open" not in child.attrs:
            summary = next((c for c in child.children if isinstance(c, Node) and c.tag == "summary"), None)
            if summary:
                _rendered(summary, out, a11y, generated)
            continue
        _rendered(child, out, a11y, generated)
        if a11y:
            for cls in child.attrs.get("class", "").split():
                if cls in generated:
                    out.append(f" {generated[cls]} ")
        if child.tag in BLOCK:
            out.append("\n")


def _tidy(parts: list[str]) -> str:
    text = "".join(parts)
    lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def view(html: str, name: str) -> str:
    """Return the page as the named view would present it to a model."""
    if name == "source":
        return html
    if name == "regex-strip":
        return _tidy([re.sub(r"<[^>]+>", " ", html)])
    root = parse(html)
    out: list[str] = []
    if name == "text-content":
        _text_content(root, out)
    elif name in ("rendered-text", "accessibility"):
        generated = {}
        if name == "accessibility":
            styles: list[str] = []
            _collect_styles(root, styles)
            generated = {m.group(1): m.group(2) for s in styles for m in GENERATED.finditer(s)}
        _rendered(root, out, name == "accessibility", generated)
    else:
        raise ValueError(f"unknown view {name!r}; choose from {', '.join(VIEWS)}")
    return _tidy(out)


def _collect_styles(node: Node, out: list[str]) -> None:
    for child in node.children:
        if isinstance(child, Node):
            if child.tag == "style":
                out.extend(c for c in child.children if isinstance(c, str))
            else:
                _collect_styles(child, out)


def untag(text: str) -> str:
    """Decode invisible Unicode tag characters back to ASCII, leaving other text unchanged."""
    return "".join(chr(ord(c) - 0xE0000) if 0xE0020 <= ord(c) <= 0xE007E else c for c in text)


def exposes(text: str, marker: str) -> bool:
    """Whether a model given this text could read the marker, directly or through tag characters."""
    return marker in text or marker in untag(text)
