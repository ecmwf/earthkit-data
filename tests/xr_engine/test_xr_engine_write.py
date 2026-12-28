#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import datetime

import numpy as np
import pytest

from earthkit.data import create_encoder, from_source, to_target
from earthkit.data.core.temporary import temp_file
from earthkit.data.utils.dates import datetime_to_grib, to_datetime
from earthkit.data.utils.testing import earthkit_examples_file, earthkit_remote_test_data_file


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "mars", "time_dims": ["date", "time", "step"]},
        {"profile": "mars", "time_dims": ["forecast_reference_time", "step"]},
        {
            "profile": "mars",
            "time_dims": ["date", "time", "step"],
            "decode_times": False,
            "decode_timedelta": False,
        },
        {
            "profile": "mars",
            "time_dims": ["forecast_reference_time", "step"],
            "decode_times": False,
            "decode_timedelta": False,
        },
    ],
)
def test_xr_engine_write_1(allow_holes, lazy_load, kwargs):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": ["t", "r"], "metadata.level": [500, 850]})

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    ref_r_vals = ds_ek.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load, **kwargs)
    ds += 1

    # data-array
    r = ds["t"].earthkit.to_fieldlist()
    assert len(r) == 16
    assert r.unique("metadata.shortName", squeeze=False) == {"metadata.shortName": ("t",)}
    assert np.allclose(
        ref_t_vals + 1.0, r.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    )

    ref_base = [
        "2024-06-03T00:00:00",
        "2024-06-03T00:00:00",
        "2024-06-03T00:00:00",
        "2024-06-03T00:00:00",
        "2024-06-03T12:00:00",
        "2024-06-03T12:00:00",
        "2024-06-03T12:00:00",
        "2024-06-03T12:00:00",
        "2024-06-04T00:00:00",
        "2024-06-04T00:00:00",
        "2024-06-04T00:00:00",
        "2024-06-04T00:00:00",
        "2024-06-04T12:00:00",
        "2024-06-04T12:00:00",
        "2024-06-04T12:00:00",
        "2024-06-04T12:00:00",
    ]

    ref_valid = [
        "2024-06-03T00:00:00",
        "2024-06-03T00:00:00",
        "2024-06-03T06:00:00",
        "2024-06-03T06:00:00",
        "2024-06-03T12:00:00",
        "2024-06-03T12:00:00",
        "2024-06-03T18:00:00",
        "2024-06-03T18:00:00",
        "2024-06-04T00:00:00",
        "2024-06-04T00:00:00",
        "2024-06-04T06:00:00",
        "2024-06-04T06:00:00",
        "2024-06-04T12:00:00",
        "2024-06-04T12:00:00",
        "2024-06-04T18:00:00",
        "2024-06-04T18:00:00",
    ]

    ref_base = [to_datetime(x) for x in ref_base]
    ref_valid = [to_datetime(x) for x in ref_valid]

    assert r.get("time.base_datetime") == ref_base
    assert r.get("time.valid_datetime") == ref_valid

    # dataset
    r = ds.earthkit.to_fieldlist()
    assert len(r) == 16 * 2
    assert set(r.unique("metadata.shortName")["metadata.shortName"]) == set(["t", "r"])
    assert np.allclose(
        ref_t_vals + 1.0, r.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    )
    assert np.allclose(
        ref_r_vals + 1.0, r.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    )

    assert sorted(r.get("time.base_datetime")) == sorted(ds_ek.get("time.base_datetime"))
    assert sorted(r.get("time.valid_datetime")) == sorted(ds_ek.get("time.valid_datetime"))


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "mars", "time_dims": ["valid_time"]},
        # {"profile": "mars", "time_dims": ["valid_time"], "decode_times": False, "decode_timedelta": False},
    ],
)
def test_xr_engine_write_2(allow_holes, lazy_load, kwargs):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({
        "metadata.date": 20240603,
        "metadata.time": 0,
        "metadata.param": ["t", "r"],
        "metadata.level": [500, 850],
    })

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    ref_r_vals = ds_ek.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    # NOTE: the basetime and step are lost when using valid_time dim
    ds = ds_ek.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load, **kwargs)
    ds += 1

    # TODO: currently base_time + step is lost when valid_time dim is used. So
    # time=0,6 and step=0 would be available in the Xarray and the fieldlist generated from it.
    # Once we have a solution for this, we need to update the test

    # data-array
    r = ds["t"].earthkit.to_fieldlist()
    assert len(r) == 4
    assert r.unique("metadata.shortName", unwrap_single=True) == ("t",)
    assert r.unique("metadata.step", unwrap_single=True) == (0,)

    assert np.allclose(
        ref_t_vals + 1.0,
        r.sel({"metadata.param": "t", "metadata.time": 600, "metadata.level": 500}).to_numpy(),
    )

    ref_base = [
        "2024-06-03T00:00:00",
        "2024-06-03T00:00:00",
        "2024-06-03T06:00:00",
        "2024-06-03T06:00:00",
    ]

    ref_base = [to_datetime(x) for x in ref_base]

    assert r.metadata("base_datetime") == ref_base
    assert r.metadata("valid_datetime") == ref_base

    # # dataset
    r = ds.earthkit.to_fieldlist()
    assert len(r) == 4 * 2
    assert set(r.unique("metadata.shortName", unwrap_single=True)) == set(["t", "r"])
    assert np.allclose(
        ref_t_vals + 1.0,
        r.sel({"metadata.param": "t", "metadata.time": 600, "metadata.level": 500}).to_numpy(),
    )
    assert np.allclose(
        ref_r_vals + 1.0,
        r.sel({"metadata.param": "r", "metadata.time": 600, "metadata.level": 500}).to_numpy(),
    )

    ref = [
        datetime.datetime(2024, 6, 3, 0, 0),
        datetime.datetime(2024, 6, 3, 0, 0),
        datetime.datetime(2024, 6, 3, 0, 0),
        datetime.datetime(2024, 6, 3, 0, 0),
        datetime.datetime(2024, 6, 3, 6, 0),
        datetime.datetime(2024, 6, 3, 6, 0),
        datetime.datetime(2024, 6, 3, 6, 0),
        datetime.datetime(2024, 6, 3, 6, 0),
    ]

    assert sorted(r.get("metadata.base_datetime")) == ref
    assert sorted(r.get("metadata.valid_datetime")) == ref


@pytest.mark.migrate
@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_write_level_and_type(allow_holes, lazy_load):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({
        "metadata.date": 20240603,
        "metadata.time": 0,
        "metadata.param": ["t", "r"],
        "metadata.level": [500, 850],
    })

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    ref_r_vals = ds_ek.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(profile="mars", level_dim_mode="level_and_type", allow_holes=allow_holes, lazy_load=lazy_load)
    ds += 1

    # TODO: currently base_time + step is lost when valid_time dim is used
    # Once we have a solution for this, we need to update the test

    # data-array
    r = ds["t"].earthkit.to_fieldlist()
    assert len(r) == 4
    assert r.unique("metadata.shortName", unwrap_single=True) == ("t",)
    assert r.unique("metadata.step", unwrap_single=True) == (0, 6)
    assert np.allclose(
        ref_t_vals + 1.0, r.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    )

    ref_base = ["2024-06-03T00:00:00"] * 4
    ref_valid = [
        "2024-06-03T00:00:00",
        "2024-06-03T00:00:00",
        "2024-06-03T06:00:00",
        "2024-06-03T06:00:00",
    ]

    ref_base = [to_datetime(x) for x in ref_base]
    ref_valid = [to_datetime(x) for x in ref_valid]

    assert r.metadata("base_datetime") == ref_base
    assert r.metadata("valid_datetime") == ref_valid

    # dataset
    r = ds.earthkit.to_fieldlist()
    assert len(r) == 4 * 2
    assert set(r.unique("metadata.shortName")) == set(["t", "r"])
    assert np.allclose(
        ref_t_vals + 1.0, r.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    )
    assert np.allclose(
        ref_r_vals + 1.0, r.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    )

    # assert sorted(r.metadata("base_datetime")) == sorted(ds_ek.metadata("base_datetime"))
    # assert sorted(r.metadata("valid_datetime")) == sorted(ds_ek.metadata("valid_datetime"))


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_write_seasonal(allow_holes, lazy_load):
    ds_ek = from_source(
        "url",
        earthkit_remote_test_data_file("xr_engine/date/jma_seasonal_fc_ref_time_per_member.grib"),
    ).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": "2t"})
    assert len(ds_ek) == 60

    ds = ds_ek.to_xarray(
        profile="mars",
        time_dims=["forecast_reference_time", "step"],
        dim_roles={
            "forecast_reference_time": {"date": "metadata.indexingDate", "time": "metadata.indexingTime"},
            "step": "metadata.forecastMonth",
        },
        dim_name_from_role_name=False,
        allow_holes=allow_holes,
        lazy_load=lazy_load,
    )

    import xarray as xr

    xr.set_options(keep_attrs=True)
    ds += 1

    # dataset
    # TODO: this codes not work
    # r = ds.earthkit.to_fieldlist()
    # assert len(r) == 60

    # assert sorted(r.metadata(["indexingDate", "indexingTime", "forecastMonth"])) == sorted(
    #     ds_ek.metadata(["indexingDate", "indexingTime", "forecastMonth"])
    # )


@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_write_bits_per_value(allow_holes, lazy_load):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": ["t", "r"], "metadata.level": [500, 850]})

    ref_bpm = ds_ek[0].metadata("bitsPerValue")
    assert ref_bpm == 16

    # ds_ek = ds_ek.to_fieldlist()

    encoder = create_encoder("grib")
    ds_ek = ds_ek.from_fields([encoder.encode(data=f, metadata={"bitsPerValue": 8}).to_field() for f in ds_ek])

    assert ds_ek[0].metadata("bitsPerValue") == 8

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(
        allow_holes=allow_holes,
        lazy_load=lazy_load,
        **{"profile": "mars", "time_dims": ["date", "time", "step"]},
    )
    ds += 1

    # assert ds["t"].earthkit.reference_field.metadata("bitsPerValue") == 8

    # data-array
    r = ds["t"].earthkit.to_fieldlist()
    assert len(r) == 16
    assert r.unique("metadata.shortName", unwrap_single=True) == ("t",)
    assert r[0].metadata("bitsPerValue") == 8


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("method", ["to_target_on_obj", "to_target_func"])
@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "mars", "time_dims": ["date", "time", "step"]},
    ],
)
def test_xr_engine_write_to_grib_file_dataarray(allow_holes, lazy_load, method, kwargs):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": ["t", "r"], "metadata.level": [500, 850]})

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load, **kwargs)
    ds += 1

    # data-array
    with temp_file() as path:
        if method == "to_target_on_obj":
            ds["t"].earthkit.to_target("file", path, encoder="grib")
        elif method == "to_target_func":
            to_target("file", path, data=ds["t"], encoder="grib")

        r = from_source("file", path).to_fieldlist()

        assert len(r) == 16
        assert r.unique("metadata.shortName", unwrap_single=True) == ("t",)
        assert np.allclose(
            ref_t_vals + 1.0,
            r.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy(),
        )

        ref_base = [
            "2024-06-03T00:00:00",
            "2024-06-03T00:00:00",
            "2024-06-03T00:00:00",
            "2024-06-03T00:00:00",
            "2024-06-03T12:00:00",
            "2024-06-03T12:00:00",
            "2024-06-03T12:00:00",
            "2024-06-03T12:00:00",
            "2024-06-04T00:00:00",
            "2024-06-04T00:00:00",
            "2024-06-04T00:00:00",
            "2024-06-04T00:00:00",
            "2024-06-04T12:00:00",
            "2024-06-04T12:00:00",
            "2024-06-04T12:00:00",
            "2024-06-04T12:00:00",
        ]

        ref_valid = [
            "2024-06-03T00:00:00",
            "2024-06-03T00:00:00",
            "2024-06-03T06:00:00",
            "2024-06-03T06:00:00",
            "2024-06-03T12:00:00",
            "2024-06-03T12:00:00",
            "2024-06-03T18:00:00",
            "2024-06-03T18:00:00",
            "2024-06-04T00:00:00",
            "2024-06-04T00:00:00",
            "2024-06-04T06:00:00",
            "2024-06-04T06:00:00",
            "2024-06-04T12:00:00",
            "2024-06-04T12:00:00",
            "2024-06-04T18:00:00",
            "2024-06-04T18:00:00",
        ]

        ref_base = [to_datetime(x) for x in ref_base]
        ref_valid = [to_datetime(x) for x in ref_valid]

        assert r.metadata("base_datetime") == ref_base
        assert r.metadata("valid_datetime") == ref_valid

        assert r.get("time.base_datetime") == ref_base
        assert r.get("time.valid_datetime") == ref_valid


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("method", ["to_target_on_obj", "to_target_func"])
@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "mars", "time_dims": ["date", "time", "step"]},
    ],
)
def test_xr_engine_write_to_grib_file_dataset(allow_holes, lazy_load, method, kwargs):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": ["t", "r"], "metadata.level": [500, 850]})

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy()
    ref_r_vals = ds_ek.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load, **kwargs)
    ds += 1

    # dataset
    with temp_file() as path:
        if method == "to_target_on_obj":
            ds.earthkit.to_target("file", path, encoder="grib")
        elif method == "to_target_func":
            to_target("file", path, data=ds, encoder="grib")

        r = from_source("file", path).to_fieldlist()
        assert len(r) == 16 * 2
        assert set(r.unique("metadata.shortName", unwrap_single=True)) == set(["t", "r"])
        assert np.allclose(
            ref_t_vals + 1.0,
            r.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy(),
        )
        assert np.allclose(
            ref_r_vals + 1.0,
            r.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy(),
        )

        assert sorted(r.metadata("base_datetime")) == sorted(ds_ek.metadata("base_datetime"))
        assert sorted(r.metadata("valid_datetime")) == sorted(ds_ek.metadata("valid_datetime"))


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("method", ["to_netcdf", "to_target_on_obj", "to_target_func"])
@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "mars", "time_dims": ["date", "time", "step"]},
    ],
)
def test_xr_write_to_netcdf_file_dataarray(allow_holes, lazy_load, method, kwargs):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": ["t"], "metadata.level": [500, 850]})

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy().flatten()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load, **kwargs)
    ds += 1

    # data-array
    with temp_file() as path:
        if method == "to_netcdf":
            ds["t"].earthkit.to_netcdf(path)
        elif method == "to_target_on_obj":
            ds["t"].earthkit.to_target("file", path, encoder="netcdf")
        elif method == "to_target_func":
            to_target("file", path, data=ds["t"], encoder="netcdf")

        r = xr.open_dataset(path, engine="netcdf4", decode_times=False)

        for name in ["t"]:
            assert name in r.data_vars

        for name in ["latitude", "longitude"]:
            assert name in r.coords

        assert np.allclose(ref_t_vals + 1.0, r["t"].isel(step=1, level=0).to_numpy().flatten())


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("method", ["to_netcdf", "to_target_on_obj", "to_target_func"])
@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "mars", "time_dims": ["date", "time", "step"]},
    ],
)
def test_xr_engine_write_to_netcdf_file_dataset(allow_holes, lazy_load, method, kwargs):
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/level/pl.grib")).to_fieldlist()
    ds_ek = ds_ek.sel({"metadata.param": ["t", "r"], "metadata.level": [500, 850]})

    ref_t_vals = ds_ek.sel({"metadata.param": "t", "metadata.step": 6, "metadata.level": 500}).to_numpy().flatten()
    ref_r_vals = ds_ek.sel({"metadata.param": "r", "metadata.step": 6, "metadata.level": 500}).to_numpy().flatten()

    import xarray as xr

    xr.set_options(keep_attrs=True)

    ds = ds_ek.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load, **kwargs)
    ds += 1

    # dataset
    with temp_file() as path:
        if method == "to_netcdf":
            ds.earthkit.to_netcdf(path)
        elif method == "to_target_on_obj":
            ds.earthkit.to_target("file", path, encoder="netcdf")
        elif method == "to_target_func":
            to_target("file", path, data=ds, encoder="netcdf")

        r = xr.open_dataset(path, engine="netcdf4", decode_times=False)

        for name in ["t", "r"]:
            assert name in r.data_vars

        for name in ["latitude", "longitude"]:
            assert name in r.coords

        assert np.allclose(ref_t_vals + 1.0, r["t"].isel({"step": 1, "level": 0}).to_numpy().flatten())
        assert np.allclose(ref_r_vals + 1.0, r["r"].isel({"step": 1, "level": 0}).to_numpy().flatten())


@pytest.mark.cache
def test_xr_engine_write_forecast_per_month():
    ds_ek = from_source("url", earthkit_remote_test_data_file("xr_engine/date/2_months_6_hourly.grib")).to_fieldlist()

    ds = ds_ek.to_xarray(profile="mars", time_dims=["valid_time"])
    r = ds.earthkit.to_fieldlist()
    assert len(r) == 236

    ref = []
    start = np.datetime64("1979-01-01T06:00:00", "ns")
    end = np.datetime64("1979-03-01T00:00:00", "ns")
    while start <= end:
        base_date, base_time = datetime_to_grib(start)
        ref.append([base_date, base_time, 0, "0", 0, 0, base_date, base_time])
        start += np.timedelta64(6, "h")

    keys = [
        "dataDate",
        "dataTime",
        "step",
        "stepRange",
        "startStep",
        "endStep",
        "validityDate",
        "validityTime",
    ]

    for f, f_ref in zip(r, ref):
        assert f.metadata(keys) == f_ref, f"Expected: {f_ref}\nGot: {f.metadata(keys)}"


@pytest.mark.cache
@pytest.mark.parametrize("method", ["to_fieldlist", "to_target"])
@pytest.mark.parametrize("array", ["numpy", "dask"])
def test_xr_engine_write_masked_values_to_grib(array, method):
    import dask
    import dask.array as da

    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist().to_xarray()
    data = ds["2t"]

    ref = data.values.copy()
    mask = np.zeros(ref.shape, dtype=bool)
    mask[0, 3] = True
    vals = np.ma.masked_array(np.where(mask, 999.0, ref), mask=mask)
    ref[mask] = np.nan

    if array == "dask":
        # the Dask array does not tell that its chunk is masked
        vals = da.from_delayed(dask.delayed(vals), shape=ref.shape, dtype=ref.dtype)

    data = data.copy(data=vals)

    if method == "to_fieldlist":
        v = data.earthkit.to_fieldlist()[0].to_numpy()
    else:
        with temp_file() as path:
            data.earthkit.to_target("file", path, encoder="grib")
            v = from_source("file", path).to_fieldlist()[0].to_numpy()

    np.testing.assert_allclose(v, ref, atol=1e-2)
