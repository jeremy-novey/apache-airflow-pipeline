"""Source-neutral retrieval records and their deployed storage representation."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypeAlias
from urllib.parse import quote

from .retrieval_identity import digest_json


JsonValue: TypeAlias = "None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]"


class SourceKind(StrEnum):
    HTML = "html"
    OPENAPI = "openapi"


class UnitKind(StrEnum):
    NARRATIVE = "narrative"
    CONFIGURATION = "configuration"
    PYTHON_SYMBOL = "python_symbol"
    OPENAPI_OPERATION = "openapi_operation"


class BlockKind(StrEnum):
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE = "table"
    CODE = "code"
    OTHER = "other"


class Attribution(StrEnum):
    LOCAL = "local"
    INHERITED = "inherited"
    SHARED = "shared"
    EXPANDED_REFERENCE = "expanded_reference"


class CoverageOutcome(StrEnum):
    EXTRACTED = "extracted"
    EXCLUDED = "excluded"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


@dataclass(frozen=True)
class SourceLocator:
    """A DOM path or specification pointer, separate from a public citation."""

    value: str

    def __post_init__(self):
        if not self.value or "\0" in self.value:
            raise ValueError("A nonempty structural locator is required")

    @classmethod
    def dom(cls, steps: tuple[tuple[str, int], ...]) -> "SourceLocator":
        """Use zero-based same-tag sibling ordinals measured before filtering."""
        if any(not name or any(char in name for char in "/[]") or index < 0 for name, index in steps):
            raise ValueError("Invalid DOM locator step")
        return cls("/" + "/".join(f"{name}[{index}]" for name, index in steps))

    @classmethod
    def pointer(cls, tokens: tuple[str, ...]) -> "SourceLocator":
        """Build an internal JSON Pointer from decoded tokens."""
        path = "".join("/" + token.replace("~", "~0").replace("/", "~1") for token in tokens)
        return cls("#" + quote(path, safe="/~"))


@dataclass(frozen=True)
class SourceIdentity:
    kind: SourceKind
    package: str
    release: str
    source: str

    def logical_key(self, kind: UnitKind, *, semantic: tuple[str, ...] = (),
                    structural: SourceLocator | None = None) -> str:
        """Pass a structural locator alongside a semantic key to disambiguate collisions."""
        if not semantic and structural is None:
            raise ValueError("A semantic or structural locator is required")
        if any(not component for component in semantic):
            raise ValueError("Semantic key components cannot be empty")
        if kind == UnitKind.OPENAPI_OPERATION and semantic:
            if len(semantic) != 2 or not semantic[1].startswith("/"):
                raise ValueError("An operation semantic key requires a method and a literal path")
            semantic = (semantic[0].upper(), semantic[1])
        return digest_json([
            "unit", self.kind, self.package, self.release, self.source, kind, semantic,
            structural.value if structural else None,
        ])


@dataclass(frozen=True)
class SourceRevision:
    source: SourceIdentity
    revision_id: int
    extraction_fingerprint: str

    def unit_key(self, logical_key: str) -> str:
        return digest_json(["generated", self.source.kind, self.revision_id,
                            self.extraction_fingerprint, logical_key])


@dataclass(frozen=True)
class TextRange:
    """Half-open Unicode character interval in a block's search text."""

    start: int
    end: int

    def __post_init__(self):
        if self.start < 0 or self.end <= self.start:
            raise ValueError("Invalid slice interval")


@dataclass(frozen=True)
class BlockRef:
    unit_key: str
    block_key: str


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    locator: SourceLocator
    search_text: str
    display: JsonValue
    role: str = "body"
    ordinal_at_locator: int = 0
    provenance: dict[str, JsonValue] = field(default_factory=dict)
    # Safe boundaries supplied by extractors are offsets after complete children.
    break_offsets: tuple[int, ...] = ()
    table_header: TextRange | None = None
    local: bool = True
    keep_with_next: bool = False

    @property
    def key(self) -> str:
        return digest_json(["block", self.locator.value, self.role, self.ordinal_at_locator])

    def __post_init__(self):
        if "\0" in self.search_text or not self.role or self.ordinal_at_locator < 0:
            raise ValueError("Invalid block text or identity")
        if tuple(sorted(set(self.break_offsets))) != self.break_offsets or any(
            offset <= 0 or offset >= len(self.search_text) for offset in self.break_offsets
        ):
            raise ValueError("Block break offsets must be distinct interior offsets in source order")
        if self.table_header and (
            self.kind != BlockKind.TABLE or self.table_header.start != 0
            or self.table_header.end >= len(self.search_text)
            or any(offset <= self.table_header.end for offset in self.break_offsets)
        ):
            raise ValueError("A repeatable table header must precede complete body rows")


@dataclass(frozen=True)
class BlockSlice:
    block: BlockRef
    interval: TextRange
    attribution: Attribution = Attribution.LOCAL


@dataclass(frozen=True)
class Identifier:
    kind: str
    value: str
    locator: SourceLocator
    block: BlockRef | None = None
    attribution: Attribution = Attribution.LOCAL
    context_key: str = ""

    def __post_init__(self):
        if not self.kind or not self.value or (self.kind == "configuration_key" and not self.context_key.strip()):
            raise ValueError("Identifier kind, value, and applicable group context are required")


@dataclass(frozen=True)
class LiteralProjection:
    block: BlockRef
    locator: SourceLocator
    text: str


@dataclass(frozen=True)
class CoverageDiagnostic:
    locator: SourceLocator
    code: str
    outcome: CoverageOutcome
    substantive: bool
    detail: dict[str, JsonValue] = field(default_factory=dict)
    recovered_content: JsonValue = None


@dataclass(frozen=True)
class LogicalUnit:
    key: str
    kind: UnitKind
    title: str
    locator: SourceLocator
    blocks: tuple[Block, ...] = ()
    parent_key: str | None = None
    anchor: str | None = None
    aliases: tuple[str, ...] = ()
    searchable: bool = True
    context: tuple[BlockSlice, ...] = ()
    shared_body: tuple[BlockRef, ...] = ()
    identifiers: tuple[Identifier, ...] = ()
    literals: tuple[LiteralProjection, ...] = ()
    subject_release: str | None = None
    subject_date: str | None = None
    metadata: dict[str, JsonValue] = field(default_factory=dict)

    def ref(self, block: Block) -> BlockRef:
        return BlockRef(self.key, block.key)


@dataclass(frozen=True)
class PhysicalChunk:
    unit_key: str
    ordinal: int
    slices: tuple[BlockSlice, ...]
    local_text: str
    inherited_text: str
    shared_text: str
    expanded_reference_text: str

    @property
    def indexed_text(self) -> str:
        return "\n".join(filter(None, (
            self.inherited_text, self.shared_text, self.expanded_reference_text, self.local_text,
        )))

    @property
    def local_length(self) -> int:
        return len(self.local_text)

    @property
    def indexed_length(self) -> int:
        return len(self.indexed_text)


@dataclass(frozen=True)
class ExtractionResult:
    revision: SourceRevision
    units: tuple[LogicalUnit, ...]
    chunks: tuple[PhysicalChunk, ...]
    diagnostics: tuple[CoverageDiagnostic, ...]

    def to_storage_rows(self) -> dict[str, list[dict[str, JsonValue]]]:
        """Serialize in dependency order for RetrievalDatabase.complete_extraction."""
        rows = {kind: [] for kind in (
            "unit", "block", "shared_body", "literal", "chunk", "chunk_slice", "identifier", "coverage",
        )}

        def block_id(ref: BlockRef) -> str:
            return digest_json(["generated block", self.revision.unit_key(ref.unit_key), ref.block_key])

        for ordinal, unit in enumerate(self.units):
            unit_id = self.revision.unit_key(unit.key)
            rows["unit"].append({
                "key": unit_id, "unit_key": unit.key, "kind": unit.kind.value, "ordinal": ordinal,
                "parent_id": self.revision.unit_key(unit.parent_key) if unit.parent_key else None,
                "title": unit.title, "locator": unit.locator.value, "anchor": unit.anchor,
                "aliases": list(unit.aliases), "searchable": unit.searchable, "metadata": unit.metadata,
                "subject_release": unit.subject_release, "subject_date": unit.subject_date,
            })
            for position, block in enumerate(unit.blocks):
                rows["block"].append({
                    "key": block_id(unit.ref(block)), "owner_id": unit_id, "ordinal": position,
                    "kind": block.kind.value, "locator": block.locator.value, "local_text": block.search_text,
                    "display_payload": block.display, "provenance": block.provenance,
                })
            for ref in unit.shared_body:
                rows["shared_body"].append({"symbol_id": unit_id, "block_id": block_id(ref)})
            for literal in unit.literals:
                rows["literal"].append({
                    "unit_id": unit_id, "block_id": block_id(literal.block),
                    "locator": literal.locator.value, "literal_text": literal.text,
                })
            for position, identifier in enumerate(unit.identifiers):
                rows["identifier"].append({
                    "unit_id": unit_id, "ordinal": position, "kind": identifier.kind,
                    "value": identifier.value, "context_key": identifier.context_key,
                    "locator": identifier.locator.value, "attribution": identifier.attribution.value,
                    "block_id": block_id(identifier.block) if identifier.block else None,
                })
        for chunk in self.chunks:
            unit_id = self.revision.unit_key(chunk.unit_key)
            chunk_id = digest_json(["generated chunk", unit_id, chunk.ordinal])
            rows["chunk"].append({
                "key": chunk_id, "unit_id": unit_id, "ordinal": chunk.ordinal,
                "indexed_text": chunk.indexed_text, "local_length": chunk.local_length,
            })
            for position, part in enumerate(chunk.slices):
                rows["chunk_slice"].append({
                    "chunk_id": chunk_id, "ordinal": position, "block_id": block_id(part.block),
                    "start_char": part.interval.start, "end_char": part.interval.end,
                    "attribution": part.attribution.value,
                })
        for diagnostic in self.diagnostics:
            rows["coverage"].append({
                "locator": diagnostic.locator.value, "diagnostic_key": diagnostic.code,
                "outcome": diagnostic.outcome.value, "substantive": diagnostic.substantive,
                "detail": diagnostic.detail, "recovered_content": diagnostic.recovered_content,
            })
        return rows
