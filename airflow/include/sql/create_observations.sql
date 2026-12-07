CREATE TABLE IF NOT EXISTS space_weather_observations (
    observed_at TIMESTAMPTZ PRIMARY KEY,
    kp_index REAL NOT NULL CHECK (kp_index BETWEEN 0 AND 9),
    a_index INTEGER NOT NULL,
    station_count INTEGER NOT NULL,
    storm_level TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);