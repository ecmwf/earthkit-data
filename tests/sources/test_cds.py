#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import io
import logging
import os
import zipfile

import pytest

from earthkit.data import config, from_source
from earthkit.data.core.temporary import temp_directory, temp_file
from earthkit.data.sources.cds import CDSRetriever
from earthkit.data.utils.testing import NO_CDS, earthkit_test_data_file, preserve_cwd

CDS_TIMEOUT = pytest.CDS_TIMEOUT


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.parametrize("prompt", [True, False])
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_prompt(prompt):
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        prompt=prompt,
        time="12:00",
    ).to_fieldlist()
    assert len(s) == 2
    assert s.metadata("param") == ["2t", "msl"]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_kwargs():
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time="12:00",
    ).to_fieldlist()
    assert len(s) == 2
    assert s.metadata("param") == ["2t", "msl"]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_dict_1():
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        dict(
            variable=["2t", "msl"],
            product_type="reanalysis",
            area=[50, -50, 20, 50],
            date="2012-12-12",
            time="12:00",
        ),
    ).to_fieldlist()
    assert len(s) == 2
    assert s.metadata("param") == ["2t", "msl"]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_dict_2():
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        dict(
            variable=["2t", "msl"],
            product_type="reanalysis",
            area=[50, -50, 20, 50],
            date="2012-12-12",
        ),
        time="12:00",
    ).to_fieldlist()

    assert len(s) == 2
    assert s.metadata("param") == ["2t", "msl"]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_split_on_var():
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time="12:00",
        split_on="variable",
    ).to_fieldlist()
    assert len(s) == 2
    assert s.metadata("param") == ["2t", "msl"]
    assert not hasattr(s, "path")
    assert len(s._indexes) == 2


@pytest.mark.parametrize(
    "date,expected_date",
    [
        # (
        #     [datetime.datetime(2012, 12, 12), datetime.datetime(2012, 12, 14)],
        #     [20121212, 20121212, 20121214, 20121214],
        # ),
        (
            ["20121212/20121214"],
            [20121212, 20121212, 20121213, 20121213, 20121214, 20121214],
        ),
        # (
        #     "2012-12-12/to/2012-12-14",
        #     [20121212, 20121212, 20121213, 20121213, 20121214, 20121214],
        # ),
        (
            "2012-12-12/2012-12-14",
            [20121212, 20121212, 20121213, 20121213, 20121214, 20121214],
        ),
        (
            ["2012-12-12/2012-12-14"],
            [20121212, 20121212, 20121213, 20121213, 20121214, 20121214],
        ),
        (
            ["2014-05-12", "2014-05-13", "2014-05-14"],
            [20140512, 20140512, 20140513, 20140513, 20140514, 20140514],
        ),
    ],
)
@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_multi_var_date(date, expected_date):
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date=date,
        time="12:00",
    ).to_fieldlist()
    assert len(s) == 6
    assert s.metadata("param") == ["2t", "msl"] * 3
    assert s.metadata("date") == expected_date


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_save():
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time="12:00",
    )
    with temp_directory() as tmpdir:
        # Check file save to assigned filename
        s.to_target("file", os.path.join(tmpdir, "test.grib"))
        assert os.path.isfile(os.path.join(tmpdir, "test.grib"))

    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time="12:00",
    ).to_fieldlist()
    with temp_directory() as tmpdir:
        # Check file can be saved in current dir with detected filename:
        with preserve_cwd():
            os.chdir(tmpdir)
            s.to_target("file")
            assert os.path.isfile(os.path.basename(s.source_filename))


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
@pytest.mark.parametrize(
    "split_on,expected_file_num,expected_param,expected_time",
    (
        [None, 1, ["2t", "msl", "2t", "msl"], [0, 0, 1200, 1200]],
        [[], 1, ["2t", "msl", "2t", "msl"], [0, 0, 1200, 1200]],
        [{}, 1, ["2t", "msl", "2t", "msl"], [0, 0, 1200, 1200]],
        ["variable", 2, ["2t", "2t", "msl", "msl"], [0, 1200] * 2],
        [("variable",), 2, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
        [{"variable": 1}, 2, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
        [{"variable": 1, "time": 2}, 2, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
        [{"variable": 2, "time": 1}, 2, ["2t", "msl", "2t", "msl"], [0, 0, 1200, 1200]],
        [("variable", "time"), 4, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
        [{"variable": 1, "time": 1}, 4, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
    ),
)
def test_cds_split_on(split_on, expected_file_num, expected_param, expected_time):
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time=["00:00", "12:00"],
        split_on=split_on,
    ).to_fieldlist()

    if expected_file_num == 1:
        assert hasattr(s, "path")
        assert not hasattr(s, "_indexes")
    else:
        assert not hasattr(s, "path")
        assert len(s._indexes) == expected_file_num

    assert len(s) == 4
    assert s.metadata("param") == expected_param
    assert s.metadata("time") == expected_time


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
@pytest.mark.parametrize(
    "split_on1,split_on2,expected_file_num,expected_param,expected_time",
    (
        [None, None, 2, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
        [None, "time", 3, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
        ["time", "time", 4, ["2t", "2t", "msl", "msl"], [0, 1200, 0, 1200]],
    ),
)
def test_cds_multiple_requests(split_on1, split_on2, expected_file_num, expected_param, expected_time):
    base_request = dict(
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time=["00:00", "12:00"],
    )
    s = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        {**base_request, **{"variable": "2t", "split_on": split_on1}},
        {**base_request, **{"variable": "msl", "split_on": split_on2}},
    ).to_fieldlist()
    assert len(s._indexes) == expected_file_num
    assert len(s) == 4
    assert s.metadata("param") == expected_param
    assert s.metadata("time") == expected_time


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_netcdf_1():
    ds = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time="12:00",
        format="netcdf",
    ).to_fieldlist()
    assert len(ds) == 2
    assert ds.get("parameter.variable") == ["t2m", "msl"]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_netcdf_save():
    ds = from_source(
        "cds",
        "reanalysis-era5-single-levels",
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12",
        time="12:00",
        format="netcdf",
    ).to_fieldlist()

    with temp_directory() as tmpdir:
        # Check file can be saved in current dir with detected filename:
        with preserve_cwd():
            os.chdir(tmpdir)
            ds.to_target("file")
            assert os.path.isfile(os.path.basename(ds.source_filename))


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(60)
def test_cds_netcdf_selection_limited():
    ds = from_source(
        "cds",
        "satellite-albedo",
        {
            "variable": "albb_bh",
            "satellite": "noaa_7",
            "sensor": "avhrr",
            "product_version": "v2",
            "horizontal_resolution": "4km",
            "year": "1983",
            "month": "01",
            "nominal_day": "10",
        },
    ).to_fieldlist()
    assert len(ds) == 9
    assert ds.get("parameter.variable") == [
        "AL_BH_BB",
        "AL_BH_BB_ERR",
        "AL_BH_NI",
        "AL_BH_NI_ERR",
        "AL_BH_VI",
        "AL_BH_VI_ERR",
        "AGE",
        "NMOD",
        "QFLAG",
    ]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_observation_csv_file_to_pandas_xarray():
    collection_id = "insitu-observations-gruan-reference-network"
    request = {
        "format": "csv-lev.zip",
        "year": "2006",
        "month": "05",
        "variable": ["air_temperature", "altitude"],
        "day": ["21", "22"],
    }
    data_cds = from_source("cds", collection_id, **request).to_fieldlist()
    data_file = from_source("file", data_cds.path).to_fieldlist()
    assert "report_timestamp" in data_cds.to_pandas().columns

    # Assert consistent behaviour for local and CDS versions
    assert data_cds.to_pandas().equals(data_file.to_pandas())
    assert data_cds.to_xarray().equals(data_file.to_xarray())

    df = data_file.to_pandas()
    assert len(df) == 11318
    assert list(df.columns)[:2] == ["station_name", "report_timestamp"]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_non_observation_csv_file_to_pandas_xarray():
    collection_id = "sis-energy-derived-projections"
    request = {
        "format": "zip",
        "variable": "wind_power_generation_onshore",
        "spatial_aggregation": "country_level",
        "energy_product_type": "capacity_factor_ratio",
        "temporal_aggregation": "daily",
        "experiment": "rcp_2_6",
        "rcm": "hirham5",
        "gcm": "ec_earth",
    }
    data_cds = from_source("cds", collection_id, **request)
    assert "Date" in data_cds.to_pandas().columns

    # Assert a consistent behviour for local and remote versions
    data_file = from_source("file", data_cds.path)
    assert data_cds.to_pandas().equals(data_file.to_pandas())
    assert data_cds.to_xarray().equals(data_file.to_xarray())


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_grib_to_pandas_xarray():
    collection_id = "reanalysis-era5-single-levels"
    request = dict(
        variable=["2t", "msl"],
        product_type="reanalysis",
        area=[50, -50, 20, 50],
        date="2012-12-12/2012-12-15",
        time="12:00",
    )
    data_cds = from_source("cds", collection_id, **request)

    with temp_file() as filename:
        data_cds.to_target("file", filename)

        # Assert a consistent behaviour for local and remote versions
        data_file = from_source("file", filename)
        assert data_cds.to_pandas().equals(data_file.to_pandas())
        assert data_cds.to_xarray().equals(data_file.to_xarray())

        df = data_file.to_pandas()
        assert len(df) == 388168
        assert list(df.columns)[:3] == ["lat", "lon", "value"]

        ds = data_file.to_xarray()
        assert len(ds) == 2
        assert len(ds.data_vars) == 2


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_CDS, reason="No access to CDS")
@pytest.mark.timeout(CDS_TIMEOUT)
def test_cds_netcdf_to_pandas_xarray():
    collection_id = "satellite-methane"
    request = {
        "format": "zip",
        "processing_level": "level_2",
        "variable": "xch4",
        "sensor_and_algorithm": "merged_emma",
        "version": "4.4",
        "year": "2021",
        "month": "01",
        "day": "01",
    }

    data_cds = from_source("cds", collection_id, **request)
    assert "xch4" in data_cds.to_xarray().data_vars

    # Assert a consistent behviour for local and remote versions
    data_file = from_source("file", data_cds.path)
    assert data_cds.to_xarray().equals(data_file.to_xarray())

    ds = data_file.to_xarray()
    assert len(ds) == 18
    assert len(ds.data_vars) == 18

    # TODO: implement to_dataframe
    # assert data_cds.to_pandas().equals(data_file.to_pandas())


class FakeCDSResult:
    location = "https://cds.climate.copernicus.eu/api/v2/resources/abcdef01-0000-1111-2222-0123456789ab"

    def download(self, target=None):
        with open(target, "wb") as f:
            f.write(b"fake cds payload")


class FakeCDSClient:
    def retrieve(self, dataset, request):
        return FakeCDSResult()


@pytest.mark.parametrize(
    "extra_request,expected_extension",
    [
        (dict(data_format="netcdf"), ".nc"),
        (dict(format="grib"), ".grib"),
        (dict(format="grib", data_format="netcdf"), ".grib"),
        (dict(), ".cache"),
    ],
)
def test_cds_cache_file_extension(monkeypatch, tmp_path, extra_request, expected_extension):
    # Offline test: the cdsapi client is mocked so no credentials or network
    # access are needed. The cache is isolated in a temporary directory.
    monkeypatch.setattr(CDSRetriever, "client", lambda self: FakeCDSClient())

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        s = CDSRetriever(
            "reanalysis-era5-single-levels",
            variable="2t",
            product_type="reanalysis",
            date="2012-12-12",
            **extra_request,
        )
        # a single request: self.path is still a one-element list here
        # (the one-element collapse happens in FileSource.mutate())
        path = s.path[0] if isinstance(s.path, (list, tuple)) else s.path
        assert path.endswith(expected_extension)
        assert os.path.isfile(path)


def write_data_and_provenance(zf):
    """Write the NetCDF data and the two files no reader can open into the zip ``zf``."""
    zf.write(earthkit_test_data_file("era5_2t_1.nc"), "tas_day_20800101-20801231.nc")
    zf.writestr("provenance.json", '{"provenance": []}')
    zf.writestr("provenance.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)


class FakeCDSZipResult(FakeCDSResult):
    # Like the CMIP6 datasets: the NetCDF data with the provenance files next to it
    def download(self, target=None):
        with zipfile.ZipFile(target, "w") as zf:
            write_data_and_provenance(zf)


class FakeCDSZipClient:
    def retrieve(self, dataset, request):
        return FakeCDSZipResult()


class FakeCDSNestedZipResult(FakeCDSResult):
    # The same data, but in a zip inside the delivered zip
    def download(self, target=None):
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as zf:
            write_data_and_provenance(zf)

        with zipfile.ZipFile(target, "w") as zf:
            zf.writestr("cmip6.zip", inner.getvalue())


class FakeCDSNestedZipClient:
    def retrieve(self, dataset, request):
        return FakeCDSNestedZipResult()


@pytest.mark.parametrize(
    "extra_request,warns",
    [
        (dict(format="netcdf"), False),
        (dict(data_format="netcdf"), False),
        (dict(), True),
    ],
)
def test_cds_zip_with_provenance_files(monkeypatch, tmp_path, caplog, recwarn, extra_request, warns):
    # Offline test for #781: with the format in the request, the provenance files
    # in the zip are skipped without an "Unknown file type" warning.
    monkeypatch.setattr(CDSRetriever, "client", lambda self: FakeCDSZipClient())

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        with caplog.at_level(logging.WARNING, logger="earthkit.data"):
            ds = from_source(
                "cds",
                "projections-cmip6",
                variable="daily_maximum_near_surface_air_temperature",
                **extra_request,
            )
            assert "t2m" in ds.to_xarray()

    unknown = [r for r in caplog.records if "Unknown file type" in r.getMessage()]
    assert bool(unknown) == warns

    # the readers that do handle a member of the zip must not get extra arguments
    user_warnings = [str(w.message) for w in recwarn if issubclass(w.category, UserWarning)]
    assert user_warnings == []


def test_cds_zip_inside_zip_with_provenance_files(monkeypatch, tmp_path, caplog, recwarn):
    # The flag must reach the readers of the members of an archive inside an archive, too.
    monkeypatch.setattr(CDSRetriever, "client", lambda self: FakeCDSNestedZipClient())

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        with caplog.at_level(logging.WARNING, logger="earthkit.data"):
            ds = from_source(
                "cds",
                "projections-cmip6",
                variable="daily_maximum_near_surface_air_temperature",
                format="netcdf",
            )
            assert "t2m" in ds.to_xarray()

    assert [r for r in caplog.records if "Unknown file type" in r.getMessage()] == []

    # the readers that do handle a member must not get extra arguments
    assert [str(w.message) for w in recwarn if issubclass(w.category, UserWarning)] == []


@pytest.mark.parametrize(
    "requests,warns",
    [
        ([dict(year="2080", format="netcdf"), dict(year="2081", format="netcdf")], False),
        ([dict(year="2080", format="netcdf"), dict(year="2081")], True),
    ],
)
def test_cds_zip_with_provenance_files_many_requests(monkeypatch, tmp_path, caplog, recwarn, requests, warns):
    # The warning is only skipped when every request names a format. Otherwise
    # an unreadable data file from a request without one would go unnoticed.
    monkeypatch.setattr(CDSRetriever, "client", lambda self: FakeCDSZipClient())

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        with caplog.at_level(logging.WARNING, logger="earthkit.data"):
            from_source("cds", "projections-cmip6", request=requests)

    unknown = [r for r in caplog.records if "Unknown file type" in r.getMessage()]
    assert bool(unknown) == warns

    user_warnings = [str(w.message) for w in recwarn if issubclass(w.category, UserWarning)]
    assert user_warnings == []


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
