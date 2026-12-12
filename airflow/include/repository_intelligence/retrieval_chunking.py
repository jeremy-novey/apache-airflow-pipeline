"""Deterministic passage construction from already extracted structural blocks."""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import groupby
import re
from collections.abc import Mapping

from .retrieval_extraction import (
    Attribution, Block, BlockKind, BlockRef, BlockSlice, CoverageDiagnostic,
    CoverageOutcome, ExtractionResult, LogicalUnit, PhysicalChunk, SourceRevision,
    TextRange, UnitKind,
)
from .retrieval_identity import digest_json, extraction_profile_inputs


@dataclass(frozen=True)
class ChunkPolicy:
    soft_target: int = 3000
    subdivision_threshold: int = 6000

    def __post_init__(self):
        if not 0 < self.soft_target <= self.subdivision_threshold:
            raise ValueError("Chunk size targets must be positive and ordered")

    def profile_config(self, config: Mapping | None = None) -> dict:
        """Return extractor settings with the common passage policy applied."""
        return {
            **(config or {}),
            "chunking": {
                "soft_target": self.soft_target,
                "subdivision_threshold": self.subdivision_threshold,
            },
        }


DEFAULT_POLICY = ChunkPolicy()


def extraction_fingerprint(kind, algorithm_version, parser, parser_version, config, files,
                           *, policy: ChunkPolicy = DEFAULT_POLICY) -> str:
    """The storage profile must be registered with the same policy-enriched config."""
    inputs = extraction_profile_inputs(
        kind, algorithm_version, parser, parser_version, policy.profile_config(config), files,
    )
    return digest_json(inputs)


def _slice_text(blocks: dict[BlockRef, Block], part: BlockSlice) -> str:
    return blocks[part.block].search_text[part.interval.start:part.interval.end]


def _text(blocks: dict[BlockRef, Block], parts: tuple[BlockSlice, ...]) -> str:
    return "\n".join(_slice_text(blocks, part) for part in parts)


def _validate(units: tuple[LogicalUnit, ...]) -> dict[BlockRef, Block]:
    parents: dict[str, set[str]] = {}
    blocks: dict[BlockRef, Block] = {}
    local_owners: set[str] = set()
    for unit in units:
        if not unit.key or unit.key in parents:
            raise ValueError("Logical unit keys must be nonempty and unique")
        if unit.parent_key is not None and unit.parent_key not in parents:
            raise ValueError("Parents must precede children in source order")
        parents[unit.key] = (
            {unit.parent_key, *parents[unit.parent_key]} if unit.parent_key is not None else set()
        )
        if unit.kind != UnitKind.NARRATIVE and (unit.subject_date or unit.subject_release):
            raise ValueError("Release-note metadata requires a narrative unit")
        for block in unit.blocks:
            ref = unit.ref(block)
            if ref in blocks:
                raise ValueError("Duplicate block identity within a unit")
            if block.local and block.key in local_owners:
                raise ValueError("A source block has more than one local owner")
            if block.local:
                local_owners.add(block.key)
            blocks[ref] = block

    def check_evidence(unit: LogicalUnit, ref: BlockRef | None, attribution: Attribution) -> None:
        if ref is None:
            if attribution != Attribution.LOCAL:
                raise ValueError("Nonlocal evidence requires a block reference")
            return
        if ref not in blocks:
            raise ValueError("Unknown block reference")
        if attribution == Attribution.SHARED:
            if ref not in unit.shared_body:
                raise ValueError("Shared evidence requires an explicit shared-body relationship")
        elif attribution == Attribution.INHERITED:
            if ref.unit_key not in parents[unit.key] and ref.unit_key != unit.key:
                raise ValueError("Inherited evidence requires the unit or a structural ancestor")
        elif ref.unit_key != unit.key:
            raise ValueError("Local and expanded evidence must be owned by the unit")

    for unit in units:
        if len(set(unit.shared_body)) != len(unit.shared_body):
            raise ValueError("Duplicate shared-body relationship")
        for ref in unit.shared_body:
            if unit.kind != UnitKind.PYTHON_SYMBOL or ref not in blocks or ref.unit_key == unit.key:
                raise ValueError("Shared descriptions require a Python symbol and another owner")
        for part in unit.context:
            if part.attribution not in (Attribution.INHERITED, Attribution.EXPANDED_REFERENCE):
                raise ValueError("Context accepts inherited and expanded-reference slices")
            check_evidence(unit, part.block, part.attribution)
            block = blocks[part.block]
            if part.interval.end > len(block.search_text):
                raise ValueError("Slice interval exceeds its block")
            if part.block.unit_key == unit.key and block.local:
                raise ValueError("A unit's explicit context must use a projection-only block")
        if len(set(unit.context)) != len(unit.context):
            raise ValueError("Duplicate context slice")
        for identifier in unit.identifiers:
            check_evidence(unit, identifier.block, identifier.attribution)
        literal_keys = set()
        for literal in unit.literals:
            key = (literal.block, literal.locator)
            if literal.block not in blocks or (
                literal.block.unit_key != unit.key and literal.block not in unit.shared_body
            ):
                raise ValueError("Literal must refer to owned or shared evidence")
            if not literal.text or key in literal_keys:
                raise ValueError("Literal projection must be nonempty and uniquely located")
            literal_keys.add(key)
    return blocks


def _whole(ref: BlockRef, block: Block, attribution=Attribution.LOCAL) -> BlockSlice:
    return BlockSlice(ref, TextRange(0, len(block.search_text)), attribution)


def _split(ref: BlockRef, block: Block, policy: ChunkPolicy) -> tuple[BlockSlice, ...]:
    text = block.search_text
    ceiling = policy.subdivision_threshold
    if len(text) <= ceiling:
        return (_whole(ref, block),)
    if block.break_offsets:
        boundaries = block.break_offsets
    elif block.kind == BlockKind.CODE:
        boundaries = tuple(match.end() for match in re.finditer("\n", text) if match.end() < len(text))
    elif block.kind == BlockKind.PARAGRAPH:
        boundaries = tuple(match.end() for match in re.finditer(r"(?<=[.!?])\s+", text) if match.end() < len(text))
    else:
        boundaries = ()
    boundaries = (*boundaries, len(text))
    parts = []
    start = cursor = 0
    while len(text) - start > policy.soft_target:
        limit = bisect_right(boundaries, start + ceiling, lo=cursor)
        if limit == cursor:
            # One structural child or code line is indivisible.
            end_index = cursor
        else:
            target = start + policy.soft_target
            next_index = bisect_right(boundaries, target, lo=cursor, hi=limit)
            choices = range(max(cursor, next_index - 1), min(limit, next_index + 1))
            end_index = min(choices, key=lambda index: (abs(boundaries[index] - target), index))
        end = boundaries[end_index]
        parts.append(BlockSlice(ref, TextRange(start, end)))
        start, cursor = end, end_index + 1
    if start < len(text):
        parts.append(BlockSlice(ref, TextRange(start, len(text))))
    return tuple(parts)


def _length(parts: list[BlockSlice]) -> int:
    return sum(part.interval.end - part.interval.start for part in parts) + max(len(parts) - 1, 0)


def _joined(parts: list[BlockSlice], part: BlockSlice) -> list[BlockSlice]:
    if parts and parts[-1].block == part.block and parts[-1].interval.end == part.interval.start:
        # The storage separator applies between projections, not contiguous parts of one block.
        combined = BlockSlice(part.block, TextRange(parts[-1].interval.start, part.interval.end))
        return [*parts[:-1], combined]
    return [*parts, part]


def _pack(parts: list[BlockSlice], blocks: dict[BlockRef, Block], policy: ChunkPolicy) -> list[list[BlockSlice]]:
    passages: list[list[BlockSlice]] = []
    current: list[BlockSlice] = []
    for part in parts:
        joined = _joined(current, part)
        if current:
            size, combined = _length(current), _length(joined)
            previous = current[-1]
            keep_pair = blocks[previous.block].keep_with_next and previous.block != part.block
            if (keep_pair and combined > policy.subdivision_threshold and len(current) > 1
                    and _length([previous, part]) <= policy.subdivision_threshold):
                passages.append(current[:-1])
                joined = [previous, part]
            elif combined > policy.subdivision_threshold or (
                not keep_pair and abs(size - policy.soft_target) <= abs(combined - policy.soft_target)
            ):
                passages.append(current)
                current = []
                joined = [part]
        current = joined
    if current:
        if passages and _length(current) * 2 < policy.soft_target:
            merged = passages[-1]
            for part in current:
                merged = _joined(merged, part)
            if _length(merged) <= policy.subdivision_threshold:
                passages[-1] = merged
                return passages
        passages.append(current)
    return passages


def _table_headers(local: list[BlockSlice], blocks: dict[BlockRef, Block]) -> tuple[BlockSlice, ...]:
    headers = []
    for ref, group in groupby(local, key=lambda part: part.block):
        header = blocks[ref].table_header
        if header and next(group).interval.start > 0:
            headers.append(BlockSlice(ref, header, Attribution.INHERITED))
    return tuple(headers)


def _chunks(unit: LogicalUnit, blocks: dict[BlockRef, Block], policy: ChunkPolicy
            ) -> tuple[list[PhysicalChunk], list[CoverageDiagnostic]]:
    if not unit.searchable:
        return [], []
    local = [_whole(unit.ref(block), block) for block in unit.blocks if block.local and block.search_text]
    inherited = tuple(part for part in unit.context if part.attribution == Attribution.INHERITED)
    expanded = tuple(part for part in unit.context if part.attribution == Attribution.EXPANDED_REFERENCE)
    shared = tuple(_whole(ref, blocks[ref], Attribution.SHARED) for ref in unit.shared_body
                   if blocks[ref].search_text)
    if not (local or shared or expanded):
        raise ValueError("Searchable units require a body or explicitly attributed search evidence")
    diagnostics = []
    passages = [local]
    if _length(local) > policy.subdivision_threshold:
        parts = []
        for part in local:
            block = blocks[part.block]
            for piece in _split(part.block, block, policy):
                interval = piece.interval
                if interval.end - interval.start > policy.subdivision_threshold:
                    diagnostics.append(CoverageDiagnostic(
                        block.locator, f"oversized:{unit.key}:{block.key}:{interval.start}:{interval.end}",
                        CoverageOutcome.EXTRACTED, True,
                        {"start": interval.start, "end": interval.end, "kind": block.kind.value,
                         "reason": "No safe boundary within the subdivision threshold"},
                    ))
                parts.append(piece)
        passages = _pack(parts, blocks, policy)
    result = []
    for ordinal, passage in enumerate(passages):
        prefix = (*inherited, *_table_headers(passage, blocks))
        # Extended evidence remains searchable without copying substantive text into every passage.
        common = shared if ordinal == 0 else ()
        references = expanded if ordinal == 0 else ()
        result.append(PhysicalChunk(
            unit.key, ordinal, (*prefix, *common, *references, *passage),
            _text(blocks, tuple(passage)), _text(blocks, prefix),
            _text(blocks, common), _text(blocks, references),
        ))
    return result, diagnostics


def build_extraction(revision: SourceRevision, units: tuple[LogicalUnit, ...],
                     diagnostics: tuple[CoverageDiagnostic, ...], *,
                     policy: ChunkPolicy = DEFAULT_POLICY) -> ExtractionResult:
    """Validate an ordered revision and build passages without mutating its display blocks."""
    if not diagnostics:
        raise ValueError("A revision must account for its source coverage, including zero-chunk revisions")
    blocks = _validate(units)
    all_chunks = []
    all_diagnostics = list(diagnostics)
    for unit in units:
        chunks, generated = _chunks(unit, blocks, policy)
        all_chunks.extend(chunks)
        all_diagnostics.extend(generated)
    keys = [(item.locator, item.code) for item in all_diagnostics]
    if len(keys) != len(set(keys)) or any(not item.code for item in all_diagnostics):
        raise ValueError("Coverage diagnostic keys must be nonempty and unique per locator")
    return ExtractionResult(revision, units, tuple(all_chunks), tuple(all_diagnostics))
