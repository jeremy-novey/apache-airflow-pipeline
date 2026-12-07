
from datetime import datetime, timedelta, timezone
import logging

from airflow.providers.http.hooks.http import HttpHook
from airflow.sdk import dag, task

from airflow.providers.postgres.hooks.postgres import PostgresHook

from airflow.sdk import get_current_context

logger = logging.getLogger(__name__)


@dag(
    dag_id="space_weather_ingestion",
    description="Retrieve and store planetary K-index data from NOAA",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="0 * * * *",
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
    },
    tags=["space-weather", "noaa"],
)
def space_weather_ingestion():

    @task
    def extract():

        context = get_current_context()

        logger.info(
            "Data interval start: %s",
            context.get("data_interval_start")
        )

        logger.info(
            "Data interval end: %s",
            context.get("data_interval_end")
        )
    
        hook = HttpHook(
            method="GET",
            http_conn_id="noaa_swpc",
        )

        response = hook.run(
            endpoint="products/noaa-planetary-k-index.json",
            extra_options={"timeout": 30},
        )

        data = response.json()

        logger.info("Retrieved %s observations", len(data))

        return data

    @task
    def validate(data):
        if not isinstance(data, list) or not data:
            raise ValueError("No valid observations received")

        required_fields = {
            "time_tag",
            "Kp",
            "a_running",
            "station_count",
        }

        for observation in data:
            if not isinstance(observation, dict):
                raise ValueError("Invalid observation format")

            if not required_fields.issubset(observation):
                raise ValueError("Missing required fields")

        logger.info("Validated %s observations", len(data))

        return data
    @task
    def transform(data):
        transformed = []

        for row in data:
            kp = float(row["Kp"])

            if not 0 <= kp <= 9:
                raise ValueError(f"Invalid K-index: {kp}")

            if kp >= 9:
                storm_level = "G5 - Extreme"
            elif kp >= 8:
                storm_level = "G4 - Severe"
            elif kp >= 7:
                storm_level = "G3 - Strong"
            elif kp >= 6:
                storm_level = "G2 - Moderate"
            elif kp >= 5:
                storm_level = "G1 - Minor"
            else:
                storm_level = "No storm"

            transformed.append({
                "observed_at": row["time_tag"],
                "kp_index": kp,
                "a_index": int(row["a_running"]),
                "station_count": int(row["station_count"]),
                "storm_level": storm_level,
            })

        logger.info(
            "Transformed %s observations", len(transformed)
        )

        return transformed
    
    @task
    def summarize(data):
        latest = max(data, key=lambda row: row["observed_at"])

        logger.info("Total observations: %s", len(data))

        for key, value in latest.items():
            logger.info("%s: %s", key, value)

    @task
    def load(data):
        from pathlib import Path

        hook = PostgresHook(
            postgres_conn_id="space_weather_db"
        )

        schema_path = (
            Path(__file__).resolve().parent.parent
            / "include"
            / "sql"
            / "create_observations.sql"
        )

        hook.run(schema_path.read_text(encoding="utf-8"))

        upsert_sql = """
            INSERT INTO space_weather_observations (
                observed_at,
                kp_index,
                a_index,
                station_count,
                storm_level
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (observed_at)
            DO UPDATE SET
                kp_index = EXCLUDED.kp_index,
                a_index = EXCLUDED.a_index,
                station_count = EXCLUDED.station_count,
                storm_level = EXCLUDED.storm_level,
                updated_at = NOW();
        """

        rows = [
            (
                row["observed_at"] + "+00:00",
                row["kp_index"],
                row["a_index"],
                row["station_count"],
                row["storm_level"],
            )
            for row in data
        ]

        with hook.get_conn() as conn:
            with conn.cursor() as cursor:
                cursor.executemany(upsert_sql, rows)
            conn.commit()

        logger.info("Upserted %s observations", len(rows))

    extracted = extract()
    validated = validate(extracted)
    transformed = transform(validated)
    loaded = load(transformed)
    summary = summarize(transformed)

    extracted >> validated >> transformed >> loaded >> summary

space_weather_ingestion()
