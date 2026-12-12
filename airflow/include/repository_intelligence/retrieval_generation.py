"""Build retrieval manifests for pinned documentation acquisitions."""

from contextlib import closing
from dataclasses import dataclass
import logging
from pathlib import Path
import re
import subprocess
from time import perf_counter

from .retrieval_extraction import SourceIdentity, SourceKind, SourceRevision
from .retrieval_html import extract_narrative_html, html_profile
from .retrieval_openapi import extract_openapi, openapi_profile


logger = logging.getLogger(__name__)
RELEASE_SELECTOR = r"^(stable|[0-9]+\.[0-9]+\.[0-9]+)$"
GIT_COMMIT = r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$"

COMMON_FILES = ("retrieval_identity.py", "retrieval_extraction.py", "retrieval_chunking.py", "retrieval_generation.py")
IMPLEMENTATION_FILES = {
    SourceKind.HTML: (*COMMON_FILES, "retrieval_html.py", "retrieval_html_blocks.py",
                      "retrieval_html_configuration.py", "retrieval_html_python.py",
                      "retrieval_html_release_notes.py"),
    SourceKind.OPENAPI: (*COMMON_FILES, "retrieval_openapi.py", "retrieval_openapi_refs.py",
                         "retrieval_openapi_yaml.py"),
}


@dataclass(frozen=True)
class RevisionMember:
    kind: SourceKind
    revision_id: int
    source_id: int
    source: str
    content_hash: str


@dataclass(frozen=True)
class Snapshot:
    package: str
    release: str
    version_id: int
    acquisition_id: int
    members: tuple[RevisionMember, ...]
    viewer_associations: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class ImplementationProvenance:
    git_commit: str
    implementation_dirty: bool

    def __post_init__(self):
        if (not isinstance(self.git_commit, str) or not re.fullmatch(GIT_COMMIT, self.git_commit)
                or not isinstance(self.implementation_dirty, bool)):
            raise ValueError("Implementation provenance requires a Git commit and a boolean dirty state")


def implementation_provenance(git_commit=None, implementation_dirty=None, *, root=None):
    """Use checkout provenance or require both explicit values for mounted DAGs."""
    if git_commit is not None or implementation_dirty is not None:
        return ImplementationProvenance(git_commit or "", implementation_dirty)
    location = Path(root) if root is not None else Path(__file__).resolve().parents[3]
    if not (location / ".git").exists():
        raise ValueError("Git metadata is unavailable. Supply git_commit and implementation_dirty.")
    paths = sorted({
        f"airflow/include/repository_intelligence/{name}" for group in IMPLEMENTATION_FILES.values() for name in group
    })
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=location, text=True).strip()
    dirty = subprocess.check_output(
        ["git", "--no-optional-locks", "status", "--porcelain=v1", "--untracked-files=all", "--", *paths],
        cwd=location, text=True,
    )
    return ImplementationProvenance(commit, bool(dirty.strip()))


def implementation_manifests(directory=None):
    directory = Path(directory) if directory is not None else Path(__file__).resolve().parent
    return {kind: {name: (directory / name).read_bytes() for name in files}
            for kind, files in IMPLEMENTATION_FILES.items()}


class DocumentationCorpus:
    """Read the existing acquisition ledger without resolving aliases over the network."""

    def __init__(self, database):
        self.database = database

    def pin(self, package, selector, acquisition_id=None):
        if not isinstance(selector, str) or not re.fullmatch(RELEASE_SELECTOR, selector):
            raise ValueError("Select a stored numeric release or stable")
        if acquisition_id is not None and (
            selector == "stable" or type(acquisition_id) is not int or acquisition_id < 1
        ):
            raise ValueError("An explicit acquisition ID requires an exact release")
        with closing(self.database.connect()) as connection:
            connection.set_session(isolation_level="REPEATABLE READ", readonly=True, autocommit=False)
            with connection, connection.cursor() as cursor:
                cursor.execute(
                    """SELECT v.id, v.version, a.id, a.expected_documents
                       FROM documentation_versions v
                       JOIN LATERAL (
                           SELECT id, expected_documents FROM documentation_acquisition_runs
                           WHERE version_id = v.id AND status = 'success' AND includes_openapi
                             AND (%s::bigint IS NULL OR id = %s)
                           ORDER BY completed_at DESC, id DESC LIMIT 1
                       ) a ON true
                       WHERE v.package = %s AND (
                           v.version = %s OR (%s = 'stable' AND v.version ~ '^[0-9]+[.][0-9]+[.][0-9]+$')
                       )
                       ORDER BY CASE WHEN v.version ~ '^[0-9]+[.][0-9]+[.][0-9]+$'
                                     THEN string_to_array(v.version, '.')::numeric[] END DESC NULLS LAST,
                                v.version COLLATE "C" DESC
                       LIMIT 1""",
                    (acquisition_id, acquisition_id, package, selector, selector),
                )
                selected = cursor.fetchone()
                if selected is None:
                    raise ValueError(f"No eligible stored acquisition for {package} {selector}")
                version_id, release, acquisition, expected_count = selected
                cursor.execute(
                    """SELECT r.id, d.id, i.document_path, r.content_hash
                       FROM documentation_acquisition_items i
                       LEFT JOIN documentation_documents d ON d.id = i.document_id
                       LEFT JOIN documentation_revisions r ON r.id = i.revision_id
                       WHERE i.acquisition_run_id = %s ORDER BY i.document_path COLLATE "C" """,
                    (acquisition,),
                )
                html = cursor.fetchall()
                if (len(html) != expected_count or not html or any(None in row for row in html)
                        or len({row[0] for row in html}) != len(html)):
                    raise ValueError("Pinned acquisition has incomplete or duplicate HTML membership")
                cursor.execute(
                    """SELECT r.id, o.resource_id, s.url, r.content_hash, i.revision_id
                       FROM documentation_openapi_observations o
                       JOIN documentation_acquisition_items i
                         ON i.acquisition_run_id = o.acquisition_run_id AND i.document_path = o.document_path
                       JOIN documentation_openapi_revisions r ON r.id = o.revision_id
                       JOIN documentation_openapi_resources s ON s.id = o.resource_id
                       WHERE o.acquisition_run_id = %s ORDER BY o.resource_id, r.id, i.revision_id""",
                    (acquisition,),
                )
                observed = cursor.fetchall()
                openapi = {row[1]: row[:4] for row in observed}
                if any(row[:4] != openapi[row[1]] for row in observed):
                    raise ValueError("Pinned acquisition observes conflicting revisions of an OpenAPI resource")
                members = (
                    *(RevisionMember(SourceKind.HTML, *row) for row in html),
                    *(RevisionMember(SourceKind.OPENAPI, *row) for row in openapi.values()),
                )
                associations = tuple(sorted({(row[4], row[0]) for row in observed}))
                return Snapshot(package, release, version_id, acquisition, members, associations)

    def content(self, snapshot, member):
        query = {
            SourceKind.HTML: """SELECT content_html FROM documentation_revisions
                                WHERE id = %s AND document_id = %s AND version_id = %s AND content_hash = %s""",
            SourceKind.OPENAPI: """SELECT content_yaml FROM documentation_openapi_revisions
                                   WHERE id = %s AND resource_id = %s AND version_id = %s AND content_hash = %s""",
        }[member.kind]
        with self.database.transaction() as cursor:
            cursor.execute(query, (member.revision_id, member.source_id, snapshot.version_id, member.content_hash))
            row = cursor.fetchone()
            if row is None:
                raise ValueError(f"Pinned {member.kind} revision {member.revision_id} is no longer available")
            return row[0]


class RetrievalGenerationBuilder:
    """Construct a complete building generation without validating or publishing it."""

    def __init__(self, database, implementation, *, manifests=None):
        self.database = database
        self.corpus = DocumentationCorpus(database)
        self.implementation = implementation
        self.manifests = implementation_manifests() if manifests is None else manifests

    def build(self, package, selector, acquisition_id=None):
        return self.build_pinned(self.corpus.pin(package, selector, acquisition_id))

    def build_pinned(self, snapshot):
        metrics = {"extracted": 0, "reused": 0, "extraction_seconds": 0.0, "persistence_seconds": 0.0}
        with self.database.generation_build_slot(snapshot.version_id) as connection:
            profiles = {}
            for kind, profile in ((SourceKind.HTML, html_profile), (SourceKind.OPENAPI, openapi_profile)):
                inputs, fingerprint = profile(self.manifests[kind])
                profiles[kind] = (self.database.register_extraction_profile(**inputs), fingerprint)
            identity = (snapshot.version_id, snapshot.acquisition_id,
                        profiles[SourceKind.HTML][0], profiles[SourceKind.OPENAPI][0])
            recovered = self.database.recover_snapshot_workers(*identity)
            assembled = self.database.assembled_generation(*identity)
            if assembled is not None:
                generation, state, _, detail, published, active = assembled
                return self._summary(snapshot, generation, detail["digest"], len(detail["blockers"]),
                                     detail["manifest"]["viewer_checks"], metrics, recovered,
                                     state="published" if published else state, active=active, reused_generation=True)
            with self.database.generation_worker(*identity, connection=connection) as worker:
                membership = []
                for index, member in enumerate(snapshot.members, start=1):
                    profile_id, fingerprint = profiles[member.kind]
                    extraction = self.database.find_extraction(profile_id, member.kind, member.revision_id)
                    if extraction is None:
                        extraction = self._extract(snapshot, member, profile_id, fingerprint, metrics)
                    else:
                        metrics["reused"] += 1
                    membership.append((member.kind, member.revision_id, extraction))
                    logger.info("Retrieval build %s member %s/%s %s revision %s (new=%s reused=%s)",
                                worker[1], index, len(snapshot.members), member.kind, member.revision_id,
                                metrics["extracted"], metrics["reused"])
                viewers = {}
                for html_revision, spec_revision in snapshot.viewer_associations:
                    viewers.setdefault(html_revision, []).append(spec_revision)
                digest, blockers, checks = self.database.assemble_generation(
                    worker, membership, viewers, metrics,
                    {"git_commit": self.implementation.git_commit,
                     "implementation_dirty": self.implementation.implementation_dirty},
                )
                return self._summary(snapshot, worker[1], digest, blockers, checks, metrics, recovered)

    def _extract(self, snapshot, member, profile_id, fingerprint, metrics):
        with self.database.extraction_worker(
            profile_id, member.kind, member.revision_id, self.implementation.git_commit,
            self.implementation.implementation_dirty,
        ) as worker:
            content = self.corpus.content(snapshot, member)
            source = SourceIdentity(member.kind, snapshot.package, snapshot.release, member.source)
            revision = SourceRevision(source, member.revision_id, fingerprint)
            start = perf_counter()
            if member.kind == SourceKind.HTML:
                # Path is stable across observations. Page titles can change in the source table.
                output = extract_narrative_html(revision, content, title=member.source)
            else:
                output = extract_openapi(revision, content)
            metrics["extraction_seconds"] += perf_counter() - start
            rows = output.to_storage_rows()
            start = perf_counter()
            extraction = self.database.complete_extraction(worker, rows)
            metrics["persistence_seconds"] += perf_counter() - start
            metrics["extracted"] += 1
            return extraction

    @staticmethod
    def _summary(snapshot, generation, digest, blockers, checks, metrics, recovered, *,
                 state="building", active=False, reused_generation=False):
        return {
            "package": snapshot.package, "release": snapshot.release, "acquisition_id": snapshot.acquisition_id,
            "generation_id": generation, "status": state, "active": active, "manifest_digest": digest,
            "members": len(snapshot.members), "coverage_blockers": blockers, "viewer_checks": checks,
            "reused_generation": reused_generation, "recovered_generations": recovered[0],
            "recovered_attempts": recovered[1], **metrics,
        }
