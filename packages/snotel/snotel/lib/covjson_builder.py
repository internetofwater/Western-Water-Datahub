# Copyright 2025 Lincoln Institute of Land Policy
# SPDX-License-Identifier: MIT

from datetime import timezone
from com.datetime import datetime_from_iso
from typing import Optional, cast
from com.helpers import EDRFieldsMapping
from com.protocols.covjson import CovjsonBuilderProtocol
from covjson_pydantic.coverage import Coverage, CoverageCollection
from covjson_pydantic.parameter import Parameter, Parameters
from covjson_pydantic.unit import Unit
from covjson_pydantic.observed_property import ObservedProperty
from covjson_pydantic.domain import Domain, Axes, ValuesAxis, DomainType
from covjson_pydantic.ndarray import NdArrayFloat
from covjson_pydantic.reference_system import (
    ReferenceSystemConnectionObject,
    ReferenceSystem,
)
from com.covjson import CoverageCollectionDict
from snotel.lib.result import ResultCollection
from awdb_com.types import DataDTO, StationDataDTO


class CovjsonBuilder(CovjsonBuilderProtocol):
    """
    A helper class for constructing a coveragejson response for EDR queries
    """

    coverages: list[Coverage]
    parameters: dict[str, Parameter] = {}
    triplesToData: dict[str, StationDataDTO]

    def __init__(
        self,
        station_triples: list[str],
        triplesToGeometry: dict[str, tuple[float, float]],
        fieldsMapper: EDRFieldsMapping,
        datetime_: Optional[str] = None,
        select_properties: Optional[list[str]] = None,
    ):
        """Initialize the builder object and fetch the necessary timeseries data"""
        self.triplesToData = ResultCollection().fetch_all_data(
            station_triples, datetime_filter=datetime_
        )
        self.triplesToGeometry = triplesToGeometry
        self.fieldsMapper = fieldsMapper
        self.select_properties = select_properties

    def _generate_parameter(self, triple: str, datastream: DataDTO):
        """Given a triple and an associated datastream, generate a covjson parameter that describes its properties and unit"""
        assert datastream.stationElement
        assert datastream.stationElement.elementCode

        edr_field = self.fieldsMapper[datastream.stationElement.elementCode]

        id = datastream.stationElement.elementCode
        title = edr_field["title"]
        param = Parameter(
            type="Parameter",
            unit=Unit(symbol=datastream.stationElement.storedUnitCode),
            id=id,
            observedProperty=ObservedProperty(
                label={"en": title, "title": title},
                id=id,
                description={"en": edr_field["description"]},
            ),
        )
        return param

    def _generate_coverage(self, triple: str, datastream: DataDTO):
        """Given a datastream generate a covjson coverage for the timeseries data"""

        assert datastream.values
        assert datastream.stationElement
        assert datastream.stationElement.elementCode

        values: list[float] = [
            data.value
            for data in datastream.values
            if data.value is not None and data.date
        ]
        if not values:
            return None
        times = [
            datetime_from_iso(data.date).astimezone(timezone.utc)
            for data in datastream.values
            if data.date and data.value is not None
        ]
        assert len(values) == len(times)
        longitude, latitude = self.triplesToGeometry[triple]
        cov = Coverage(
            type="Coverage",
            domain=Domain(
                type="Domain",
                domainType=DomainType.point_series,
                axes=Axes(
                    t=ValuesAxis(values=times),
                    x=ValuesAxis(values=[longitude]),
                    y=ValuesAxis(values=[latitude]),
                ),
                referencing=[
                    ReferenceSystemConnectionObject(
                        coordinates=["x", "y"],
                        system=ReferenceSystem(
                            type="GeographicCRS",
                            id="http://www.opengis.net/def/crs/OGC/1.3/CRS84",
                        ),
                    ),
                    ReferenceSystemConnectionObject(
                        coordinates=["t"],
                        system=ReferenceSystem(
                            type="TemporalRS",
                            id="http://www.opengis.net/def/crs/OGC/1.3/CRS84",
                            calendar="Gregorian",
                        ),
                    ),
                ],
            ),
            ranges={
                datastream.stationElement.elementCode: NdArrayFloat(
                    shape=[len(values)],
                    values=values,  # type: ignore
                    axisNames=["t"],
                ),
            },
        )
        return cov

    def render(self) -> CoverageCollectionDict:
        """Build the covjson and return it as a dictionary"""
        coverages: list[Coverage] = []
        parameters: dict[str, Parameter] = {}

        for triple, result in self.triplesToData.items():
            assert result.data
            for datastream in result.data:
                if not datastream.values:
                    continue
                assert datastream.stationElement
                assert datastream.stationElement.elementCode
                id = datastream.stationElement.elementCode
                if self.select_properties and id not in self.select_properties:
                    continue
                cov = self._generate_coverage(triple, datastream)
                if cov is None:
                    continue
                parameters[id] = self._generate_parameter(triple, datastream)
                coverages.append(cov)

                assert len(cov.ranges) == 1

        covCol = CoverageCollection(
            coverages=coverages,
            domainType=DomainType.point_series,
            parameters=Parameters(root=parameters),
        )
        return cast(
            CoverageCollectionDict, covCol.model_dump(by_alias=True, exclude_none=True)
        )  # pydantic covjson must dump with exclude none
