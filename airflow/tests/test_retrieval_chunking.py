from dataclasses import replace
from itertools import accumulate

import pytest

from include.repository_intelligence.retrieval_chunking import (
    ChunkPolicy,
    build_extraction,
    extraction_fingerprint,
)
from include.repository_intelligence.retrieval_extraction import (
    Attribution,
    Block,
    BlockKind,
    BlockRef,
    BlockSlice,
    CoverageDiagnostic,
    CoverageOutcome,
    Identifier,
    LiteralProjection,
    LogicalUnit,
    SourceIdentity,
    SourceKind,
    SourceLocator,
    SourceRevision,
    TextRange,
    UnitKind,
)
from include.repository_intelligence.retrieval_identity import canonical_json


SOURCE = SourceIdentity(SourceKind.HTML, "apache-airflow", "test-1", "test-page")
REVISION = SourceRevision(SOURCE, 14, "f" * 64)
COVERAGE = (CoverageDiagnostic(SourceLocator("/page"), "fixture", CoverageOutcome.EXTRACTED, True),)


def block(label, text, kind=BlockKind.PARAGRAPH, **options):
    return Block(kind, SourceLocator(f"/page/{label}"), text, {"original": text}, **options)


def unit(label, *blocks, kind=UnitKind.NARRATIVE, **options):
    return LogicalUnit(SOURCE.logical_key(kind, semantic=(label,)), kind, label,
                       SourceLocator(f"/{label}"), blocks, **options)


def extract(*units, policy=ChunkPolicy()):
    return build_extraction(REVISION, units, COVERAGE, policy=policy)


def test_deterministic_keys_and_canonical_storage_rows():
    page = unit("intro", block("p", "Some 🧪 text", provenance={"z": 2, "a": 1}), anchor="intro")
    item = extract(page)
    assert canonical_json(item.to_storage_rows()) == canonical_json(extract(page).to_storage_rows())
    reordered = replace(page.blocks[0], provenance={"a": 1, "z": 2})
    assert canonical_json(item.to_storage_rows()) == canonical_json(
        extract(replace(page, blocks=(reordered,))).to_storage_rows()
    )
    assert item.chunks[0].ordinal == 0
    assert page.key != SOURCE.logical_key(UnitKind.NARRATIVE, structural=page.locator)
    assert page.key != SOURCE.logical_key(UnitKind.NARRATIVE, semantic=("intro",), structural=page.locator)
    assert page.key != replace(SOURCE, release="test-2").logical_key(UnitKind.NARRATIVE, semantic=("intro",))
    other = build_extraction(replace(REVISION, revision_id=15), (page,), COVERAGE)
    assert item.to_storage_rows()["unit"][0]["unit_key"] == other.to_storage_rows()["unit"][0]["unit_key"]
    assert item.to_storage_rows()["chunk"][0]["key"] != other.to_storage_rows()["chunk"][0]["key"]
    assert item.to_storage_rows()["unit"][0]["anchor"] == "intro"
    assert SourceLocator.dom((("section", 0), ("p", 2))).value == "/section[0]/p[2]"
    assert SourceLocator.pointer(("paths", "/a~b", "get")).value == "#/paths/~1a~0b/get"
    assert SourceLocator.pointer(("literal%", "#")).value == "#/literal%25/%23"
    assert SOURCE.logical_key(UnitKind.OPENAPI_OPERATION, semantic=("get", "/A")) == SOURCE.logical_key(
        UnitKind.OPENAPI_OPERATION, semantic=("GET", "/A")
    )
    assert SOURCE.logical_key(UnitKind.OPENAPI_OPERATION, semantic=("GET", "/A")) != SOURCE.logical_key(
        UnitKind.OPENAPI_OPERATION, semantic=("GET", "/a")
    )


@pytest.mark.parametrize(("size", "count"), [(12, 1), (2999, 1), (3000, 1), (3001, 1), (6000, 1), (6001, 2)])
def test_thresholds_use_local_length_including_separators(size, count):
    if size <= 3001:
        page = unit("intro", block("one", "a" * size))
    else:
        page = unit("intro", block("one", "a" * 3000), block("two", "b" * (size - 3001)))
    result = extract(page)
    assert len(result.chunks) == count
    if count == 1:
        assert result.chunks[0].local_length == size
    else:
        assert [chunk.local_length for chunk in result.chunks] == [3000, 3000]


@pytest.mark.parametrize("kind", (BlockKind.PARAGRAPH, BlockKind.LIST_ITEM, BlockKind.TABLE, BlockKind.CODE))
def test_oversized_blocks_split_at_safe_boundaries(kind):
    if kind == BlockKind.PARAGRAPH:
        parts = ["x" * 2798 + ". "] * 3
    elif kind == BlockKind.CODE:
        parts = ["    " + "x" * 2795 + "\n"] * 3
    else:
        parts = ["x" * 2799 + "\n"] * 3
    text = "".join(parts)
    boundaries = tuple(accumulate(map(len, parts)))[:-1] if kind in (BlockKind.TABLE, BlockKind.LIST_ITEM) else ()
    body = block("b", text, kind, break_offsets=boundaries)
    result = extract(unit("section", body))
    assert [chunk.local_text for chunk in result.chunks] == parts
    assert result.to_storage_rows()["block"][0]["display_payload"] == {"original": text}
    assert [item.interval.start for chunk in result.chunks for item in chunk.slices] == [0, 2800, 5600]


def test_repeated_table_headers_ancestry_and_unicode_lengths():
    label = block("heading", "Cafe\u0301 🧪", local=False)
    parent = unit("parent", label, searchable=False)
    header = "Name | Value"
    first = header + "\n" + "a" * 3100 + "\n"
    second = "顔" * 3100 + "\n"
    table = block("table", first + second, BlockKind.TABLE,
                  break_offsets=(len(first),), table_header=TextRange(0, len(header)))
    child = unit("child", table, parent_key=parent.key, context=(
        BlockSlice(parent.ref(label), TextRange(0, len(label.search_text)), Attribution.INHERITED),
    ))
    result = extract(parent, child)
    one, two = result.chunks
    assert one.inherited_text == label.search_text
    assert two.inherited_text == label.search_text + "\n" + header
    assert two.local_text == second
    assert two.indexed_text == two.inherited_text + "\n" + second
    assert two.indexed_length == len(two.indexed_text)
    assert two.indexed_length < len(two.indexed_text.encode("utf-8"))
    assert [part.attribution for part in two.slices] == [
        Attribution.INHERITED, Attribution.INHERITED, Attribution.LOCAL,
    ]


def test_shared_and_expanded_projections_and_exact_literal_are_separate():
    shared = block("description", "Shared payload.")
    container = unit("shared", shared, searchable=False)
    raw = ("a" * 2989 + " ERROR: CAFE\u0301\n") + ("SECOND_LINE " + "b" * 2988 + "\n") + "c" * 800
    body = block("code", raw, BlockKind.CODE)
    expanded = block("reference", "Referenced schema", local=False)
    method = unit("method", body, expanded, kind=UnitKind.PYTHON_SYMBOL, shared_body=(container.ref(shared),))
    method = replace(method,
                     context=(BlockSlice(method.ref(expanded), TextRange(0, 17), Attribution.EXPANDED_REFERENCE),),
                     literals=(LiteralProjection(method.ref(body), SourceLocator("/error"), "ERROR: CAFE\u0301\nSECOND_LINE"),),
                     identifiers=(Identifier("python_symbol", "Foo.BAR", SourceLocator("/id"), container.ref(shared),
                                             Attribution.SHARED),))
    result = extract(container, method)
    assert len(result.chunks) > 1
    assert result.chunks[0].shared_text == "Shared payload."
    assert result.chunks[0].expanded_reference_text == "Referenced schema"
    assert all(not item.shared_text and not item.expanded_reference_text for item in result.chunks[1:])
    assert result.to_storage_rows()["literal"][0]["literal_text"] == "ERROR: CAFE\u0301\nSECOND_LINE"
    assert all("ERROR: CAFE\u0301\nSECOND_LINE" not in part.local_text for part in result.chunks)
    assert result.to_storage_rows()["identifier"][0]["attribution"] == "shared"


def test_indivisible_block_reports_exception_and_display_is_intact():
    body = block("line", "x" * 7000, BlockKind.CODE)
    output = extract(unit("example", body))
    assert output.chunks[0].local_length == 7000
    diagnostic = output.diagnostics[-1]
    assert diagnostic.outcome == CoverageOutcome.EXTRACTED
    assert diagnostic.detail["end"] == 7000
    assert output.to_storage_rows()["block"][0]["display_payload"] == body.display


def test_context_only_units_and_revision_with_no_search_chunks():
    parent = unit("label", block("shell", "REST API"), searchable=False)
    assert extract(parent).chunks == ()
    excluded = CoverageDiagnostic(SourceLocator("/shell"), "dynamic", CoverageOutcome.EXCLUDED, False)
    assert build_extraction(REVISION, (), (excluded,)).to_storage_rows()["coverage"][0]["outcome"] == "excluded"
    with pytest.raises(ValueError, match="coverage"):
        build_extraction(REVISION, (), ())


def test_lead_in_moves_with_following_block_when_the_pair_fits():
    page = unit("section", block("prior", "p" * 2500), block("lead", "l" * 100, keep_with_next=True),
                block("example", "e" * 4200, BlockKind.CODE))
    one, two = extract(page).chunks
    assert one.local_length == 2500
    assert two.local_text.startswith("l" * 100 + "\n")


@pytest.mark.parametrize(("start", "end"), [(-1, 4), (0, 0), (3, 2)])
def test_invalid_slice_intervals(start, end):
    with pytest.raises(ValueError, match="interval"):
        TextRange(start, end)


def test_invalid_references_and_ownership_are_rejected():
    paragraph = block("p", "text")
    parent = unit("parent", paragraph)
    stray_block = block("stray", "text")
    stray = unit("stray", stray_block)
    child_block = block("child", "text")
    child = unit("child", child_block, parent_key=parent.key)
    with pytest.raises(ValueError, match="Parents"):
        extract(child, parent)
    with pytest.raises(ValueError, match="Unknown block"):
        extract(replace(child, parent_key=None, context=(
            BlockSlice(BlockRef("missing", "missing"), TextRange(0, 1), Attribution.INHERITED),
        )))
    with pytest.raises(ValueError, match="exceeds"):
        extract(parent, replace(child, context=(
            BlockSlice(parent.ref(paragraph), TextRange(0, 9), Attribution.INHERITED),
        )))
    with pytest.raises(ValueError, match="ancestor"):
        extract(parent, stray, replace(child, context=(
            BlockSlice(stray.ref(stray_block), TextRange(0, 1), Attribution.INHERITED),
        )))
    with pytest.raises(ValueError, match="another owner"):
        extract(parent, replace(child, shared_body=(parent.ref(paragraph),)))
    with pytest.raises(ValueError, match="owned"):
        extract(parent, replace(child, identifiers=(Identifier("symbol", "Foo", child.locator,
                                                                parent.ref(paragraph)),)))
    with pytest.raises(ValueError, match="projection-only"):
        extract(parent, replace(child, context=(
            BlockSlice(child.ref(child_block), TextRange(0, 1), Attribution.EXPANDED_REFERENCE),
        )))
    with pytest.raises(ValueError, match="Duplicate block"):
        extract(unit("duplicate", paragraph, paragraph))
    with pytest.raises(ValueError, match="one local owner"):
        extract(parent, unit("duplicate-owner", paragraph))


def test_fingerprint_tracks_only_selected_implementation_and_configuration():
    def fingerprint(repository, settings=None, policy=ChunkPolicy()):
        files = {name: repository[name] for name in ("retrieval_extraction.py", "retrieval_chunking.py")}
        return extraction_fingerprint("html", "1", "bs4", "4", settings or {}, files, policy=policy)

    repo = {"retrieval_extraction.py": b"records", "retrieval_chunking.py": b"builder", "README.md": b"original"}
    before = fingerprint(repo)
    assert fingerprint({**repo, "README.md": b"unrelated"}) == before
    assert fingerprint({**repo, "retrieval_chunking.py": b"changed"}) != before
    assert fingerprint(repo, {"feature": True}) != before
    assert fingerprint(repo, policy=ChunkPolicy(2999, 6000)) != before
