# Copyright 2025 Lincoln Institute of Land Policy
# SPDX-License-Identifier: MIT

import pytest
from snotel.lib.parameters import ParametersCollection
from snotel.lib.result import ResultCollection


@pytest.fixture
def fields():
    res = ParametersCollection().get_fields()
    assert "TMIN" in res
    return res


def test_get_one_element_metadata(fields):
    collection = ResultCollection()._fetch_metadata_for_elements(
        station_triplets=["908:WA:SNTL"], element_code="TMIN"
    )
    assert collection[0].data
    assert collection[0].data[0].stationElement


def test_get_all_data(fields):
    collection = ResultCollection().fetch_all_data(
        station_triplets=["908:WA:SNTL", "301:CA:SNTL"],
        element_code="*",
    )
    assert len(collection) == 2
    assert collection["908:WA:SNTL"].data
    assert collection["301:CA:SNTL"].data


@pytest.mark.parametrize(
    "window, expected",
    [
        ("2019-12-31/2020-01-01", [0, 3]),
        ("2020-01-01", [3]),
        ("2020-01-02", []),
        ("../2019-12-31", [1, 0]),
        ("2020-01-01/..", [3, 4]),
        ("2021-01-01/2021-02-01", []),
        (None, [1, 0, 3, 4]),
    ],
)
def test_query_window(monkeypatch, window, expected):
    from unittest.mock import AsyncMock

    from snotel.lib.covjson_builder import CovjsonBuilder

    triple = "1175:AK:SNTL"
    stream = {
        "stationElement": {
            "elementCode": "PRCP",
            "storedUnitCode": "in",
            "beginDate": "2019-12-30",
            "endDate": "2020-09-01",
        },
        "values": [
            {"date": "2019-12-30", "value": 1},
            {"date": "2019-12-31", "value": 0},
            {"date": "2020-01-01", "value": 3},
            {"date": "2020-01-02", "value": None},
            {"date": "2020-09-01", "value": 4},
        ],
    }
    response = [{"stationTriplet": triple, "data": [stream]}]
    cache = AsyncMock()
    cache.get_or_fetch_json.return_value = response
    cache.get_or_fetch_group.return_value = {"url": response}
    monkeypatch.setattr("snotel.lib.result.RedisCache", lambda: cache)
    collection = CovjsonBuilder(
        [triple],
        {triple: (-150, 60)},
        {"PRCP": {"title": "Precipitation", "description": "Daily precipitation"}},
        datetime_=window,
    ).render()
    coverages = collection["coverages"]
    if not expected:
        assert coverages == []
        return
    (coverage,) = coverages
    assert coverage["ranges"]["PRCP"]["values"] == expected
    assert len(coverage["domain"]["axes"]["t"]["values"]) == len(expected)
