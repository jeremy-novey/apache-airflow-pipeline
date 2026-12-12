"""Live read-only Streamlit smoke test. Run inside the dashboard container."""
from streamlit.testing.v1 import AppTest

import data


def check_page(app):
    assert not app.exception and not app.error
    assert app.title[0].value == app.radio[0].value


def main():
    with data.connect() as conn, conn.cursor() as cur:
        cur.execute("SHOW transaction_read_only")
        assert cur.fetchone() == ("on",)
    conn.close()
    app = AppTest.from_file("app.py", default_timeout=45).run()
    check_page(app)
    assert len(app.metric) == 4 and all(int(m.value.replace(",", "")) > 0 for m in app.metric)
    assert len(app.get("arrow_vega_lite_chart")) == 3
    assert len(app.dataframe) == 2 and all(len(t.value) for t in app.dataframe)
    print("Health", [m.value for m in app.metric])

    app.radio[0].set_value("Recurring Problems").run()
    check_page(app)
    assert len(app.expander) == len(app.dataframe) == 5
    assert sum(len(t.value) for t in app.dataframe) == 34
    assert all(t.value.GitHub.str.startswith("https://github.com/apache/airflow/issues/").all()
               for t in app.dataframe)
    assert any("PendingRollbackError" in m.value for m in app.markdown)
    print("Reviewed families", [len(t.value) for t in app.dataframe])

    families = list(data.families().problem_name.unique())
    for family in families:
        app.button(key=f"gap-{family}").click().run()
        check_page(app)
        assert app.title[0].value == "Documentation Gaps"
        assert app.selectbox[0].value == family
        assert len(app.text) == 3 and not app.warning and app.get("link_button")
        assert any("github.com/apache/airflow/issues/" in m.value for m in app.markdown)
        app.radio[0].set_value("Recurring Problems").run()
    app.radio[0].set_value("Documentation Gaps").run()
    app.selectbox[0].select("Transaction reconnect failures").run()
    app.selectbox(key="probe-Transaction reconnect failures").select("3.1.7 · PendingRollbackError")
    next(b for b in app.button if b.label == "Run search").click().run()
    assert any("No matching passages" in msg.value for msg in app.info)
    app.selectbox(key="probe-Transaction reconnect failures").select("3.4.1 · PendingRollbackError")
    next(b for b in app.button if b.label == "Run search").click().run()
    check_page(app)
    assert len(app.text) > 3 and "61943" in app.text[-1].value
    print("All five gap investigations, links and live comparison passed")

    app.radio[0].set_value("Documentation Search").run()
    check_page(app)
    assert app.selectbox[0].options == data.releases()
    print("Releases", app.selectbox[0].options)
    app.selectbox[0].select("3.4.1")
    app.selectbox[1].select("configuration")
    app.number_input[0].set_value(1)
    app.text_input[0].set_value("AIRFLOW__LOGGING__REMOTE_LOGGING")
    app.button[0].click().run()
    check_page(app)
    assert any("Exact Identifier" in c.value and "3.4.1" in c.value for c in app.caption)
    assert len(app.get("link_button")) == 1 and len(app.text) > 0
    app.selectbox[0].select("2.10.5")
    app.button[0].click().run()
    check_page(app)
    assert any("Exact Identifier" in c.value and "2.10.5" in c.value for c in app.caption)
    app.text_input[0].set_value("zzxnomatches987654")
    app.button[0].click().run()
    check_page(app)
    assert "No matches" in app.info[0].value
    print("Search filters, evidence and empty state passed")


if __name__ == "__main__":
    main()
