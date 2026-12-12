"""Deterministic operation extraction from one observed OpenAPI YAML revision."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from importlib.metadata import version
import re

from .retrieval_chunking import DEFAULT_POLICY, ChunkPolicy, build_extraction, extraction_fingerprint
from .retrieval_extraction import (
    Attribution, Block, BlockKind, BlockRef, BlockSlice, CoverageDiagnostic, CoverageOutcome,
    ExtractionResult, Identifier, LiteralProjection, LogicalUnit, SourceKind, SourceLocator,
    SourceRevision, TextRange, UnitKind,
)
from .retrieval_identity import canonical_json
from .retrieval_openapi_refs import COMPONENTS, METHODS, SCHEMA_KEYS_31, References, location, structured_nodes
from .retrieval_openapi_yaml import OpenApiParseError, YamlLimits, parse_openapi_yaml


OPENAPI_ALGORITHM = "openapi-v2"
EXTRACTED = CoverageOutcome.EXTRACTED
EXCLUDED = CoverageOutcome.EXCLUDED
FAILED = CoverageOutcome.FAILED
UNSUPPORTED = CoverageOutcome.UNSUPPORTED
TEMPLATE_PARAMETER = re.compile(r"\{([^{}]+)\}")
MARKDOWN_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)
TECHNICAL_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]*")
WRAPPER_OVERRIDES = {kind: ("description",) for kind in (
    "parameter", "response", "request_body", "header", "link", "security_scheme",
)}
WRAPPER_OVERRIDES["example"] = ("description", "summary")


@dataclass(frozen=True)
class OpenApiPolicy:
    yaml: YamlLimits = YamlLimits()
    wrapper_hops: int = 16
    schema_hops: int = 1
    schema_summary_chars: int = 2000

    def __post_init__(self):
        if self.wrapper_hops < 1 or self.schema_hops not in (0, 1) or self.schema_summary_chars < 0:
            raise ValueError("Invalid OpenAPI reference budgets")


DEFAULT_OPENAPI_POLICY = OpenApiPolicy()


def openapi_profile(implementation_files: Mapping[str, bytes], *,
                    policy: OpenApiPolicy = DEFAULT_OPENAPI_POLICY, chunks: ChunkPolicy = DEFAULT_POLICY):
    config = asdict(policy)
    parser_version = version("PyYAML")
    fingerprint = extraction_fingerprint(
        SourceKind.OPENAPI, OPENAPI_ALGORITHM, "PyYAML", parser_version, config, implementation_files,
        policy=chunks,
    )
    return {
        "kind": SourceKind.OPENAPI, "algorithm_version": OPENAPI_ALGORITHM, "parser": "PyYAML",
        "parser_version": parser_version, "config": chunks.profile_config(config), "files": implementation_files,
    }, fingerprint


@dataclass
class _Operation:
    key: str
    occurrence: tuple
    definition: tuple
    title: str
    blocks: list = field(default_factory=list)
    context: list = field(default_factory=list)
    identifiers: list = field(default_factory=list)
    literals: list = field(default_factory=list)
    references: dict = field(default_factory=dict)
    summarized: set = field(default_factory=set)
    exhausted_targets: set = field(default_factory=set)
    schema_sites: dict = field(default_factory=dict)
    summary_size: int = 0

    def block(self, role, text, payload, *, attribution=Attribution.LOCAL, definition=None,
              kind=BlockKind.OTHER, keep_with_next=False):
        locator = SourceLocator.pointer((*self.occurrence, "@retrieval", role, str(len(self.blocks))))
        body = Block(kind, locator, text, payload, role=role, local=attribution == Attribution.LOCAL,
                     provenance={"definition": location(definition) if definition is not None else None,
                                 "operation": location(self.occurrence), "attribution": attribution.value},
                     keep_with_next=keep_with_next)
        self.blocks.append(body)
        ref = BlockRef(self.key, body.key)
        if attribution != Attribution.LOCAL and text:
            self.context.append(BlockSlice(ref, TextRange(0, len(text)), attribution))
        return ref

    def identifier(self, kind, value, pointer, ref, attribution=Attribution.LOCAL):
        if isinstance(value, str) and value:
            self.identifiers.append(Identifier(kind, value, SourceLocator.pointer(pointer), ref, attribution))


class _Extractor:
    def __init__(self, revision, root, policy, resource_url):
        self.revision = revision
        self.root = root
        self.policy = policy
        self.dialect = root["openapi"][:3]
        self.url = resource_url
        self.refs = References(root, self.dialect)
        self.reference_order = {pointer: index for index, pointer in enumerate(self.refs.sites)}
        self.notes = {}
        self.reference_uses = defaultdict(set)
        self.named_components = set()
        self.units = []
        self.operation_ids = defaultdict(list)

    def note(self, pointer, code, outcome, *, substantive=True, recovered=None, **detail):
        locator = SourceLocator.pointer(pointer)
        self.notes.setdefault((locator, code), CoverageDiagnostic(locator, code, outcome, substantive, detail, recovered))

    def extract(self):
        self._inventory()
        for path, value in self.root["paths"].items():
            self._path(path, value)
            if isinstance(value, dict):
                for method in value:
                    pointer = ("paths", path, method)
                    if method in METHODS and (SourceLocator.pointer(pointer), "operation") not in self.notes:
                        self.note(pointer, "unexplained-operation", FAILED, recovered=value[method])
        for key, occurrences in self.operation_ids.items():
            if len(occurrences) > 1:
                for pointer in occurrences:
                    self.note(pointer, "duplicate-operation-id", EXTRACTED, substantive=False, operation_id=key)
        targets = {reference.target[:3] for reference in self.refs.sites.values() if reference.resolution == "resolved"}
        used = {self.refs.sites[pointer].target[:3] for pointer in self.reference_uses
                if self.refs.sites[pointer].resolution == "resolved"} | self.named_components
        for group, entries in self.root.get("components", {}).items() if isinstance(self.root.get("components"), dict) else ():
            if group in COMPONENTS and isinstance(entries, dict):
                for name in entries:
                    pointer = ("components", group, name)
                    referenced = pointer in targets or pointer in used
                    self.note(pointer, "reusable-component", EXTRACTED if referenced else EXCLUDED,
                              substantive=False, referenced=referenced, observed_from_operation=pointer in used)
        for pointer, reference in self.refs.sites.items():
            outcomes = sorted(self.reference_uses[pointer])
            record = reference.record("cycle" if pointer in self.refs.cycles else "not_requested")
            record["operation_expansions"] = outcomes
            self.note(pointer, "reference", EXTRACTED if reference.resolution == "resolved" else UNSUPPORTED,
                      recovered=reference.raw, **record)
            if reference.siblings and self.dialect == "3.0":
                authored = self.root
                for segment in pointer[:-1]:
                    authored = authored[int(segment)] if isinstance(authored, list) else authored[segment]
                self.note(pointer, "ignored-reference-siblings", EXCLUDED,
                          recovered={key: authored[key] for key in reference.siblings},
                          dialect=self.dialect, reference=reference.raw, definition=record["definition"])
            elif reference.siblings:
                self.note(pointer, "unsupported-reference-siblings", UNSUPPORTED,
                          recovered=list(reference.siblings), dialect=self.dialect)
        paths = self.root["paths"]
        viewer_inventory = None
        if all(isinstance(item, dict) and "$ref" not in item for item in paths.values()):
            viewer_inventory = [[method.upper(), path] for path, item in paths.items()
                                for method in item if method in METHODS]
        self.note((), "specification", EXTRACTED, substantive=False, dialect=self.root["openapi"],
                  paths=len(self.root["paths"]), resource_url=self.url,
                  viewer_operation_inventory=viewer_inventory,
                  authored={key: self.root[key] for key in ("info", "tags", "security", "servers", "externalDocs")
                            if key in self.root})
        return tuple(self.units), tuple(self.notes.values())

    def _inventory(self):
        for key in ("webhooks",):
            if key in self.root:
                self.note((key,), f"unsupported-{key}", UNSUPPORTED, recovered=self.root[key])
        for pointer, value, kind, _, _ in structured_nodes(self.root, (), "document"):
            if kind == "schema":
                if isinstance(value, bool) and self.dialect == "3.0" and pointer[-1] != "additionalProperties":
                    self.note(pointer, "unsupported-boolean-schema", UNSUPPORTED, recovered=value)
                elif isinstance(value, dict):
                    if self.dialect == "3.0":
                        keywords = SCHEMA_KEYS_31 & value.keys()
                        if isinstance(value.get("type"), list) or value.get("type") == "null":
                            keywords.add("type")
                    else:
                        keywords = {"nullable", "$id", "$anchor", "$dynamicAnchor", "$dynamicRef"} & value.keys()
                    if keywords:
                        self.note(pointer, "unsupported-schema-keywords", UNSUPPORTED,
                                  recovered={key: value[key] for key in sorted(keywords)}, dialect=self.dialect)
                elif not isinstance(value, bool):
                    self.note(pointer, "malformed-schema", UNSUPPORTED, recovered=value)
            if not isinstance(value, dict):
                continue
            if kind == "operation" and "callbacks" in value:
                self._callback_coverage((*pointer, "callbacks"), value["callbacks"])
            if kind == "path_item" and "security" in value:
                self.note((*pointer, "security"), "unsupported-path-security", UNSUPPORTED, recovered=value["security"])
        components = self.root.get("components", {})
        if not isinstance(components, dict):
            self.note(("components",), "malformed-components", UNSUPPORTED, recovered=components)
        else:
            for key, value in components.items():
                if key == "callbacks":
                    self._callback_coverage(("components", key), value)
                elif key == "pathItems" and self.dialect == "3.0":
                    self.note(("components", key), "unsupported-component-dialect", UNSUPPORTED, recovered=value)
                elif key not in COMPONENTS or not isinstance(value, dict):
                    self.note(("components", key), "unrecognized-component-group", UNSUPPORTED, recovered=value)

    def _callback_coverage(self, pointer, value):
        if value == {}:
            self.note(pointer, "empty-callbacks", EXCLUDED, substantive=False)
        else:
            self.note(pointer, "unsupported-callbacks", UNSUPPORTED, recovered=value)

    def _use(self, operation, ref, expansion):
        key = (ref.pointer, expansion)
        operation.references.setdefault(key, ref.record(expansion))
        self.reference_uses[ref.pointer].add(expansion)

    def _wrapper(self, node, pointer, operation=None):
        """Return a resolved wrapper plus origin. Descriptions and authored siblings stay explicit."""
        seen, chain, overrides = {pointer}, [], []
        current, origin = node, pointer
        while isinstance(current, dict) and "$ref" in current:
            ref = self.refs.sites.get((*origin, "$ref"))
            if ref is None or ref.resolution != "resolved":
                if ref is not None:
                    chain.append((ref, "not_expanded"))
                current = None
                break
            if ref.target in seen:
                chain.append((ref, "cycle"))
                self.note(ref.pointer, "wrapper-cycle", UNSUPPORTED, recovered=ref.raw)
                current = None
                break
            if len(chain) >= self.policy.wrapper_hops:
                chain.append((ref, "wrapper_budget"))
                self.note(ref.pointer, "wrapper-budget", UNSUPPORTED, recovered=ref.raw)
                current = None
                break
            chain.append((ref, "wrapper"))
            if self.dialect == "3.1":
                overrides.append({key: current[key] for key in WRAPPER_OVERRIDES.get(ref.kind, ()) if key in current})
            seen.add(ref.target)
            origin = ref.target
            current = self.refs.values[ref.pointer]
        if operation is not None:
            for ref, expansion in chain:
                self._use(operation, ref, expansion)
        if isinstance(current, dict):
            # Reference Object siblings override only a field the referenced object type supports.
            effective = dict(current)
            for authored in reversed(overrides):
                effective.update(authored)
            current = effective
        return current, origin, chain

    def _path(self, path, node):
        pointer = ("paths", path)
        if not path.startswith("/") or not isinstance(node, dict):
            self.note(pointer, "malformed-path", FAILED, recovered=node)
            if isinstance(node, dict):
                for method in sorted(METHODS & node.keys()):
                    self.note((*pointer, method), "operation", FAILED, recovered=node[method])
            return
        _, _, chain = self._wrapper(node, pointer)
        layers = [(pointer, node)]
        layers.extend((ref.target, self.refs.values[ref.pointer]) for ref, status in chain if status == "wrapper")
        fields = defaultdict(list)
        for source, layer in reversed(layers):
            for name, value in layer.items():
                if name != "$ref":
                    fields[name].append((value, (*source, name)))
        self.note(pointer, "path", EXTRACTED, substantive=False)
        effective = {name: declarations[0] for name, declarations in fields.items() if len(declarations) == 1}
        for name, declarations in fields.items():
            if len(declarations) <= 1:
                continue
            evidence = [{"value": value, "definition": location(origin)} for value, origin in declarations]
            self.note((*pointer, name), "ambiguous-path-item-reference", UNSUPPORTED, recovered=evidence)
            if name in METHODS:
                self.note((*pointer, name), "operation", FAILED, recovered=evidence)
        for method, (value, origin) in effective.items():
            if method in METHODS:
                occurrence = (*pointer, method)
                if not isinstance(value, dict) or "$ref" in value:
                    self.note(occurrence, "operation", FAILED, recovered=value)
                    continue
                self._operation(path, method, value, occurrence, origin, effective, chain)
            elif method not in {"parameters", "servers", "summary", "description", "security"} and not method.startswith("x-"):
                self.note((*pointer, method), "unrecognized-path-field", UNSUPPORTED, recovered=value)

    def _operation(self, path, method, value, occurrence, origin, path_fields, path_refs):
        key = self.revision.source.logical_key(UnitKind.OPENAPI_OPERATION, semantic=(method, path))
        op = _Operation(key, occurrence, origin, f"{method.upper()} {path}")
        for ref, expansion in path_refs:
            self._use(op, ref, expansion)
        operation_id = value.get("operationId")
        if isinstance(operation_id, str) and operation_id:
            self.operation_ids[operation_id].append((*origin, "operationId"))
        else:
            self.note((*occurrence, "operationId"), "missing-or-invalid-operation-id", EXTRACTED,
                      substantive=False, recovered=operation_id)
        identity = op.block("endpoint", "\n".join(filter(None, (op.title,
                            operation_id if isinstance(operation_id, str) else ""))),
                            {"method": method.upper(), "path": path, "operationId": operation_id}, definition=origin)
        op.identifier("http_method", method.upper(), occurrence, identity)
        op.identifier("api_path", path, occurrence[:-1], identity)
        op.identifier("api_operation", op.title, occurrence, identity)
        op.identifier("operation_id", operation_id, (*origin, "operationId"), identity)
        tags = value.get("tags", [])
        if isinstance(tags, list):
            for index, tag in enumerate(tags):
                op.identifier("operation_tag", tag, (*origin, "tags", str(index)), identity)
        else:
            self.note((*origin, "tags"), "malformed-operation-tags", UNSUPPORTED, recovered=tags)
        op.literals.append(LiteralProjection(identity, SourceLocator.pointer(occurrence), op.title))
        specification = {name: self.root["info"][name] for name in ("title", "version") if name in self.root["info"]}
        inherited = {name: item[0] for name, item in path_fields.items() if name in {"summary", "description"}}
        if specification or inherited:
            op.block("specification_context", "\n".join(str(value) for value in (*specification.values(), *inherited.values())),
                     {"specification": specification, "path": inherited}, attribution=Attribution.INHERITED,
                     definition=occurrence[:-1])
        for name, field in value.items():
            if name in {"summary", "description"} and isinstance(field, str) and field:
                ref = op.block(name, field, {name: field}, definition=(*origin, name), kind=BlockKind.PARAGRAPH)
                self._prose_literals(op, field, (*origin, name), ref)
        parameters = self._parameters(op, path, path_fields.get("parameters"), value, origin)
        security = self._security(op, value, origin)
        servers = self._servers(op, path, path_fields, value, origin)
        for item, pointer in parameters:
            self._schema_evidence(op, item, pointer, "parameter")
        if "requestBody" in value:
            self._message(op, "request_body", "Request", value["requestBody"], (*origin, "requestBody"))
        responses = value.get("responses")
        if isinstance(responses, dict):
            for status, response in responses.items():
                self._message(op, "response", f"Response {status}", response, (*origin, "responses", status))
        else:
            self.note((*occurrence, "responses"), "malformed-operation-responses", UNSUPPORTED, recovered=responses)
        for pointer in sorted(op.schema_sites, key=self.reference_order.__getitem__):
            self._expand_schema(op, op.schema_sites[pointer])
        self._reference_identifiers(op)
        self.note(occurrence, "operation", EXTRACTED, method=method.upper(), path=path)
        self.units.append(LogicalUnit(
            key, UnitKind.OPENAPI_OPERATION, op.title, SourceLocator.pointer(occurrence), tuple(op.blocks),
            context=tuple(op.context), identifiers=tuple(op.identifiers), literals=tuple(op.literals),
            metadata={
                "method": method.upper(), "path": path, "operation_id": operation_id,
                "occurrence": location(occurrence), "definition": location(origin), "resource_url": self.url,
                "openapi_version": self.root["openapi"], "api_version": self.root["info"].get("version"),
                "tags": tags, "deprecated": value.get("deprecated"), "external_docs": value.get("externalDocs"),
                "extensions": {key: item for key, item in value.items() if key.startswith("x-")},
                "security": security, "servers": servers, "references": list(op.references.values()),
            },
        ))

    def _parameter_scope(self, op, authored, attribution):
        if authored is None:
            return {}
        values, location_path = authored
        if not isinstance(values, list):
            self.note(location_path, "malformed-parameter-list", UNSUPPORTED, recovered=values)
            return {}
        parameters = {}
        for index, value in enumerate(values):
            occurrence = (*location_path, str(index))
            item, origin, _ = self._wrapper(value, occurrence, op)
            if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k] for k in ("name", "in")):
                code = "unavailable-parameter-wrapper" if isinstance(value, dict) and "$ref" in value else "malformed-parameter"
                self.note(occurrence, code, UNSUPPORTED, recovered=value)
                op.block("unresolved_parameter", "Parameter " + canonical_json(self.refs.effective(value, occurrence)),
                         value, attribution=attribution,
                         definition=occurrence)
                continue
            key = (item["name"], item["in"])
            if key in parameters:
                self.note(occurrence, "duplicate-parameter", UNSUPPORTED, recovered=value, name=key[0], in_=key[1])
                op.block("duplicate_parameter", "Parameter " + canonical_json(self.refs.effective(value, occurrence)), value,
                         attribution=attribution, definition=occurrence)
                # Multiple declarations at the same scope have no unambiguous effective value.
                before = parameters[key]
                if before is not None:
                    original, previous, _, _ = before
                    op.block("duplicate_parameter", "Parameter " + canonical_json(self.refs.effective(original, previous)), original,
                             attribution=attribution, definition=previous)
                parameters[key] = None
            else:
                parameters[key] = (item, origin, attribution, occurrence)
        return parameters

    def _parameters(self, op, path, path_values, operation, origin):
        path_parameters = self._parameter_scope(op, path_values, Attribution.INHERITED)
        operation_parameters = self._parameter_scope(
            op, (operation["parameters"], (*origin, "parameters")) if "parameters" in operation else None,
            Attribution.LOCAL,
        )
        effective = {**path_parameters, **operation_parameters}
        seen_path = set()
        sites = []
        for key, row in effective.items():
            if row is None:
                continue
            item, definition, attribution, occurrence = row
            name, place = key
            if place == "path":
                seen_path.add(name)
                if item.get("required") is not True:
                    self.note(occurrence, "path-parameter-not-required", UNSUPPORTED, recovered=item)
            override = path_parameters.get(key) if key in operation_parameters else None
            projected = self.refs.effective(item, definition)
            ref = op.block(
                "parameter", f"Parameter {name} ({place})\n" + canonical_json(projected),
                {"parameter": projected, "occurrence": location(occurrence),
                 "overrides": location(override[3]) if override else None,
                 "overridden_parameter": override[0] if override else None},
                attribution=attribution, definition=definition,
            )
            op.identifier("parameter_name", name, (*definition, "name"), ref, attribution)
            self._literals(op, item, definition, "parameter", ref)
            sites.append((item, definition))
        missing = [name for name in TEMPLATE_PARAMETER.findall(path) if name not in seen_path]
        if missing:
            self.note(op.occurrence, "missing-path-template-parameter", UNSUPPORTED, recovered=missing)
        return sites

    def _security(self, op, operation, origin):
        source = (*origin, "security") if "security" in operation else ("security",)
        value = operation.get("security", self.root.get("security"))
        declared = "security" in operation or "security" in self.root
        result = {"declared": declared, "effective": value, "origin": location(source) if declared else None,
                  "overrides": self.root.get("security") if "security" in operation else None}
        if not declared:
            return result
        valid = isinstance(value, list) and all(
            isinstance(alternative, dict)
            and all(isinstance(scopes, list) and all(isinstance(scope, str) for scope in scopes)
                    for scopes in alternative.values())
            for alternative in value
        )
        if not valid:
            self.note(source, "malformed-security", UNSUPPORTED, recovered=value)
            result.update(authored=value, effective=None)
            return result
        attribution = Attribution.LOCAL if "security" in operation else Attribution.INHERITED
        ref = op.block("security", "Security: " + canonical_json(value), result, attribution=attribution, definition=source)
        for index, requirement in enumerate(value):
            for name in requirement:
                op.identifier("security_scheme", name, (*source, str(index), name), ref, attribution)
                definition = self.root.get("components", {})
                schemes = definition.get("securitySchemes", {}) if isinstance(definition, dict) else {}
                if isinstance(schemes, dict) and name in schemes:
                    self.named_components.add(("components", "securitySchemes", name))
                    self._wrapper(schemes[name], ("components", "securitySchemes", name), op)
        return result

    def _servers(self, op, path, path_fields, operation, origin):
        if "servers" in operation:
            value, pointer, level = operation["servers"], (*origin, "servers"), "operation"
        elif "servers" in path_fields:
            value, pointer = path_fields["servers"]
            level = "path"
        else:
            value, pointer, level = self.root.get("servers"), ("servers",), "specification"
        declared = level != "specification" or "servers" in self.root
        implicit = level == "specification" and (not declared or value == [])
        effective = [{"url": "/"}] if implicit else value
        qualified = []
        if not isinstance(effective, list) or not all(isinstance(item, dict) and isinstance(item.get("url"), str)
                                                     and item["url"] for item in effective):
            self.note(pointer, "malformed-servers", UNSUPPORTED, recovered=value)
            effective = None
        elif not effective:
            self.note(pointer, "empty-server-override", UNSUPPORTED, recovered=value)
            effective = None
        else:
            for index, item in enumerate(effective):
                url = item["url"]
                if url.startswith(("/", "http://", "https://", "{")) and "?" not in url and "#" not in url:
                    qualified.append((index, url.rstrip("/") + path))
        result = {"scope": level, "declared": declared, "authored": value, "effective": effective, "implicit": implicit,
                  "origin": location(pointer) if declared else None, "qualified_paths": [item[1] for item in qualified],
                  "overrides": {
                      **({"specification": self.root["servers"]}
                         if level != "specification" and "servers" in self.root else {}),
                      **({"path": path_fields["servers"][0]} if level == "operation" and "servers" in path_fields else {}),
                  }}
        attribution = Attribution.LOCAL if level == "operation" else Attribution.INHERITED
        ref = op.block("servers", "Servers: " + canonical_json(effective if effective is not None else value),
                       result, attribution=attribution, definition=pointer if declared else None)
        for index, endpoint in qualified:
            if endpoint != path:
                op.identifier("server_qualified_path", endpoint, (*pointer, str(index), "url"), ref, attribution)
        return result

    def _message(self, op, kind, label, authored, pointer):
        value, origin, _ = self._wrapper(authored, pointer, op)
        if not isinstance(value, dict):
            code = f"unavailable-{kind}-wrapper" if isinstance(authored, dict) and "$ref" in authored else f"malformed-{kind}"
            self.note(pointer, code, UNSUPPORTED, recovered=authored)
            op.block(kind, label + "\n" + canonical_json(self.refs.effective(authored, pointer)),
                     authored, definition=pointer)
            return
        content = value.get("content", {})
        body = {key: item for key, item in value.items() if key != "content"}
        projected = self.refs.effective(body, origin)
        ref = op.block(kind, label + ("\n" + canonical_json(projected) if body else ""),
                       {"definition": projected, "authored_reference": authored if origin != pointer else None},
                       definition=origin, keep_with_next=bool(content))
        if kind == "response":
            op.identifier("response_status", pointer[-1], pointer, ref)
            for name in value.get("headers", {}) if isinstance(value.get("headers", {}), dict) else ():
                op.identifier("response_header", name, (*origin, "headers", name), ref)
        self._literals(op, body, origin, kind, ref)
        if isinstance(body.get("description"), str):
            self._prose_literals(op, body["description"], (*origin, "description"), ref)
        self._schema_evidence(op, value, origin, kind)
        if not isinstance(content, dict):
            self.note((*origin, "content"), "malformed-media-types", UNSUPPORTED, recovered=content)
            op.block("malformed_content", label + "\n" + canonical_json(content), content, definition=origin)
            return
        for media, variant in content.items():
            definition = (*origin, "content", media)
            if not isinstance(variant, dict):
                self.note(definition, "malformed-media-variant", UNSUPPORTED, recovered=variant)
            projected = self.refs.effective(variant, definition)
            ref = op.block(
                "media", f"{label} · {media}\n" + canonical_json(projected),
                {"status": pointer[-1] if kind == "response" else None, "media_type": media, "content": projected},
                definition=definition,
            )
            op.identifier("media_type", media, definition, ref)
            self._literals(op, variant, definition, "media", ref)

    def _literals(self, op, value, pointer, kind, ref):
        for path, node, node_kind, _, _ in structured_nodes(value, pointer, kind):
            if not isinstance(node, dict):
                continue
            node = self.refs.effective(node, path)
            for key in ("example", "default", "examples", "value"):
                if key not in node or key == "value" and node_kind != "example":
                    continue
                if key == "examples" and node_kind != "schema":
                    # Each explicit Example Object contributes its own value.
                    continue
                content = node[key]
                text = content if isinstance(content, str) else canonical_json(content)
                if text:
                    op.literals.append(LiteralProjection(ref, SourceLocator.pointer((*path, key)), text))

    @staticmethod
    def _prose_literals(op, text, pointer, ref):
        for match in MARKDOWN_CODE.finditer(text):
            literal = match[2]
            if len(match[1]) >= 3 and "\n" in literal:
                literal = literal.partition("\n")[2]
            if literal:
                span = (*pointer, f"range[{match.start(2)}:{match.end(2)}]")
                op.literals.append(LiteralProjection(ref, SourceLocator.pointer(span), literal))
                if len(match[1]) == 1 and TECHNICAL_TOKEN.fullmatch(literal):
                    op.identifier("inline_code", literal, span, ref)

    def _schema_evidence(self, op, node, pointer, kind):
        pending, visited = [(node, pointer, kind)], set()
        while pending:
            value, path, role = pending.pop()
            if (path, role) in visited:
                continue
            visited.add((path, role))
            for current, item, item_kind, _, _ in structured_nodes(value, path, role):
                if not isinstance(item, dict):
                    continue
                if item_kind == "schema":
                    for field in ("$ref", "$dynamicRef"):
                        if ref := self.refs.sites.get((*current, field)):
                            op.schema_sites.setdefault(ref.pointer, ref)
                elif "$ref" in item:
                    resolved, origin, _ = self._wrapper(item, current, op)
                    if resolved is not None and origin != current:
                        pending.append((resolved, origin, item_kind))

    def _expand_schema(self, op, reference):
        if reference.resolution != "resolved":
            self._use(op, reference, "not_expanded")
            return
        target = reference.target
        if reference.pointer in self.refs.cycles:
            self._use(op, reference, "cycle")
            return
        if not self.policy.schema_hops:
            self._use(op, reference, "schema_hop_limit")
            return
        schema = self.refs.values[reference.pointer]
        # References inside the target remain visible, even when the summary budget is exhausted.
        for path, node, _, _, _ in structured_nodes(schema, target, "schema"):
            if isinstance(node, dict):
                for field in ("$ref", "$dynamicRef"):
                    if nested := self.refs.sites.get((*path, field)):
                        state = "cycle" if nested.pointer in self.refs.cycles else (
                            "schema_hop_limit" if nested.resolution == "resolved" else "not_expanded"
                        )
                        self._use(op, nested, state)
        if target in op.summarized:
            self._use(op, reference, "already_summarized")
            return
        if target in op.exhausted_targets:
            self._use(op, reference, "budget_limited")
            return
        lines = []
        for line in _schema_lines(target, self.refs.effective(schema, target)):
            cost = len(line) + int(bool(op.summary_size))
            if op.summary_size + cost > self.policy.schema_summary_chars:
                self._use(op, reference, "budget_limited")
                break
            op.summary_size += cost
            lines.append(line)
        else:
            self._use(op, reference, "schema_summary")
        if lines:
            op.summarized.add(target)
            ref = op.block(
                "schema_summary", "\n".join(lines), {"reference": reference.record(), "lines": lines},
                attribution=Attribution.EXPANDED_REFERENCE, definition=target,
            )
            if target:
                op.identifier("schema_name", target[-1], target, ref, Attribution.EXPANDED_REFERENCE)
        else:
            op.exhausted_targets.add(target)

    def _reference_identifiers(self, operation):
        """Retain exact authored pointers independently of any summary budget."""
        blocks = {}
        for pointer in dict.fromkeys(key[0] for key in operation.references):
            ref = self.refs.sites[pointer]
            if not isinstance(ref.raw, str):
                continue
            attribution = Attribution.EXPANDED_REFERENCE
            if pointer[:len(operation.definition)] == operation.definition:
                attribution = Attribution.LOCAL
            elif any(pointer[:len(path)] == path for path in (operation.occurrence[:-1], operation.definition[:-1])):
                attribution = Attribution.INHERITED
            if attribution not in blocks:
                blocks[attribution] = operation.block(
                    "reference_identifiers", "", {"reference_evidence": attribution.value},
                    attribution=attribution,
                )
            block = blocks[attribution]
            operation.identifier("reference_pointer", ref.raw, pointer, block, attribution)
            if ref.target:
                operation.identifier("reference_name", ref.target[-1], pointer, block, attribution)


def _schema_lines(target, schema):
    yield "Schema " + (target[-1] if target else "#")
    if isinstance(schema, bool):
        yield canonical_json(schema)
    elif isinstance(schema, dict):
        for key, value in schema.items():
            if key in {"title", "description", "type", "format", "required", "enum", "const", "default", "nullable",
                       "allOf", "anyOf", "oneOf", "not", "items", "prefixItems", "discriminator", "$ref"}:
                yield f"{key}: {canonical_json(value)}"
            elif key == "properties" and isinstance(value, dict):
                for name, field in value.items():
                    shape = {k: v for k, v in field.items() if k in {"type", "format", "$ref", "nullable"}} if isinstance(
                        field, dict
                    ) else field
                    yield f"{name}: {canonical_json(shape)}"


def extract_openapi(revision: SourceRevision, yaml_text: str, *,
                    policy: OpenApiPolicy = DEFAULT_OPENAPI_POLICY, chunks: ChunkPolicy = DEFAULT_POLICY,
                    resource_url: str | None = None) -> ExtractionResult:
    """Extract only from the supplied revision. No external reference is fetched."""
    if revision.source.kind != SourceKind.OPENAPI:
        raise ValueError("OpenAPI extraction requires an OpenAPI revision")
    if resource_url is None and revision.source.source.startswith(("http://", "https://")):
        resource_url = revision.source.source
    try:
        root = parse_openapi_yaml(yaml_text, policy.yaml)
    except OpenApiParseError as error:
        diagnostic = CoverageDiagnostic(SourceLocator.pointer(()), "openapi-parse-failure", FAILED, True,
                                        {"reason": str(error)})
        return build_extraction(revision, (), (diagnostic,), policy=chunks)
    units, diagnostics = _Extractor(revision, root, policy, resource_url).extract()
    return build_extraction(revision, units, diagnostics, policy=chunks)
