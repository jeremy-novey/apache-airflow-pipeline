
from datetime import datetime, timedelta, timezone
import logging

from airflow.providers.http.hooks.http import HttpHook
from airflow.sdk import dag, task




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
    def summarize(data):
        latest = max(data, key=lambda row: row["time_tag"])

        logger.info("Total observations: %s", len(data))
        logger.info("Latest observation: %s", latest)
        logger.info("Observation time: %s", latest["time_tag"])
        logger.info("Planetary K-index: %s", latest["Kp"])
        logger.info("Running A-index: %s", latest["a_running"])
        logger.info("Station count: %s", latest["station_count"])

    extracted = extract()
    validated = validate(extracted)
    summary = summarize(validated)

    extracted >> validated >> summary

space_weather_ingestion()
