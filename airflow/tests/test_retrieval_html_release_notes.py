"""Release-note boundaries and source evidence."""

from include.repository_intelligence.retrieval_extraction import (
    Attribution, CoverageOutcome, SourceIdentity, SourceKind, SourceRevision,
)
from include.repository_intelligence.retrieval_html import extract_narrative_html
from include.repository_intelligence.retrieval_identity import canonical_json


SOURCE = SourceIdentity(SourceKind.HTML, "apache-airflow", "3.4.1", "release_notes")
REVISION = SourceRevision(SOURCE, 1790, "a" * 64)


def parse(html):
    return extract_narrative_html(REVISION, html, title="Release Notes")


def role(result, name):
    return [unit for unit in result.units if unit.metadata.get("release_note_role") == name]


def text(unit):
    return "\n".join(block.search_text for block in unit.blocks if block.local)


def test_source_release_subject_release_dates_and_ambiguous_boundaries():
    result = parse("""
        <h1>Release Notes</h1><p>General historical guidance.</p>
        <h2>Airflow 3.4.0 (2026-11-06)</h2><h3>Features</h3><ul><li>First change.</li></ul>
        <h2>Airflow next</h2><h3>Bug Fixes</h3><ul><li>Undated draft.</li></ul>
        <h2>Airflow 3.3.1 (November 2026)</h2><h3>Miscellaneous</h3><ul><li>Explicit release only.</li></ul>
        <h2>Release v3.3.0 (November 6, 2026)</h2><h3>Security</h3><ul><li>Explicit long date.</li></ul>
    """)
    assert result.revision.source.release == "3.4.1"
    assert [(unit.subject_release, unit.subject_date) for unit in role(result, "release")] == [
        ("3.4.0", "2026-11-06"), (None, None), ("3.3.1", None), ("3.3.0", "2026-11-06"),
    ]
    assert [unit.subject_release for unit in role(result, "list_entry")] == ["3.4.0", None, "3.3.1", "3.3.0"]
    assert "General historical guidance." in [text(unit) for unit in result.units if unit.subject_release is None]
    assert {"ambiguous-subject-release", "ambiguous-release-date"} <= {item.code for item in result.diagnostics}


def test_nested_and_repeated_category_labels_preserve_ancestry_and_citations():
    result = parse("""
        <section id="r"><h2>Airflow 3.4.0 (2026-11-06)</h2>
          <section id="major"><h3>Significant Changes</h3>
            <section id="first-bugs"><h4>Bug Fixes</h4><ul><li>First fix.</li></ul></section>
          </section>
          <section id="second-bugs"><h3>Bug Fixes</h3><ul><li>Second fix.</li></ul></section>
        </section>
    """)
    major, nested, peer = role(result, "category")
    first, second = role(result, "list_entry")
    assert nested.parent_key == major.key
    assert not any(unit.searchable for unit in role(result, "release") + role(result, "category"))
    assert first.parent_key == nested.key and second.parent_key == peer.key
    assert first.metadata["categories"] == ["Significant Changes", "Bug Fixes"]
    assert second.metadata["categories"] == ["Bug Fixes"]
    assert first.anchor == "first-bugs" and second.anchor == "second-bugs"
    assert [chunk.local_text for chunk in result.chunks] == ["First fix.", "Second fix."]
    assert result.chunks[0].inherited_text == "Airflow 3.4.0 (2026-11-06)\nSignificant Changes\nBug Fixes"


def test_titled_change_keeps_nested_lists_and_compound_evidence():
    result = parse("""
        <section id="r"><h2>Airflow 3.4.0 (2026-11-06)</h2>
          <section id="changes"><h3>Significant Changes</h3>
            <section id="task-loops"><h4>Task Loops (#73005)</h4>
              <p>Inline <code>LOOP_MAX</code>.</p>
              <ul><li>Supporting detail<ul><li>Nested detail.</li></ul></li></ul>
              <div class="admonition note"><p>Note</p><pre>  ERROR: LOOP_MAX\n</pre></div>
            </section>
          </section>
        </section>
    """)
    change, = role(result, "titled_change")
    assert not role(result, "list_entry")
    assert change.anchor == "task-loops" and change.subject_release == "3.4.0"
    assert "Supporting detail\nNested detail." in text(change)
    assert "  ERROR: LOOP_MAX\n" in text(change)
    assert {literal.text for literal in change.literals} == {"LOOP_MAX", "  ERROR: LOOP_MAX\n"}
    assert [ref["number"] for ref in change.metadata["github_references"]] == [73005]
    assert change.metadata["github_references"][0]["kind"] == "reference"


def test_observed_github_issue_pull_and_untyped_occurrences():
    result = parse("""
        <h2>Airflow 3.4.0</h2><h3>Bug Fixes</h3><ul>
          <li><a href="https://github.com/apache/airflow/issues/101">#101</a> and
            <a href="https://github.com/apache/airflow/pull/102">PR #102</a>; #103, issue #104, PR #105.
            <pre>#106 is a code comment</pre>
          </li>
        </ul>
    """)
    change, = role(result, "list_entry")
    refs = change.metadata["github_references"]
    assert [(ref["kind"], ref["number"]) for ref in refs] == [
        ("issue", 101), ("pull_request", 102), ("reference", 103), ("issue", 104), ("pull_request", 105),
    ]
    assert refs[0]["repository"] == refs[1]["repository"] == "apache/airflow"
    assert "repository" not in refs[2]
    assert all(identifier.attribution == Attribution.LOCAL and identifier.block.unit_key == change.key
               for identifier in change.identifiers)


def test_identical_unanchored_entries_have_deterministic_structural_identities():
    html = """<section id="release"><h2>Airflow 2.2.5, (2022-04-04)</h2>
        <section id="fixes"><h3>Bug Fixes</h3>
        <ul><li>Repeated label.</li><li>Repeated label.</li><li id="explicit">Anchored entry.</li></ul>
        </section></section>"""
    result = parse(html)
    first, second, explicit = role(result, "list_entry")
    assert first.key != second.key and first.anchor == second.anchor == "fixes"
    assert explicit.anchor == "explicit"
    assert first.subject_date == "2022-04-04"
    assert canonical_json(result.to_storage_rows()) == canonical_json(parse(html).to_storage_rows())
    assert sum(item.code == "release-entry-citation-fallback" for item in result.diagnostics) == 2
    assert not any(item.outcome == CoverageOutcome.FAILED for item in result.diagnostics)
    assert sum(text(unit).count("Repeated label.") for unit in result.units) == 2


def test_category_prose_and_unknown_subsections_are_retained_once():
    result = parse("""<section id="release"><h2>Airflow 3.4.0</h2>
    <h3>Deprecations</h3><p>Read this preface.</p><ul><li>One option changes.</li></ul>
    <section><p>Unheaded material.</p></section></section>""")
    assert sum(text(unit).count("Read this preface.") for unit in result.units) == 1
    assert sum(text(unit).count("Unheaded material.") for unit in result.units) == 1
    assert any(d.code == "unrecognized-release-section" for d in result.diagnostics)
    assert not any(d.outcome == CoverageOutcome.FAILED for d in result.diagnostics)


def test_oversized_direct_entry_splits_at_child_boundaries_and_keeps_display():
    first, second = "a" * 3100, "b" * 3100
    result = parse(f"<h2>Airflow 3.4.0</h2><h3>Bug Fixes</h3>"
                   f"<ul><li><p>{first}</p><p>{second}</p></li></ul>")
    entry, = role(result, "list_entry")
    assert [chunk.local_text for chunk in result.chunks] == [first + "\n", second]
    assert all(chunk.unit_key == entry.key for chunk in result.chunks)
    assert len(entry.blocks) == 1
    assert entry.blocks[0].display["nodes"][0]["tag"] == "li"
