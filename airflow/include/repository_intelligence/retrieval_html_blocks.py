"""Shared HTML block projections. Rendering keeps source markup as structured data."""

import re

from bs4 import Comment, Doctype, NavigableString, Tag

from .retrieval_extraction import Block, BlockKind, CoverageOutcome, TextRange


INLINE = frozenset({
    "a", "abbr", "b", "br", "cite", "code", "em", "i", "img", "kbd", "mark", "q",
    "s", "samp", "small", "span", "strong", "sub", "sup", "time", "u", "var", "wbr",
})
COMPOUND = frozenset({
    "article", "aside", "blockquote", "caption", "dd", "details", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header",
    "hr", "li", "main", "nav", "ol", "p", "pre", "section", "summary", "table", "tbody",
    "td", "tfoot", "th", "thead", "tr", "ul", "col", "colgroup",
})
VERBATIM = frozenset({"code", "kbd", "samp"})
DISPLAY_ATTRIBUTES = frozenset({
    "alt", "aria-label", "class", "colspan", "data", "headers", "height", "href", "id", "lang", "name",
    "for", "rel", "role", "rowspan", "scope", "src", "start", "title", "type", "value", "width",
})
VERSION_CLASSES = {
    "versionadded": "added", "versionchanged": "changed", "deprecated": "deprecated",
    "versionremoved": "removed", "versionmodified": "version_note",
}
VERSION_TEXT = re.compile(
    r"^(Added|New|Changed|Deprecated|Removed) (?:in |since )?version "
    r"([0-9]+(?:\.[0-9]+)*(?:[A-Za-z0-9.+-]*))(?=[:\s.,]|$)", re.I,
)


class HtmlBlocks:
    inline_tags = INLINE

    def __init__(self, document, specialized_region):
        self.document = document
        self.specialized_region = specialized_region
        self.literal_index = {}
        self.source_index = {}
        self.tab_sets = {}
        self.tab_labels = {}
        for group in document.root.select(".sd-tab-set"):
            self._index_tab_set(group)

    def _index_tab_set(self, group):
        labels = group.find_all("label", recursive=False)
        if not labels:
            return
        tabs = []
        for label in labels:
            control, panel = label.find_previous_sibling(), label.find_next_sibling()
            target = label.get("for")
            if (
                not target or "sd-tab-label" not in label.get("class", ())
                or not label.get_text(strip=True)
                or control is None or control.name != "input" or control.get("type") != "radio"
                or control.get("id") != target or self.document.anchors.get(target, []) != [control]
                or panel is None or "sd-tab-content" not in panel.get("class", ())
            ):
                return
            name = " ".join(label.get_text().split())
            theme = (name.casefold() in {"dark", "light"} and not panel.get_text(strip=True)
                     and panel.find("img") is not None)
            tabs.append((label, control, panel, {
                "label": name, "control_id": target, "label_locator": self.document.locator(label).value,
                "panel_locator": self.document.locator(panel).value, "theme": theme,
            }))
        self.tab_sets[id(group)] = tabs
        self.tab_labels.update((id(label), binding) for label, _, _, binding in tabs)

    @staticmethod
    def diagram(node):
        return (node.name == "object" and node.get("type") == "image/svg+xml"
                and node.get("data") and node.get_text(strip=True))

    @staticmethod
    def has_viewer_content(node):
        return bool(node.get_text(strip=True) or node.find(True))

    @staticmethod
    def is_admonition(node):
        return "admonition" in node.get("class", ())

    def exclusion(self, node):
        if node.name in {"script", "style", "template"}:
            return "non-content-markup"
        if node.name == "a" and "headerlink" in node.get("class", ()) and node.get_text(strip=True) in ("", "¶", "#"):
            return "heading-permalink-control"
        classes = set(node.get("class", ()))
        if (node.get("role") == "navigation" and "pager" in classes
                and node.get("aria-label") == "related navigation" and not node.get_text(strip=True)):
            links = node.find_all("a")
            if links and all(set(link.get("rel", ())) & {"prev", "next"} for link in links) and not node.find(
                ["img", "svg", "iframe", "object", "embed", "math", "video", "audio", "canvas"]
            ):
                return "documented-next-prev-pager"
        if node.name == "nav" and {"contents", "local"} <= classes:
            links = node.find_all("a")
            if links and self._confirmed_toc(node, links):
                return "verified-local-contents"
        return None

    def _confirmed_toc(self, node, links):
        if any(tag.name not in {"p", "ul", "ol", "li", "a", "span", "em", "code", "strong"}
               for tag in node.find_all()):
            return False
        for link in links:
            href = link.get("href", "")
            targets = self.document.anchors.get(href[1:], ()) if href.startswith("#") else ()
            if len(targets) != 1:
                return False
            target = targets[0]
            heading = target if re.fullmatch(r"h[1-6]", target.name) else target.find(
                re.compile(r"^h[1-6]$"), recursive=False,
            )
            if heading is None or heading.get_text(" ", strip=True) != link.get_text(" ", strip=True):
                return False
        outside = " ".join(
            str(text).strip() for text in node.strings if text.strip() and not text.find_parent("a")
        )
        return outside in {"", "Contents", "Table of contents"}

    def emit(self, nodes, *, role="body", local=True, omissions=(), delegate=None, skip_region=None):
        omitted = set()
        for node, reason, outcome in omissions:
            self.document.claim([node], reason, outcome)
            omitted.add(id(node))
        unsupported = []
        for node in nodes:
            self._inspect(node, omitted, unsupported, delegate, skip_region)
        active = [node for node in nodes if id(node) not in omitted]
        if not active:
            return None
        node = active[0]
        display = [self._display(child, omitted) for child in active]
        if role == "signature":
            kind, search, boundaries, header = BlockKind.CODE, self._verbatim(node, omitted), (), None
        else:
            kind, search, boundaries, header = self._projection(active, omitted)
        candidates = any(
            id(child) in self.document.candidates
            for item in active for child in self.document._contents(item, omitted)
        )
        if not search and not candidates:
            return None
        payload = {"nodes": display}
        if kind == BlockKind.CODE:
            language = node.get("data-language")
            for parent in (node, *list(node.parents)[:2]):
                if not language and isinstance(parent, Tag):
                    language = next((name.removeprefix("highlight-") for name in parent.get("class", ())
                                     if name.startswith("highlight-") and name != "highlight-default"), None)
            if language:
                payload["language"] = language
        block = Block(
            kind, self.document.locator(node), search, payload, role=role,
            break_offsets=boundaries, table_header=header, local=local and bool(search.strip()),
        )
        self.document.claim(active, "owned-block", CoverageOutcome.EXTRACTED, omitted=omitted,
                            detail={"kind": kind.value, "role": role, "indexed": bool(search) and local})
        for tag in unsupported:
            self.document.note(tag, f"unsupported-tag:{tag.name}", CoverageOutcome.UNSUPPORTED, True,
                               recovered=self._display(tag, omitted))
        self.literal_index[id(block)] = tuple(
            literal for item in active for literal in self._literals(item, omitted)
        )
        self.source_index[id(block)] = (active, omitted)
        return block

    def _inspect(self, node, omitted, unsupported, delegate, skip_region):
        if not isinstance(node, Tag) or id(node) in omitted:
            return
        region = self.specialized_region(node) if node is not skip_region else None
        exclusion = self.exclusion(node)
        if region and delegate is not None and delegate(node):
            omitted.add(id(node))
            return
        if region or exclusion:
            outcome = CoverageOutcome.UNSUPPORTED if region else CoverageOutcome.EXCLUDED
            detail = {"empty_shell": not self.has_viewer_content(node)} if region == "deferred-openapi-viewer" else None
            self.document.claim([node], region or exclusion, outcome, detail=detail,
                                recovered=str(node) if region else None)
            omitted.add(id(node))
            return
        if self.diagram(node):
            self.document.note(node, "diagram-visual-content-not-indexed", CoverageOutcome.EXCLUDED, False,
                               {"asset": node["data"], "fallback_preserved": True,
                                "visual_content_interpreted": False})
        if node.name not in INLINE | COMPOUND and id(node) not in self.tab_labels and not self.diagram(node) and (
            node.get_text(strip=True) or node.name in {"svg", "iframe", "object", "embed", "math", "video", "audio", "canvas"}
        ):
            unsupported.append(node)
        for child in node.children:
            self._inspect(child, omitted, unsupported, delegate, skip_region)

    def _display(self, node, omitted):
        if not isinstance(node, Tag):
            return str(node)
        display = {
            "tag": node.name,
            "attributes": {key: value for key, value in node.attrs.items() if key in DISPLAY_ATTRIBUTES},
            "children": [self._display(child, omitted) for child in self._children(node, omitted)],
        }
        if binding := self.tab_labels.get(id(node)):
            display["tab_binding"] = binding
        if self.diagram(node):
            display["diagram"] = {
                "asset": node["data"], "media_type": node["type"], "visual_content_indexed": False,
            }
        return display

    @staticmethod
    def _children(node, omitted):
        return [child for child in node.children if id(child) not in omitted and not isinstance(child, (Comment, Doctype))]

    def _verbatim(self, node, omitted):
        if not isinstance(node, Tag):
            return str(node)
        if node.name == "br":
            return "\n"
        return "".join(self._verbatim(child, omitted) for child in self._children(node, omitted))

    def _inline(self, node, omitted):
        if not isinstance(node, Tag):
            return re.sub(r"\s+", " ", str(node))
        if node.name == "br":
            return "\n"
        if node.name == "img":
            return node.get("alt", "")
        if node.name in VERBATIM:
            return self._verbatim(node, omitted)
        text = "".join(self._inline(child, omitted) for child in self._children(node, omitted))
        if node.name == "a" and not text.strip():
            return node.get("title") or node.get("aria-label") or text
        return text

    def _flow(self, nodes, omitted):
        return "\n".join(self._flow_parts(nodes, omitted))

    def _flow_parts(self, nodes, omitted):
        parts, inline = [], []
        for node in nodes:
            if isinstance(node, Tag) and node.name not in INLINE:
                if inline:
                    parts.append("".join(inline).strip())
                    inline = []
                parts.append(self._projection([node], omitted)[1])
            else:
                inline.append(self._inline(node, omitted))
        if inline:
            parts.append("".join(inline).strip())
        return tuple(part for part in parts if part)

    @staticmethod
    def _sequence(parts):
        texts = [part for part in parts if part]
        offsets, position = [], 0
        for part in texts[:-1]:
            position += len(part) + 1
            offsets.append(position)
        return "\n".join(texts), tuple(offsets)

    def _projection(self, nodes, omitted):
        if len(nodes) == 1 and isinstance(nodes[0], Tag):
            node = nodes[0]
            children = self._children(node, omitted)
            if node.name == "pre":
                return BlockKind.CODE, self._verbatim(node, omitted), (), None
            if (binding := self.tab_labels.get(id(node))) and binding["theme"]:
                return BlockKind.OTHER, "", (), None
            if self.diagram(node):
                fallback = self._verbatim(node, omitted).strip("\n")
                if ("graphviz" in node.get("class", ()) or
                        re.match(r"\s*(?:erDiagram|flowchart\b|sequenceDiagram)", fallback)):
                    return BlockKind.CODE, fallback, (), None
            if node.name == "table":
                return self._table(node, omitted)
            if node.name in {"ul", "ol"}:
                # Retain a complete direct item, including its nested list, at each safe boundary.
                parts = [self._flow(self._children(child, omitted), omitted)
                         if isinstance(child, Tag) and child.name == "li" else self._inline(child, omitted).strip()
                         for child in children]
                text, boundaries = self._sequence(parts)
                return BlockKind.LIST_ITEM, text, boundaries, None
            if node.name == "li":
                text, boundaries = self._sequence(self._flow_parts(children, omitted))
                return BlockKind.LIST_ITEM, text, boundaries, None
            if node.name in INLINE:
                return BlockKind.PARAGRAPH, self._inline(node, omitted).strip(), (), None
            if node.name == "p" or re.fullmatch(r"h[1-6]", node.name):
                return BlockKind.PARAGRAPH, self._flow(children, omitted), (), None
            return BlockKind.OTHER, self._flow(children, omitted), (), None
        return BlockKind.PARAGRAPH, self._flow(nodes, omitted), (), None

    def _table(self, node, omitted):
        rows = []
        caption = ""
        notes = []
        complex_table = False
        for child in self._children(node, omitted):
            if not isinstance(child, Tag):
                if child.strip():
                    notes.append(self._inline(child, omitted).strip())
                continue
            if child.name == "caption":
                caption = self._flow(self._children(child, omitted), omitted)
            elif child.name == "tr":
                rows.append(child)
            elif child.name in {"thead", "tbody", "tfoot"}:
                for row in self._children(child, omitted):
                    if isinstance(row, Tag) and row.name == "tr":
                        rows.append(row)
                    elif extra := self._flow([row], omitted):
                        notes.append(extra)
            elif child.name != "colgroup":
                notes.append(self._projection([child], omitted)[1])
        projected = []
        widths = set()
        for row in rows:
            cells = []
            for cell in self._children(row, omitted):
                if isinstance(cell, Tag) and cell.name in {"th", "td"}:
                    cells.append(cell)
                elif extra := self._flow([cell], omitted):
                    notes.append(extra)
            complex_table |= any(
                cell.get("colspan", "1") != "1" or cell.get("rowspan", "1") != "1" or cell.find("table")
                for cell in cells
            )
            fields = [self._flow(self._children(cell, omitted), omitted) for cell in cells]
            if fields:
                widths.add(len(fields))
                projected.append((" | ".join(fields), row.parent.name == "thead" or all(cell.name == "th" for cell in cells)))
        texts = [caption, *(value for value, _ in projected), *notes]
        text, boundaries = self._sequence(texts)
        header_count = next((index for index, (_, header) in enumerate(projected) if not header), len(projected))
        if complex_table or notes or len(widths) > 1:
            return BlockKind.TABLE, text, (), None
        header = "\n".join(filter(None, (caption, *(value for value, _ in projected[:header_count]))))
        if header and 0 < header_count < len(projected):
            return BlockKind.TABLE, text, tuple(end for end in boundaries if end > len(header) + 1), TextRange(0, len(header))
        return BlockKind.TABLE, text, boundaries, None

    def _literals(self, node, omitted):
        if not isinstance(node, Tag):
            return
        if node.name == "pre" or node.name in VERBATIM:
            value = self._verbatim(node, omitted)
            if value:
                yield self.document.locator(node), value, "code_block" if node.name == "pre" else "inline_code"
            return
        for child in self._children(node, omitted):
            yield from self._literals(child, omitted)

    def literals(self, block):
        return self.literal_index.pop(id(block), ())

    def sources(self, block):
        """Return the original nodes and omissions for source-specific evidence."""
        return self.source_index.pop(id(block))

    def search_text(self, node):
        """Project an authored field or annotation under the same whitespace rules as a block."""
        return self._projection([node], frozenset())[1]

    def version_annotation(self, node):
        classes = node.get("class", ())
        role = next((role for label, role in VERSION_CLASSES.items() if label in classes), None)
        if role is None and node.name != "blockquote":
            return None
        if any(any(label in parent.get("class", ()) for label in VERSION_CLASSES) for parent in node.parents):
            return None
        if node.name == "blockquote" and node.find(class_=list(VERSION_CLASSES)):
            return None
        text = self.search_text(node)
        match = VERSION_TEXT.match(text)
        if role is None and match is None:
            return None
        if match and role in (None, "version_note"):
            role = "added" if match[1].lower() == "new" else match[1].lower()
        return {"role": role, "version": match[2].rstrip(".") if match else None,
                "text": text, "locator": self.document.locator(node).value}
