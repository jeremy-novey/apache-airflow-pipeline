import os
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import psycopg

password = os.environ.get("POSTGRES_PASSWORD")
if not password:
    raise SystemExit("Set POSTGRES_PASSWORD in the host environment before generating charts.")

OUTPUT_DIR = Path(__file__).resolve().parents[2] / "docs" / "images"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Retrieve observations from PostgreSQL
with psycopg.connect(
    host="127.0.0.1",
    port=5433,
    dbname="spaceweather",
    user="spaceweather",
    password=password,
) as conn:
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT observed_at, kp_index, a_index, storm_level
            FROM space_weather_observations
            ORDER BY observed_at
        """)
        rows = cursor.fetchall()

df = pd.DataFrame(
    rows,
    columns=["observed_at", "kp_index", "a_index", "storm_level"],
)

if df.empty:
    raise ValueError("No observations available")

df["observed_at"] = pd.to_datetime(df["observed_at"], utc=True)

start = df["observed_at"].min().strftime("%Y-%m-%d")
end = df["observed_at"].max().strftime("%Y-%m-%d")

plt.style.use("dark_background")

# Planetary K-index
fig, ax = plt.subplots(figsize=(12, 5))

ax.plot(
    df["observed_at"],
    df["kp_index"],
    color="#38BDF8",
    linewidth=2,
    marker="o",
    markersize=3,
)

ax.axhline(
    y=5,
    color="#F59E0B",
    linestyle="--",
    label="Geomagnetic storm threshold",
)

ax.fill_between(
    df["observed_at"],
    df["kp_index"],
    alpha=0.15,
    color="#38BDF8",
)

ax.set_title("Planetary K-index", fontsize=18)
ax.set_ylabel("Kp")
ax.set_ylim(0, 9)
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
ax.grid(alpha=0.15)
ax.legend()

fig.text(
    0.5, 0.01,
    f"Source: NOAA SWPC | {start} to {end} (UTC)",
    ha="center",
    fontsize=9,
)

fig.tight_layout(rect=[0, 0.04, 1, 1])
fig.savefig(OUTPUT_DIR / "kp-history.png", dpi=160)
plt.close(fig)

# Planetary A-index
fig, ax = plt.subplots(figsize=(12, 5))

ax.bar(
    df["observed_at"],
    df["a_index"],
    width=0.09,
    color="#38BDF8",
)

ax.set_title("Planetary A-index", fontsize=18)
ax.set_ylabel("A-index")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
ax.grid(axis="y", alpha=0.15)

fig.text(
    0.5, 0.01,
    f"Source: NOAA SWPC | {start} to {end} (UTC)",
    ha="center",
    fontsize=9,
)

fig.tight_layout(rect=[0, 0.04, 1, 1])
fig.savefig(OUTPUT_DIR / "a-index-history.png", dpi=160)
plt.close(fig)

print(f"Generated charts from {len(df)} observations")
print(f"Observation period: {start} to {end}")
print(f"Peak K-index: {df['kp_index'].max()}")
print(f"Images saved to: {OUTPUT_DIR}")