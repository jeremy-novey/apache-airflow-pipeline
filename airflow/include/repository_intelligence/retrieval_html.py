"""Traversal and ownership for stored narrative HTML revisions."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from importlib.metadata import version
from platform import python_version
import re

from bs4 import BeautifulSoup, Comment, Doctype, NavigableString, Tag

from .retrieval_chunking import ChunkPolicy, DEFAULT_POLICY, build_extraction, extraction_fingerprint
from .retrieval_extraction import (
    Attribution, Block, BlockSlice, CoverageDiagnostic, CoverageOutcome, ExtractionResult,
    Identifier, LiteralProjection, LogicalUnit, SourceKind, SourceLocator, SourceRevision, TextRange, UnitKind,
)
from .retrieval_html_blocks import HtmlBlocks
from .retrieval_html_configuration import ConfigurationEvidence, group_name, option_name
from .retrieval_html_python import DefinitionGroup, PythonEvidence, module_name, python_definition, source_links
from .retrieval_html_release_notes import ReleaseNotes, release_candidate


HTML_PARSER = "html.parser"
HTML_ALGORITHM = "structure-aware-html-v5"
HEADINGS = frozenset(f"h{level}" for level in range(1, 7))
TRANSPARENT = frozenset({"html", "body", "main", "article", "div", "header", "footer", "aside", "nav"})
MEDIA = frozenset({"img", "svg", "iframe", "object", "embed", "video", "audio", "canvas", "math", "redoc"})
VIEWER_IDS = frozenset({"core-rest-api-ref", "sam-token-api-ref", "simple-auth-manager-token-api-ref"})


def html_profile(implementation_files: Mapping[str, bytes], *, policy: ChunkPolicy = DEFAULT_POLICY):
    """Return storage registration inputs and the matching extraction fingerprint."""
    parser_version = version("beautifulsoup4")
    settings = {"root_selection": "main-body-fragment", "html_parser_runtime": python_version()}
    fingerprint = extraction_fingerprint(
        SourceKind.HTML, HTML_ALGORITHM, HTML_PARSER, parser_version, settings, implementation_files, policy=policy,
    )
    return {
        "kind": SourceKind.HTML, "algorithm_version": HTML_ALGORITHM, "parser": HTML_PARSER,
        "parser_version": parser_version, "config": policy.profile_config(settings), "files": implementation_files,
    }, fingerprint


def _text(node):
    return " ".join(node.get_text().split())


def _classes(node):
    return node.get("class", ())


def _heading(section):
    for child in section.find_all(recursive=False):
        if child.name in HEADINGS:
            return child
        if child.name == "header":
            heading = next((tag for tag in child.find_all(recursive=False) if tag.name in HEADINGS), None)
            if heading is not None:
                return heading
    return None


class HtmlDocument:
    """Index the original DOM before exclusions, and account for disjoint source candidates."""

    def __init__(self, html):
        parsed = BeautifulSoup(html, HTML_PARSER)
        mains = parsed.select('div.body[role="main"]')
        self.root = mains[0] if len(mains) == 1 else (parsed.body or parsed)
        self.locations = {id(self.root): SourceLocator("/")}
        self.anchors = defaultdict(list)
        self.candidates = {}
        self.claimed = set()
        self.diagnostics = []
        self._index(self.root)
        if len(mains) > 1:
            self.note(self.root, "ambiguous-main", CoverageOutcome.UNSUPPORTED, True, {"count": len(mains)})
        for name, targets in self.anchors.items():
            if len(targets) > 1:
                for node in targets:
                    self.note(node, f"duplicate-anchor:{name}", CoverageOutcome.EXTRACTED, False,
                              {"anchor": name, "occurrences": len(targets)})

    def _index(self, node):
        for anchor in self.identifiers(node):
            self.anchors[anchor].append(node)
        if node.name in MEDIA or node.get("id") in VIEWER_IDS or node.name == "a" and node.get("href"):
            self.candidates[id(node)] = node
        counts = Counter()
        for child in node.children:
            if isinstance(child, (Comment, Doctype)):
                continue
            name = child.name if isinstance(child, Tag) else "#text"
            parent_path = self.locator(node).value.rstrip("/")
            self.locations[id(child)] = SourceLocator(f"{parent_path}/{name}[{counts[name]}]")
            counts[name] += 1
            if isinstance(child, Tag):
                self._index(child)
            elif str(child).strip():
                self.candidates[id(child)] = child

    def locator(self, node):
        return self.locations[id(node)]

    @staticmethod
    def identifiers(node):
        values = (node.get("id"), node.get("name") if node.name == "a" else None)
        return tuple(dict.fromkeys(value for value in values if value))

    def valid_anchors(self, nodes):
        return tuple(dict.fromkeys(anchor for node in nodes for anchor in self.identifiers(node)
                                   if len(self.anchors[anchor]) == 1))

    def note(self, node, code, outcome, substantive, detail=None, recovered=None):
        self.diagnostics.append(
            CoverageDiagnostic(self.locator(node), code, outcome, substantive, detail or {}, recovered)
        )

    def claim(self, nodes, code, outcome, *, detail=None, recovered=None, omitted=frozenset()):
        """Claim source candidates once. Compound blocks claim only their own rendered nodes."""
        ids = [id(candidate) for node in nodes for candidate in self._contents(node, omitted)
               if id(candidate) in self.candidates]
        if any(identity in self.claimed for identity in ids) or len(ids) != len(set(ids)):
            raise ValueError("Source candidates have duplicate ownership")
        self.claimed.update(ids)
        self.note(nodes[0], code, outcome, bool(ids), {**(detail or {}), "candidates": len(ids)}, recovered)

    @staticmethod
    def _contents(node, omitted):
        if id(node) in omitted:
            return
        yield node
        if isinstance(node, Tag):
            for child in node.children:
                yield from HtmlDocument._contents(child, omitted)

    def finish(self):
        for identity, node in self.candidates.items():
            if identity not in self.claimed:
                self.note(node, "unexplained-content", CoverageOutcome.FAILED, True,
                          recovered=str(node) if isinstance(node, NavigableString) else _text(node))
        if not self.diagnostics:
            self.note(self.root, "empty-document", CoverageOutcome.EXCLUDED, False)
        return tuple(self.diagnostics)


@dataclass
class _Section:
    unit: LogicalUnit
    level: int = 0
    blocks: list[Block] = field(default_factory=list)
    identifiers: list[Identifier] = field(default_factory=list)
    literals: list[LiteralProjection] = field(default_factory=list)
    context_only: bool = False


class NarrativeHtml:
    """Walk transparent containers and delegate block rendering and specialized regions."""

    def __init__(self, revision, html, title):
        self.revision = revision
        self.document = HtmlDocument(html)
        self.blocks = HtmlBlocks(self.document, self._region)
        self.python = PythonEvidence(self.document, self.blocks)
        self.title = title
        self.path = revision.source.source.removesuffix(".html").strip("/")
        self.is_configuration = self.path.rsplit("/", 1)[-1] == "configurations-ref"
        self.is_release_notes = self.path.rsplit("/", 1)[-1] == "release_notes"
        self.releases = ReleaseNotes(self)
        self.sections = []
        self.sections_by_key = {}
        self.preamble = None
        self.heading_nodes = set()
        self.logical_keys = set()

    def _region(self, node):
        tabs = self.blocks.tab_sets.get(id(node), ())
        if any(not binding["theme"] for _, _, _, binding in tabs):
            return "instructional-tab-set"
        if python_definition(node):
            return "python-definition"
        if node.name == "table" and "autosummary" in _classes(node):
            return "python-autosummary"
        if node.name == "redoc" or (
            node.get("id") in VIEWER_IDS
            and not _text(node) and not node.find(MEDIA)
        ):
            return "deferred-openapi-viewer"
        return None

    def _start(self, node, heading, parent, *, kind=UnitKind.NARRATIVE, semantic=(),
               metadata=None, use_anchors=True, title=None, anchor_nodes=(), context_only=False,
               subject_release=None, subject_date=None):
        locator = self.document.locator(node)
        candidates = [node, *anchor_nodes]
        if heading is not None and heading is not node:
            candidates.append(heading)
        for boundary in tuple(candidates):
            if boundary is self.document.root:
                continue
            aliases = []
            for sibling in boundary.previous_siblings:
                if isinstance(sibling, Comment) or isinstance(sibling, NavigableString) and not sibling.strip():
                    continue
                if (not isinstance(sibling, Tag) or sibling.name not in {"a", "span"}
                        or sibling.get("href") or sibling.find(True) or sibling.get_text(strip=True)):
                    break
                aliases.append(sibling)
            candidates.extend(reversed(aliases))
        anchors = self.document.valid_anchors(candidates) if use_anchors else ()
        source = self.revision.source
        key_components = semantic or anchors[:1]
        key = source.logical_key(
            kind, semantic=key_components, structural=None if key_components else locator,
        )
        if key in self.logical_keys:
            key = source.logical_key(kind, semantic=key_components, structural=locator)
            if kind in (UnitKind.CONFIGURATION, UnitKind.PYTHON_SYMBOL):
                code = "ambiguous-configuration-key" if kind == UnitKind.CONFIGURATION else "ambiguous-python-key"
                self.document.note(node, code, CoverageOutcome.UNSUPPORTED, True,
                                   {"semantic": list(semantic)}, recovered=str(node))
            else:
                self.document.note(node, "logical-key-collision", CoverageOutcome.EXTRACTED, False)
        self.logical_keys.add(key)
        title = title or (_text(heading) if heading else self.title)
        context = parent.unit.context if parent else ()
        if parent and parent.unit.kind == UnitKind.PYTHON_SYMBOL:
            parent_signature = next((block for block in parent.blocks
                                     if block.role == "signature" and block.local), None)
            if parent_signature:
                context = (*context, BlockSlice(parent.unit.ref(parent_signature),
                            TextRange(0, len(parent_signature.search_text)), Attribution.INHERITED))
        section = _Section(LogicalUnit(
            key, kind, title, locator, parent_key=parent.unit.key if parent else None,
            anchor=anchors[0] if anchors else (parent.unit.anchor if parent else None),
            aliases=anchors[1:], subject_release=subject_release, subject_date=subject_date,
            metadata={**(metadata or {}), "own_anchor": anchors[0] if anchors else None},
        ), int(heading.name[1]) if heading else 0, context_only=context_only)
        self.sections.append(section)
        self.sections_by_key[key] = section
        if not anchors and heading is not None:
            self.document.note(heading, "citation-fallback", CoverageOutcome.EXTRACTED, False,
                               {"anchor": section.unit.anchor})
        if heading is not None:
            self.heading_nodes.add(id(heading))
            label = self.blocks.emit([heading], role="heading", local=False)
            if label is not None:
                self._add(section, label)
                if label.search_text:
                    context = (*context, BlockSlice(section.unit.ref(label),
                                TextRange(0, len(label.search_text)), Attribution.INHERITED))
        section.unit = replace(section.unit, context=context)
        return section

    def _add(self, section, block):
        section.blocks.append(block)
        self.releases.record(section, block, *self.blocks.sources(block))
        for locator, value, kind in self.blocks.literals(block):
            ref = section.unit.ref(block)
            section.literals.append(LiteralProjection(ref, locator, value))
            if kind == "inline_code":
                section.identifiers.append(Identifier(kind, value, locator, ref))

    def _emit(self, nodes, owner, *, omissions=()):
        block = self.blocks.emit(nodes, omissions=omissions, delegate=lambda node: self._delegate_python(node, owner))
        if block is None:
            return
        self._add(owner or self._preamble(), block)

    def handle_region(self, node, owner, reason):
        """Specialized traversal can override this boundary and use the same DOM ledger."""
        if self._delegate_python(node, owner):
            return
        self.document.claim([node], reason, CoverageOutcome.UNSUPPORTED, recovered=str(node),
                            detail={"empty_shell": not self.blocks.has_viewer_content(node)})

    def _delegate_python(self, node, owner):
        tabs = self.blocks.tab_sets.get(id(node), ())
        if any(not binding["theme"] for _, _, _, binding in tabs):
            owner = owner or self._preamble()
            controls = set()
            for label, control, panel, binding in tabs:
                controls.update(map(id, (label, control, panel)))
                section = self._start(panel, None, owner, title=binding["label"], use_anchors=False,
                                      metadata={"tab_binding": binding})
                label_block = self.blocks.emit([label], role="tab-label", local=False)
                if label_block is not None:
                    self._add(section, label_block)
                    if label_block.search_text:
                        context = (*section.unit.context, BlockSlice(section.unit.ref(label_block),
                                   TextRange(0, len(label_block.search_text)), Attribution.INHERITED))
                        section.unit = replace(section.unit, context=context)
                self._walk(panel, section, headings=False)
            self._walk(node, owner, children=[child for child in node.children if id(child) not in controls],
                       headings=False)
            return True
        if python_definition(node):
            self._python_definition(node, self._python_parent(owner))
            return True
        if node.name == "table" and "autosummary" in _classes(node):
            omitted = tuple((row, "redundant-autosummary-row", CoverageOutcome.EXCLUDED)
                            for row in self.python.redundant_rows(node))
            # Render the table itself as a normal block. Its nested definitions still delegate.
            self._emit_autosummary(node, owner, omitted)
            return True
        return False

    def _emit_autosummary(self, node, owner, omissions):
        block = self.blocks.emit([node], omissions=omissions, skip_region=node,
                                 delegate=lambda child: self._delegate_python(child, owner))
        if block is not None:
            self._add(owner or self._preamble(), block)

    def _preamble(self):
        if self.preamble is None:
            self.preamble = self._start(self.document.root, None, None)
        return self.preamble

    def _walk(self, container, base, inherited_stack=(), *, children=None, headings=True):
        stack = list(inherited_stack)
        inline = []
        nodes = list(container.children if children is None else children)
        consumed = 0
        for index, node in enumerate(nodes):
            if index < consumed:
                continue
            if id(node) in self.heading_nodes or isinstance(node, (Comment, Doctype)):
                continue
            if isinstance(node, NavigableString) or node.name in self.blocks.inline_tags:
                inline.append(node)
                continue
            owner = stack[-1] if stack else base
            if inline:
                self._emit(inline, owner)
                inline = []
            heading = self._boundary_heading(node) if headings and (self.is_configuration or self.is_release_notes) else None
            group = group_name(heading) if self.is_configuration else None
            if self.is_configuration and heading is not None and not group and _text(heading).startswith("["):
                self.document.note(heading, "unrecognized-configuration-group", CoverageOutcome.UNSUPPORTED, True,
                                   recovered=_text(heading))
            if headings and self.is_configuration and node.name == "dl" and "field-list" in _classes(node):
                self.document.note(node, "unscoped-configuration-fields", CoverageOutcome.UNSUPPORTED, True,
                                   recovered=str(node))
            if group:
                while stack and stack[-1].level >= int(heading.name[1]):
                    stack.pop()
                parent = stack[-1] if stack else base
                if node.name == "section":
                    self._configuration_group(node, heading, tuple(node.children), parent, group)
                else:
                    consumed = self._heading_end(nodes, index, heading)
                    self._configuration_group(node, heading, nodes[index + 1:consumed], parent, group)
            elif self.is_release_notes and release_candidate(heading):
                while stack and stack[-1].level >= int(heading.name[1]):
                    stack.pop()
                parent = stack[-1] if stack else base
                if node.name == "section":
                    self.releases.extract(node, heading, node.children, parent)
                else:
                    consumed = self._heading_end(nodes, index, heading)
                    self.releases.extract(node, heading, nodes[index + 1:consumed], parent)
            elif headings and node.name in HEADINGS:
                while stack and stack[-1].level >= int(node.name[1]):
                    stack.pop()
                stack.append(self._start(node, node, stack[-1] if stack else base))
            elif reason := self._region(node):
                self.handle_region(node, owner, reason)
            elif headings and node.name == "section":
                observed_heading = _heading(node)
                name = module_name(node, observed_heading)
                if name:
                    self._python_module(node, observed_heading, base, name)
                else:
                    self._walk(node, self._start(node, observed_heading, base))
            elif node.name in TRANSPARENT and not (
                self.blocks.is_admonition(node) or self.blocks.exclusion(node)
            ):
                self._walk(node, base, tuple(stack), headings=headings)
            else:
                self._emit([node], owner)
        if inline:
            self._emit(inline, stack[-1] if stack else base)

    @staticmethod
    def _boundary_heading(node):
        if not isinstance(node, Tag):
            return None
        if node.name in HEADINGS:
            return node
        if node.name == "section":
            return _heading(node)
        return None

    def _heading_end(self, nodes, start, heading):
        level = int(heading.name[1])
        for index in range(start + 1, len(nodes)):
            following = self._boundary_heading(nodes[index])
            if following is not None and int(following.name[1]) <= level:
                return index
        return len(nodes)

    def _configuration_group(self, node, heading, children, parent, group):
        section = self._start(
            node, heading, parent, kind=UnitKind.CONFIGURATION, semantic=(group,),
            metadata={"configuration_role": "group", "group": group},
        )
        intro = []
        consumed = 0
        for index, child in enumerate(children):
            if index < consumed or id(child) in self.heading_nodes:
                continue
            child_heading = self._boundary_heading(child)
            name = option_name(child_heading, heading)
            if name is None:
                if child_heading is not None or isinstance(child, Tag) and child.name == "section":
                    self.document.note(child, "unrecognized-configuration-structure", CoverageOutcome.UNSUPPORTED,
                                       True, recovered=str(child))
                intro.append(child)
                continue
            self._group_prose(node, section, intro)
            intro = []
            if child.name == "section":
                body = tuple(child.children)
            else:
                consumed = self._heading_end(children, index, child_heading)
                body = children[index + 1:consumed]
            self._configuration_option(child, child_heading, body, section, group, *name)
        self._group_prose(node, section, intro)

    def _group_prose(self, container, group, nodes):
        first = next((node for node in nodes if (
            isinstance(node, Tag) and (node.get_text(strip=True) or node.find(MEDIA))
            or isinstance(node, NavigableString) and not isinstance(node, Comment) and node.strip()
        )), None)
        if first is None:
            # Empty alias and wrapper nodes still flow through normal coverage handling.
            self._walk(container, group, children=nodes, headings=False)
            return
        prose = self._start(first, None, group, use_anchors=False, title=f"{group.unit.title} overview")
        self._walk(container, prose, children=nodes, headings=False)

    def _configuration_option(self, node, heading, body, group, group_name_value, name, status):
        option = self._start(
            node, heading, group, kind=UnitKind.CONFIGURATION, semantic=(group_name_value, name),
            metadata={"configuration_role": "option", "group": group_name_value, "option": name,
                      "heading_status": status},
        )
        self._walk(node, option, children=body, headings=False)
        unit = replace(option.unit, blocks=tuple(option.blocks))
        fields, annotations, variables = ConfigurationEvidence(self.document, self.blocks).collect(
            (child for child in body if child is not heading), unit,
        )
        option.unit = replace(option.unit, metadata={
            **option.unit.metadata, "fields": fields, "version_annotations": annotations,
        })
        option.identifiers.insert(0, Identifier(
            "configuration_key", name, self.document.locator(heading),
            option.unit.ref(option.blocks[0]) if option.blocks else None, context_key=group_name_value,
        ))
        variable_locations = {identifier.locator for identifier in variables}
        option.identifiers = [
            item for item in option.identifiers
            if item.kind != "inline_code" or item.locator not in variable_locations
        ] + variables

    def _python_parent(self, owner):
        current = owner
        while current is not None:
            if current.unit.kind == UnitKind.PYTHON_SYMBOL:
                return current
            current = self.sections_by_key.get(current.unit.parent_key)
        return owner

    def _python_module(self, node, heading, parent, name):
        section = self._start(node, heading, parent, kind=UnitKind.PYTHON_SYMBOL,
                              semantic=("module", name), metadata={"symbol_kind": "module", "qualified_name": name})
        section.identifiers.append(Identifier("python_symbol", name, self.document.locator(node),
                                              section.unit.ref(section.blocks[0]) if section.blocks else None))
        self._walk(node, section)

    def _python_definition(self, definition, parent):
        kind = self.python.kind(definition)
        if not definition.find("dt", recursive=False):
            self.document.note(definition, "missing-python-signature", CoverageOutcome.UNSUPPORTED, True,
                               recovered=str(definition))
        declared = {}
        for group in self.python.groups(definition, kind):
            if not isinstance(group, DefinitionGroup):
                self.document.note(group, "orphan-python-definition-content", CoverageOutcome.UNSUPPORTED, True,
                                   recovered=str(group))
                self._emit([group], parent)
                continue
            members = {}
            for signature in group.signatures:
                name = signature.qualified_name
                section = declared.get(name) if name else None
                if section is None:
                    section = self._new_python_symbol(definition, signature, kind, parent)
                    if name:
                        declared[name] = section
                self._add_python_signature(section, signature)
                members[section.unit.key] = section
            if not group.descriptions:
                term = group.signatures[0].node
                self.document.note(term, "missing-python-description", CoverageOutcome.UNSUPPORTED, True,
                                   recovered=str(term))
            elif len(members) == 1:
                self._python_description(next(iter(members.values())), group.descriptions)
            else:
                self._shared_python_description(parent, tuple(members.values()), group.descriptions)

    def _new_python_symbol(self, definition, signature, kind, parent):
        name = signature.qualified_name
        node = signature.node
        title = name or signature.short_name or _text(node) or "Python definition"
        extra = (definition,) if len(definition.find_all("dt", recursive=False)) == 1 else ()
        section = self._start(
            node, None, parent, kind=UnitKind.PYTHON_SYMBOL, title=title, anchor_nodes=extra,
            semantic=(kind, name) if name else (),
            metadata={"symbol_kind": kind, "qualified_name": name, "signatures": []},
        )
        if not name:
            self.document.note(node, "structural-python-identity", CoverageOutcome.UNSUPPORTED, True,
                               recovered=str(node))
        if not section.unit.metadata["own_anchor"]:
            self.document.note(node, "citation-fallback", CoverageOutcome.EXTRACTED, False,
                               {"anchor": section.unit.anchor})
        return section

    def _add_python_signature(self, section, signature):
        links = source_links(signature.node)
        omissions = tuple((link, "python-source-link", CoverageOutcome.EXTRACTED) for link in links)
        block = self.blocks.emit([signature.node], role="signature", omissions=omissions)
        if block is None or not block.search_text.strip():
            self.document.note(signature.node, "empty-python-signature", CoverageOutcome.UNSUPPORTED, True,
                               recovered=str(signature.node))
            if block is not None:
                self._add(section, block)
            return
        self._add(section, block)
        metadata = self.python.signature_metadata(signature, block, links)
        section.unit.metadata["signatures"].append(metadata)
        if signature.qualified_name and signature.evidence in ("anchor", "signature"):
            section.identifiers.append(Identifier(
                "python_symbol", signature.qualified_name, self.document.locator(signature.node), section.unit.ref(block),
            ))
        aliases = self.document.valid_anchors([signature.node])
        own_anchor = section.unit.metadata["own_anchor"]
        anchors = tuple(dict.fromkeys((*section.unit.aliases, *(alias for alias in aliases if alias != own_anchor))))
        section.unit = replace(section.unit, aliases=anchors)

    def _python_description(self, section, descriptions):
        for description in descriptions:
            self._walk(description, section, headings=False)
        metadata = self.python.description_metadata(descriptions)
        for key, values in metadata.items():
            section.unit.metadata.setdefault(key, []).extend(values)

    def _shared_python_description(self, parent, members, descriptions):
        shared = self._start(descriptions[0], None, parent, use_anchors=False, context_only=True,
                             title="Shared Python description", metadata={"python_shared_body": True})
        if any(description.find("dl", class_="py") for description in descriptions):
            self.document.note(descriptions[0], "nested-symbol-in-shared-description", CoverageOutcome.UNSUPPORTED,
                               True, recovered=str(descriptions[0]))
        self._python_description(shared, descriptions)
        refs = tuple(shared.unit.ref(block) for block in shared.blocks)
        for section in members:
            section.unit = replace(section.unit, shared_body=(*section.unit.shared_body, *refs))
            section.identifiers.extend(replace(item, attribution=Attribution.SHARED) for item in shared.identifiers)

    def extract(self, policy=DEFAULT_POLICY):
        self._walk(self.document.root, None)
        units = tuple(replace(
            section.unit, blocks=tuple(section.blocks), literals=tuple(section.literals),
            identifiers=tuple(section.identifiers),
            searchable=not section.context_only and (
                bool(section.unit.shared_body) or any(block.local and block.search_text for block in section.blocks)
            ),
        ) for section in self.sections)
        return build_extraction(self.revision, units, self.document.finish(), policy=policy)


def extract_narrative_html(revision: SourceRevision, html: str, *, title: str,
                           policy: ChunkPolicy = DEFAULT_POLICY) -> ExtractionResult:
    """Build narrative rows from one stored fragment. No fetch or database access."""
    if revision.source.kind != SourceKind.HTML:
        raise ValueError("Narrative extraction requires an HTML revision")
    return NarrativeHtml(revision, html, title).extract(policy)
