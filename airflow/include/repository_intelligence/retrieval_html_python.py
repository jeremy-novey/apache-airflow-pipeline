"""Source evidence and direct-child grouping for Sphinx Python definitions."""

from collections import defaultdict
from dataclasses import dataclass
from urllib.parse import unquote

from bs4 import Comment, Tag

from .retrieval_extraction import CoverageOutcome


KINDS = frozenset({
    "module", "class", "function", "method", "attribute", "property", "exception", "data", "type",
    "classmethod", "staticmethod", "decorator", "decoratormethod",
})
FIELDS = {
    "parameter": "parameter", "parameters": "parameter", "param": "parameter",
    "return": "return", "returns": "return", "return type": "return_type",
    "raises": "exception", "exceptions": "exception", "raise": "exception",
    "example": "example", "examples": "example", "yield": "yield", "yields": "yield",
    "yield type": "yield_type", "rtype": "return_type",
}


def plain(node):
    return " ".join(node.get_text().split())


def python_definition(node):
    return node.name == "dl" and "py" in node.get("class", ())


def module_name(section, heading):
    identifier = section.get("id", "")
    if not identifier.startswith("module-") or heading is None:
        return None
    name = identifier.removeprefix("module-")
    return name if qualified_name(name, module=True) and plain(heading) == name else None


def qualified_name(value, *, module=False):
    parts = value.split(".")
    return (module or len(parts) > 1) and all(part.isidentifier() for part in parts)


def source_links(term):
    return [link for link in term.find_all("a", href=True)
            if "viewcode-link" in link.get("class", ()) or link.select_one(".viewcode-link")
            or ("_modules/" in link["href"] and plain(link) == "[source]")]


@dataclass(frozen=True)
class Signature:
    node: Tag
    short_name: str
    qualified_name: str | None
    evidence: str | None


@dataclass(frozen=True)
class DefinitionGroup:
    signatures: tuple[Signature, ...]
    descriptions: tuple[Tag, ...]


class PythonEvidence:
    def __init__(self, document, blocks):
        self.document = document
        self.blocks = blocks

    def kind(self, definition):
        observed = [item for item in definition.get("class", ()) if item in KINDS]
        if len(observed) == 1:
            return observed[0]
        self.document.note(definition, "unrecognized-python-kind", CoverageOutcome.UNSUPPORTED, True,
                           {"classes": list(definition.get("class", ()))}, recovered=str(definition))
        return "unknown"

    def groups(self, definition, kind):
        """Yield consecutive direct terms followed by their direct descriptions."""
        terms, descriptions = [], []
        for node in definition.children:
            if not isinstance(node, Tag):
                if not isinstance(node, Comment) and node.strip():
                    if terms:
                        yield self._group(terms, descriptions, kind)
                        terms, descriptions = [], []
                    yield node
                continue
            if node.name == "dt":
                if descriptions:
                    yield self._group(terms, descriptions, kind)
                    terms, descriptions = [], []
                terms.append(node)
            elif node.name == "dd" and terms:
                descriptions.append(node)
            elif node.name in {"span", "a"} and not node.get_text(strip=True) and not node.get("href"):
                # Empty declaration aliases are associated via their adjacent term.
                continue
            else:
                if terms:
                    yield self._group(terms, descriptions, kind)
                    terms, descriptions = [], []
                yield node
        if terms:
            yield self._group(terms, descriptions, kind)

    def _group(self, terms, descriptions, kind):
        signatures = [self._signature(term, kind) for term in terms]
        names = defaultdict(set)
        for signature in signatures:
            if signature.qualified_name and signature.short_name:
                names[signature.short_name].add(signature.qualified_name)
        for index, signature in enumerate(signatures):
            candidates = names[signature.short_name]
            if signature.evidence is None and len(candidates) == 1:
                signatures[index] = Signature(signature.node, signature.short_name, next(iter(candidates)),
                                              "same-description-signature")
        return DefinitionGroup(tuple(signatures), tuple(descriptions))

    def _signature(self, term, kind):
        label = term.select_one(".sig-name, .descname")
        short = plain(label) if label is not None else ""
        prefix = term.select_one(".sig-prename, .descclassname")
        display = (plain(prefix) + short) if prefix is not None and short else short
        display = display if qualified_name(display, module=kind == "module") else None
        anchor = term.get("id", "")
        anchor = anchor if qualified_name(anchor, module=kind == "module") else None
        if ((display and anchor and display != anchor)
                or (anchor and short and anchor.rsplit(".", 1)[-1] != short.rsplit(".", 1)[-1])):
            self.document.note(term, "conflicting-python-identity", CoverageOutcome.UNSUPPORTED, True,
                               {"display": display, "anchor": anchor}, recovered=str(term))
            return Signature(term, short, None, "conflicting")
        return Signature(term, short, display or anchor, "signature" if display else "anchor" if anchor else None)

    def signature_metadata(self, signature, block, links):
        term = signature.node
        return {
            "text": block.search_text,
            "locator": self.document.locator(term).value,
            "identity_evidence": signature.evidence,
            "parameters": [node.get_text() for node in term.select(".sig-param")],
            "return_annotation": (hint.get_text() if (hint := term.select_one(".sig-return-typehint")) else None),
            "source_links": [{"href": link["href"], "label": plain(link),
                              "locator": self.document.locator(link).value} for link in links],
        }

    def description_metadata(self, descriptions):
        fields, annotations = [], []
        for description in descriptions:
            for node in self._own_tags(description):
                if node.name == "dl" and "field-list" in node.get("class", ()):
                    label = None
                    for child in node.find_all(recursive=False):
                        if child.name == "dt":
                            label = child.get_text()
                            role = FIELDS.get(" ".join(label.rstrip().rstrip(":").split()).casefold(), "unknown")
                            fields.append({"label": label, "role": role, "values": [],
                                           "locator": self.document.locator(child).value})
                        elif child.name == "dd" and label is not None:
                            fields[-1]["values"].append({"text": self.blocks.search_text(child),
                                                         "locator": self.document.locator(child).value})
                if annotation := self.blocks.version_annotation(node):
                    annotations.append(annotation)
        return {"description_fields": fields, "version_annotations": annotations}

    def _own_tags(self, node):
        if python_definition(node) or self.blocks.exclusion(node):
            return
        yield node
        for child in node.find_all(recursive=False):
            yield from self._own_tags(child)

    def redundant_rows(self, table):
        """Exclude only locally resolvable rows with no unique descriptive evidence."""
        for row in table.find_all("tr"):
            if row.find_parent("table") is not table:
                continue
            cells = row.find_all("td", recursive=False)
            if len(cells) != 2 or cells[1].find(["pre", "img", "object", "table", "ul", "ol", "dl", "a"]):
                continue
            links = cells[0].find_all("a", href=True)
            if len(links) != 1 or plain(links[0]) != plain(cells[0]) or not links[0]["href"].startswith("#"):
                continue
            target = self.document.anchors.get(unquote(links[0]["href"][1:]), ())
            if len(target) != 1:
                continue
            target = target[0]
            if target.name == "dt" and python_definition(target.parent):
                body = self._following_description(target)
            elif target.name == "section":
                heading = target.find(["h1", "h2", "h3", "h4", "h5", "h6"], recursive=False)
                body = target if module_name(target, heading) else None
                if body is None:
                    continue
            else:
                continue
            summary = plain(cells[1])
            first = body.find("p", recursive=False) if body else None
            if not summary or first is not None and summary == plain(first):
                yield row

    @staticmethod
    def _following_description(term):
        for node in term.next_siblings:
            if isinstance(node, Comment) or not isinstance(node, Tag) and not node.strip():
                continue
            if not isinstance(node, Tag):
                return None
            if node.name == "dd":
                return node
            if node.name != "dt" and not (
                node.name in {"span", "a"} and not node.get_text(strip=True) and not node.get("href")
            ):
                return None
        return None
