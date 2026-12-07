import pytest

from include.space_weather import (
    validate_observations,
    transform_observations,
    classify_storm,
)


@pytest.fixture
def sample_observations():
    return [
        {
            "time_tag": "2026-12-07T09:00:00",
            "Kp": 1.67,
            "a_running": 6,
            "station_count": 8,
        }
    ]


def test_validate_observations(sample_observations):
    assert validate_observations(
        sample_observations
    ) == sample_observations


@pytest.mark.parametrize("data", [[], None, {}, "invalid"])
def test_validate_invalid_data(data):
    with pytest.raises(ValueError):
        validate_observations(data)


def test_validate_missing_fields():
    with pytest.raises(ValueError):
        validate_observations([{"Kp": 5}])


def test_validate_invalid_observation():
    with pytest.raises(ValueError):
        validate_observations(["invalid"])


@pytest.mark.parametrize(
    "kp, expected",
    [
        (0, "No storm"),
        (4.99, "No storm"),
        (5, "G1 - Minor"),
        (6, "G2 - Moderate"),
        (7, "G3 - Strong"),
        (8, "G4 - Severe"),
        (9, "G5 - Extreme"),
    ],
)
def test_classify_storm(kp, expected):
    assert classify_storm(kp) == expected


@pytest.mark.parametrize("kp", [-1, 10, float("nan")])
def test_classify_invalid_kp(kp):
    with pytest.raises(ValueError):
        classify_storm(kp)


def test_transform_observations(sample_observations):
    result = transform_observations(sample_observations)

    assert result == [
        {
            "observed_at": "2026-12-07T09:00:00",
            "kp_index": 1.67,
            "a_index": 6,
            "station_count": 8,
            "storm_level": "No storm",
        }
    ]


def test_transform_data_types():
    result = transform_observations([
        {
            "time_tag": "2026-12-07T09:00:00",
            "Kp": "5.33",
            "a_running": "48",
            "station_count": "8",
        }
    ])

    assert isinstance(result[0]["kp_index"], float)
    assert isinstance(result[0]["a_index"], int)
    assert isinstance(result[0]["station_count"], int)