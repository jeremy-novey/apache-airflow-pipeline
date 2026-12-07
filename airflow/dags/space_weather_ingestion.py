
from datetime import datetime, timedelta, timezone
import logging

from airflow.providers.http.hooks.http import HttpHook
from airflow.sdk import dag, task

from airflow.providers.postgres.hooks.postgres import PostgresHook



logger = logging.getLogger(__name__)


@dag(
    dag_id="space_weather_ingestion",
    description="Retrieve planetary K-index data from NOAA",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
    },
    tags=["space-weather", "noaa"],
)
def space_weather_ingestion():

    @task
    def extract():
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
    def test_database():
        hook = PostgresHook(
            postgres_conn_id="space_weather_db"
        )

        result = hook.get_first(
            "SELECT current_database(), current_user;"
        )

        logger.info("Database: %s", result[0])
        logger.info("User: %s", result[1])

    extracted = extract()
    validated = validate(extracted)
    transformed = transform(validated)
    summary = summarize(transformed)
    database_test = test_database()

    extracted >> validated >> transformed >> summary >> database_test

space_weather_ingestion()
