#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Integration tests on a real CMIP6 model level file (CanESM5 style, ``cmip-ml.nc``).

The file has ``ta(time, lev, lat, lon)`` on 49 hybrid sigma pressure levels stored surface-first, the surface
pressure ``ps(time, lat, lon)`` and the ``ap``/``b`` coefficients with their bounds. The model top is at 50 Pa
(not at zero pressure) and there are no model level numbers in the file.
"""

import datetime

import numpy as np
import pytest

from earthkit.data import from_object, from_source
from earthkit.data.field.component.vertical import ParametricVertical, Vertical
from earthkit.data.utils.testing import earthkit_remote_test_data_file

HYBRID = "atmosphere_hybrid_sigma_pressure_coordinate"
NLEV = 49
NTIME = 2
TIMES = [datetime.datetime(1971, 1, 1, 0, 0), datetime.datetime(1971, 1, 1, 6, 0)]
TIME_STRS = ["1971-01-01T00:00", "1971-01-01T06:00"]


@pytest.fixture(scope="module")
def ds():
    """The dataset of the file, loaded in memory, so that it can be compared to the fields."""
    return from_source("url", earthkit_remote_test_data_file("cmip-ml.nc")).to_xarray()


@pytest.fixture(scope="module", params=["nc", "xr"])
def fl(request, ds):
    """The fieldlist read from the file ("nc") or from the opened xarray dataset ("xr")."""
    if request.param == "nc":
        return from_source("url", earthkit_remote_test_data_file("cmip-ml.nc")).to_fieldlist()
    return from_object(ds).to_fieldlist()


@pytest.fixture(scope="module")
def ta(fl):
    return fl.sel({"parameter.variable": "ta"})


@pytest.fixture(scope="module")
def ps(fl):
    return fl.sel({"parameter.variable": "ps"})


def _half_levels(ds, name):
    """The half level values of ``name`` ("ap" or "b") from the bounds, top first (index 0 is the model top).

    The file is stored surface-first and the row ``i`` of the bounds is ``(lower, upper)`` of the level ``i``,
    so that the bounds of the level above start where the bounds of this level end.
    """
    bnds = ds[f"{name}_bnds"].values
    # contiguous
    np.testing.assert_array_equal(bnds[1:, 0], bnds[:-1, 1])
    return np.concatenate([bnds[-1:, 1], bnds[::-1, 0]])


def _index(level):
    """The index along the stored (surface-first) ``lev`` dimension of the model level number ``level``."""
    return NLEV - level


def test_cmip_ml_file_layout(ds):
    # what the tests below rely on
    assert ds["ta"].dims == ("time", "lev", "lat", "lon")
    assert ds["ta"].shape == (NTIME, NLEV, 64, 128)
    assert ds["ps"].dims == ("time", "lat", "lon")
    assert ds["ps"].attrs["standard_name"] == "air_pressure"

    lev = ds["lev"]
    assert lev.attrs["standard_name"] == HYBRID
    assert lev.attrs["formula_terms"] == "ap: ap b: b ps: ps"
    assert lev.attrs["positive"] == "down"
    assert "p0" not in ds.variables

    # stored surface-first
    assert np.all(np.diff(lev.values) < 0)
    assert lev.values[0] == pytest.approx(0.995, abs=1e-3)
    assert lev.values[-1] == pytest.approx(0.00108, abs=1e-5)

    # the surface half level is (0, 1), the model top is not at zero pressure
    ap = _half_levels(ds, "ap")
    b = _half_levels(ds, "b")
    assert ap.shape == b.shape == (NLEV + 1,)
    assert ds["ap"].shape == ds["b"].shape == (NLEV,)
    assert (ap[0], b[0]) == (50.0, 0.0)
    assert (ap[-1], b[-1]) == (0.0, 1.0)

    assert [(t.year, t.month, t.day, t.hour, t.minute) for t in ds["time"].values] == [
        (1971, 1, 1, 0, 0),
        (1971, 1, 1, 6, 0),
    ]


def test_cmip_ml_fields(fl, ta, ps):
    assert len(fl) == NTIME * NLEV + NTIME
    assert fl.unique("parameter.variable") == {"parameter.variable": ("ps", "ta")}
    assert len(ta) == NTIME * NLEV == 98
    assert len(ps) == NTIME == 2
    assert fl.unique("time.valid_datetime") == {"time.valid_datetime": tuple(TIMES)}


def test_cmip_ml_ps_fields(ps, ds):
    # the surface pressure is a field without vertical levels
    assert len(ps) == NTIME
    for f in ps:
        assert f.vertical.level_type() == "unknown"
        assert type(f.vertical) is Vertical
        assert not isinstance(f.vertical, ParametricVertical)
        assert f.vertical.coefficients() is None

    for i, t in enumerate(TIME_STRS):
        f = ps.sel({"time.valid_datetime": t})
        assert len(f) == 1
        np.testing.assert_array_equal(f[0].to_numpy(), ds["ps"].values[i])


def test_cmip_ml_ta_vertical(ta):
    assert len(ta) == 98
    for f in ta:
        v = f.vertical
        assert isinstance(v, ParametricVertical)
        assert v.level_type() == "hybrid"
        assert v.number_of_levels() == NLEV
        assert isinstance(v.level(), int)

    # the model level numbers 1..49, each at the two times
    levels = [f.vertical.level() for f in ta]
    assert sorted(set(levels)) == list(range(1, NLEV + 1))
    assert all(levels.count(level) == NTIME for level in range(1, NLEV + 1))
    assert sorted(ta.unique("vertical.level")["vertical.level"]) == list(range(1, NLEV + 1))
    assert ta.unique("vertical.level_type") == {"vertical.level_type": ("hybrid",)}

    # the file is stored surface-first, so the first fields are the bottom level (the top is level 1)
    assert levels[:2] == [NLEV, NLEV]


def test_cmip_ml_ta_coefficients(ta, ds):
    ap = _half_levels(ds, "ap")
    b = _half_levels(ds, "b")

    A, B = ta[0].vertical.coefficients()
    assert len(A) == len(B) == NLEV + 1 == 50
    assert (A[0], B[0]) == (50.0, 0.0)  # the top, not at zero pressure
    assert (A[-1], B[-1]) == (0.0, 1.0)  # the surface

    # the half level coefficients are the bounds of the file, top first
    np.testing.assert_array_equal(A, ap)
    np.testing.assert_array_equal(B, b)

    # B increases from the top to the surface
    assert np.all(np.diff(B) > 0)

    # all the fields share the same coefficients
    for f in ta:
        cA, cB = f.vertical.coefficients()
        np.testing.assert_array_equal(cA, A)
        np.testing.assert_array_equal(cB, B)


def test_cmip_ml_ta_level_order(ta, ds):
    # level 1 is the top (the last stored level), level 49 is the bottom (the first stored level)
    top = ta.sel({"vertical.level": 1})
    bottom = ta.sel({"vertical.level": NLEV})
    assert len(top) == len(bottom) == NTIME

    assert ds["lev"].values[_index(1)] == ds["lev"].values[-1] == pytest.approx(0.00108, abs=1e-5)
    assert ds["lev"].values[_index(NLEV)] == ds["lev"].values[0] == pytest.approx(0.995, abs=1e-3)

    for i, t in enumerate(TIME_STRS):
        np.testing.assert_array_equal(top.sel({"time.valid_datetime": t})[0].to_numpy(), ds["ta"].values[i, -1])
        np.testing.assert_array_equal(bottom.sel({"time.valid_datetime": t})[0].to_numpy(), ds["ta"].values[i, 0])


@pytest.mark.parametrize("level", [1, 2, 10, 25, 48, 49])
@pytest.mark.parametrize("time_index", [0, 1])
def test_cmip_ml_ta_sel_level_and_time(ta, ds, level, time_index):
    r = ta.sel({"vertical.level": level, "time.valid_datetime": TIME_STRS[time_index]})
    assert len(r) == 1

    f = r[0]
    assert f.vertical.level() == level
    assert f.get("time.valid_datetime") == TIMES[time_index]
    assert isinstance(f.vertical, ParametricVertical)

    v = f.to_numpy()
    assert v.shape == (64, 128)
    np.testing.assert_array_equal(v, ds["ta"].values[time_index, _index(level)])


@pytest.mark.parametrize("level", [1, 25, 49])
def test_cmip_ml_ta_sel_level(ta, ds, level):
    r = ta.sel({"vertical.level": level})
    assert len(r) == NTIME

    # in time order
    assert [f.get("time.valid_datetime") for f in r] == TIMES
    for i, f in enumerate(r):
        assert f.vertical.level() == level
        np.testing.assert_array_equal(f.to_numpy(), ds["ta"].values[i, _index(level)])

    np.testing.assert_array_equal(r.to_numpy(), ds["ta"].values[:, _index(level)])


def test_cmip_ml_ta_sel_levels_keep_coefficients(ta, ds):
    A, B = ta[0].vertical.coefficients()

    r = ta.sel({"vertical.level": [1, 25, 49]})
    assert len(r) == 3 * NTIME
    assert sorted(r.unique("vertical.level")["vertical.level"]) == [1, 25, 49]
    for f in r:
        assert isinstance(f.vertical, ParametricVertical)
        cA, cB = f.vertical.coefficients()
        np.testing.assert_array_equal(cA, A)
        np.testing.assert_array_equal(cB, B)


def test_cmip_ml_ta_all_values(ta, ds):
    # every field is the slice of the file given by its level and its valid time
    ref = ds["ta"].values
    for f in ta:
        i = TIMES.index(f.get("time.valid_datetime"))
        np.testing.assert_array_equal(f.to_numpy(), ref[i, _index(f.vertical.level())])


def test_cmip_ml_half_level_pressure(ta, ps, ds):
    # The ap and b of the file are the values at the full levels and not the mean of their bounds, so
    # the full level pressure cannot be compared with the mean of the half level pressures. It must still
    # be between the half levels, which are strictly increasing towards the surface, for the real ps.
    A, B = ta[0].vertical.coefficients()
    A = A[:, None, None]
    B = B[:, None, None]
    full_ap = ds["ap"].values[::-1, None, None]  # top first
    full_b = ds["b"].values[::-1, None, None]

    for i, t in enumerate(TIME_STRS):
        ps_values = ps.sel({"time.valid_datetime": t})[0].to_numpy().astype(np.float64)
        np.testing.assert_array_equal(ps_values, ds["ps"].values[i])

        half = A + B * ps_values
        full = full_ap + full_b * ps_values
        assert half.shape == (NLEV + 1, 64, 128)
        assert full.shape == (NLEV, 64, 128)

        np.testing.assert_allclose(half[0], A[0, 0, 0])  # the model top
        np.testing.assert_allclose(half[-1], ps_values)  # the surface
        assert np.all(np.diff(half, axis=0) > 0)
        assert np.all(full > half[:-1])
        assert np.all(full < half[1:])
