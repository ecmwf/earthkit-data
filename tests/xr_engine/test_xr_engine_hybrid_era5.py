#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Integration tests for the hybrid model levels of two real ERA5 GRIB files.

Both files hold t and q on hybrid (model) levels and lnsp (on hybrid level 1), on a 30x30 degree
global grid (7 latitudes, 12 longitudes), valid at 2020-12-07 06:00:

- ``t-q-lnsp-137ml-era5.grib``: the 137 model levels (275 fields)
- ``t-q-lnsp-132-137ml-era5.grib``: the levels 132 to 137 (13 fields)

``t-q-sp-132-137ml-era5.grib`` has t and q on the levels 132 to 137 and sp instead of lnsp (13 fields).

The tests cover the GRIB metadata, the conversion to xarray with the CF parametric vertical
coordinate and the round trip through a NetCDF file.
"""

import datetime
import warnings
from typing import NamedTuple

import numpy as np
import pytest
import xarray as xr

import earthkit.data as ekd
from earthkit.data.field.cf import decode_parametric_vertical, parse_formula_terms
from earthkit.data.field.component.vertical import ParametricVertical, Vertical
from earthkit.data.utils.testing import earthkit_remote_test_data_file

NUMBER_OF_LEVELS = 137
VARIABLES = ["lnsp", "q", "t"]
NLAT = 7
NLON = 12
LATITUDES = [90.0, 60.0, 30.0, 0.0, -30.0, -60.0, -90.0]
LONGITUDES = [float(x) for x in range(0, 360, 30)]
P0 = 101325.0

# attributes of the integer level dimension coordinate
LEVEL_ATTRS = {
    "standard_name": "model_level_number",
    "long_name": "model level number",
    "units": "1",
    "positive": "down",
}

# attributes of the auxiliary parametric coordinate "eta" (besides the long_name, formula_terms and bounds)
ETA_ATTRS = {
    "standard_name": "atmosphere_hybrid_sigma_pressure_coordinate",
    "units": "1",
    "positive": "down",
    "axis": "Z",
    "computed_standard_name": "air_pressure",
}

PS_ATTRS = {
    "standard_name": "surface_air_pressure",
    "units": "Pa",
    "long_name": "surface air pressure",
    "comment": "computed as exp(lnsp)",
}


class Case(NamedTuple):
    name: str
    count: int
    levels: tuple

    def read(self):
        return ekd.from_source("url", earthkit_remote_test_data_file("xr_engine", self.name)).to_fieldlist()


CASE_LNSP_137 = Case("t-q-lnsp-137ml-era5.grib", 275, tuple(range(1, 138)))
CASE_LNSP_132_137 = Case("t-q-lnsp-132-137ml-era5.grib", 13, tuple(range(132, 138)))
CASE_SP_132_137 = Case("t-q-sp-132-137ml-era5.grib", 13, tuple(range(132, 138)))

CASES_LNSP = [pytest.param(CASE_LNSP_137, id="137ml"), pytest.param(CASE_LNSP_132_137, id="132-137ml")]
CASES_SP = [pytest.param(CASE_SP_132_137, id="sp_ml")]


@pytest.fixture(params=CASES_LNSP)
def case_lnsp(request):
    return request.param


@pytest.fixture(params=CASES_SP)
def case_sp(request):
    return request.param


@pytest.fixture
def fl(case_lnsp):
    return case_lnsp.read()


def sub(fl, variable, level=None):
    sel = {"parameter.variable": variable}
    if level is not None:
        sel["vertical.level"] = level
    return fl.sel(sel)


def levels_of(fl, variable):
    return sub(fl, variable).unique("vertical.level")["vertical.level"]


def grib_coefficients(fl):
    """Return the half level coefficients (A in Pa, B) of the first t field."""
    A, B = sub(fl, "t")[0].vertical.coefficients()
    return np.asarray(A, dtype=np.float64), np.asarray(B, dtype=np.float64)


def values_by_level(fl, variable):
    """Return the values of the 3D variable ``variable``, shape (levels, latitude, longitude)."""
    return sub(fl, variable).order_by("vertical.level").to_numpy()


def lnsp_values(fl):
    return sub(fl, "lnsp")[0].to_numpy()


def check_values(fl, ds, levels, check_levels):
    """Compare the values of the dataset ``ds`` with the ones of the GRIB fields of ``fl``."""
    for var in ("t", "q"):
        ref = values_by_level(fl, var)
        assert ref.shape == (len(levels), NLAT, NLON)
        values = np.asarray(ds[var].values)
        assert values.size == ref.size
        np.testing.assert_array_equal(values.reshape(ref.shape), ref)

        # selection by the level number
        for lev in check_levels:
            exp = sub(fl, var, lev)[0].to_numpy()
            np.testing.assert_array_equal(np.asarray(ds[var].sel(level=lev).values).reshape(exp.shape), exp)

    ref = lnsp_values(fl)
    assert ref.shape == (NLAT, NLON)
    np.testing.assert_array_equal(np.asarray(ds["lnsp"].values).reshape(ref.shape), ref)


def a_few_levels(levels):
    return [levels[0], levels[len(levels) // 2], levels[-1]]


# GRIB fields


def test_xr_engine_hybrid_era5_fieldlist(case_lnsp, fl):
    assert len(fl) == case_lnsp.count
    assert sorted(fl.unique("parameter.variable")["parameter.variable"]) == VARIABLES
    assert fl.unique("vertical.level_type")["vertical.level_type"] == ("hybrid",)

    n = len(case_lnsp.levels)
    for var in ("t", "q"):
        assert len(sub(fl, var)) == n
        assert levels_of(fl, var) == case_lnsp.levels
    assert len(sub(fl, "lnsp")) == 1

    # all the fields are on the same grid and time
    assert fl[0].shape == (NLAT, NLON)
    assert fl.unique("time.valid_datetime")["time.valid_datetime"] == (datetime.datetime(2020, 12, 7, 6, 0),)


def test_xr_engine_hybrid_era5_fieldlist_lnsp(fl):
    lnsp = sub(fl, "lnsp")
    assert len(lnsp) == 1
    f = lnsp[0]

    # lnsp is on the hybrid level 1
    assert f.get("vertical.level") == 1
    assert f.get("vertical.level_type") == "hybrid"
    assert f.get("metadata.shortName") == "lnsp"
    assert f.get("metadata.typeOfLevel") == "hybrid"
    assert f.get("metadata.level") == 1
    # ecCodes has no standard name for lnsp
    assert f.get("parameter.standard_name") is None

    # lnsp = log(surface pressure in Pa)
    values = f.to_numpy()
    assert values.shape == (NLAT, NLON)
    assert 11.0 < values.min() < values.max() < 11.7


def test_xr_engine_hybrid_era5_fieldlist_vertical(case_lnsp, fl):
    A_ref, B_ref = grib_coefficients(fl)

    for var in ("t", "q"):
        for f in sub(fl, var):
            vertical = f.vertical
            assert isinstance(vertical, ParametricVertical)
            assert vertical.level() in case_lnsp.levels
            assert vertical.level_type() == "hybrid"
            assert vertical.number_of_levels() == NUMBER_OF_LEVELS

            A, B = vertical.coefficients()
            assert len(A) == len(B) == NUMBER_OF_LEVELS + 1
            np.testing.assert_array_equal(A, A_ref)
            np.testing.assert_array_equal(B, B_ref)


def test_xr_engine_hybrid_era5_coefficients():
    A, B = grib_coefficients(CASE_LNSP_137.read())

    assert A.shape == B.shape == (NUMBER_OF_LEVELS + 1,)
    # model top
    assert A[0] == 0.0
    assert B[0] == 0.0
    # surface
    assert A[-1] == 0.0
    assert B[-1] == 1.0

    # known values of the ERA5 L137 half levels (A in Pa)
    np.testing.assert_allclose(A[1], 2.000365, rtol=1e-6)
    np.testing.assert_allclose(B[-2], 0.99763012, rtol=1e-6)
    # pure pressure levels in the upper part, sigma-like part with B increasing towards the surface
    assert np.all(B[:54] == 0.0)
    assert B[54] > 0.0
    assert np.all(np.diff(B) >= 0.0)
    assert np.all(A >= 0.0)


def test_xr_engine_hybrid_era5_same_coefficients():
    # the 6 level file keeps the coefficients of the whole model
    A1, B1 = grib_coefficients(CASE_LNSP_137.read())
    A2, B2 = grib_coefficients(CASE_LNSP_132_137.read())

    np.testing.assert_array_equal(A1, A2)
    np.testing.assert_array_equal(B1, B2)


# xarray


@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("squeeze", [True, False])
def test_xr_engine_hybrid_era5_to_xarray_dims(case_lnsp, fl, squeeze, lazy_load):
    ds = fl.to_xarray(squeeze=squeeze, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == VARIABLES

    if squeeze:
        assert ds["lnsp"].dims == ("latitude", "longitude")
        for var in ("t", "q"):
            assert ds[var].dims == ("level", "latitude", "longitude")
        assert "level_type" not in ds.variables
        assert "forecast_reference_time" not in ds.variables
    else:
        # the dimensions with a single value are kept, but not the ones of the vertical for lnsp
        assert ds["lnsp"].dims == ("forecast_reference_time", "step", "latitude", "longitude")
        for var in ("t", "q"):
            assert ds[var].dims == (
                "forecast_reference_time",
                "step",
                "level",
                "level_type",
                "latitude",
                "longitude",
            )
        assert ds["level_type"].values.tolist() == ["hybrid"]
        np.testing.assert_array_equal(
            ds["forecast_reference_time"].values, np.array(["2020-12-07T06:00:00"], dtype="datetime64[ns]")
        )
        np.testing.assert_array_equal(ds["step"].values, np.array([0], dtype="timedelta64[ns]"))

    assert ds.sizes["level"] == len(case_lnsp.levels)
    assert ds.sizes["latitude"] == NLAT
    assert ds.sizes["longitude"] == NLON
    assert ds["latitude"].values.tolist() == LATITUDES
    assert ds["longitude"].values.tolist() == LONGITUDES

    check_values(fl, ds, case_lnsp.levels, a_few_levels(case_lnsp.levels))

    assert ds["t"].attrs["standard_name"] == "air_temperature"
    assert ds["q"].attrs["standard_name"] == "specific_humidity"
    # lnsp has no standard name, it is found with the other metadata
    assert "standard_name" not in ds["lnsp"].attrs


@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("squeeze", [True, False])
def test_xr_engine_hybrid_era5_to_xarray_cf_coords(case_lnsp, fl, squeeze, lazy_load):
    A, B = grib_coefficients(fl)
    ds = fl.to_xarray(squeeze=squeeze, lazy_load=lazy_load)

    # the dimension coordinate has the model level numbers
    levels = np.asarray(ds["level"].values)
    assert levels.tolist() == list(case_lnsp.levels)
    assert levels.dtype.kind == "i"
    assert ds["level"].attrs == LEVEL_ATTRS
    assert "level" in ds.indexes
    assert "bounds" not in ds["level"].attrs
    assert "formula_terms" not in ds["level"].attrs

    # all the coordinates of the CF parametric vertical coordinate
    names = ["eta", "eta_bnds", "ap", "b", "p0", "ap_bnds", "b_bnds", "ps"]
    for name in names:
        assert name in ds.coords, name
        assert name not in ds.data_vars, name
    # the auxiliary coordinates do not have an index
    for name in names:
        assert name not in ds.indexes, name

    # the half levels around each full level
    ilev = levels
    ap_bnds = np.stack([A[ilev - 1], A[ilev]], axis=1)
    b_bnds = np.stack([B[ilev - 1], B[ilev]], axis=1)

    assert ds["ap_bnds"].dims == ("level", "bnds")
    assert ds["b_bnds"].dims == ("level", "bnds")
    assert ds.sizes["bnds"] == 2
    np.testing.assert_allclose(ds["ap_bnds"].values, ap_bnds, rtol=1e-12)
    np.testing.assert_allclose(ds["b_bnds"].values, b_bnds, rtol=1e-12)
    assert ds["ap_bnds"].attrs["units"] == "Pa"
    assert ds["b_bnds"].attrs["units"] == "1"

    # the full level coefficients are the mean of the ones of the half levels
    assert ds["ap"].dims == ("level",)
    assert ds["b"].dims == ("level",)
    np.testing.assert_allclose(ds["ap"].values, ap_bnds.mean(axis=1), rtol=1e-12)
    np.testing.assert_allclose(ds["b"].values, b_bnds.mean(axis=1), rtol=1e-12)
    assert ds["ap"].attrs["units"] == "Pa"
    assert ds["b"].attrs["units"] == "1"

    # reference pressure
    assert ds["p0"].dims == ()
    assert float(ds["p0"]) == P0
    assert ds["p0"].attrs["units"] == "Pa"
    assert ds["p0"].attrs["standard_name"] == "reference_air_pressure_for_atmosphere_vertical_coordinate"

    # eta = ap/p0 + b, increasing from the top to the surface
    eta = ds["eta"]
    assert eta.dims == ("level",)
    np.testing.assert_allclose(eta.values, ds["ap"].values / P0 + ds["b"].values, rtol=1e-12)
    assert np.all(np.diff(eta.values) > 0)
    assert 0.0 < eta.values[0] < eta.values[-1] < 1.0

    eta_bnds = ds["eta_bnds"]
    assert eta_bnds.dims == ("level", "bnds")
    np.testing.assert_allclose(eta_bnds.values, ap_bnds / P0 + b_bnds, rtol=1e-12)
    # the bounds of the levels are contiguous
    np.testing.assert_array_equal(eta_bnds.values[1:, 0], eta_bnds.values[:-1, 1])
    np.testing.assert_array_equal(ds["ap_bnds"].values[1:, 0], ds["ap_bnds"].values[:-1, 1])
    np.testing.assert_array_equal(ds["b_bnds"].values[1:, 0], ds["b_bnds"].values[:-1, 1])

    # CF attributes
    assert ETA_ATTRS.items() <= eta.attrs.items()
    assert eta.attrs["standard_name"] == "atmosphere_hybrid_sigma_pressure_coordinate"
    assert eta.attrs["positive"] == "down"
    assert eta.attrs["long_name"]
    assert eta.attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert parse_formula_terms(eta.attrs["formula_terms"]) == {"ap": "ap", "b": "b", "ps": "ps", "p0": "p0"}
    assert eta.attrs["bounds"] == "eta_bnds"
    assert eta_bnds.attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    assert "standard_name" not in eta_bnds.attrs


@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("squeeze", [True, False])
def test_xr_engine_hybrid_era5_to_xarray_ps(case_lnsp, fl, squeeze, lazy_load):
    ds = fl.to_xarray(squeeze=squeeze, lazy_load=lazy_load)

    # ps is a coordinate computed from lnsp. lnsp is not changed
    assert "ps" in ds.coords
    assert "ps" not in ds.data_vars
    assert "lnsp" in ds.data_vars
    assert "lnsp" not in ds.coords
    assert ds["ps"].dims == ds["lnsp"].dims
    assert ds["ps"].dtype == ds["lnsp"].dtype == np.float64
    assert ds["ps"].attrs == PS_ATTRS

    ref = np.exp(lnsp_values(fl))
    ps = np.asarray(ds["ps"].values)
    np.testing.assert_array_equal(ps, np.exp(np.asarray(ds["lnsp"].values)))
    np.testing.assert_array_equal(ps.reshape(NLAT, NLON), ref)

    # real surface pressure in Pa
    assert 80000.0 < ps.min() < ps.max() < 110000.0

    # the pressure of a full level is between the ones of the half levels around it (formula: ap + b * ps)
    ps = ps.reshape(NLAT, NLON)

    def pressure(ap, b):
        return ap[:, None, None] + b[:, None, None] * ps

    p_top = pressure(ds["ap_bnds"].values[:, 0], ds["b_bnds"].values[:, 0])
    p = pressure(ds["ap"].values, ds["b"].values)
    p_bottom = pressure(ds["ap_bnds"].values[:, 1], ds["b_bnds"].values[:, 1])
    assert p.shape == (len(case_lnsp.levels), NLAT, NLON)
    assert np.all(p_top < p)
    assert np.all(p < p_bottom)
    # the half level below the last model level is the surface
    assert case_lnsp.levels[-1] == NUMBER_OF_LEVELS
    np.testing.assert_allclose(p_bottom[-1], ps, rtol=1e-12)


@pytest.mark.parametrize("squeeze", [True, False])
def test_xr_engine_hybrid_era5_to_xarray_same_for_both_files(squeeze):
    # the 6 level dataset is the corresponding part of the 137 level dataset
    ds1 = CASE_LNSP_137.read().to_xarray(squeeze=squeeze)
    ds2 = CASE_LNSP_132_137.read().to_xarray(squeeze=squeeze)

    sel = ds1.sel(level=list(CASE_LNSP_132_137.levels))
    for name in ("ap", "b", "eta", "ap_bnds", "b_bnds", "eta_bnds"):
        np.testing.assert_array_equal(ds2[name].values, sel[name].values)
    for name in ("p0", "ps", "lnsp"):
        np.testing.assert_array_equal(ds2[name].values, ds1[name].values)
    for name in ("t", "q"):
        np.testing.assert_array_equal(ds2[name].values, sel[name].values)


# sp instead of lnsp


@pytest.mark.skip(reason="GRIB grid id still depends on a checksum")
def test_xr_engine_hybrid_era5_sp_fieldlist():
    fl = CASE_SP_132_137.read()
    assert sorted(fl.unique("parameter.variable")["parameter.variable"]) == ["q", "sp", "t"]
    for var in ("t", "q"):
        assert levels_of(fl, var) == CASE_LNSP_132_137.levels

    sp = sub(fl, "sp")
    assert len(sp) == 1
    f = sp[0]
    assert f.get("metadata.paramId") == 134
    assert f.get("vertical.level_type") == "surface"
    assert f.get("parameter.standard_name") == "surface_air_pressure"
    assert f.shape == (NLAT, NLON)
    # surface pressure in Pa
    assert 40000.0 < f.to_numpy().min() < f.to_numpy().max() < 110000.0


@pytest.mark.skip(reason="GRIB grid id still depends on a checksum")
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize(
    "value",
    [
        # the default value
        None,
        {"sp": {"metadata.paramId": 134}},
        {"sp": {"parameter.variable": "sp"}},
        {"sp": {"parameter.standard_name": "surface_air_pressure"}},
        {"lnsp": {"metadata.paramId": 152}, "sp": {"metadata.paramId": 134}},
    ],
)
def test_xr_engine_hybrid_era5_sp_to_xarray_ps(value, lazy_load):
    fl = CASE_SP_132_137.read()
    A, B = grib_coefficients(fl)

    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        ds = fl.to_xarray(lazy_load=lazy_load, surface_pressure=value)

    assert not [r for r in records if issubclass(r.category, UserWarning) and "surface_pressure" in str(r.message)]
    assert sorted(ds.data_vars) == ["q", "sp", "t"]

    # the ps term refers to the sp variable, nothing is added
    assert "ps" not in ds.variables
    assert "sp" in ds.data_vars
    assert "sp" not in ds.coords
    assert ds["sp"].dims == ("latitude", "longitude")
    assert ds["sp"].attrs["standard_name"] == "surface_air_pressure"
    np.testing.assert_array_equal(np.asarray(ds["sp"].values), sub(fl, "sp")[0].to_numpy())

    eta = ds["eta"]
    assert eta.attrs["formula_terms"] == "ap: ap b: b ps: sp p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: sp p0: p0"
    assert ds["level"].values.tolist() == list(CASE_LNSP_132_137.levels)
    ilev = np.asarray(CASE_LNSP_132_137.levels)
    np.testing.assert_allclose(ds["ap_bnds"].values, np.stack([A[ilev - 1], A[ilev]], axis=1), rtol=1e-12)
    np.testing.assert_allclose(ds["b_bnds"].values, np.stack([B[ilev - 1], B[ilev]], axis=1), rtol=1e-12)


@pytest.mark.skip(reason="GRIB grid id still depends on a checksum")
def test_xr_engine_hybrid_era5_sp_to_xarray_only_lnsp():
    fl = CASE_SP_132_137.read()
    # the file has no lnsp
    with pytest.warns(UserWarning, match="No surface pressure variable found") as records:
        ds = fl.to_xarray(surface_pressure={"lnsp": {"metadata.paramId": 152}})

    assert len(records) == 1
    assert "'level'" in str(records[0].message)
    assert "ps" not in ds.variables
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"


@pytest.mark.skip(reason="GRIB grid id still depends on a checksum")
def test_xr_engine_hybrid_era5_sp_to_xarray_disabled():
    fl = CASE_SP_132_137.read()
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        ds = fl.to_xarray(surface_pressure=False)

    assert not [r for r in records if issubclass(r.category, UserWarning) and "surface_pressure" in str(r.message)]
    # sp is not looked for
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert "ps" not in ds.variables


@pytest.mark.skip(reason="GRIB grid id still depends on a checksum")
def test_xr_engine_hybrid_era5_sp_to_xarray_netcdf_roundtrip(tmp_path):
    fl = CASE_SP_132_137.read()
    path = str(tmp_path / "era5_sp_ml.nc")
    fl.to_xarray(add_earthkit_attrs=False).to_netcdf(path)

    with xr.open_dataset(path) as ds:
        assert sorted(ds.data_vars) == ["q", "sp", "t"]
        assert "ps" not in ds.variables
        assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: sp p0: p0"
        assert ds["sp"].attrs["standard_name"] == "surface_air_pressure"
        model = decode_parametric_vertical(ds)
        assert model.ps_name == "sp"
        assert model.levels.tolist() == list(CASE_LNSP_132_137.levels)


# to_fieldlist


def test_xr_engine_hybrid_era5_to_fieldlist(case_lnsp, fl):
    ds = fl.to_xarray()

    fl2 = ds.earthkit.to_fieldlist()

    # the coordinate ps does not add any field
    assert len(fl2) == len(fl) == case_lnsp.count
    assert sorted(fl2.unique("parameter.variable")["parameter.variable"]) == VARIABLES

    lnsp = sub(fl2, "lnsp")
    assert len(lnsp) == 1
    assert lnsp[0].get("vertical.level_type") == "hybrid"
    assert lnsp[0].get("vertical.level") == 1
    np.testing.assert_array_equal(lnsp[0].to_numpy(), lnsp_values(fl))

    A_ref, B_ref = grib_coefficients(fl)
    for var in ("t", "q"):
        assert levels_of(fl2, var) == case_lnsp.levels
        np.testing.assert_array_equal(values_by_level(fl2, var), values_by_level(fl, var))
        for f in sub(fl2, var):
            assert f.get("vertical.level_type") == "hybrid"
            assert isinstance(f.vertical, ParametricVertical)
            A, B = f.vertical.coefficients()
            np.testing.assert_array_equal(A, A_ref)
            np.testing.assert_array_equal(B, B_ref)


# NetCDF round trip


def to_netcdf(fl, tmp_path):
    path = str(tmp_path / "era5_ml.nc")
    fl.to_xarray(add_earthkit_attrs=False).to_netcdf(path)
    return path


def check_netcdf_file(path, fl, levels):
    """Check the CF coordinates written to the NetCDF file."""
    A, B = grib_coefficients(fl)
    ilev = np.asarray(levels)

    with xr.open_dataset(path) as ds:
        assert sorted(ds.data_vars) == VARIABLES
        assert ds["level"].values.tolist() == list(levels)
        assert ds["level"].attrs == LEVEL_ATTRS
        assert ETA_ATTRS.items() <= ds["eta"].attrs.items()
        assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
        assert ds["ps"].attrs["standard_name"] == "surface_air_pressure"
        np.testing.assert_array_equal(ds["ps"].values, np.exp(ds["lnsp"].values))

        # the coordinate can be decoded
        model = decode_parametric_vertical(ds)
        assert model.levels.tolist() == list(levels)
        assert model.positive == "down"
        assert model.p0 == P0
        ap_bnds = np.stack([A[ilev - 1], A[ilev]], axis=1)
        b_bnds = np.stack([B[ilev - 1], B[ilev]], axis=1)
        np.testing.assert_array_equal(model.ap_bnds, ap_bnds)
        np.testing.assert_array_equal(model.b_bnds, b_bnds)
        np.testing.assert_allclose(model.ap, ap_bnds.mean(axis=1), rtol=1e-12)
        np.testing.assert_allclose(model.b, b_bnds.mean(axis=1), rtol=1e-12)


def check_roundtrip_fields(fl, fl2, levels):
    """Check what does not depend on the vertical coordinate of the fields read back."""
    assert len(fl2) == len(fl)
    assert sorted(fl2.unique("parameter.variable")["parameter.variable"]) == VARIABLES
    for var in ("t", "q"):
        assert len(sub(fl2, var)) == len(levels)
        assert levels_of(fl2, var) == tuple(levels)
        for f in sub(fl2, var):
            assert f.get("vertical.level_type") == "hybrid"
            assert f.shape == (NLAT, NLON)

        np.testing.assert_array_equal(values_by_level(fl2, var), values_by_level(fl, var))
        for lev in a_few_levels(levels):
            ref = sub(fl, var, lev)[0].to_numpy()
            f = sub(fl2, var, lev)
            assert len(f) == 1
            np.testing.assert_array_equal(f[0].to_numpy(), ref)

    # lnsp does not have a level in the file
    lnsp = sub(fl2, "lnsp")
    assert len(lnsp) == 1
    assert lnsp[0].get("vertical.level_type") == "unknown"
    np.testing.assert_array_equal(lnsp[0].to_numpy(), lnsp_values(fl))


def test_xr_engine_hybrid_era5_netcdf_roundtrip_137(tmp_path):
    fl = CASE_LNSP_137.read()
    path = to_netcdf(fl, tmp_path)
    check_netcdf_file(path, fl, CASE_LNSP_137.levels)

    fl2 = ekd.from_source("file", path).to_fieldlist()

    check_roundtrip_fields(fl, fl2, CASE_LNSP_137.levels)

    # all the 137 levels are there, so the half level coefficients of the model are rebuilt
    A_ref, B_ref = grib_coefficients(fl)
    for var in ("t", "q"):
        for f in sub(fl2, var):
            vertical = f.vertical
            assert isinstance(vertical, ParametricVertical)
            assert vertical.number_of_levels() == NUMBER_OF_LEVELS
            assert vertical.level() == f.get("vertical.level")
            A, B = vertical.coefficients()
            assert len(A) == len(B) == NUMBER_OF_LEVELS + 1
            np.testing.assert_array_equal(A, A_ref)
            np.testing.assert_array_equal(B, B_ref)

    # the same is obtained from the dataset
    with xr.open_dataset(path) as ds:
        model = decode_parametric_vertical(ds)
        assert model.level_numbers().tolist() == list(CASE_LNSP_137.levels)
        A, B = model.half_level_coefficients()
        np.testing.assert_array_equal(A, A_ref)
        np.testing.assert_array_equal(B, B_ref)


def test_xr_engine_hybrid_era5_netcdf_roundtrip_132_137(tmp_path):
    fl = CASE_LNSP_132_137.read()
    path = to_netcdf(fl, tmp_path)
    check_netcdf_file(path, fl, CASE_LNSP_132_137.levels)

    fl2 = ekd.from_source("file", path).to_fieldlist()

    check_roundtrip_fields(fl, fl2, CASE_LNSP_132_137.levels)

    # the coefficients of the whole model cannot be rebuilt from 6 levels: the vertical is a plain one
    for var in ("t", "q"):
        for f in sub(fl2, var):
            assert type(f.vertical) is Vertical
            assert f.vertical.coefficients() is None
            assert f.get("vertical.level") in CASE_LNSP_132_137.levels

    with xr.open_dataset(path) as ds:
        model = decode_parametric_vertical(ds)
        # the level numbers are known, but the levels are only a part of the model
        assert model.level_numbers().tolist() == list(CASE_LNSP_132_137.levels)
        with pytest.raises(ValueError):
            model.half_level_coefficients()
