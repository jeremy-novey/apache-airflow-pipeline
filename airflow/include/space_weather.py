def validate_observations(data):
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

    return data


def classify_storm(kp):
    if not 0 <= kp <= 9:
        raise ValueError(f"Invalid K-index: {kp}")

    if kp >= 9:
        return "G5 - Extreme"
    if kp >= 8:
        return "G4 - Severe"
    if kp >= 7:
        return "G3 - Strong"
    if kp >= 6:
        return "G2 - Moderate"
    if kp >= 5:
        return "G1 - Minor"

    return "No storm"


def transform_observations(data):
    transformed = []

    for row in data:
        kp = float(row["Kp"])

        transformed.append({
            "observed_at": row["time_tag"],
            "kp_index": kp,
            "a_index": int(row["a_running"]),
            "station_count": int(row["station_count"]),
            "storm_level": classify_storm(kp),
        })

    return transformed