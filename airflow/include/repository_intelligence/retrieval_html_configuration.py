"""Configuration-specific recognition and metadata over the shared HTML DOM."""

import re

from bs4 import Tag

from .retrieval_extraction import CoverageOutcome, Identifier, SourceLocator


GROUP = re.compile(r"^\[([A-Za-z0-9_.-]+)\]$")
OPTION = re.compile(r"^([A-Za-z_][A-Za-z0-9_.-]*)(?:\s+\((Deprecated|Experimental|Renamed|Removed|Changed)\))?$", re.I)
BARE_VARIABLES = re.compile(r"[A-Z_][A-Z0-9_]*(?:\s*,\s*[A-Z_][A-Z0-9_]*)*")
EXPLICIT_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LITERAL_SENTINELS = {"none", "null", "true", "false"}
FIELDS = {
    "type": "type", "default": "default", "example": "example", "examples": "example",
    "environment variable": "environment_variable", "environment variables": "environment_variable",
    "allowed values": "allowed_values", "valid values": "allowed_values", "choices": "allowed_values",
    "description": "description",
}


def heading_text(heading):
    return " ".join(heading.get_text().split()) if heading is not None else ""


def group_name(heading):
    match = GROUP.fullmatch(heading_text(heading))
    return match[1] if match else None


def option_name(heading, group_heading):
    if heading is None or int(heading.name[1]) != int(group_heading.name[1]) + 1:
        return None
    match = OPTION.fullmatch(heading_text(heading))
    if match is None:
        return None
    return match[1], match[2].lower() if match[2] else None


class ConfigurationEvidence:
    """Capture authored fields and occurrences without converting defaults to values."""

    def __init__(self, document, blocks):
        self.document = document
        self.blocks = blocks

    def collect(self, roots, unit):
        fields, annotations, variables = [], [], []
        for root in roots:
            if not isinstance(root, Tag):
                continue
            for node in self._elements(root):
                if node.name == "dl" and "field-list" in node.get("class", ()):
                    for label, values in self._pairs(node):
                        self._record_field(label, values, unit, fields, variables)
                annotation = self.blocks.version_annotation(node)
                if annotation is not None:
                    annotations.append(annotation)
        return fields, annotations, variables

    def _elements(self, node):
        if self.blocks.specialized_region(node) or self.blocks.exclusion(node):
            return
        yield node
        for child in node.find_all(recursive=False):
            yield from self._elements(child)

    def _pairs(self, field_list):
        label = None
        values = []
        for child in field_list.find_all(recursive=False):
            if child.name == "dt":
                if label is not None:
                    yield label, values
                label, values = child, []
            elif child.name == "dd" and label is not None:
                values.append(child)
            else:
                self.document.note(child, "malformed-configuration-field", CoverageOutcome.UNSUPPORTED, True,
                                   recovered=child.get_text())
        if label is not None:
            yield label, values

    def _record_field(self, label, values, unit, fields, variables):
        original = label.get_text()
        role = FIELDS.get(" ".join(original.rstrip().rstrip(":").split()).casefold(), "unknown")
        locator = self.document.locator(label)
        if not values or not original.strip(" :\t\r\n"):
            self.document.note(label, "malformed-configuration-label", CoverageOutcome.UNSUPPORTED, True,
                               recovered=original)
        entries = []
        for value in values:
            text = self.blocks.search_text(value)
            entries.append({"text": text, "state": "literal" if text else "empty",
                            "locator": self.document.locator(value).value})
            if role == "environment_variable":
                variables.extend(self._variables(value, unit))
        fields.append({"label": original, "role": role, "locator": locator.value, "values": entries})

    def _variables(self, value, unit):
        emitted = []
        containers = [node for node in value.find_all(["p", "li"]) if not node.find(["p", "li"])] or [value]
        for container in containers:
            marked = container.find_all(["code", "kbd", "samp"])
            if marked:
                occurrences = []
                for node in marked:
                    text = node.get_text()
                    if EXPLICIT_VARIABLE.fullmatch(text) and text.casefold() not in LITERAL_SENTINELS:
                        occurrences.append((node, text, None))
                    elif text and text.casefold() not in LITERAL_SENTINELS:
                        self.document.note(node, "unrecognized-environment-variable-token",
                                           CoverageOutcome.UNSUPPORTED, True, recovered=text)
            else:
                text = container.get_text(" ", strip=True)
                occurrences = []
                if BARE_VARIABLES.fullmatch(text):
                    occurrences = [(container, match[0], match.span()) for match in EXPLICIT_VARIABLE.finditer(text)
                                   if match[0].casefold() not in LITERAL_SENTINELS]
                elif text and text.casefold() not in LITERAL_SENTINELS:
                    self.document.note(container, "unrecognized-environment-variable-value",
                                       CoverageOutcome.UNSUPPORTED, True, recovered=container.get_text())
            for node, name, span in occurrences:
                locator = self.document.locator(node)
                owners = [block for block in unit.blocks if (
                    locator.value == block.locator.value or locator.value.startswith(block.locator.value + "/")
                )]
                if not owners:
                    self.document.note(node, "unowned-environment-variable", CoverageOutcome.FAILED, True,
                                       recovered=name)
                    continue
                block = max(owners, key=lambda candidate: len(candidate.locator.value))
                if span is not None:
                    locator = SourceLocator(f"{locator.value}/projection[{span[0]}:{span[1]}]")
                emitted.append(Identifier("environment_variable", name, locator, unit.ref(block)))
        return emitted
