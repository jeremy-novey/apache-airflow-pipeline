"""Strict, bounded loading of OpenAPI YAML into JSON-compatible data."""

from dataclasses import dataclass
import math
import re

import yaml
from yaml import events, nodes


@dataclass(frozen=True)
class YamlLimits:
    max_bytes: int = 2 * 1024 * 1024
    max_depth: int = 64
    max_nodes: int = 150_000
    max_alias_expansion: int = 0

    def __post_init__(self):
        if min(self.max_bytes, self.max_depth, self.max_nodes) < 1 or self.max_alias_expansion < 0:
            raise ValueError("Invalid YAML resource limits")


class OpenApiParseError(ValueError):
    pass


class _Loader(yaml.SafeLoader):
    # JSON-compatible implicit scalars. In particular, keep yes/no and dates as authored strings.
    yaml_implicit_resolvers = {}

    def construct_mapping(self, node, deep=False):
        mapping = {}
        for key, value in node.value:
            if not isinstance(key, nodes.ScalarNode):
                raise OpenApiParseError("OpenAPI mappings require scalar keys")
            # Preserve spelling for numeric and other plain keys, including response codes.
            name = key.value
            if name in mapping:
                raise OpenApiParseError(f"Duplicate YAML key {name!r} at {key.start_mark}")
            mapping[name] = self.construct_object(value, deep=deep)
        return mapping


TAG = "tag:yaml.org,2002:"
TAGS = frozenset(TAG + kind for kind in ("null", "bool", "int", "float", "str", "map", "seq"))
for kind, pattern, starts in (
    ("null", r"^(?:null|)$", ["n", ""]),
    ("bool", r"^(?:true|false)$", ["t", "f"]),
    ("int", r"^-?(?:0|[1-9][0-9]*)$", "-0123456789"),
    ("float", r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+(?:[eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+)$", "-0123456789"),
):
    _Loader.add_implicit_resolver(TAG + kind, re.compile(pattern), starts)


@dataclass
class _Collection:
    anchor: str | None
    size: int = 1
    depth: int = 1


def _preflight(text, limits):
    collections = []
    anchors, declared = {}, set()
    count = alias_expansion = 0

    def add_child(size, depth):
        if len(collections) + depth > limits.max_depth:
            raise OpenApiParseError("YAML nesting depth limit exceeded")
        if collections:
            parent = collections[-1]
            parent.size += size
            parent.depth = max(parent.depth, 1 + depth)

    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        if isinstance(event, events.AliasEvent):
            if not limits.max_alias_expansion:
                raise OpenApiParseError("YAML alias expansion limit exceeded")
            if event.anchor not in anchors:
                raise OpenApiParseError("Recursive or unresolved YAML alias")
            size, depth = anchors[event.anchor]
            alias_expansion += size
            if alias_expansion > limits.max_alias_expansion:
                raise OpenApiParseError("YAML alias expansion limit exceeded")
            add_child(size, depth)
        elif isinstance(event, (events.ScalarEvent, events.CollectionStartEvent)):
            count += 1
            if count > limits.max_nodes:
                raise OpenApiParseError("YAML node count limit exceeded")
            if event.tag is not None and event.tag not in TAGS:
                raise OpenApiParseError(f"Unsupported YAML tag {event.tag!r}")
            if event.anchor:
                if event.anchor in declared:
                    raise OpenApiParseError("Duplicate YAML anchor")
                declared.add(event.anchor)
            if isinstance(event, events.CollectionStartEvent):
                if len(collections) >= limits.max_depth:
                    raise OpenApiParseError("YAML nesting depth limit exceeded")
                collections.append(_Collection(event.anchor))
            else:
                add_child(1, 0)
                if event.anchor:
                    anchors[event.anchor] = (1, 0)
        elif isinstance(event, events.CollectionEndEvent):
            frame = collections.pop()
            add_child(frame.size, frame.depth)
            if frame.anchor:
                anchors[frame.anchor] = (frame.size, frame.depth)


def _finite(value):
    if isinstance(value, str):
        if "\0" in value:
            raise OpenApiParseError("NUL is unsupported in OpenAPI text")
        value.encode("utf-8")
    if isinstance(value, float) and not math.isfinite(value):
        raise OpenApiParseError("Nonfinite YAML numbers are unsupported")
    if isinstance(value, dict):
        for key, child in value.items():
            _finite(key)
            _finite(child)
    elif isinstance(value, list):
        for child in value:
            _finite(child)


def parse_openapi_yaml(text: str, limits: YamlLimits = YamlLimits()) -> dict:
    try:
        if len(text.encode("utf-8")) > limits.max_bytes:
            raise OpenApiParseError("YAML input byte limit exceeded")
        _preflight(text, limits)
        root = yaml.load(text, Loader=_Loader)
        _finite(root)
    except OpenApiParseError:
        raise
    except (yaml.YAMLError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as error:
        raise OpenApiParseError(str(error)) from error
    if not isinstance(root, dict):
        raise OpenApiParseError("The OpenAPI root must be a mapping")
    version = root.get("openapi")
    if not isinstance(version, str) or not re.fullmatch(r"3\.[01]\.\d+", version):
        raise OpenApiParseError("The OpenAPI version must be 3.0.x or 3.1.x")
    if not isinstance(root.get("info"), dict) or not isinstance(root.get("paths"), dict):
        raise OpenApiParseError("OpenAPI info and paths must be mappings")
    return root
