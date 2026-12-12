"""Reduced corpus shapes and synthetic edge cases for narrative extraction."""

from dataclasses import replace

import pytest

from include.repository_intelligence.retrieval_extraction import (
    Attribution, BlockKind, CoverageOutcome, SourceIdentity, SourceKind, SourceRevision,
)
from include.repository_intelligence.retrieval_html import HTML_PARSER, HtmlDocument, extract_narrative_html, html_profile
from include.repository_intelligence.retrieval_identity import canonical_json


def parse(html, *, path="test-page", release="3.4.1"):
    source = SourceIdentity(SourceKind.HTML, "apache-airflow", release, path)
    revision = SourceRevision(source, 1, "a" * 64)
    return extract_narrative_html(revision, html, title="Observed page")


def by_title(result):
    return {unit.title: unit for unit in result.units}


def body_text(unit):
    return "\n".join(block.search_text for block in unit.blocks if block.local)


def test_instructional_tabs_keep_context_in_every_passage_and_single_ownership():
    body = "".join(f"<p>{'x' * 1500} {index}.</p>" for index in range(8))
    result = parse(f"""
        <section><h1>Install</h1><div class="admonition"><p>Caution.</p>
        <div class="sd-tab-set"><input type="radio" id="tab-uv">
        <label class="sd-tab-label" for="tab-uv">uv</label><div class="sd-tab-content">{body}</div>
        <input type="radio" id="tab-pip">
        <label class="sd-tab-label" for="tab-pip">pip</label><div class="sd-tab-content"><p>Run pip.</p></div>
        </div></div></section>
    """)
    uv = by_title(result)["uv"]
    assert uv.metadata["tab_binding"]["control_id"] == "tab-uv"
    passages = [chunk for chunk in result.chunks if chunk.unit_key == uv.key]
    assert len(passages) > 1
    assert all("uv" in chunk.inherited_text and "pip" not in chunk.indexed_text for chunk in passages)
    assert "Caution." in body_text(by_title(result)["Install"])
    assert body_text(by_title(result)["pip"]) == "Run pip."
    assert not any(d.outcome == CoverageOutcome.FAILED for d in result.diagnostics)
    assert not any(d.code == "unsupported-tag:label" for d in result.diagnostics)


def test_theme_label_is_display_only_and_malformed_binding_remains_a_finding():
    result = parse("""
        <div class="sd-tab-set"><input type="radio" id="dark">
        <label class="sd-tab-label" for="dark">Dark</label>
        <div class="sd-tab-content"><img src="diagram.png" alt="An overview"></div></div>
        <div class="sd-tab-set"><input type="radio" id="broken">
        <label class="sd-tab-label" for="unknown">Try this</label>
        <div class="sd-tab-content"><p>Keep this body.</p></div></div>
    """)
    assert all("Dark" not in chunk.indexed_text for chunk in result.chunks)
    assert any('"theme":true' in canonical_json(block.display) for u in result.units for block in u.blocks)
    assert any("Keep this body." in chunk.indexed_text for chunk in result.chunks)
    assert sum(d.code == "unsupported-tag:label" for d in result.diagnostics) == 1


def test_diagram_preserves_one_fallback_and_reports_uninterpreted_visuals():
    result = parse("""
        <object type="image/svg+xml" data="one.svg"><pre>flowchart TD
   A --&gt; B</pre></object>
        <object type="image/svg+xml" data="unknown.svg"></object>
    """)
    assert sum(block.search_text.count("A --> B") for unit in result.units for block in unit.blocks) == 1
    assert sum(d.code == "unsupported-tag:object" for d in result.diagnostics) == 1
    assert any(d.code == "diagram-visual-content-not-indexed" and d.detail["asset"] == "one.svg"
               and not d.detail["visual_content_interpreted"] for d in result.diagnostics)


def test_section_ancestry_and_scope_boundaries():
    result = parse("""
        <section id="tasks"><header><h1>Tasks</h1></header>
          <section id="states"><h3>States</h3><p>State guidance.</p>
            <h5 id="pending">Pending</h5><p>Pending guidance.</p>
          </section>
          <p>Parent after the child.</p>
        </section>
        <section id="next"><h1>Next</h1><p>Next guidance.</p></section>
    """)
    units = by_title(result)
    assert units["States"].parent_key == units["Tasks"].key
    assert units["Pending"].parent_key == units["States"].key
    assert units["Next"].parent_key is None
    assert body_text(units["Tasks"]) == "Parent after the child."
    assert body_text(units["States"]) == "State guidance."
    assert body_text(units["Pending"]) == "Pending guidance."
    subsection = next(chunk for chunk in result.chunks if chunk.unit_key == units["Pending"].key)
    assert subsection.inherited_text == "Tasks\nStates\nPending"


def test_heading_fallback_skipped_levels_multiple_roots_and_introduction():
    result = parse("""
        <body><p>Introductory prose.</p>
        <h1>First</h1><h4>Deep</h4><p>Independently searchable.</p>
        <h2>Peer</h2><p>Peer guidance.</p><h1>Second</h1><p>Second guidance.</p></body>
    """)
    units = by_title(result)
    assert body_text(units["Observed page"]) == "Introductory prose."
    assert units["Observed page"].parent_key is None
    assert units["First"].parent_key is None
    assert not units["First"].searchable
    assert units["Deep"].parent_key == units["Peer"].parent_key == units["First"].key
    assert units["Second"].parent_key is None
    assert units["Deep"].searchable


def test_main_root_ignores_unstored_chrome_and_parsing_is_reproducible():
    html = """<!doctype html><html><body><p>Outside main</p>
        <div class="body" role="main"><p>Inside main</p></div></body></html>"""
    first = parse(html)
    assert first.chunks[0].local_text == "Inside main"
    assert canonical_json(first.to_storage_rows()) == canonical_json(parse(html).to_storage_rows())
    profile, fingerprint = html_profile({"retrieval_html.py": b"fixture"})
    assert profile["parser"] == HTML_PARSER
    assert profile["parser_version"] and profile["config"]["html_parser_runtime"]
    assert len(fingerprint) == 64
    assert not parse("").chunks


def test_observed_aliases_duplicates_and_ancestor_fallback():
    result = parse("""
        <a name="section-legacy"></a>
        <section id="root"><span id="root-legacy"></span><h1 id="root-heading">Root</h1>
          <section id="duplicate"><h3>One</h3><p>One body.</p></section>
          <section id="duplicate"><h3>Two</h3><p>Two body.</p></section>
          <section><a id="real-alias"></a><h3 id="real">Real</h3><p>Real body.</p></section>
        </section>
    """)
    units = by_title(result)
    assert units["Root"].anchor == "root"
    assert units["Root"].aliases == ("root-heading", "section-legacy", "root-legacy")
    assert units["One"].anchor == units["Two"].anchor == "root"
    assert units["One"].key != units["Two"].key
    assert units["Real"].anchor == "real" and units["Real"].aliases == ("real-alias",)
    assert sum(d.code == "duplicate-anchor:duplicate" for d in result.diagnostics) == 2
    assert sum(d.code == "citation-fallback" for d in result.diagnostics) == 2


def test_compound_shapes_and_literals_keep_one_owner_and_intact_display():
    result = parse("""
    <h1 id="guide">Guide</h1>
    <ol start="3"><li>Top <ul><li>Nested <code>AIRFLOW__EXACT</code></li></ul></li>
      <li>Next item</li></ol>
    <table><caption>Retry settings</caption><thead><tr><th scope="col">Name</th><th>Value</th></tr></thead>
      <tbody><tr><td>Retries</td><td>3</td></tr><tr><td>Delay</td><td>5s</td></tr></tbody></table>
    <div class="admonition warning"><p class="admonition-title">Warning</p><p>Retain context.</p></div>
    <blockquote><p>Quoted <a href="../reference.html">reference</a>.</p></blockquote>
    <figure><img src="../figure.svg" alt="States"><figcaption>State diagram.</figcaption></figure>
    <div class="highlight-python"><div class="highlight">
    <pre><span>  ERR</span><span>OR</span><br>    recovery()\n</pre></div></div>
    """)
    unit = result.units[0]
    assert len(unit.blocks) == 7
    has_list, has_table, admonition, quote, figure, code = unit.blocks[1:]
    assert has_list.kind == BlockKind.LIST_ITEM
    assert has_list.search_text == "Top\nNested AIRFLOW__EXACT\nNext item"
    assert len(has_list.break_offsets) == 1
    assert has_list.display["nodes"][0]["attributes"]["start"] == "3"
    assert has_table.kind == BlockKind.TABLE
    assert has_table.search_text == "Retry settings\nName | Value\nRetries | 3\nDelay | 5s"
    assert has_table.table_header.end == len("Retry settings\nName | Value")
    assert len(has_table.break_offsets) == 1
    assert admonition.search_text == "Warning\nRetain context."
    assert "../reference.html" in canonical_json(quote.display)
    assert figure.search_text == "States\nState diagram."
    assert "../figure.svg" in canonical_json(figure.display)
    assert code.search_text == "  ERROR\n    recovery()\n"
    assert code.display["language"] == "python"
    assert [literal.text for literal in unit.literals] == ["AIRFLOW__EXACT", "  ERROR\n    recovery()\n"]
    assert [identifier.value for identifier in unit.identifiers] == ["AIRFLOW__EXACT"]
    assert not [diagnostic for diagnostic in result.diagnostics if diagnostic.outcome == CoverageOutcome.FAILED]
    assert result.chunks[0].slices[0].attribution == Attribution.INHERITED


def test_code_at_fragment_root_and_oversized_code_preserves_literal():
    first = "  error: " + "a" * 2990 + "\n"
    second = "    recovery: " + "b" * 2990 + "\n"
    result = parse(f"<pre><span>{first}</span>{second}</pre>")
    assert [chunk.local_text for chunk in result.chunks] == [first, second]
    assert result.units[0].literals[0].text == first + second
    assert result.units[0].blocks[0].search_text == first + second


def test_long_table_repeats_verified_header_but_does_not_split_merged_cells():
    first, second = "a" * 3100, "b" * 3100
    markup = f"<table><tr><th>Header</th></tr><tr><td>{first}</td></tr><tr><td>{second}</td></tr></table>"
    result = parse(markup)
    assert [chunk.local_text for chunk in result.chunks] == ["Header\n" + first + "\n", second]
    assert result.chunks[1].inherited_text == "Header"
    merged = parse(markup.replace("<th>", '<th colspan="2">'))
    assert len(merged.chunks) == 1
    assert merged.units[0].blocks[0].break_offsets == ()
    assert any(diagnostic.code.startswith("oversized:") for diagnostic in merged.diagnostics)


def test_navigation_exclusion_is_specific_and_preserves_unique_descriptions():
    result = parse("""
    <h1 id="guide">Guide</h1>
    <div role="navigation" aria-label="related navigation" class="pager"><a rel="next" href="next.html"></a></div>
    <nav class="contents local"><p>Contents</p><ul><li><a href="#target">Target</a></li></ul></nav>
    <nav class="contents local"><p>Unique navigation description.</p><a href="#target">Target</a></nav>
    <nav><a href="jump.html" title="Descriptive navigation title"></a></nav>
    <section id="target"><h2>Target</h2><p>Body.</p></section>
    """)
    codes = {row.code for row in result.diagnostics}
    assert {"documented-next-prev-pager", "verified-local-contents"} <= codes
    assert "Unique navigation description." in body_text(by_title(result)["Guide"])
    assert "Descriptive navigation title" in body_text(by_title(result)["Guide"])
    assert "next.html" not in canonical_json(result.to_storage_rows())


@pytest.mark.parametrize(("path", "markup", "code"), [
    ("api", "<div id='sam-token-api-ref'></div>", "deferred-openapi-viewer"),
])
def test_specialized_regions_are_explicitly_deferred(path, markup, code):
    result = parse("<p>Overview.</p>" + markup, path=path)
    assert len(result.chunks) == 1 and result.chunks[0].local_text == "Overview."
    assert any(row.code == code and row.outcome == CoverageOutcome.UNSUPPORTED for row in result.diagnostics)


def test_unsupported_embeds_retain_fallback_text_and_source_url():
    result = parse('<object data="../diagram.svg"><p>State transition fallback.</p></object>')
    assert result.chunks[0].local_text == "State transition fallback."
    diagnostic = next(row for row in result.diagnostics if row.code == "unsupported-tag:object")
    assert diagnostic.recovered_content["attributes"]["data"] == "../diagram.svg"


def test_unexplained_candidate_is_reported_with_its_pre_filter_location():
    document = HtmlDocument("<p></p><p>Unclaimed.</p>")
    diagnostic, = document.finish()
    assert diagnostic.code == "unexplained-content"
    assert diagnostic.outcome == CoverageOutcome.FAILED
    assert diagnostic.locator.value == "/p[1]/#text[0]"
    assert diagnostic.recovered_content == "Unclaimed."


@pytest.mark.parametrize(("release", "headings"), [
    ("2.10.5", ("What is Airflow?", "Workflows as code", "Why Airflow?")),
    ("3.0.6", ("What is Airflow?", "Workflows as code", "Task SDK")),
    ("3.4.1", ("What is Airflow?", "Task SDK", "Why Airflow?")),
])
def test_reduced_stored_landing_page_shape(release, headings):
    html = '<div class="body" role="main"><blockquote></blockquote>' + "".join(
        f'<section id="heading-{i}"><h1>{title}</h1><p>Fixture prose.</p></section>'
        for i, title in enumerate(headings)
    ) + "</div>"
    result = parse(html, path="index", release=release)
    assert [unit.title for unit in result.units] == list(headings)
    assert all(unit.parent_key is None for unit in result.units)
    assert len(result.chunks) == len(headings)
