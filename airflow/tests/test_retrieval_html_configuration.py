"""Configuration source shapes, metadata, and chunk ownership."""

from include.repository_intelligence.retrieval_extraction import (
    Attribution, CoverageOutcome, SourceIdentity, SourceKind, SourceRevision, UnitKind,
)
from include.repository_intelligence.retrieval_html import extract_narrative_html
from include.repository_intelligence.retrieval_identity import canonical_json


SOURCE = SourceIdentity(SourceKind.HTML, "apache-airflow", "3.4.1", "configurations-ref")
REVISION = SourceRevision(SOURCE, 1710, "a" * 64)


def parse(html):
    return extract_narrative_html(REVISION, html, title="Configuration Reference")


def options(result):
    return [unit for unit in result.units if unit.metadata.get("configuration_role") == "option"]


def fields(unit):
    return unit.metadata["fields"]


def text(unit):
    return "\n".join(block.search_text for block in unit.blocks if block.local)


def test_groups_scope_identical_keys_and_capture_observed_aliases():
    result = parse("""
      <section id="configuration"><h1>Configuration</h1>
        <section id="core"><h3>[core]</h3>
          <section id="same"><span id="config-core-same"></span><h4>same</h4><p>Core evidence.</p></section>
        </section>
        <section id="logging"><h3>[logging]</h3>
          <section id="same-logging"><span id="config-logging-same"></span><h4>same</h4><p>Logging evidence.</p></section>
        </section>
      </section>
    """)
    groups = [unit for unit in result.units if unit.metadata.get("configuration_role") == "group"]
    core, logging = options(result)
    assert [group.key for group in groups] == [
        SOURCE.logical_key(UnitKind.CONFIGURATION, semantic=("core",)),
        SOURCE.logical_key(UnitKind.CONFIGURATION, semantic=("logging",)),
    ]
    assert [entry.key for entry in (core, logging)] == [
        SOURCE.logical_key(UnitKind.CONFIGURATION, semantic=("core", "same")),
        SOURCE.logical_key(UnitKind.CONFIGURATION, semantic=("logging", "same")),
    ]
    assert core.parent_key == groups[0].key and logging.parent_key == groups[1].key
    assert not any(group.searchable for group in groups)
    assert core.anchor == "same" and core.aliases == ("config-core-same",)
    assert logging.identifiers[0].context_key == "logging"
    assert logging.identifiers[0].attribution == Attribution.LOCAL
    assert [(chunk.local_text, chunk.inherited_text) for chunk in result.chunks] == [
        ("Core evidence.", "Configuration\n[core]\nsame"),
        ("Logging evidence.", "Configuration\n[logging]\nsame"),
    ]


def test_fields_order_labels_values_and_exact_variable_occurrences():
    result = parse("""
      <h3>[logging]</h3><h4 id="remote">remote_logging (Deprecated)</h4>
      <p>Configure remote logging.</p>
      <blockquote><div class="versionadded"><p>Added in version 2.0.0.</p></div></blockquote>
      <div class="deprecated"><p>Deprecated since version 3.4.1: See the revised example.</p></div>
      <div class="versionchanged"><p>Changed in version 3.4.0: Clarified the example.</p></div>
      <dl class="field-list"><dt>Type<span>:</span></dt><dd><code>string</code></dd>
      <dt>Default :</dt><dd><p><code>False</code></p></dd>
      <dt>Environment Variable :</dt><dd><p><code>AIRFLOW__LOGGING__REMOTE_LOGGING</code></p></dd>
      <dt>Environment Variables:</dt><dd><ul><li><p><code>Airflow__logging__EXACT</code></p></li>
      <li><p>LOG_MODE, LOG_ALT</p></li></ul></dd>
      <dt>Example:</dt><dd><pre>  remote_logging = False\n</pre></dd>
      <dt>Allowed values:</dt><dd><ul><li>True</li><li>False</li></ul></dd>
      <dt>Unfamiliar Field:</dt><dd><p>Keep source text.</p></dd></dl>
    """)
    entry, = options(result)
    assert entry.metadata["option"] == "remote_logging"
    assert entry.metadata["heading_status"] == "deprecated"
    assert [field["label"] for field in fields(entry)] == [
        "Type:", "Default :", "Environment Variable :", "Environment Variables:",
        "Example:", "Allowed values:", "Unfamiliar Field:",
    ]
    assert [field["role"] for field in fields(entry)] == [
        "type", "default", "environment_variable", "environment_variable", "example", "allowed_values", "unknown",
    ]
    assert fields(entry)[0]["values"][0]["text"] == "string"
    assert fields(entry)[1]["values"][0]["text"] == "False"
    assert fields(entry)[4]["values"][0]["text"] == "  remote_logging = False\n"
    assert fields(entry)[5]["values"][0]["text"] == "True\nFalse"
    assert [(note["role"], note["version"]) for note in entry.metadata["version_annotations"]] == [
        ("added", "2.0.0"), ("deprecated", "3.4.1"), ("changed", "3.4.0"),
    ]
    variables = [identifier for identifier in entry.identifiers if identifier.kind == "environment_variable"]
    assert [identifier.value for identifier in variables] == [
        "AIRFLOW__LOGGING__REMOTE_LOGGING", "Airflow__logging__EXACT", "LOG_MODE", "LOG_ALT",
    ]
    assert all(identifier.attribution == Attribution.LOCAL for identifier in variables)
    assert all(identifier.block.unit_key == entry.key and "/dd[" in identifier.locator.value
               for identifier in variables)
    assert not any(identifier.kind == "inline_code" and identifier.value == variables[0].value
                   for identifier in entry.identifiers)


def test_absent_empty_and_literal_values_remain_distinct():
    result = parse("""
    <h3>[core]</h3><h4>missing</h4><p>No declared fields.</p>
    <h4>empty</h4><dl class="field-list"><dt>Default:</dt><dd><p></p></dd></dl>
    <h4>none_literal</h4><dl class="field-list"><dt>Default:</dt><dd><code>None</code></dd></dl>
    <h4>quoted_empty</h4><dl class="field-list"><dt>Default:</dt><dd><code>""</code></dd></dl>
    <h4>broken</h4><dl class="field-list"><dt>Default:</dt></dl>
    """)
    missing, empty, none, quoted, broken = options(result)
    assert fields(missing) == []
    assert fields(empty)[0]["values"][0]["state"] == "empty"
    assert fields(empty)[0]["values"][0]["text"] == ""
    assert fields(none)[0]["values"][0]["state"] == "literal"
    assert fields(none)[0]["values"][0]["text"] == "None"
    assert fields(quoted)[0]["values"][0]["text"] == '""'
    assert fields(broken)[0]["values"] == []
    assert any(diagnostic.code == "malformed-configuration-label" for diagnostic in result.diagnostics)
    assert not any(identifier.kind == "environment_variable" for entry in options(result)
                   for identifier in entry.identifiers)


def test_ambiguous_keys_and_regions_preserve_source_evidence():
    result = parse("""
      <p>Outside overview.</p><h3>[core]</h3><p>Group overview.</p>
      <h4 id="dup">same</h4><p>First definition.</p>
      <h4 id="dup">same</h4><p>Second definition.</p>
      <h4>Heading with prose</h4><p>Keep unrecognized content.</p>
      <h2>After the group</h2><p>Other narrative.</p>
      <h3>[invalid group]</h3><dl class="field-list"><dt>Default:</dt><dd>Value outside group.</dd></dl>
    """)
    left, right = options(result)
    assert left.key != right.key
    assert left.anchor is None and right.anchor is None
    assert [text(left), text(right)] == ["First definition.", "Second definition."]
    codes = [diagnostic.code for diagnostic in result.diagnostics]
    assert {"ambiguous-configuration-key", "duplicate-anchor:dup", "unrecognized-configuration-structure",
            "unrecognized-configuration-group", "unscoped-configuration-fields"} <= set(codes)
    narrative = "\n".join(text(unit) for unit in result.units if unit.kind == UnitKind.NARRATIVE)
    assert all(item in narrative for item in ("Outside overview.", "Group overview.", "Keep unrecognized content.",
                                              "Other narrative.", "Value outside group."))
    assert "First definition." not in narrative


def test_nested_entry_reuses_block_builder_and_reconciles_coverage():
    first, second = "a" * 3100, "b" * 3100
    html = f"""
    <section id="group"><h3>[example]</h3>
      <section id="option"><h4>limit</h4>
        <p>See <a href="../example.html">the example</a>.</p>
        <table><tr><th>Header</th></tr><tr><td>{first}</td></tr><tr><td>{second}</td></tr></table>
        <div class="admonition note"><p>Notice</p><ul><li>Nested.</li></ul></div>
        <pre>  sample()\n</pre>
      </section>
    </section>
    """
    result = parse(html)
    entry, = options(result)
    assert len(result.chunks) >= 2 and all(chunk.unit_key == entry.key for chunk in result.chunks)
    assert any("Header" in chunk.inherited_text for chunk in result.chunks[1:])
    assert "../example.html" in canonical_json(result.to_storage_rows())
    assert [literal.text for literal in entry.literals] == ["  sample()\n"]
    assert not any(row.outcome == CoverageOutcome.FAILED for row in result.diagnostics)
    assert canonical_json(result.to_storage_rows()) == canonical_json(parse(html).to_storage_rows())
