"""Release-note ownership and authored reference evidence."""

from dataclasses import dataclass, replace
from datetime import date
import re
from urllib.parse import urlsplit

from bs4 import Comment, Doctype, NavigableString, Tag

from .retrieval_extraction import CoverageOutcome, Identifier, SourceLocator


RELEASE = re.compile(
    r"^(?:(?:Apache\s+)?Airflow|Release)\s+v?"
    r"(?P<release>\d+(?:\.\d+){1,3}(?:(?:a|b|rc)\d+)?)"
    r"(?:\s*,?\s*\((?P<date>[^()]*)\))?$", re.I,
)
RELEASE_CANDIDATE = re.compile(
    r"^(?:(?:Apache\s+)?Airflow|Release)\s+(?:v?\d+(?:\.(?:\d+|x))*\b|next\b|unreleased\b|upcoming\b|TBD\b)",
    re.I,
)
CATEGORIES = frozenset({
    "significant changes", "bug fixes", "bugfixes", "fixes", "new features", "new feature", "features", "highlights",
    "improvements", "improvement", "improvement changes", "breaking changes", "incompatible changes",
    "deprecations", "deprecations and removals", "deprecated features", "removed features", "security",
    "security changes", "security fixes", "doc only changes", "docs only changes", "documentation",
    "documentation changes", "misc/internal",
    "miscellaneous", "misc", "changelog", "updated dependencies", "dependency updates",
})
BARE_REFERENCE = re.compile(r"(?<![\w/])(?:(?P<label>pull request|PR|issue)\s+)?#(?P<number>[1-9]\d*)\b", re.I)
GITHUB_PATH = re.compile(r"^/([^/]+)/([^/]+)/(issues|pull)/([1-9]\d*)(?:/|$)")
WRAPPERS = frozenset({"div", "article", "main"})
MONTHS = {name: index for index, name in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"), start=1,
)}


@dataclass(frozen=True)
class Subject:
    release: str | None
    date: str | None
    label: str
    categories: tuple[str, ...] = ()

    def metadata(self, role):
        return {"release_note_role": role, "release_heading": self.label,
                "categories": list(self.categories)}


def heading_text(node):
    return " ".join(node.get_text().split()) if node is not None else ""


def release_candidate(heading):
    label = heading_text(heading)
    return bool(RELEASE_CANDIDATE.match(label)) or label.casefold() == "unreleased"


def _category(label):
    normalized = " ".join(label.casefold().replace("&", " and ").replace("-", " ").split()).rstrip(":")
    return normalized in CATEGORIES


def _release_date(text):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return date.fromisoformat(text).isoformat()
    match = re.fullmatch(r"([A-Za-z]+) (\d{1,2}), (\d{4})", text)
    if match and match[1].casefold() in MONTHS:
        return date(int(match[3]), MONTHS[match[1].casefold()], int(match[2])).isoformat()
    raise ValueError("Release date must explicitly identify year, month, and day")


class ReleaseNotes:
    """Delegate ordinary block rendering and unit construction to the shared session."""

    def __init__(self, session):
        self.session = session
        self.document = session.document

    def extract(self, node, heading, children, parent):
        label = heading_text(heading)
        match = RELEASE.fullmatch(label)
        release, released_on = None, None
        if match is None:
            self.document.note(heading, "ambiguous-subject-release", CoverageOutcome.UNSUPPORTED, True,
                               recovered=label)
        else:
            release = match["release"]
            authored_date = match["date"]
            if authored_date is not None:
                try:
                    released_on = _release_date(authored_date)
                except ValueError:
                    self.document.note(heading, "ambiguous-release-date", CoverageOutcome.UNSUPPORTED, True,
                                       recovered=authored_date)
        subject = Subject(release, released_on, label)
        owner = self._start(node, heading, parent, subject, "release", context_only=True)
        self._region(node, children, owner, subject)

    def _start(self, node, heading, parent, subject, role, **options):
        metadata = subject.metadata(role)
        if role != "release":
            metadata["github_references"] = []
        return self.session._start(
            node, heading, parent, metadata=metadata, subject_release=subject.release,
            subject_date=subject.date, **options,
        )

    def _region(self, container, children, owner, subject):
        nodes = list(children)
        prose = []
        consumed = 0
        for index, node in enumerate(nodes):
            if index < consumed or id(node) in self.session.heading_nodes:
                continue
            if isinstance(node, (Comment, Doctype)) or isinstance(node, NavigableString) and not node.strip():
                continue
            heading = self.session._boundary_heading(node)
            if heading is not None:
                self._prose(container, prose, owner, subject)
                prose = []
                if node.name == "section":
                    body = node.children
                else:
                    consumed = self.session._heading_end(nodes, index, heading)
                    body = nodes[index + 1:consumed]
                label = heading_text(heading)
                if _category(label):
                    branch = replace(subject, categories=(*subject.categories, label))
                    category = self._start(node, heading, owner, branch, "category", context_only=True)
                    self._region(node, body, category, branch)
                else:
                    role = "overview" if label.casefold().rstrip(":") == "resources" else "titled_change"
                    change = self._start(node, heading, owner, subject, role)
                    self.session._walk(node, change, children=body, headings=False)
            elif isinstance(node, Tag) and node.name in ("ul", "ol"):
                self._prose(container, prose, owner, subject)
                prose = []
                self._list(node, owner, subject)
            elif (isinstance(node, Tag) and node.name in WRAPPERS
                  and not self.session.blocks.is_admonition(node) and not self.session.blocks.exclusion(node)):
                self._prose(container, prose, owner, subject)
                prose = []
                self._region(node, node.children, owner, subject)
            else:
                if isinstance(node, Tag) and node.name == "section":
                    self.document.note(node, "unrecognized-release-section", CoverageOutcome.UNSUPPORTED, True,
                                       recovered=str(node))
                prose.append(node)
        self._prose(container, prose, owner, subject)

    def _list(self, node, owner, subject):
        for child in node.children:
            if isinstance(child, (Comment, Doctype)) or isinstance(child, NavigableString) and not child.strip():
                continue
            if not isinstance(child, Tag) or child.name != "li":
                self.document.note(child, "unrecognized-release-list-child", CoverageOutcome.UNSUPPORTED, True,
                                   recovered=str(child))
                self._prose(node, [child], owner, subject)
                continue
            title = heading_text(child)[:120] or owner.unit.title
            change = self._start(child, None, owner, subject, "list_entry", title=title)
            if change.unit.metadata["own_anchor"] is None:
                self.document.note(child, "release-entry-citation-fallback", CoverageOutcome.EXTRACTED, False,
                                   {"anchor": change.unit.anchor})
            # The direct item owns its nested lists, lead-in, code, and other compound blocks.
            self.session._emit([child], change)

    def _prose(self, container, nodes, owner, subject):
        if not nodes:
            return
        narrative = self._start(nodes[0], None, owner, subject, "overview",
                                title=owner.unit.title, use_anchors=False)
        self.session._walk(container, narrative, children=nodes, headings=False)

    def record(self, section, block, roots, omitted):
        """Attach references only from nodes rendered into this owned block."""
        if "github_references" not in section.unit.metadata:
            return
        for root in roots:
            for reference in self._references(root, omitted):
                section.unit.metadata["github_references"].append(reference)
                section.identifiers.append(Identifier(
                    f"github_{reference['kind']}", f"#{reference['number']}",
                    SourceLocator(reference["locator"]), section.unit.ref(block),
                    context_key=reference.get("repository", ""),
                ))

    def _references(self, node, omitted):
        if id(node) in omitted or isinstance(node, (Comment, Doctype)):
            return
        if isinstance(node, Tag):
            if node.name == "pre":
                return
            if node.name == "a" and (reference := self._github_link(node)) is not None:
                yield reference
                return
            for child in node.children:
                yield from self._references(child, omitted)
        else:
            location = self.document.locator(node).value
            for match in BARE_REFERENCE.finditer(str(node)):
                label = match["label"]
                kind = "issue" if label and label.casefold() == "issue" else "pull_request" if label else "reference"
                yield {"number": int(match["number"]), "kind": kind, "evidence": "text",
                       "text": match[0], "locator": f"{location}/range[{match.start()}:{match.end()}]"}

    def _github_link(self, link):
        href = link.get("href", "")
        try:
            url = urlsplit(href)
        except ValueError:
            return None
        match = GITHUB_PATH.match(url.path) if url.hostname == "github.com" and url.scheme in ("http", "https") else None
        if match:
            owner, repository, kind, number = match.groups()
            return {"number": int(number), "kind": "issue" if kind == "issues" else "pull_request",
                    "repository": f"{owner}/{repository}", "evidence": "link", "href": href,
                    "text": heading_text(link), "locator": self.document.locator(link).value}
        return None
