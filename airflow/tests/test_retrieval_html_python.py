"""Sphinx Python-domain shapes, provenance, and ownership."""

from collections import Counter

from include.repository_intelligence.retrieval_extraction import (
    Attribution, CoverageOutcome, SourceIdentity, SourceKind, SourceRevision, UnitKind,
)
from include.repository_intelligence.retrieval_html import extract_narrative_html
from include.repository_intelligence.retrieval_identity import canonical_json


SOURCE = SourceIdentity(SourceKind.HTML, "apache-airflow", "3.4.1", "_api/example/index")
REVISION = SourceRevision(SOURCE, 42, "a" * 64)


def parse(html):
    return extract_narrative_html(REVISION, html, title="Example")


def symbols(result):
    return [unit for unit in result.units if unit.kind == UnitKind.PYTHON_SYMBOL]


def names(result):
    return {unit.metadata["qualified_name"]: unit for unit in symbols(result)}


def local(unit):
    return "\n".join(block.search_text for block in unit.blocks if block.local)


def term(name, short, tail=""):
    anchor = f' id="{name}"' if name else ""
    return f'<dt{anchor}><span class="sig-name descname">{short}</span>{tail}</dt>'


def test_module_and_nested_class_member_kinds_keep_description_ownership():
    result = parse(f"""
        <p>Narrative around the module.</p>
        <section id="module-example"><h1>example</h1><section id="contents"><h2>Module Contents</h2>
          <dl class="py class">{term("example.Outer", "Outer", "()")}<dd><p>Outer documentation.</p>
            <dl class="py class">{term("example.Outer.Inner", "Inner", "()")}<dd><p>Inner text.</p>
              <dl class="py method">{term("example.Outer.Inner.go", "go", "(self)")}<dd>Method documentation.</dd></dl>
              <dl class="py attribute">{term("example.Outer.Inner.value", "value")}<dd>Attribute documentation.</dd></dl>
              <dl class="py property">{term("example.Outer.Inner.ready", "ready")}<dd>Property documentation.</dd></dl>
            </dd></dl>
          </dd></dl>
          <dl class="py function">{term("example.run", "run", "()")}<dd>Function documentation.</dd></dl>
          <dl class="py exception">{term("example.Error", "Error", "()")}<dd>Exception documentation.</dd></dl>
        </section></section>
    """)
    units = names(result)
    assert Counter(unit.metadata["symbol_kind"] for unit in units.values()) == {
        "module": 1, "class": 2, "method": 1, "attribute": 1, "property": 1, "function": 1, "exception": 1,
    }
    parent, inner, method = [units[name] for name in ("example.Outer", "example.Outer.Inner", "example.Outer.Inner.go")]
    assert not units["example"].searchable
    assert parent.parent_key == units["example"].key
    assert inner.parent_key == parent.key and method.parent_key == inner.key
    assert "Method documentation." not in local(inner)
    assert "Inner text." not in local(parent)
    assert "Narrative around the module." in canonical_json(result.to_storage_rows())
    assert any("Inner()" in chunk.inherited_text for chunk in result.chunks if chunk.unit_key == method.key)


def test_explicit_signature_identity_and_structural_fallback():
    result = parse("""
        <section id="module-example"><h1>example</h1>
          <dl class="py function"><dt id="local-anchor"><span class="sig-prename">pkg.</span>
          <span class="sig-name">explicit</span>()</dt><dd>Explicit name.</dd></dl>
          <dl class="py function"><dt><span class="sig-name">unqualified</span>()</dt><dd>Unqualified name.</dd></dl>
          <dl class="py function"><dt id="wrong.other"><span class="sig-prename">pkg.</span>
          <span class="sig-name">conflict</span>()</dt><dd>Conflicting name.</dd></dl>
        </section>
    """)
    module, explicit, fallback, conflict = symbols(result)
    assert explicit.key == SOURCE.logical_key(UnitKind.PYTHON_SYMBOL, semantic=("function", "pkg.explicit"))
    assert explicit.anchor == "local-anchor"
    assert fallback.key == SOURCE.logical_key(UnitKind.PYTHON_SYMBOL, structural=fallback.locator)
    assert fallback.anchor == module.anchor
    assert not fallback.identifiers and not conflict.identifiers
    assert {"structural-python-identity", "conflicting-python-identity", "citation-fallback"} <= {
        diagnostic.code for diagnostic in result.diagnostics
    }


def test_adjacent_overloaded_signatures_share_one_unit_and_keep_observed_aliases():
    result = parse(f"""
        <dl class="py method"><span id="legacy-call"></span>
          {term("example.Task.__call__", "__call__", "(func)")}
          {term(None, "__call__", "(*, mode=None)")}
          <dd><p>One description.</p></dd>
          {term("example.Task.__call__", "__call__", "(func, mode)")}
          <dd><p>Additional authored description.</p></dd>
        </dl>
    """)
    unit, = symbols(result)
    signatures = unit.metadata["signatures"]
    assert [item["text"] for item in signatures] == [
        "__call__(func)", "__call__(*, mode=None)", "__call__(func, mode)",
    ]
    assert signatures[1]["identity_evidence"] == "same-description-signature"
    assert unit.anchor == "legacy-call"  # the duplicate signature ID is unavailable as a citation
    assert local(unit).count("One description.") == 1
    assert len([item for item in unit.identifiers if item.kind == "python_symbol"]) == 2


def test_distinct_symbols_share_description_with_single_owner_and_explicit_attribution():
    result = parse(f"""
        <dl class="py attribute">
          {term("example.first", "first")} {term("example.second", "second")}
          <dd><p>A common <code>EXACT</code> description.</p><pre>  code()\n</pre></dd>
        </dl>
    """)
    left, right = symbols(result)
    shared, = [unit for unit in result.units if unit.metadata.get("python_shared_body")]
    assert not shared.searchable
    assert len(left.shared_body) == 2 and left.shared_body == right.shared_body
    assert {ref.unit_key for ref in left.shared_body} == {shared.key}
    assert "common" not in local(left) + local(right)
    assert local(shared).count("description.") == 1
    assert all(chunk.shared_text == "A common EXACT description.\n  code()\n" for chunk in result.chunks)
    assert all(any(identifier.value == "EXACT" and identifier.attribution == Attribution.SHARED
                   for identifier in unit.identifiers) for unit in (left, right))
    assert len(result.to_storage_rows()["shared_body"]) == 4


def test_parameters_fields_type_annotations_examples_and_source_link_metadata():
    result = parse("""
    <dl class="py function"><dt id="example.run"><span class="sig-name">run</span>(
    <em class="sig-param">value: int</em>) → <span class="sig-return-typehint">str</span><a
    href="../_modules/example.html#run"><span class="viewcode-link">[source]</span></a></dt>
    <dd><dl class="field-list"><dt>Parameters:</dt><dd><p>value – Input.</p></dd>
    <dt>Returns:</dt><dd>Display value.</dd><dt>Raises:</dt><dd>ValueError</dd></dl>
    <div class="versionchanged"><p>Changed in version 3.4.0: More detail.</p></div>
    <div class="admonition note"><p>Example</p><pre>    run(1)\n</pre></div></dd></dl>
    """)
    unit, = symbols(result)
    signature, = unit.metadata["signatures"]
    assert signature["parameters"] == ["value: int"]
    assert signature["return_annotation"] == "str"
    assert signature["source_links"][0]["href"] == "../_modules/example.html#run"
    assert "[source]" not in signature["text"]
    assert [field["role"] for field in unit.metadata["description_fields"]] == ["parameter", "return", "exception"]
    assert unit.metadata["version_annotations"][0]["version"] == "3.4.0"
    assert unit.literals[0].text == "    run(1)\n"


def test_autosummary_removes_only_demonstrably_redundant_local_rows():
    result = parse(f"""
    <table class="autosummary"><tr><td><a href="#example.first">first</a></td><td>Redundant sentence.</td></tr>
      <tr><td><a href="#example.second">second</a></td><td>Unique summary.</td></tr>
      <tr><td><a href="external.html#external">external</a></td><td>External summary.</td></tr>
      <tr><td><a href="#other">Other documentation</a></td><td></td></tr></table>
    <dl class="py function">{term("example.first", "first", "()")}<dd><p>Redundant sentence.</p></dd></dl>
    <dl class="py function">{term("example.second", "second", "()")}<dd><p>Different description.</p></dd></dl>
    <section id="other"><h2>More material</h2><p>Documentation.</p></section>
    """)
    body = "\n".join(local(unit) for unit in result.units)
    assert body.count("Redundant sentence.") == 1
    assert "Unique summary." in body and "External summary." in body
    assert "Other documentation" in body
    assert sum(diagnostic.code == "redundant-autosummary-row" for diagnostic in result.diagnostics) == 1


def test_malformed_content_preserved_and_nested_compounds_do_not_double_own():
    result = parse(f"""
    <dl class="py unknown"><dd>Orphan description.</dd>{term("example.odd", "odd")}</dl>
    <dl class="py class">{term("example.Model", "Model")}<dd>
      <div class="admonition"><p>Class description.</p>
      <dl class="py method">{term("example.Model.save", "save", "()")}<dd><p>Nested evidence.</p></dd></dl>
      </div></dd></dl>
    """)
    units = names(result)
    assert units["example.Model.save"].parent_key == units["example.Model"].key
    assert "Nested evidence." not in local(units["example.Model"])
    assert "Class description." in local(units["example.Model"])
    assert "Orphan description." in canonical_json(result.to_storage_rows())
    assert {"orphan-python-definition-content", "missing-python-description", "unrecognized-python-kind"} <= {
        diagnostic.code for diagnostic in result.diagnostics
    }
    assert not any(diagnostic.outcome == CoverageOutcome.FAILED for diagnostic in result.diagnostics)


def test_long_python_description_preserves_compound_blocks_and_is_deterministic():
    rows = "<tr><td>" + "a" * 3100 + "</td></tr><tr><td>" + "b" * 3100 + "</td></tr>"
    html = (f'<dl class="py function">{term("example.run", "run", "()")}<dd>'
            f'<ul><li>List</li></ul><table><tr><th>Header</th></tr>{rows}</table></dd></dl>')
    result = parse(html)
    assert len(result.chunks) >= 2
    assert any("Header" in chunk.inherited_text for chunk in result.chunks[1:])
    assert len(symbols(result)) == 1
    assert canonical_json(result.to_storage_rows()) == canonical_json(parse(html).to_storage_rows())
