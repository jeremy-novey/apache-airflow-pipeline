from datetime import datetime, timedelta, timezone
import logging

from airflow.sdk import dag, task
from airflow.providers.http.hooks.http import HttpHook

logger = logging.getLogger(__name__)

ENDPOINTS = [
    {
        "name": "planetary_k_index",
        "path": "products/noaa-planetary-k-index.json",
    },
    {
        "name": "planetary_k_index_forecast",
        "path": "products/noaa-planetary-k-index-forecast.json",
    },
    {
        "name": "kyoto_dst",
        "path": "products/kyoto-dst.json",
    },
]


@dag(
    dag_id="space_weather_monitoring",
    description="Monitor multiple NOAA space weather datasets",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
    },
    tags=["space-weather", "noaa", "dynamic-mapping"],
)
def space_weather_monitoring():

    @task
    def discover_endpoints():
        return ENDPOINTS

    @task(map_index_template="{{ task.op_kwargs['endpoint']['name'] }}")
    def fetch(endpoint):
        hook = HttpHook(
            method="GET",
            http_conn_id="noaa_swpc",
        )

        response = hook.run(
            endpoint=endpoint["path"],
            extra_options={"timeout": 30},
        )

        data = response.json()

        if not isinstance(data, list) or not data:
            raise ValueError(
                f"No observations from {endpoint['name']}"
            )

        count = len(data)

        if isinstance(data[0], list):
            count -= 1

        logger.info(
            "%s: Retrieved %s observations",
            endpoint["name"],
            count,
        )

        return {
            "dataset": endpoint["name"],
            "observations": count,
        }

    @task
    def summarize(results):
        total = 0

        for result in results:
            logger.info(
                "%s: %s observations",
                result["dataset"],
                result["observations"],
            )
            total += result["observations"]

        logger.info("Total observations: %s", total)

    endpoints = discover_endpoints()
    fetched = fetch.expand(endpoint=endpoints)
    summary = summarize(fetched)

    endpoints >> fetched >> summary


space_weather_monitoring()