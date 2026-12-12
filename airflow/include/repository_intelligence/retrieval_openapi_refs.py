"""Local OpenAPI pointer resolution and schema reference inventory."""

from collections import defaultdict
from dataclasses import dataclass
import re
from urllib.parse import unquote

from .retrieval_extraction import SourceLocator


METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
COMPONENTS = {
    "schemas": "schema", "parameters": "parameter", "responses": "response",
    "requestBodies": "request_body", "headers": "header", "examples": "example",
    "links": "link", "pathItems": "path_item", "securitySchemes": "security_scheme",
    "callbacks": "callback",
}
SCHEMA_MAPS = {"properties", "patternProperties", "$defs", "definitions", "dependentSchemas"}
SCHEMA_ARRAYS = {"allOf", "anyOf", "oneOf", "prefixItems"}
SCHEMA_FIELDS = {
    "items", "additionalItems", "additionalProperties", "not", "if", "then", "else", "contains",
    "propertyNames", "unevaluatedProperties", "unevaluatedItems", "contentSchema",
}
SCHEMA_KEYS_31 = {
    "$schema", "$id", "$anchor", "$dynamicAnchor", "$dynamicRef", "$defs", "const", "prefixItems",
    "if", "then", "else", "dependentSchemas", "patternProperties", "unevaluatedProperties",
    "unevaluatedItems", "propertyNames", "contains", "contentSchema", "examples",
}
MAP_CHILDREN = {
    "paths": {"*": "path_item"}, "parameters": {"*": "parameter"},
    "responses": {"*": "response"}, "content": {"*": "media"},
    "headers": {"*": "header"}, "examples": {"*": "example"}, "links": {"*": "link"},
}
CHILDREN = {
    "document": {"paths": "paths", "components": "components"},
    "path_item": {"parameters": "parameters", **dict.fromkeys(METHODS, "operation")},
    "operation": {"parameters": "parameters", "requestBody": "request_body", "responses": "responses"},
    "parameter": {"schema": "schema", "content": "content", "examples": "examples"},
    "header": {"schema": "schema", "content": "content", "examples": "examples"},
    "request_body": {"content": "content"},
    "response": {"content": "content", "headers": "headers", "links": "links"},
    "media": {"schema": "schema", "examples": "examples", "encoding": "encodings"},
    "encodings": {"*": "encoding"},
    "encoding": {"headers": "headers"},
    **MAP_CHILDREN,
}
TARGET_MARKERS = {
    "parameter": {"name", "in"}, "response": {"description"},
    "request_body": {"content"}, "security_scheme": {"type"},
}

Pointer = tuple[str, ...]


def location(parts: Pointer) -> str:
    return SourceLocator.pointer(parts).value


class PointerError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def resolve_pointer(root, reference):
    """Resolve a URI-fragment JSON Pointer using exact, unescaped mapping keys."""
    if not isinstance(reference, str):
        raise PointerError("invalid", "Reference must be a string")
    if not reference.startswith("#"):
        raise PointerError("unsupported_external", "External reference was not fetched")
    try:
        fragment = reference[1:]
        if re.search(r"%(?![0-9a-fA-F]{2})", fragment):
            raise ValueError("Invalid percent escape")
        decoded = unquote(fragment, errors="strict")
    except ValueError as error:
        raise PointerError("invalid", str(error)) from error
    if decoded and not decoded.startswith("/"):
        raise PointerError("unsupported_anchor", "Local fragment is not a JSON Pointer")
    target, pointer = root, []
    for part in decoded.split("/")[1:]:
        if re.search(r"~(?![01])", part):
            raise PointerError("invalid", "Invalid JSON Pointer escape")
        token = part.replace("~1", "/").replace("~0", "~")
        if isinstance(target, dict) and token in target:
            target = target[token]
        elif isinstance(target, list) and re.fullmatch(r"0|[1-9][0-9]*", token) and len(token) < 12 and int(token) < len(target):
            target = target[int(token)]
        else:
            raise PointerError("unresolved", f"Pointer token {token!r} is not present")
        pointer.append(token)
    return tuple(pointer), target


def _expected(target, path, kind, dialect):
    if dialect == "3.0" and path[:2] == ("components", "pathItems"):
        return False
    if len(path) == 3 and path[0] == "components" and COMPONENTS.get(path[1], kind) != kind:
        return False
    if kind == "schema" and isinstance(target, bool):
        return dialect == "3.1"
    if not isinstance(target, dict):
        return False
    if "$ref" in target:
        return True
    if kind in TARGET_MARKERS:
        return TARGET_MARKERS[kind] <= target.keys()
    if kind == "path_item":
        return not target or bool(target.keys() & (METHODS | {"parameters", "servers", "summary", "description"}))
    return True


def structured_nodes(value, pointer, kind, *, schema_root=None, unsupported_base=False):
    """Walk only OpenAPI and schema positions. Examples and defaults are data."""
    if isinstance(value, list) and kind == "parameters":
        for index, child in enumerate(value):
            yield from structured_nodes(child, (*pointer, str(index)), "parameter")
        return
    if kind == "schema":
        schema_root = pointer if schema_root is None else schema_root
        unsupported_base = unsupported_base or isinstance(value, dict) and "$id" in value
    yield pointer, value, kind, schema_root, unsupported_base
    if not isinstance(value, dict):
        return
    for key, child in value.items():
        sub = (*pointer, key)
        if kind == "components" and key in COMPONENTS and isinstance(child, dict):
            for name, definition in child.items():
                yield from structured_nodes(definition, (*sub, name), COMPONENTS[key])
        elif kind == "schema":
            if key in SCHEMA_MAPS and isinstance(child, dict):
                for name, schema in child.items():
                    yield from structured_nodes(schema, (*sub, name), "schema",
                                                schema_root=schema_root, unsupported_base=unsupported_base)
            elif key in SCHEMA_ARRAYS and isinstance(child, list):
                for index, schema in enumerate(child):
                    yield from structured_nodes(schema, (*sub, str(index)), "schema",
                                                schema_root=schema_root, unsupported_base=unsupported_base)
            elif key in SCHEMA_FIELDS:
                yield from structured_nodes(child, sub, "schema", schema_root=schema_root,
                                            unsupported_base=unsupported_base)
        else:
            mapping = CHILDREN.get(kind, {})
            child_kind = mapping.get(key, mapping.get("*"))
            if child_kind:
                yield from structured_nodes(child, sub, child_kind)


@dataclass(frozen=True)
class Reference:
    pointer: Pointer
    kind: str
    raw: object
    resolution: str
    target: Pointer | None = None
    reason: str | None = None
    siblings: tuple[str, ...] = ()

    def record(self, expansion="not_requested"):
        return {
            "occurrence": location(self.pointer), "kind": self.kind, "reference": self.raw,
            "resolution": self.resolution, "definition": location(self.target) if self.target is not None else None,
            "expansion": expansion, "reason": self.reason, "unsupported_siblings": list(self.siblings),
        }


class References:
    def __init__(self, root, dialect):
        self.root = root
        self.dialect = dialect
        self.sites = {}
        self.values = {}
        self.graph = defaultdict(list)
        self.cycles = set()
        inventory = list(structured_nodes(root, (), "document"))
        self.kinds = {pointer: kind for pointer, _, kind, _, _ in inventory}
        for pointer, node, kind, schema_root, unsupported_base in inventory:
            if schema_root is not None and schema_root != pointer:
                parent = pointer[:-1]
                while self.kinds.get(parent) != "schema":
                    parent = parent[:-1]
                self.graph[parent].append((pointer, None))
            if isinstance(node, dict):
                for key in ("$ref", "$dynamicRef"):
                    if key in node and (key == "$ref" or kind == "schema"):
                        ref = self._reference(pointer, node, kind, unsupported_base, key)
                        self.sites[ref.pointer] = ref
                        if ref.resolution == "resolved" and schema_root is not None:
                            self.graph[pointer].append((ref.target, ref.pointer))
        self._find_cycles()

    def _reference(self, pointer, node, kind, unsupported_base, key):
        raw = node[key]
        site = (*pointer, key)
        allowed = (
            set(node) if kind == "path_item" or kind == "schema" and self.dialect == "3.1"
            else {"$ref", "summary", "description"} if self.dialect == "3.1" else {"$ref"}
        )
        siblings = tuple(name for name in node if name not in allowed)
        if key == "$dynamicRef" or unsupported_base:
            return Reference(site, kind, raw, "unsupported_base", reason="Unsupported dynamic reference or schema base",
                             siblings=siblings)
        try:
            target, value = resolve_pointer(self.root, raw)
        except PointerError as error:
            return Reference(site, kind, raw, error.status, reason=str(error), siblings=siblings)
        if self.kinds.get(target, kind) != kind or target[:1] == ("info",) or not _expected(value, target, kind, self.dialect):
            return Reference(site, kind, raw, "invalid_target", target, "Unexpected reference target kind", siblings)
        self.values[site] = value
        return Reference(site, kind, raw, "resolved", target, siblings=siblings)

    def effective(self, node, pointer):
        """Remove ignored 3.0 siblings at recognized reference sites only."""
        if self.dialect != "3.0" or not isinstance(node, (dict, list)):
            return node
        if isinstance(node, list):
            return [self.effective(value, (*pointer, str(index))) for index, value in enumerate(node)]
        ref = self.sites.get((*pointer, "$ref"))
        ignored = ref.siblings if ref else ()
        return {key: self.effective(value, (*pointer, key))
                for key, value in node.items() if key not in ignored}

    def _find_cycles(self):
        # A depth-first back edge is a cycle. Completed branches can be shared safely.
        completed = set()
        for root in self.graph:
            if root in completed:
                continue
            active = {root}
            stack = [(root, iter(self.graph[root]), None)]
            while stack:
                current, edges, _ = stack[-1]
                edge = next(edges, None)
                if edge is None:
                    stack.pop()
                    active.remove(current)
                    completed.add(current)
                    continue
                target, reference = edge
                if target in active:
                    if reference is None:
                        for ancestor, _, incoming in reversed(stack):
                            if ancestor == target:
                                break
                            if incoming is not None:
                                reference = incoming
                                break
                    if reference is not None:
                        self.cycles.add(reference)
                elif target in self.graph and target not in completed:
                    active.add(target)
                    stack.append((target, iter(self.graph[target]), reference))
