"""Local Repository Intelligence explorer."""
import json
import re
from pathlib import Path
from time import perf_counter

import psycopg2
import streamlit as st

import data
import analysis_local
from include.repository_intelligence.retrieval_search import SOURCE_TYPES

st.set_page_config(page_title="Repository Intelligence", layout="wide", page_icon=":material/analytics:")
TEAL, BLUE = "#087D75", "#4265BA"


def repository_health():
    with st.spinner("Reading repository activity…"):
        totals, issues, prs, ages, times, areas, docs = data.health()
    st.caption("Stored GitHub activity · Update-based coverage can omit older records. Boundary months may be partial.")
    for col, title, value in zip(st.columns(4), ("Issues", "Open issues", "Pull requests", "Docs-related PRs"), totals):
        col.metric(title, f"{value:,}", border=True)
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Monthly activity")
        trend = issues.merge(prs, on="month", how="outer").sort_values("month")
        trend.columns = ["Month", "Issues opened", "PRs opened"]
        st.line_chart(trend, x="Month", color=[TEAL, BLUE], height=270)
    with right.container(border=True):
        st.subheader("Documentation merges")
        st.bar_chart(docs.rename(columns={"month": "Month", "documentation_prs": "Docs PRs"}),
                     x="Month", y="Docs PRs", height=230, color=TEAL)
        st.caption("Merged pull requests carrying documentation labels.")
    with left.container(border=True):
        st.subheader("Open issue age")
        st.bar_chart(ages.rename(columns={"age_group": "Age", "open_issues": "Issues"}),
                     x="Age", y="Issues", horizontal=True, color=BLUE, height=260)
    with right.container(border=True):
        st.subheader("Frequently affected components")
        table = areas.iloc[:8, :4].copy()
        table.columns = ["Area label", "Issues", "Open", "Closed"]
        st.dataframe(table, hide_index=True, width="stretch")
    st.subheader("Time to closure")
    st.caption("Issue types with at least 10 completed closures. Closure alone cannot establish a released fix. Labels can overlap.")
    times.columns = ["Issue type", "Completed", "Mean days", "Median days", "90th percentile days"]
    st.dataframe(times, hide_index=True, width="stretch")


def open_investigation(name):
    st.session_state.workspace = "Documentation Gaps"
    st.session_state.family = name


def recurring_problems():
    with st.spinner("Loading reviewed issues…"):
        rows = data.families()
    st.info("Counts describe a fixed set of reviewed GitHub issues. Incident rates and the number of affected users are unknown.")
    groups = rows.groupby("problem_name")
    counts = groups.size().sort_values(ascending=False)
    st.subheader(f"{len(counts)} families · {rows.issue_number.nunique()} reviewed issues")
    st.caption("Versions come from issue reports. Exception names are extracted from descriptions and may be incidental.")
    for name, count in counts.items():
        group = groups.get_group(name)
        with st.container(border=True):
            st.markdown(f"#### {name}  :green-badge[{count} issues]")
            versions = sorted(v for v in group.version.unique() if len(v) <= 20)
            if len(versions) < group.version.nunique():
                versions.append("Additional details in evidence")
            st.write("**Reported versions**  " + " · ".join(versions))
            patterns = sorted({item for values in group.exceptions for item in values})
            st.write("**Exceptions**  " + (" · ".join(patterns) or "None extracted"))
            st.button("View gap investigation", key=f"gap-{name}", on_click=open_investigation, args=(name,))
            with st.expander(f"View {count} GitHub issues"):
                evidence = group[["html_url", "title", "version", "state"]].copy()
                evidence.columns = ["GitHub", "Issue", "Version", "State"]
                st.dataframe(evidence, hide_index=True, width="stretch",
                             column_config={"GitHub": st.column_config.LinkColumn(display_text=r"issues/(\d+)")})


def documentation_search():
    versions = data.releases()
    if not versions:
        st.info("No published documentation releases are available.")
        return
    st.caption(f"{len(versions)} published releases · Exact technical identifiers rank first.")
    with st.form("search", border=True):
        query = st.text_input("Search documentation", placeholder="Try Task Loops or AIRFLOW__LOGGING__REMOTE_LOGGING")
        a, b, c = st.columns(3)
        version = a.selectbox("Airflow release", versions)
        source = b.selectbox("Source type", [None, *SOURCE_TYPES],
                             format_func=lambda x: x.replace("_", " ").title() if x else "All sources")
        limit = c.number_input("Result limit", 1, 50, 5)
        submitted = st.form_submit_button("Search", type="primary", icon=":material/search:")
    if not submitted:
        return
    if not query.strip():
        st.info("Enter a phrase or a technical identifier.")
        return
    start = perf_counter()
    rows = data.lookup(query, version, source, limit)
    st.caption(f"{len(rows)} results · {(perf_counter() - start) * 1000:.0f} ms · Airflow {version}")
    if not rows:
        st.info("No matches in this selection. Try fewer terms, another release or all sources.")
    for rank, row in enumerate(rows, 1):
        with st.container(border=True):
            context = [row[k] for k in ("document_title", "parent_section", "section")]
            st.markdown(f"#### {rank}. " + " › ".join(dict.fromkeys(filter(None, context))), unsafe_allow_html=False)
            tag = row["match_type"].replace("_", " ").title()
            kind = row["source_type"].replace("_", " ").title()
            st.caption(f"{tag}  ·  {kind}  ·  {row['version']}  ·  Score {row['score']:.3f}")
            passage = row["passage"]
            if len(passage) > 550:
                position = passage.lower().find(query.strip().lower())
                start_at = max(0, position - 120)
                excerpt = passage[start_at:start_at + 500]
                st.text(("…" if start_at else "") + excerpt + ("…" if start_at + 500 < len(passage) else ""))
                with st.expander("Full passage"):
                    st.text(passage)
            else:
                st.text(passage)
            if row["source_url"]:
                st.link_button("Open source", row["source_url"], icon=":material/open_in_new:")
            else:
                st.caption("No source URL recorded for this acquisition.")


def show_passage(row):
    st.caption(f"Airflow {row['version']} · {row['document_title']} · {row['section']} · Chunk {row['chunk_id']}")
    st.text(row["passage"])
    if row["source_url"]:
        st.link_button("Open documentation", row["source_url"])
    else:
        st.caption("No URL recorded for this acquisition.")


def inline_code(text):
    """Preserve single-backtick spans without accepting model-authored Markdown links."""
    parts = re.split(r"(`[^`\n]+`)", text)
    return "".join(part if i % 2 else re.sub(r"([\\`*_{}\[\]()<>#+.!|~$-])", r"\\\1", part)
                   for i, part in enumerate(parts))


def assisted_analysis(name, review, cohort):
    st.subheader("AI-Assisted Analysis")
    versions = data.releases()
    if not versions:
        st.info("No published documentation available.")
        return
    version = st.selectbox("Documentation release", versions, key="analysis_release")
    config = analysis_local.settings()
    payload, links, omitted, empty, queries = analysis_local.assemble(name, review, cohort, version, config)
    items = payload["evidence"]
    st.caption(f"Local Ollama · {config['model']} · {len(items)} excerpts · Human review required")
    st.caption("Issue versions can differ from the selected documentation. A later release cannot establish earlier behavior.")
    with st.expander("Evidence supplied to the model"):
        st.caption("I = GitHub issue · C = comment · D = documentation chunk. Only this JSON is sent with the analysis instructions.")
        st.code(json.dumps(payload, indent=2, ensure_ascii=False), language="json", wrap_lines=True)
        for key in items:
            if links[key]:
                st.markdown(f"[{key}]({links[key]})")
            else:
                st.caption(f"{key} · No observed source URL")
    st.caption("One top hit per query, deduplicated · " + " / ".join(queries))
    st.caption("Scope limited to the preliminary review’s selected issues and comments. Other records excluded.")
    if empty:
        st.caption("No result for " + ", ".join(empty))
    truncated = [key for key, value in items.items() if "…" in value]
    if truncated:
        st.caption("Shortened excerpts · " + ", ".join(truncated))
    if omitted:
        st.caption("Omitted for context budget · " + ", ".join(omitted))
    if not any(k.startswith("D") for k in items) or not any(k.startswith("I") for k in items):
        st.info("Insufficient evidence for comparison. Try another release.")
        return
    if st.button("Analyze Evidence", type="primary"):
        try:
            with st.spinner("Analyzing evidence locally…"):
                start = perf_counter()
                output, model, tokens = analysis_local.analyze(payload, config)
                elapsed = perf_counter() - start
        except ValueError as error:
            st.error(str(error))
            return
        st.info(f"Generated by {model} · {elapsed:.2f} s · {tokens} prompt tokens · Human review required")
        if not any(value.startswith(version + " | ") for key, value in items.items() if key.startswith("I")):
            st.warning(f"{version} is the documentation release. No supplied issue has that exact structured "
                       "version label. Check any generated version claims against the sources.")
        left, right = st.columns(2)
        with left:
            st.markdown("#### Generated assessment")
            for field in analysis_local.FIELDS:
                label = "Reported findings" if field == "established_facts" else field.replace("_", " ").capitalize()
                st.markdown(f"**{label}**")
                st.markdown(inline_code(output[field]))
            st.caption("Verified identifiers only · Claim accuracy requires review")
            for key in dict.fromkeys(output["evidence_ids"]):
                if links[key]:
                    st.markdown(f"[{key}]({links[key]})")
                else:
                    st.caption(key)
        with right:
            st.markdown("#### Preliminary assessment")
            st.caption(review["provenance"] + " · Withheld from model")
            for field in ("summary", "scope", "coverage", "classification", "action", "limit"):
                st.write(review[field])


def documentation_gaps():
    reviews = json.loads(Path(__file__).with_name("assessments.json").read_text(encoding="utf-8"))
    name = st.selectbox("Problem family", list(reviews), key="family")
    review = reviews[name]
    rows = data.families()
    cohort = rows[rows.problem_name == name].set_index("issue_number")
    st.caption(f"{review['provenance']} · {len(cohort)} issues · December 2026")
    st.write(review["summary"])
    with st.container(border=True):
        st.subheader(review["classification"])
        st.markdown("**Coverage assessment**")
        st.write(review["coverage"])
        st.markdown("**Proposed documentation improvement**")
        st.write(review["action"])
        st.info(review["limit"])
    assisted_analysis(name, review, cohort)
    st.subheader("GitHub evidence")
    st.caption("Review notes summarize reports and discussion. Reported behavior has not been independently reproduced.")
    for number, note, *comment in review["evidence"]:
        issue = cohort.loc[number]
        links = f"[#{number}]({issue.html_url})"
        if comment:
            links += f"  ·  [Discussion]({issue.html_url}#issuecomment-{comment[0]})"
        st.markdown(f"{links}  —  {note}")
    st.subheader("Reviewed documentation")
    st.write(review["scope"])
    for version, query, chunk in review["docs"]:
        with st.expander(f"Airflow {version} · {query}"):
            hits = data.lookup(query, version, None, 10)
            selected = next((r for r in hits if r["chunk_id"] == chunk), None)
            if selected:
                show_passage(selected)
            else:
                st.warning(f"Reviewed chunk {chunk} is outside the current top ten. Recheck the assessment.")
    st.subheader("Live search · automatic results")
    st.caption("These searches do not change the stored assessment. An empty result cannot establish missing documentation.")
    probes = [item[:2] for item in review["docs"]] + review["extra"]
    options = {" · ".join(p): p for p in probes}
    choice = st.selectbox("Release and search terms", list(options), key=f"probe-{name}")
    version, query = options[choice]
    if st.button("Run search"):
        results = data.lookup(query, version, None, 3)
        if not results:
            st.info("No matching passages in this release. Try alternative terminology.")
        for rank, row in enumerate(results, 1):
            with st.expander(f"{rank}. {row['section']}", expanded=rank == 1):
                show_passage(row)


pages = {"Repository Health": repository_health, "Recurring Problems": recurring_problems,
         "Documentation Search": documentation_search, "Documentation Gaps": documentation_gaps}
with st.sidebar:
    st.header("Repository Intelligence")
    st.caption("apache / airflow")
    page = st.radio("Workspace", list(pages), key="workspace")
    st.divider()
    st.caption("Local PostgreSQL · Read only")
st.title(page)
try:
    pages[page]()
except (psycopg2.Error, OSError):
    st.error("Could not load repository data. Check the local database and dashboard connection.")
