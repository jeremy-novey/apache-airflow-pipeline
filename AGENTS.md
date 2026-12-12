# Repository agent instructions

## Repository overview

This repository contains two technical portfolio projects and a Mintlify
documentation site:

- Space Weather Pipeline
- Repository Intelligence Pipeline
- Mintlify documentation site

The projects share local Airflow and PostgreSQL infrastructure but have
distinct objectives, implementations, and data models.

Do not modify one project while working on another unless explicitly
authorized.

## Project context

Before working on the Repository Intelligence Pipeline, read:

- `repository-intelligence/README.md`
- `repository-intelligence/ROADMAP.md`
- `repository-intelligence/ARCHITECTURE.md`
- `repository-intelligence/HANDOFF.md`

Consult relevant reports in `repository-intelligence/reports/` before
making decisions that depend on previous analytical findings.

Treat the implementation and database state as authoritative when
verifying current behavior. Report discrepancies between implementation
and project documentation.

## Collaboration preferences

The repository owner wants to understand the implementation, not simply
receive working code.

- Work on one clearly defined engineering objective at a time.
- Preserve milestone and step numbering.
- Explain significant architectural decisions and tradeoffs.
- Obtain approval before introducing major architectural changes.
- Execute routine implementation and validation work autonomously within
  the approved objective.
- Do not request confirmation for every minor implementation detail.
- Avoid repeating instructions and lengthy progress summaries.
- Report unexpected findings, failed tests, and unresolved limitations.
- Never claim successful validation without supporting evidence.
- Pause at meaningful engineering boundaries for review.

## Development environment

The primary development environment uses:

- Windows 11
- PowerShell
- Visual Studio Code
- Python virtual environments
- Docker Desktop
- Astro CLI
- Apache Airflow 3
- PostgreSQL
- Git
- Mintlify

Prefer PowerShell-compatible commands.

Inspect the existing environment before assuming container names,
connection settings, installed dependencies, or service availability.

Use existing infrastructure whenever practical.

## Engineering standards

- Inspect existing implementation patterns before introducing new ones.
- Prefer maintainable, modular implementations.
- Keep acquisition, persistence, orchestration, and analysis concerns
  separate.
- Use explicit Airflow task dependencies with `>>` when dependencies
  exist between multiple tasks.
- Use parameterized SQL for application database operations.
- Preserve transaction boundaries and database integrity constraints.
- Use meaningful logging and actionable error messages.
- Handle failures explicitly.
- Preserve historical records and analytical reproducibility.
- Avoid unnecessary dependencies and architectural complexity.
- Prefer deterministic behavior where practical.
- Do not silently substitute approximate results for exact results.

## Operational safeguards

The following actions require explicit approval:

- Deleting persistent database records.
- Dropping or truncating database tables.
- Destructive database schema changes.
- Removing Docker volumes.
- Resetting or rewriting Git history.
- Switching branches.
- Committing or pushing changes.
- Modifying credentials or connection settings.
- Installing additional software or dependencies.
- Introducing paid services or external model dependencies.
- Publishing documentation.
- Modifying unrelated projects.

Never expose credentials, tokens, passwords, or other secrets in source
files, logs, reports, or generated documentation.

Do not restart shared infrastructure unnecessarily.

Use isolated synthetic data for destructive or failure-oriented tests.

## Validation requirements

Validate significant implementation changes before declaring them complete.

Appropriate validation may include:

- Python syntax checks.
- Unit tests.
- Integration tests.
- Airflow DAG import checks.
- Controlled task execution.
- Independent PostgreSQL queries.
- Database constraint verification.
- Transaction rollback tests.
- Git diff and whitespace checks.

A successful application log does not replace independent database
validation when persistent data integrity is involved.

Prefer retained, reproducible automated tests over temporary manual
tests when practical.

Do not modify existing tests merely to conceal implementation failures.

## Repository Intelligence Pipeline

### Portfolio delivery

- Prioritize visible end-to-end results. Use the simplest reasonable
  solution within the existing architecture, dependencies and infrastructure.
- Combine related checkpoints into one reviewable outcome. Reuse verified
  findings unless a component changed or new evidence warrants inspection.
- Test primary workflows and significant integrity risks. Preserve existing
  safeguards, completed work and independent database verification.
- Defer uncommon edge cases and optional optimizations to the short
  backlog in `repository-intelligence/ROADMAP.md`.
- Keep reports concise. Consolidate context updates at major milestones.

### Analytical principles

- Distinguish observations from interpretations.
- Preserve source identifiers and evidence.
- Preserve documentation package and release identity.
- Do not silently substitute representative releases for exact releases.
- Do not treat GitHub issue counts as software incident rates.
- Do not assume merged pull requests correspond to released fixes.
- Do not assume recurring software defects indicate documentation gaps.
- Do not assume unsuccessful retrieval proves documentation is missing.
- Distinguish missing source coverage from retrieval failure.
- Preserve uncertainty when evidence is insufficient.

### Documentation corpus

Use the latest successful OpenAPI-enabled acquisition for each
documentation version when constructing the effective retrieval corpus.

Do not treat failed or incomplete acquisitions as complete snapshots.

Preserve:

- Document identity.
- Content revisions.
- Acquisition history.
- Manifest observations.
- OpenAPI resource and revision associations.
- Source URLs and section anchors.

All documentation acquisition writers must follow the existing
version-specific advisory locking protocol.

Do not bypass acquisition locks or move acquisition writes onto
independent database sessions.

### Retrieval strategy

Establish and evaluate a deterministic PostgreSQL full-text search
baseline before introducing vector embeddings or external models.

Prefer structure-aware document chunking using preserved HTML.

Preserve technical identifiers, configuration names, error messages,
code examples, heading context, and source references.

Treat OpenAPI specifications as structured technical content rather
than exclusively as undifferentiated YAML text.

Evaluate retrieval quality using representative real-world problems
and reproducible relevance judgments.

### Infrastructure constraints

Prefer:

- Local execution.
- Existing PostgreSQL infrastructure.
- Existing Airflow infrastructure.
- Open-source tools.
- Free dependencies.
- Reproducible workflows.

Additional infrastructure must have a demonstrated benefit.

Do not introduce vector databases, hosted AI services, or model
dependencies solely because they are available.

## Git workflow

- Inspect the current branch and working tree before editing.
- Preserve unrelated changes.
- Keep changes focused on the approved objective.
- Review diffs before presenting completed work.
- Run whitespace validation before requesting a commit.
- Obtain approval before committing or pushing.
- Do not commit credentials, temporary exports, or generated artifacts
  unless they are intentionally part of the repository.

## Project documentation maintenance

Maintain persistent project context as implementation progresses.

| File | Responsibility |
|---|---|
| `ROADMAP.md` | Milestones, progress, and remaining objectives |
| `ARCHITECTURE.md` | System design and architectural decisions |
| `HANDOFF.md` | Current state, immediate next steps, and unresolved issues |
| `reports/` | Analytical findings, validation evidence, and reproducible queries |

Update relevant context files at meaningful milestone boundaries.

Avoid duplicating detailed reports in context files. Reference the
original reports instead.

Preserve historical findings rather than silently rewriting them to
reflect newer observations.

## Mintlify documentation site

The documentation site is built using Mintlify:

https://mintlify.com

These instructions apply specifically to Mintlify-related work.

Before performing a Mintlify task, run:

```sh
mint instructions
```

If the CLI is unavailable or does not recognize the command, use:

```sh
npx mint@latest instructions
```

Obtain approval before downloading or installing additional tools.

Consult current Mintlify guidance before:

- Building documentation automations, CI, or scripts.
- Changing documentation access controls.
- Publishing documentation.
- Configuring custom domains.
- Introducing MCP or other AI and agent features.

### Site conventions

- Documentation pages use MDX with YAML frontmatter.
- Site configuration lives in `docs.json`.
- Preserve existing navigation and project organization.
- Keep Space Weather and Repository Intelligence content separate.
- Validate documentation changes before publication.

Use available Mintlify MCP integrations when configured and appropriate:

- https://mcp.mintlify.com
- https://www.mintlify.com/docs/mcp

Do not assume these integrations are installed or authorized.

### Documentation style

- Use active voice.
- Use second person for procedural instructions.
- Keep sentences concise.
- Use sentence case for headings.
- Use bold formatting for UI elements.
- Use code formatting for filenames, commands, paths, and identifiers.
- Explain why significant technical decisions were made.
- Distinguish verified behavior from assumptions.
- Avoid promotional language and unsupported claims.
- Write for technically knowledgeable readers.

Analytical reports may use a more formal, evidence-oriented style than
procedural documentation.

### Portfolio content boundaries

The documentation site should demonstrate:

- Technical understanding.
- Engineering judgment.
- Architectural reasoning.
- Implementation quality.
- Analytical methodology.
- Reproducible validation.
- Awareness of limitations.

Do not publish secrets, private environment details, or unsupported
claims about project capabilities.
