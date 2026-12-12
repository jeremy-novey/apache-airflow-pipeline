"""Canonical identity shared by extraction and persistence."""

from hashlib import sha256
import json
from collections.abc import Mapping


def canonical_json(value) -> str:
    """Use sorted object keys and preserve array order and Unicode spelling."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest_json(value) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def extraction_implementation_digest(files: Mapping[str, bytes]) -> str:
    """Hash the explicitly selected, output-affecting implementation files."""
    if not files:
        raise ValueError("An explicit extraction implementation manifest is required")
    return digest_json({path: sha256(content).hexdigest() for path, content in files.items()})


def extraction_profile_inputs(kind, algorithm_version, parser, parser_version, config, files):
    """Return the fingerprint inputs used by the storage profile registry."""
    return {
        "kind": kind,
        "algorithm_version": algorithm_version,
        "parser": parser,
        "parser_version": parser_version,
        "config": config,
        "implementation_digest": extraction_implementation_digest(files),
    }
