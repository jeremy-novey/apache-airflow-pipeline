"""OpenAPI extraction, bounded parsing, and reference semantics."""

from dataclasses import replace
from textwrap import dedent

import pytest

from include.repository_intelligence.retrieval_extraction import (
    Attribution, CoverageOutcome, SourceIdentity, SourceKind, SourceRevision, UnitKind,
)
from include.repository_intelligence.retrieval_identity import canonical_json
from include.repository_intelligence.retrieval_openapi import OpenApiPolicy, extract_openapi, openapi_profile
from include.repository_intelligence.retrieval_openapi_refs import PointerError, resolve_pointer
from include.repository_intelligence.retrieval_openapi_yaml import OpenApiParseError, YamlLimits, parse_openapi_yaml


SOURCE = SourceIdentity(SourceKind.OPENAPI, "apache-airflow", "fixture", "https://example.test/spec.yaml")
REVISION = SourceRevision(SOURCE, 1, "f" * 64)


def specification(body, dialect="3.1.0"):
    return f"openapi: {dialect}\ninfo: {{title: Fixture, version: '2'}}\n" + dedent(body)


def extract(body, dialect="3.1.0", policy=OpenApiPolicy()):
    return extract_openapi(REVISION, specification(body, dialect), policy=policy)


def references(result):
    return [item.detail for item in result.diagnostics if item.code == "reference"]


@pytest.mark.parametrize("version", ("3.0.3", "3.1.0"))
def test_dialects_preserve_literal_response_keys_and_json_scalar_types(version):
    loaded = parse_openapi_yaml(specification("""
        paths:
          /A:
            get:
              responses:
                200: {description: yes, example: null}
                2XX: {description: 2026-12-11, example: true}
                default: {description: no}
    """, version))
    responses = loaded["paths"]["/A"]["get"]["responses"]
    assert list(responses) == ["200", "2XX", "default"]
    assert responses["200"]["description"] == "yes"
    assert responses["2XX"]["description"] == "2026-12-11"
    assert responses["2XX"]["example"] is True
    assert responses["200"]["example"] is None


@pytest.mark.parametrize(("body", "limits", "error"), [
    ("paths: {}\npaths: {}", YamlLimits(), "Duplicate"),
    ("paths: {/A: {get: {responses: {200: {}, '200': {}}}}}", YamlLimits(), "Duplicate"),
    ("paths: !custom {}", YamlLimits(), "Unsupported YAML tag"),
    ("paths: {}", YamlLimits(max_bytes=12), "byte limit"),
    ("paths: {/A: {get: {}}}", YamlLimits(max_depth=2), "depth limit"),
    ("paths: {}", YamlLimits(max_nodes=3), "node count"),
    ("paths: {a: &a {}, b: *a}", YamlLimits(), "alias expansion"),
    ("paths: {a: &a [*a]}", YamlLimits(max_alias_expansion=50), "Recursive"),
    ("paths: {a: &a [1, 2], b: *a}", YamlLimits(max_alias_expansion=2), "alias expansion"),
])
def test_strict_loading_and_resource_limits(body, limits, error):
    with pytest.raises(OpenApiParseError, match=error):
        parse_openapi_yaml(specification(body), limits)
    result = extract(body, policy=OpenApiPolicy(yaml=limits))
    assert result.units == ()
    assert result.diagnostics[0].outcome == CoverageOutcome.FAILED


def test_operation_identity_and_exact_occurrences():
    result = extract("""
        paths:
          /Exact:
            get: {operationId: GetExact, responses: {200: {description: OK}}}
          /exact:
            get: {operationId: GetExact, responses: {200: {description: OK}}}
    """)
    first, second = result.units
    assert first.key == SOURCE.logical_key(UnitKind.OPENAPI_OPERATION, semantic=("GET", "/Exact"))
    assert first.key != second.key
    assert first.metadata["resource_url"] == SOURCE.source and first.anchor is None
    assert [(item.kind, item.value) for item in first.identifiers if item.kind in ("operation_id", "api_path")] == [
        ("api_path", "/Exact"), ("operation_id", "GetExact"),
    ]
    assert sum(item.code == "duplicate-operation-id" for item in result.diagnostics) == 2


def test_parameter_overrides_preserve_exact_name_location_and_origin():
    result = extract("""
        paths:
          /dags/{dag_id}:
            parameters:
              - {$ref: '#/components/parameters/DAGID'}
              - {name: limit, in: query, schema: {default: 10}}
              - {name: limit, in: header}
            get:
              parameters:
                - {name: limit, in: query, schema: {default: 99}}
              responses: {200: {description: OK}}
        components:
          parameters:
            DAGID: {name: dag_id, in: path, required: true}
    """)
    op, = result.units
    params = [block for block in op.blocks if block.role == "parameter"]
    assert [part.display["parameter"]["name"] for part in params] == ["dag_id", "limit", "limit"]
    assert [part.local for part in params] == [False, True, False]
    assert params[0].provenance["definition"] == "#/components/parameters/DAGID"
    assert params[1].display["parameter"]["schema"]["default"] == 99
    assert params[1].display["overridden_parameter"]["schema"]["default"] == 10
    assert "Parameter dag_id (path)" in result.chunks[0].inherited_text


def test_security_and_servers_preserve_alternatives_and_empty_overrides():
    result = extract("""
        servers: [{url: /root}]
        security: [{OAuth: [write], Bearer: []}, {}]
        paths:
          /Thing:
            servers: [{url: /path}]
            get:
              responses: {200: {description: OK}}
            post:
              servers: [{url: 'https://example.test/{stage}', variables: {stage: {default: prod}}}]
              security: []
              responses: {200: {description: OK}}
            delete:
              servers: []
              responses: {200: {description: OK}}
          /Other:
            get: {responses: {200: {description: OK}}}
    """)
    first, second, third, other = result.units
    assert first.metadata["security"]["effective"] == [{"OAuth": ["write"], "Bearer": []}, {}]
    assert second.metadata["security"]["effective"] == []
    assert second.metadata["security"]["origin"].endswith("/post/security")
    assert first.metadata["servers"]["qualified_paths"] == ["/path/Thing"]
    assert second.metadata["servers"]["qualified_paths"] == ["https://example.test/{stage}/Thing"]
    assert third.metadata["servers"]["effective"] is None
    assert other.metadata["servers"]["qualified_paths"] == ["/root/Other"]
    assert all(unit.metadata["path"] in ("/Thing", "/Other") for unit in result.units)


def test_request_response_media_and_example_evidence():
    result = extract("""
        paths:
          /auth/token:
            post:
              operationId: create_token
              requestBody:
                required: true
                content:
                  application/json: {schema: {type: object}, example: 'Exact Error!'}
                  application/x-www-form-urlencoded: {schema: {type: object}}
              responses:
                201:
                  description: Created
                  headers: {X-Mode: {schema: {type: string, default: ACTIVE}}}
                  content: {application/json: {schema: {type: object}}}
    """)
    unit, = result.units
    variants = [(block.display["status"], block.display["media_type"]) for block in unit.blocks if block.role == "media"]
    assert variants == [(None, "application/json"), (None, "application/x-www-form-urlencoded"), ("201", "application/json")]
    assert {item.text for item in unit.literals} >= {"Exact Error!", "ACTIVE"}
    assert any(item.kind == "response_header" and item.value == "X-Mode" for item in unit.identifiers)


def test_pointer_escapes_are_exact_and_do_not_treat_plus_as_space():
    assert resolve_pointer({"A/B~C +": [{"~1": 2}]}, "#/A~1B~0C%20+/0/~01") == (("A/B~C +", "0", "~1"), 2)
    with pytest.raises(PointerError, match="Invalid JSON Pointer"):
        resolve_pointer({}, "#/~5")
    with pytest.raises(PointerError, match="percent"):
        resolve_pointer({}, "#/%ZZ")
    with pytest.raises(PointerError, match="not present"):
        resolve_pointer({"a": [1]}, "#/a/01")


def test_reference_outcomes_cycles_escaping_and_invalid_target_kinds():
    result = extract("""
        paths:
          /example:
            get:
              responses:
                200:
                  description: OK
                  content:
                    application/json:
                      schema:
                        oneOf:
                          - {$ref: '#/components/schemas/A~1B~0C'}
                          - {$ref: '#/components/schemas/Missing'}
                          - {$ref: 'https://example.test/external.yaml'}
                          - {$ref: '#anchor'}
                          - {$ref: '#/components/responses/Reply'}
                          - {$ref: '#/~2'}
        components:
          responses: {Reply: {description: valid response}}
          schemas:
            A/B~C:
              properties:
                descendant: {$ref: '#/components/schemas/A~1B~0C'}
                value: {type: string}
                sibling: {$ref: '#/components/schemas/A~1B~0C/properties/value'}
    """)
    refs = references(result)
    by_location = {item["occurrence"]: item for item in refs}
    assert {item["resolution"] for item in refs} == {
        "resolved", "unresolved", "unsupported_external", "unsupported_anchor", "invalid_target", "invalid",
    }
    assert sum(item["expansion"] == "cycle" for item in refs) == 1
    assert next(item for key, item in by_location.items() if "/sibling/" in key)["expansion"] != "cycle"
    assert any(item.kind == "reference_pointer" and item.value.endswith("A~1B~0C")
               for item in result.units[0].identifiers)


@pytest.mark.parametrize(("dialect", "unsupported"), [("3.0.3", True), ("3.1.0", False)])
def test_schema_composition_and_reference_siblings_are_dialect_specific(dialect, unsupported):
    result = extract("""
        paths:
          /A:
            post:
              requestBody: {content: {application/json: {schema: {$ref: '#/components/schemas/Combined', default: 9}}}}
              responses: {200: {description: OK}}
        components:
          schemas:
            Combined:
              anyOf: [{type: string}, {type: integer}]
              description: An authored union
    """, dialect)
    ignored = [item for item in result.diagnostics if item.code == "ignored-reference-siblings"]
    assert bool(ignored) is unsupported
    media = next(block.search_text for block in result.units[0].blocks if block.role == "media")
    assert ('"default":9' not in media) is unsupported
    if unsupported:
        assert ignored[0].recovered_content == {"default": 9}
        assert ignored[0].outcome == CoverageOutcome.EXCLUDED
        assert all(item.text != "9" for item in result.units[0].literals)
    summary = next(block.search_text for block in result.units[0].blocks if block.role == "schema_summary")
    assert 'anyOf: [{"type":"string"},{"type":"integer"}]' in summary


def test_nested_ignored_nullable_does_not_mask_target_or_adjacent_schema_fields():
    result = extract("""
        paths:
          /A:
            get:
              responses:
                200:
                  description: OK
                  content: {application/json: {schema: {$ref: '#/components/schemas/Outer'}}}
        components:
          schemas:
            Outer:
              allOf:
                - properties:
                    field: {$ref: '#/components/schemas/Target', nullable: true}
                    adjacent: {type: string, nullable: true}
            Target: {type: string}
    """, "3.0.3")
    summary = next(block.search_text for block in result.units[0].blocks if block.role == "schema_summary")
    assert '"field":{"$ref":"#/components/schemas/Target"}' in summary
    assert '"adjacent":{"nullable":true,"type":"string"}' in summary
    assert next(item for item in result.diagnostics if item.code == "ignored-reference-siblings").recovered_content == {
        "nullable": True,
    }


def test_one_hop_and_character_budget_are_separate_from_resolution():
    result = extract("""
        paths:
          /A:
            get:
              responses:
                200: {description: OK, content: {application/json: {schema: {$ref: '#/components/schemas/First'}}}}
                201: {description: OK, content: {application/json: {schema: {$ref: '#/components/schemas/Second'}}}}
        components:
          schemas:
            First: {$ref: '#/components/schemas/Second', description: long description}
            Second: {type: string}
            Unused: {type: string}
    """, policy=OpenApiPolicy(schema_summary_chars=15))
    unit, = result.units
    assert len("\n".join(block.search_text for block in unit.blocks if block.role == "schema_summary")) <= 15
    outcomes = {(ref["resolution"], ref["expansion"]) for ref in unit.metadata["references"]}
    assert ("resolved", "budget_limited") in outcomes
    assert ("resolved", "schema_hop_limit") in outcomes
    assert all(item.outcome != CoverageOutcome.FAILED for item in result.diagnostics)
    assert any(item.code == "reusable-component" and item.outcome == CoverageOutcome.EXCLUDED
               and item.locator.value.endswith("/Unused") for item in result.diagnostics)


def test_wrapper_hop_limit_and_recursive_wrappers_are_bounded():
    source = """
        paths:
          /A:
            get:
              responses:
                200: {$ref: '#/components/responses/First'}
        components:
          responses:
            First: {$ref: '#/components/responses/Second'}
            Second: {$ref: '#/components/responses/First'}
    """
    limited = extract(source, policy=OpenApiPolicy(wrapper_hops=1))
    assert any(item.code == "wrapper-budget" for item in limited.diagnostics)
    assert any(item.code == "wrapper-cycle" for item in extract(source).diagnostics)
    assert all(item["resolution"] == "resolved" for item in references(limited))


def test_path_item_reference_tracks_definition_and_rejects_conflicting_fields():
    source = """
        paths:
          /A:
            $ref: '#/components/pathItems/Item'
        components:
          pathItems:
            Item:
              get: {responses: {200: {description: OK}}}
    """
    unit, = extract(source).units
    assert unit.locator.value == "#/paths/~1A/get"
    assert unit.metadata["definition"] == "#/components/pathItems/Item/get"
    conflicting = extract(dedent(source).replace(
        "$ref: '#/components/pathItems/Item'", "$ref: '#/components/pathItems/Item'\n    get: {}",
    ))
    assert any(item.code == "ambiguous-path-item-reference" for item in conflicting.diagnostics)


def test_deterministic_storage_rows_and_chunking_keep_media_context():
    description = "First. " * 1200
    body = f"""
        paths:
          /A:
            post:
              description: '{description}'
              requestBody: {{content: {{application/json: {{schema: {{type: object}}}}}}}}
              responses: {{200: {{description: OK, content: {{text/plain: {{schema: {{type: string}}}}}}}}}}
    """
    result = extract(body)
    assert len(result.chunks) >= 2
    assert all(chunk.local_length <= 6000 for chunk in result.chunks)
    assert any("Response 200 · text/plain" in chunk.indexed_text for chunk in result.chunks)
    assert canonical_json(result.to_storage_rows()) == canonical_json(extract(body).to_storage_rows())
    args, fingerprint = openapi_profile({"fixture.py": b"OpenAPI contract"})
    assert args["config"]["yaml"]["max_alias_expansion"] == 0
    assert openapi_profile({"fixture.py": b"OpenAPI contract"},
                           policy=replace(OpenApiPolicy(), schema_summary_chars=5))[1] != fingerprint


def test_examples_are_authored_data_and_boolean_schema_rules_are_dialect_specific():
    source = """
        paths:
          /A:
            post:
              requestBody:
                content:
                  application/json:
                    schema: false
                    example: {$ref: "ordinary data"}
              responses: {200: {description: OK}}
    """
    assert any(item.code == "unsupported-boolean-schema" for item in extract(source, "3.0.3").diagnostics)
    current = extract(source)
    assert not references(current)
    assert not any(item.outcome == CoverageOutcome.UNSUPPORTED for item in current.diagnostics)
    assert any(item.text == '{"$ref":"ordinary data"}' for item in current.units[0].literals)


def test_reference_object_description_override_is_only_effective_in_31():
    source = """
        paths:
          /A:
            get:
              parameters:
                - {$ref: '#/components/parameters/Mode', description: Local description}
              responses: {200: {description: OK}}
        components:
          parameters: {Mode: {name: mode, in: query}}
    """
    historical = next(block for block in extract(source, "3.0.3").units[0].blocks if block.role == "parameter")
    current = next(block for block in extract(source).units[0].blocks if block.role == "parameter")
    assert "description" not in historical.display["parameter"]
    assert current.display["parameter"]["description"] == "Local description"


def test_markdown_code_and_literal_error_content_remain_exact():
    result = extract("""
        paths:
          /A:
            get:
              description: |
                Use `ERROR_CODE`.
                ```text
                Expected error:  exact spacing.
                ```
              responses: {200: {description: OK}}
    """)
    op, = result.units
    assert any(term.kind == "inline_code" and term.value == "ERROR_CODE" for term in op.identifiers)
    assert any(literal.text == "Expected error:  exact spacing.\n" for literal in op.literals)
