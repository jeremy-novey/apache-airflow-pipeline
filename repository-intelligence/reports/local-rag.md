# Local documentation gap analysis

## Evidence selection

The selected family in `dashboard/assessments.json` supplies issue and
comment IDs and search terms. The dashboard reads those Airflow records
from PostgreSQL. Exact structured issue versions take priority, followed
by contrasting API, migration and Triggerer examples for reconnect failures.
Each distinct reviewed query contributes its highest-ranked published
passage for the selected release. Duplicate chunk IDs are removed.

The preview shows the JSON supplied to the model. Issue titles and bodies
use up to 82 and 155 characters respectively, comments 165 and passages
330, plus truncation markers. The dashboard identifies shortened excerpts,
budget omissions and queries without results. Other records outside the
selected sample are excluded. An empty search cannot establish a gap.

## Budget and validation

The default 4,096-token window reserves 768 tokens for generation and
256 for chat formatting. The client conservatively counts each UTF-8 byte
of instructions and serialized input as one token, allowing 3,072 bytes.
It tries an issue, a passage and a comment first, then adds excerpts that fit.
Inference requires at least one issue and one documentation passage.

The response must contain six nonempty text fields and a nonempty list of
evidence IDs. The interface labels `established_facts` as **Reported findings**.
Unknown listed IDs or inline identifiers matching the evidence ID format
cause the client to withhold the response. Follow the links or match IDs
to the preview if an older acquisition lacks an observed URL.

## Live verification

For transaction reconnect failures and Airflow 3.4.1 documentation,
`qwen3:1.7b` processed 794 prompt tokens in both the initial 18.32-second
run and the 12.48-second presentation check. Timing covers the local
inference request and response validation, excluding evidence assembly.
Thinking was disabled, temperature was 0.1 and the timeout was 90 seconds.
These are individual observations.

The presentation check returned nine linked IDs, including
[I61761](https://github.com/apache/airflow/issues/61761),
[C3906876981](https://github.com/apache/airflow/issues/61761#issuecomment-3906876981)
and [D120369](https://airflow.apache.org/docs/apache-airflow/3.4.1/release_notes.html#id30).
The last passage records a 3.2.0 FAB user-loading fix. It cannot establish
resolution of migration or Triggerer failures.

Earlier outputs attributed reports to unsupported versions and changed
configuration names such as `sql_alchemy_pool_pre_ping`. Valid IDs establish
source membership only. Check the claim, version, identifier spelling and
cause against the original evidence. Human validation remains pending.
