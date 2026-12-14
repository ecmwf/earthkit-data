#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Tests for the CF hybrid sigma pressure coordinate read by readers.xarray (netCDF and xarray objects)."""

import logging
import warnings

import numpy as np
import pytest
import xarray as xr

import earthkit.data.field.cf
from earthkit.data import from_object, from_source
from earthkit.data.field.cf import AtmosphereHybridSigmaPressureCoordinate as CLS
from earthkit.data.field.cf import add_parametric_vertical
from earthkit.data.field.component.vertical import ParametricVertical, Vertical
from earthkit.data.utils.testing import earthkit_examples_file, earthkit_test_data_file

HYBRID = "atmosphere_hybrid_sigma_pressure_coordinate"
N = 137
LAT = [30.0, 20.0, 10.0]
LON = [0.0, 10.0, 20.0, 30.0]
TIMES = np.array(["2020-01-01T00:00", "2020-01-01T06:00"], dtype="datetime64[ns]")


@pytest.fixture(scope="module")
def l137():
    ds = from_source("file", earthkit_test_data_file("ml_data.grib")).to_fieldlist()
    A, B = ds[0].vertical.coefficients()
    return np.asarray(A), np.asarray(B)


def _data(*shape):
    return np.random.default_rng(0).random(shape)


def _read(ds, mode, tmp_path):
    """Read ``ds`` as a netCDF file ("nc") or as an in-memory dataset ("xr")."""
    if mode == "nc":
        path = str(tmp_path / "data.nc")
        ds.to_netcdf(path)
        return from_source("file", path).to_fieldlist()
    return from_object(ds).to_fieldlist()


def _l137_dataset(l137, variables=("t",)):
    """Dataset with ``t(time, level, latitude, longitude)`` and the CF hybrid coordinate of the full L137 model.

    The surface pressure ``ps(latitude, longitude)`` is a coordinate, as in the datasets of the xarray engine.
    """
    ps_attrs = {"standard_name": "surface_air_pressure", "units": "Pa", "long_name": "surface air pressure"}
    ds = xr.Dataset(
        {v: (("time", "level", "latitude", "longitude"), _data(2, N, 3, 4)) for v in variables},
        coords={
            "time": TIMES,
            "level": np.arange(1, N + 1),
            "latitude": LAT,
            "longitude": LON,
            "ps": (("latitude", "longitude"), np.full((3, 4), 1e5), ps_attrs),
        },
    )
    model = CLS.from_half_levels(*l137)
    return add_parametric_vertical(ds, model, "level")


def _l137_dataset_level_without_standard_name(l137):
    """L137 model levels with `eta(level)` as an auxiliary coordinate variable, `level` coordinate variable removed."""
    ds = _l137_dataset(l137)
    del ds["level"].attrs["standard_name"]
    return ds


def _surface_first_dataset(l137):
    """New layout dataset of the full L137 model with the levels stored surface-first (level N first)."""
    return _l137_dataset(l137).isel(level=slice(None, None, -1))


def _cmip6_dataset(l137, with_level_number=False, mln_first=False, levels=None, lev_name="lev"):
    """Strict-CF (CMIP-style) dataset: the hybrid coordinate is the dimension coordinate.

    The levels of the model (the full L137 model by default) are stored surface-first. The
    dimension coordinate ``lev_name`` is ``ap/p0 + b`` with the CMIP ``formula_terms`` (no ``p0``),
    there is a real ``ps`` data variable and optionally an auxiliary ``mln`` model level number.
    """
    A, B = l137
    m = CLS.from_half_levels(A, B, levels=levels)
    n = len(m.ap)
    numbers = np.arange(n, 0, -1) if levels is None else np.asarray(levels)[::-1]
    p0 = 100000.0

    ap, b = m.ap[::-1], m.b[::-1]
    ap_bnds, b_bnds = m.ap_bnds[::-1], m.b_bnds[::-1]  # (upper, lower)
    lev = ap / p0 + b
    lev_bnds = ap_bnds / p0 + b_bnds

    lev_attrs = {
        "standard_name": HYBRID,
        "units": "1",
        "axis": "Z",
        "positive": "down",
        "bounds": "lev_bnds",
        "formula_terms": "ap: ap b: b ps: ps",
    }
    coords = {}
    mln = ("lev", numbers, {"standard_name": "model_level_number"})
    if with_level_number and mln_first:
        coords["mln"] = mln
    coords["lev"] = ("lev", lev, lev_attrs)
    if with_level_number and not mln_first:
        coords["mln"] = mln
    coords["time"] = TIMES
    coords["lat"] = ("lat", LAT, {"standard_name": "latitude", "units": "degrees_north"})
    coords["lon"] = ("lon", LON, {"standard_name": "longitude", "units": "degrees_east"})

    ds = xr.Dataset(
        data_vars={
            "t": (("time", "lev", "lat", "lon"), _data(2, n, 3, 4), {"units": "K"}),
            "ps": (
                ("time", "lat", "lon"),
                _data(2, 3, 4) + 1e5,
                {"units": "Pa", "standard_name": "surface_air_pressure"},
            ),
            "ap": ("lev", ap, {"units": "Pa"}),
            "b": ("lev", b),
            "ap_bnds": (("lev", "bnds"), ap_bnds, {"units": "Pa"}),
            "b_bnds": (("lev", "bnds"), b_bnds),
            "lev_bnds": (("lev", "bnds"), lev_bnds, {"formula_terms": "ap: ap_bnds b: b_bnds ps: ps"}),
        },
        coords=coords,
    )

    if lev_name != "lev":
        ds = ds.rename({"lev": lev_name})
    return ds


def _levels(fl, var=None):
    if var is not None:
        fl = fl.sel({"parameter.variable": var})
    return [f.vertical.level() for f in fl]


def _check_parametric(fl, l137, levels, var="t"):
    A, B = l137
    fl = fl.sel({"parameter.variable": var})
    assert len(fl) > 0
    assert sorted(set(_levels(fl))) == sorted(levels)
    for f in fl:
        v = f.vertical
        assert isinstance(v, ParametricVertical)
        assert v.level_type() == "hybrid"
        assert v.number_of_levels() == N
        cA, cB = v.coefficients()
        np.testing.assert_array_equal(cA, A)
        np.testing.assert_array_equal(cB, B)


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_full_l137(l137, mode, tmp_path):
    fl = _read(_l137_dataset(l137), mode, tmp_path)

    assert len(fl) == 2 * N
    _check_parametric(fl, l137, range(1, N + 1))

    # selection on level and iteration keep the coefficients
    for sel in ({"vertical.level": 5}, {"vertical.level": [1, 137]}):
        r = fl.sel(sel)
        assert len(r) == 2 * len(np.atleast_1d(list(sel.values())[0]))
        _check_parametric(r, l137, np.atleast_1d(list(sel.values())[0]))

    r = fl.sel({"vertical.level": 10, "time.valid_datetime": "2020-01-01T06:00"})
    assert len(r) == 1
    _check_parametric(r, l137, [10])

    for f in fl[::17]:
        assert isinstance(f.vertical, ParametricVertical)
    assert all(isinstance(f.vertical, ParametricVertical) for f in fl)

    # the surface pressure is a coordinate, not a field
    assert fl.unique("parameter.variable") == {"parameter.variable": ("t",)}


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_xr_engine_level_subset(mode, tmp_path, caplog):
    ml = from_source("file", earthkit_test_data_file("ml_data.grib")).to_fieldlist()
    ref_levels = ml.sel({"parameter.variable": "t"}).unique("vertical.level")["vertical.level"]
    assert ref_levels[0] == 1 and ref_levels[-1] == N and len(ref_levels) == 35

    ds = ml.to_xarray(add_earthkit_attrs=False)

    with caplog.at_level(logging.DEBUG):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl)

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert fl.unique("parameter.variable") == {"parameter.variable": ("lnsp", "t")}

    t = [f for f in fields if f.get("parameter.variable") == "t"]
    assert len(t) == 35
    assert tuple(f.vertical.level() for f in t) == tuple(ref_levels)
    for f in t:
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_surface_first(l137, mode, tmp_path):
    ds = _surface_first_dataset(l137)
    assert np.all(np.diff(ds["level"].values) < 0)  # surface first
    assert np.all(np.diff(ds["eta"].values) < 0)

    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": "t"})

    # model order: 1 = top. The dataset is stored surface-first
    assert len(t) == 2 * N
    assert list(dict.fromkeys(_levels(t))) == list(range(N, 0, -1))
    assert all(isinstance(x, int) for x in _levels(t))
    _check_parametric(fl, l137, range(1, N + 1))

    # the level number is that of the model level of the data: array index i is level N - i
    for level in (1, 60, N):
        f = t.sel({"vertical.level": level, "time.valid_datetime": "2020-01-01T00:00"})
        assert len(f) == 1
        np.testing.assert_allclose(f[0].to_numpy(), ds["t"].values[0, N - level])


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("with_level_number", [False, True])
def test_netcdf_hybrid_cmip6(l137, mode, with_level_number, tmp_path):
    # the hybrid coordinate is the dimension coordinate (CMIP style), stored surface-first
    ds = _cmip6_dataset(l137, with_level_number=with_level_number)
    assert np.all(np.diff(ds["lev"].values) < 0)  # surface first

    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": "t"})

    # model order: 1 = top. The dataset is stored surface-first
    assert len(t) == 2 * N
    assert list(dict.fromkeys(_levels(t))) == list(range(N, 0, -1))
    assert all(isinstance(x, int) for x in _levels(t))
    _check_parametric(fl, l137, range(1, N + 1))

    # the level number is that of the model level of the data: array index i is level N - i
    for level in (1, 60, N):
        f = t.sel({"vertical.level": level, "time.valid_datetime": "2020-01-01T00:00"})
        assert len(f) == 1
        np.testing.assert_allclose(f[0].to_numpy(), ds["t"].values[0, N - level])

    # the CMIP-style ps data variable is a field
    ps = fl.sel({"parameter.variable": "ps"})
    assert len(ps) == 2
    assert ps[0].vertical.level_type() == "unknown"
    assert type(ps[0].vertical) is Vertical

    # the bounds and the formula terms are not fields
    assert set(fl.unique("parameter.variable")["parameter.variable"]) == {"ps", "t"}


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_level_numbers_subset(l137, mode, tmp_path):
    # a subset of the model with model_level_number: the levels come from it, no coefficients
    ds = _cmip6_dataset(l137, with_level_number=True, levels=list(range(10, 21)))
    assert ds["lev"].dtype.kind == "f"

    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": "t"})
    assert len(t) == 2 * 11
    assert list(dict.fromkeys(_levels(t))) == list(range(20, 9, -1))
    assert all(isinstance(x, int) for x in _levels(t))
    for f in t:
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None

    f = t.sel({"vertical.level": 12, "time.valid_datetime": "2020-01-01T00:00"})
    assert len(f) == 1
    np.testing.assert_allclose(f[0].to_numpy(), ds["t"].values[0, 20 - 12])


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("with_level_number", [False, True])
def test_netcdf_hybrid_cmip6_scalar(l137, mode, with_level_number, tmp_path, caplog):
    # a single model level of a CMIP-style dataset: `lev` (and `mln`) are scalar coordinates. The dataset is
    # stored surface-first, so index 0 is the lowest model level
    ds = _cmip6_dataset(l137, with_level_number=with_level_number).isel(lev=0)
    assert ds["lev"].ndim == 0
    assert ("mln" in ds.coords) == with_level_number
    lev = ds["lev"].item()

    with caplog.at_level(logging.DEBUG), warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        fl = _read(ds, mode, tmp_path)
        t = [f for f in fl if f.get("parameter.variable") == "t"]

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    # the model level number if there is one, the coordinate value otherwise; no coefficients
    assert len(t) == 2
    for f in t:
        if with_level_number:
            assert ds["mln"].item() == N
            assert f.vertical.level() == N
            assert isinstance(f.vertical.level(), int)
        else:
            assert f.vertical.level() == pytest.approx(lev)
            assert isinstance(f.vertical.level(), float)
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_incomplete_model(l137, mode, tmp_path):
    # a subset of the model without level numbers: the levels are the coordinate values, no coefficients
    ds = _cmip6_dataset(l137, levels=list(range(10, 21)))
    lev = ds["lev"].values

    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": "t"})
    assert len(t) == 2 * 11
    assert sorted(set(_levels(t))) == pytest.approx(sorted(lev))
    for f in t:
        assert isinstance(f.vertical.level(), float)
        assert type(f.vertical) is Vertical
        assert f.vertical.level_type() == "hybrid"
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_non_zero_top(l137, mode, tmp_path):
    # a complete model without level numbers whose top is not at zero pressure (ap=1 Pa, b=0, so that the
    # full level values stay monotonic), like the CMIP model CanESM5 (50 Pa), stored surface-first
    A, B = l137
    A = A.copy()
    A[0] = 1.0
    ds = _cmip6_dataset((A, B))
    assert np.all(np.diff(ds["lev"].values) < 0)  # surface first

    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": "t"})

    # model order: 1 = top. The dataset is stored surface-first
    assert len(t) == 2 * N
    assert list(dict.fromkeys(_levels(t))) == list(range(N, 0, -1))
    assert all(isinstance(x, int) for x in _levels(t))
    _check_parametric(fl, (A, B), range(1, N + 1))

    for level in (1, 60, N):
        f = t.sel({"vertical.level": level, "time.valid_datetime": "2020-01-01T00:00"})
        assert len(f) == 1
        np.testing.assert_allclose(f[0].to_numpy(), ds["t"].values[0, N - level])

    assert set(fl.unique("parameter.variable")["parameter.variable"]) == {"ps", "t"}


# start of the warning about the numbering of levels whose numbers are not in the data (CMIP style dataset)
TOP_WARNING = "The model level numbers of 'lev' are not in the data"


def _read_top_warnings(ds, mode, tmp_path):
    """Read ``ds``, use the fields and return the fieldlist and the messages of the warning about the model top."""
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fl = _read(ds, mode, tmp_path)
        list(fl.sel({"parameter.variable": "t"}))

    messages = [str(w.message) for w in record if issubclass(w.category, UserWarning)]
    return fl, [m for m in messages if m.startswith("The model level numbers of ")]


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize(
    "first,top,warns",
    [
        (29, 926, False),  # the top half level is below the 1000 Pa limit of a model top: not suspicious
        (30, 1037, True),
        (54, 6912, True),  # the last suffix with b=0 at the top half level
    ],
)
def test_netcdf_hybrid_cmip6_suffix_taken_for_whole_model(l137, mode, first, top, warns, tmp_path):
    # Accepted risk: without level numbers the lowest levels of a model whose upper half levels have b=0
    # (b is 0 on the half levels 0..53 of L137) are numbered as if they were the whole model. It is warned about
    # when the top half level (index first - 1) is at more than 1000 Pa, which no model top is
    A, B = l137
    n = N - first + 1
    assert B[first - 1] == 0.0
    assert round(A[first - 1]) == top
    assert (A[first - 1] > 1000.0) == warns

    ds = _cmip6_dataset(l137, levels=list(range(first, N + 1)))

    fl, messages = _read_top_warnings(ds, mode, tmp_path)

    # the numbering and the coefficients are the same whether it warns or not
    t = fl.sel({"parameter.variable": "t"})
    assert len(t) == 2 * n
    assert list(dict.fromkeys(_levels(t))) == list(range(n, 0, -1))
    for f in t:
        assert isinstance(f.vertical, ParametricVertical)
        cA, cB = f.vertical.coefficients()
        np.testing.assert_array_equal(cA, A[first - 1 :])
        np.testing.assert_array_equal(cB, B[first - 1 :])

    if warns:
        assert len(messages) == 1
        assert messages[0].startswith(
            f"{TOP_WARNING}: its {n} levels were numbered 1..{n} as if they were the whole model, "
            f"but its top half level is at {top} Pa, too low in the atmosphere for a model top. "
        )
        assert "may be wrong" in messages[0]
        assert "standard_name='model_level_number'" in messages[0]
    else:
        assert messages == []


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_suffix_warning_once_per_coordinate(l137, mode, tmp_path):
    # the coordinate is shared by the variables, and it is decoded once: so is the warning
    ds = _cmip6_dataset(l137, levels=list(range(54, N + 1)))
    ds["u"] = ds["t"] + 1

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        fl = _read(ds, mode, tmp_path)
        assert len(list(fl.sel({"parameter.variable": ["t", "u"]}))) == 4 * 84
        assert len(list(fl.sel({"vertical.level": 3}))) == 4

    messages = [str(w.message) for w in record if str(w.message).startswith(TOP_WARNING)]
    assert len(messages) == 1


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_suffix_warning_as_error(l137, mode, tmp_path, caplog):
    # a warning that is turned into an error reaches the caller. It must not be taken for a decoding error:
    # that is only logged and the levels are then read without the level numbers and the coefficients
    ds = _cmip6_dataset(l137, levels=list(range(54, N + 1)))

    with caplog.at_level(logging.DEBUG), warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(UserWarning, match=f"^{TOP_WARNING}: its 84 levels were numbered 1..84"):
            _read(ds, mode, tmp_path)

    assert not [r for r in caplog.records if "Cannot decode" in r.getMessage()]


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize(
    "case,first",
    [
        ("whole_model", 1),  # top at 0 Pa
        ("non_zero_top", 1),  # top at 1 Pa
        ("suffix_level_numbers", 30),  # the numbers are known: nothing to warn about
        ("suffix_level_numbers", 54),
        ("suffix_b_not_zero_at_top", 100),  # the evidence for the numbering does not hold, there is no numbering
        ("prefix", 1),  # idem: the lowest half level is not the surface
    ],
)
def test_netcdf_hybrid_cmip6_no_warning_about_the_top(l137, mode, case, first, tmp_path):
    A, B = l137
    kwargs = {}
    if case == "non_zero_top":
        A = A.copy()
        A[0] = 1.0
    elif case == "suffix_level_numbers":
        kwargs = {"with_level_number": True}
    if case == "prefix":
        kwargs = {"levels": list(range(1, 51))}
    elif first > 1:
        kwargs = {**kwargs, "levels": list(range(first, N + 1))}

    ds = _cmip6_dataset((A, B), **kwargs)

    fl, messages = _read_top_warnings(ds, mode, tmp_path)
    assert messages == []

    t = fl.sel({"parameter.variable": "t"})
    levels = list(dict.fromkeys(_levels(t)))
    if case in ("whole_model", "non_zero_top"):
        assert levels == list(range(N, 0, -1))
    elif case == "suffix_level_numbers":
        assert levels == list(range(N, first - 1, -1))
        assert all(f.vertical.coefficients() is None for f in t)
    else:
        assert all(isinstance(x, float) for x in levels)
        assert all(f.vertical.coefficients() is None for f in t)


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("levels", [[136, 137], list(range(100, N + 1))])
def test_netcdf_hybrid_cmip6_suffix_with_b_not_zero_at_top(l137, mode, levels, tmp_path):
    # the half level at the top end has b > 0: not the whole model, the levels are the coordinate values
    ds = _cmip6_dataset(l137, levels=levels)
    lev = ds["lev"].values

    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": "t"})
    assert len(t) == 2 * len(levels)
    assert sorted(set(_levels(t))) == pytest.approx(sorted(lev))
    for f in t:
        assert isinstance(f.vertical.level(), float)
        assert type(f.vertical) is Vertical
        assert f.vertical.level_type() == "hybrid"
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("lev_name", ["lev", "level"])
def test_netcdf_hybrid_cmip6_malformed_formula_terms(l137, mode, lev_name, tmp_path, caplog):
    ds = _cmip6_dataset(l137, lev_name=lev_name)
    ds[lev_name].attrs["formula_terms"] = "ap: missing b: b ps: ps"
    lev = ds[lev_name].values

    with caplog.at_level(logging.WARNING):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl.sel({"parameter.variable": "t"}))

    records = [r for r in caplog.records if r.levelno == logging.WARNING and "hybrid level coordinate" in r.message]
    assert len(records) == 1
    assert "missing" in records[0].message

    # the coordinate value, no coefficients
    assert len(fields) == 2 * N
    assert sorted(set(f.vertical.level() for f in fields)) == pytest.approx(sorted(lev))
    for f in fields:
        assert type(f.vertical) is Vertical
        assert f.vertical.level_type() == "hybrid"
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("lev_name", ["lev", "level"])
def test_netcdf_hybrid_cmip6_without_formula_terms(l137, mode, lev_name, tmp_path, caplog):
    ds = _cmip6_dataset(l137, lev_name=lev_name)
    del ds[lev_name].attrs["formula_terms"]
    lev = ds[lev_name].values

    with caplog.at_level(logging.DEBUG):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl.sel({"parameter.variable": "t"}))

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(fields) == 2 * N
    assert sorted(set(f.vertical.level() for f in fields)) == pytest.approx(sorted(lev))
    for f in fields:
        assert type(f.vertical) is Vertical
        assert f.vertical.level_type() == "hybrid"
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_level_name(l137, mode, tmp_path):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    # "level" is a pressure level coordinate by its name, the standard name makes it a hybrid one
    ds = _cmip6_dataset(l137, lev_name="level")
    assert "level" in ds["t"].dims
    assert ds["level"].attrs["standard_name"] == HYBRID

    fl = _read(ds, mode, tmp_path)
    t = [v for v in fl.variables if v.name == "t"][0]
    level_coords = [c for c in t.coordinates if isinstance(c, LevelCoordinate)]
    assert [c.name for c in level_coords] == ["level"]
    assert level_coords[0].levtype == "ml"
    assert level_coords[0].hybrid is not None

    t = fl.sel({"parameter.variable": "t"})
    assert len(t) == 2 * N
    assert list(dict.fromkeys(_levels(t))) == list(range(N, 0, -1))
    _check_parametric(fl, l137, range(1, N + 1))
    assert not [f for f in t if f.vertical.level_type() == "pressure"]


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_level_type_not_pressure(l137, mode, tmp_path):
    # also without a formula the dimension coordinate named "level" is not a pressure level
    ds = _cmip6_dataset(l137, lev_name="level")
    del ds["level"].attrs["formula_terms"]

    t = _read(ds, mode, tmp_path).sel({"parameter.variable": "t"})
    assert len(t) == 2 * N
    assert {f.vertical.level_type() for f in t} == {"hybrid"}


def test_netcdf_hybrid_cmip6_decode_coords_all(l137, tmp_path):
    ds = _cmip6_dataset(l137)
    path = str(tmp_path / "all.nc")
    ds.to_netcdf(path)

    ds2 = xr.open_dataset(path, decode_coords="all")
    try:
        # the formula_terms attribute is in the encoding, the standard_name is still an attribute
        assert "formula_terms" not in ds2["lev"].attrs
        assert "formula_terms" in ds2["lev"].encoding
        assert ds2["lev"].attrs["standard_name"] == HYBRID

        fl = from_object(ds2).to_fieldlist()
        t = fl.sel({"parameter.variable": "t"})
        assert len(t) == 2 * N
        assert list(dict.fromkeys(_levels(t))) == list(range(N, 0, -1))
        assert all(isinstance(x, int) for x in _levels(t))
        _check_parametric(fl, l137, range(1, N + 1))
    finally:
        ds2.close()


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_cmip6_decode_once(l137, mode, tmp_path, monkeypatch):
    calls = _count_decode(monkeypatch)

    # two variables share the level coordinate
    ds = _cmip6_dataset(l137)
    ds["u"] = ds["t"] + 1
    fl = _read(ds, mode, tmp_path)
    t = fl.sel({"parameter.variable": ["t", "u"]})
    assert len(t) == 4 * N

    assert calls == ["lev"]

    A, B = t[0].vertical.coefficients()
    for f in t:
        cA, cB = f.vertical.coefficients()
        assert cA is A
        assert cB is B

    assert calls == ["lev"]


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("mln_first", [False, True])
def test_netcdf_hybrid_cmip6_precedence_model_level_number(l137, mode, mln_first, tmp_path):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    ds = _cmip6_dataset(l137, with_level_number=True, mln_first=mln_first)
    # both coordinates are level coordinates
    names = list(ds["t"].coords)
    assert names.index("mln") < names.index("lev") if mln_first else names.index("mln") > names.index("lev")

    fl = _read(ds, mode, tmp_path)
    t = [v for v in fl.variables if v.name == "t"][0]
    level_coords = [c.name for c in t.coordinates if isinstance(c, LevelCoordinate)]
    assert sorted(level_coords) == ["lev", "mln"]
    assert level_coords == (["mln", "lev"] if mln_first else ["lev", "mln"])

    # the hybrid coordinate is used whatever the order, the levels come from model_level_number
    sel = fl.sel({"parameter.variable": "t"})
    assert list(dict.fromkeys(_levels(sel))) == list(range(N, 0, -1))
    _check_parametric(fl, l137, range(1, N + 1))

    # the hybrid coordinate is decoded and attached to the dimension coordinate only
    hybrid = {c.name: c.hybrid for c in t.coordinates if isinstance(c, LevelCoordinate)}
    assert hybrid["lev"] is not None
    assert hybrid["mln"] is None


@pytest.mark.parametrize("eta_first", [False, True])
def test_netcdf_hybrid_cmip6_and_aux_eta_decoded_once(l137, eta_first, monkeypatch):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    # a dimension coordinate with its own formula and an auxiliary hybrid coordinate on the same
    # dimension: the dimension coordinate is decoded, whatever the order of the coordinates
    ds = _cmip6_dataset(l137)
    eta = ("lev", ds["lev"].values.copy(), dict(ds["lev"].attrs, bounds="lev_bnds"))
    if eta_first:
        lev = ds["lev"]
        ds = ds.drop_vars("lev").assign_coords(eta=eta).assign_coords(lev=lev)
    else:
        ds = ds.assign_coords(eta=eta)
    names = list(ds["t"].coords)
    assert names.index("eta") < names.index("lev") if eta_first else names.index("eta") > names.index("lev")

    calls = _count_decode(monkeypatch)
    fl = from_object(ds).to_fieldlist()
    assert calls == ["lev"]

    t = [v for v in fl.variables if v.name == "t"][0]
    level_coords = {c.name: c for c in t.coordinates if isinstance(c, LevelCoordinate)}
    assert sorted(level_coords) == ["eta", "lev"]
    assert level_coords["lev"].hybrid.name == "lev"
    _check_parametric(fl, l137, range(1, N + 1))
    assert calls == ["lev"]


@pytest.mark.parametrize("eta_first", [False, True])
def test_netcdf_hybrid_aux_eta_is_not_a_level_coordinate(l137, eta_first, monkeypatch):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    ds = _l137_dataset(l137)
    if eta_first:
        level = ds["level"]
        ds = ds.drop_vars("level").assign_coords(level=level)
    names = list(ds["t"].coords)
    assert names.index("eta") < names.index("level") if eta_first else names.index("eta") > names.index("level")
    assert ds["eta"].dims == ("level",)
    assert ds["eta"].attrs["standard_name"] == HYBRID

    calls = _count_decode(monkeypatch)
    fl = from_object(ds).to_fieldlist()
    assert calls == ["eta"]

    t = [v for v in fl.variables if v.name == "t"][0]
    level_coords = {c.name: c for c in t.coordinates if isinstance(c, LevelCoordinate)}
    assert sorted(level_coords) == ["eta", "level"]

    # the levels are the model level numbers and not the eta values
    _check_parametric(fl, l137, range(1, N + 1))
    assert calls == ["eta"]


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_level_numbers_subset(l137, mode, tmp_path):
    # a subset of the model: the levels come from the model level numbers, no coefficients
    model = CLS.from_half_levels(*l137, levels=list(range(10, 21)))
    ds = model.encode()
    ds = ds.assign_coords(latitude=LAT, longitude=LON)
    ds["t"] = (("level", "latitude", "longitude"), _data(11, 3, 4))

    fl = _read(ds, mode, tmp_path)
    assert len(fl) == 11
    assert [f.vertical.level() for f in fl] == list(range(10, 21))
    for f in fl:
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_malformed_formula_terms(l137, mode, tmp_path, caplog):
    ds = _l137_dataset(l137)
    ds["eta"].attrs["formula_terms"] = "ap: missing b: b ps: ps"

    with caplog.at_level(logging.WARNING):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl.sel({"parameter.variable": "t"}))

    records = [r for r in caplog.records if r.levelno == logging.WARNING and "hybrid level coordinate" in r.message]
    assert len(records) == 1
    assert "missing" in records[0].message

    # the model level numbers, no coefficients
    assert len(fields) == 2 * N
    assert sorted(set(f.vertical.level() for f in fields)) == list(range(1, N + 1))
    for f in fields:
        assert type(f.vertical) is Vertical
        assert f.vertical.level_type() == "hybrid"
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize("what", ["formula_terms", "eta"])
def test_netcdf_hybrid_without_eta(l137, mode, what, tmp_path, caplog):
    ds = _l137_dataset(l137)
    if what == "formula_terms":
        del ds["eta"].attrs["formula_terms"]
    else:
        ds = ds.drop_vars("eta")

    with caplog.at_level(logging.DEBUG):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl.sel({"parameter.variable": "t"}))

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(fields) == 2 * N
    assert sorted(set(f.vertical.level() for f in fields)) == list(range(1, N + 1))
    for f in fields:
        assert type(f.vertical) is Vertical
        assert f.vertical.level_type() == "hybrid"
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_pressure_levels_unchanged(mode):
    from earthkit.data.utils.testing import load_nc_or_xr_source

    fl = load_nc_or_xr_source(earthkit_examples_file("tuv_pl.nc"), mode)
    f = fl[0]
    assert type(f.vertical) is Vertical
    assert f.vertical.level() == 1000
    assert f.vertical.level_type() == "pressure"
    assert f.vertical.coefficients() is None


def test_netcdf_hybrid_decode_coords_all(l137, tmp_path):
    ds = _l137_dataset(l137)
    path = str(tmp_path / "all.nc")
    ds.to_netcdf(path)

    ds2 = xr.open_dataset(path, decode_coords="all")
    try:
        # the formula_terms attribute is in the encoding
        assert "formula_terms" not in ds2["eta"].attrs
        assert "formula_terms" in ds2["eta"].encoding

        fl = from_object(ds2).to_fieldlist()
        assert len(fl) == 2 * N
        _check_parametric(fl, l137, range(1, N + 1))
    finally:
        ds2.close()


def _count_decode(monkeypatch):
    calls = []
    orig = earthkit.data.field.cf.decode_parametric_vertical

    def decode(ds, coord_name=None):
        calls.append(coord_name)
        return orig(ds, coord_name)

    monkeypatch.setattr(earthkit.data.field.cf, "decode_parametric_vertical", decode)
    return calls


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_decode_once(l137, mode, tmp_path, monkeypatch):
    calls = _count_decode(monkeypatch)

    # two variables share the level coordinate
    fl = _read(_l137_dataset(l137, variables=("t", "u")), mode, tmp_path)
    fields = list(fl)
    assert len(fields) == 4 * N

    assert calls == ["eta"]

    A, B = fields[0].vertical.coefficients()
    for f in fields:
        cA, cB = f.vertical.coefficients()
        assert cA is A
        assert cB is B

    # sel with the generic code path, then iterating again
    r = fl.sel({"vertical.level": [3, 4]})
    assert len(r) == 8
    for f in r:
        assert f.vertical.coefficients()[0] is A

    assert calls == ["eta"]


def test_netcdf_hybrid_decode_once_variable_sel(l137, monkeypatch):
    """The decoded levels survive Variable.sel and Coordinate.reduced (used by FieldList.sel for big fieldlists)."""
    calls = _count_decode(monkeypatch)

    fl = from_object(_l137_dataset(l137)).to_fieldlist()
    assert calls == ["eta"]

    var = fl.variables[0]
    f0 = var[0]
    A, B = f0.vertical.coefficients()

    # select the level
    v1 = var.sel({}, level=7)
    assert v1.length == 2
    for i in range(v1.length):
        f = v1[i]
        assert isinstance(f.vertical, ParametricVertical)
        assert f.vertical.level() == 7
        assert f.vertical.number_of_levels() == N
        assert f.vertical.coefficients()[0] is A
        assert f.vertical.coefficients()[1] is B

    # select the time and then the level
    v2 = var.sel({}, time=np.datetime64("2020-01-01T06:00", "ns"))
    assert v2.length == N
    v3 = v2.sel({}, level=137)
    assert v3.length == 1
    f = v3[0]
    assert isinstance(f.vertical, ParametricVertical)
    assert f.vertical.level() == 137
    assert f.vertical.coefficients()[0] is A

    # without a level selection the (still unreduced) level coordinate is used
    f = v2[4]
    assert f.vertical.level() == 5
    assert f.vertical.coefficients()[0] is A

    assert calls == ["eta"]


def test_netcdf_hybrid_level_coordinates(l137):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    fl = from_object(_l137_dataset(l137)).to_fieldlist()
    t = [v for v in fl.variables if v.name == "t"][0]

    # the integer dimension coordinate is the level coordinate, the decoded eta is attached to it
    level_coords = {c.name: c for c in t.coordinates if isinstance(c, LevelCoordinate)}
    assert sorted(level_coords) == ["eta", "level"]
    assert level_coords["level"].levtype == "ml"
    assert level_coords["level"].hybrid is not None
    assert level_coords["level"].hybrid.name == "eta"
    assert level_coords["level"].is_dim
    assert level_coords["eta"].levtype == "ml"
    assert level_coords["eta"].hybrid is None
    assert not level_coords["eta"].is_dim

    _check_parametric(fl, l137, range(1, N + 1))


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_level_coordinates_scalar(l137, mode, tmp_path, caplog):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    # a single model level: both the model level number and the decoded eta are scalar coordinates
    ds = _l137_dataset(l137).sel(level=137)
    assert ds["level"].ndim == 0
    assert ds["eta"].ndim == 0

    with caplog.at_level(logging.DEBUG), warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        fl = _read(ds, mode, tmp_path)
        fields = list(fl)

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    # the model level number and the level type come from the hybrid coordinate; one level
    # cannot rebuild the A/B of the whole model
    t = [f for f in fields if f.get("parameter.variable") == "t"]
    assert len(t) == 2
    for f in t:
        assert f.vertical.level() == 137
        assert isinstance(f.vertical.level(), int)
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None

    # the surface pressure is a coordinate, not a field
    assert fl.unique("parameter.variable") == {"parameter.variable": ("t",)}

    # both scalar coordinates are level coordinates of the variable, the decoded eta is attached to one of them
    var = [v for v in fl.variables if v.name == "t"][0]
    level_coords = {c.name: c for c in var.coordinates if isinstance(c, LevelCoordinate)}
    assert sorted(level_coords) == ["eta", "level"]
    for c in level_coords.values():
        assert c.levtype == "ml"
        assert not c.is_dim

    hybrids = [c.hybrid for c in level_coords.values() if c.hybrid is not None]
    assert len(hybrids) == 1
    assert hybrids[0].name == "eta"


def test_netcdf_hybrid_level_coordinates_without_standard_name(l137):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    with pytest.warns(UserWarning, match="'level' is treated as model levels"):
        fl = from_object(_l137_dataset_level_without_standard_name(l137)).to_fieldlist()
    t = [v for v in fl.variables if v.name == "t"][0]

    # the integer dimension coordinate is the level coordinate, the decoded eta is attached to it
    level_coords = {c.name: c for c in t.coordinates if isinstance(c, LevelCoordinate)}
    assert sorted(level_coords) == ["eta", "level"]
    assert level_coords["level"].levtype == "ml"
    assert level_coords["level"].hybrid is not None
    assert level_coords["level"].hybrid.name == "eta"
    assert level_coords["level"].is_dim
    assert level_coords["eta"].levtype == "ml"
    assert level_coords["eta"].hybrid is None
    assert not level_coords["eta"].is_dim

    _check_parametric(fl, l137, range(1, N + 1))


# half level coefficients of the small complete model (3 levels) of the dataset below
AUX_A = np.array([100.0, 5000.0, 3000.0, 0.0])
AUX_B = np.array([0.0, 0.2, 0.6, 1.0])


def _aux_eta_level_dataset(level_name="level"):
    """Dataset with an integer dimension ``level`` without attributes and an auxiliary ``eta(level)``.

    The values of ``level`` (10, 20, 30) are not model level numbers. ``eta`` is the CF hybrid sigma
    pressure coordinate of the complete 3-level model given by ``AUX_A`` and ``AUX_B``, with ``p0``.
    The level dimension is called ``level_name``.
    """
    ap_bnds = np.stack([AUX_A[:-1], AUX_A[1:]], axis=1)
    b_bnds = np.stack([AUX_B[:-1], AUX_B[1:]], axis=1)
    ap = ap_bnds.mean(axis=1)
    b = b_bnds.mean(axis=1)
    p0 = 100000.0

    ds = xr.Dataset(
        {
            "t": (
                ("level", "lat", "lon"),
                np.full((3, 2, 3), 280.0),
                {"standard_name": "air_temperature", "units": "K"},
            ),
            "ps": (("lat", "lon"), np.full((2, 3), p0), {"standard_name": "surface_air_pressure", "units": "Pa"}),
            "ap": (("level",), ap, {"long_name": "vertical coordinate formula term: ap(k)", "units": "Pa"}),
            "b": (("level",), b, {"long_name": "vertical coordinate formula term: b(k)", "units": "1"}),
            "ap_bnds": (("level", "bnds"), ap_bnds, {"units": "Pa"}),
            "b_bnds": (("level", "bnds"), b_bnds, {"units": "1"}),
            "p0": ((), p0, {"units": "Pa"}),
            "eta_bnds": (
                ("level", "bnds"),
                ap_bnds / p0 + b_bnds,
                {"formula_terms": "ap: ap_bnds b: b_bnds ps: ps p0: p0"},
            ),
        },
        coords={
            "level": ("level", np.array([10, 20, 30], dtype="int32")),  # no attributes at all
            "eta": (
                ("level",),
                ap / p0 + b,
                {
                    "standard_name": HYBRID,
                    "long_name": "hybrid level",
                    "units": "1",
                    "positive": "down",
                    "formula_terms": "ap: ap b: b ps: ps p0: p0",
                    "bounds": "eta_bnds",
                },
            ),
            "lat": ("lat", [10.0, 0.0], {"standard_name": "latitude", "units": "degrees_north"}),
            "lon": ("lon", [0.0, 10.0, 20.0], {"standard_name": "longitude", "units": "degrees_east"}),
        },
    )
    for v in ds.variables.values():
        v.encoding["_FillValue"] = None
    if level_name != "level":
        ds = ds.rename({"level": level_name})
    return ds


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_aux_eta_level_without_attributes(mode, tmp_path):
    # This is the layout of the PR review issue 1: the integer dimension coordinate `level` has no
    # attributes and the hybrid coordinate is the auxiliary `eta(level)`. The raw values of `level` are
    # not model level numbers: they must not become the levels, and `level` must not be taken for a
    # pressure coordinate.
    ds = _aux_eta_level_dataset()
    assert ds["level"].attrs == {}
    assert ds["level"].values.tolist() == [10, 20, 30]
    assert ds["eta"].dims == ("level",)

    match = (
        r"vertical coordinate 'level' has the type 'pl'.*auxiliary coordinate 'eta'.*"
        r"'level' is treated as model levels \('ml'\)"
    )
    with pytest.warns(UserWarning, match=match) as record:
        fl = _read(ds, mode, tmp_path)
        t = [f for f in fl if f.get("parameter.variable") == "t"]

    messages = [str(w.message) for w in record if "is treated as model levels" in str(w.message)]
    assert len(messages) == 1

    # the level type comes from the name of the coordinate, so that the earthkit attribute levtype works
    assert "Set the earthkit attribute levtype='ml' on 'level' to silence this warning" in messages[0]
    assert "standard_name='model_level_number' if its values are the model level numbers" in messages[0]

    # the levels are the model level numbers decoded from `eta`, not the values of `level`
    assert len(t) == 3
    assert [f.vertical.level() for f in t] == [1, 2, 3]
    assert all(isinstance(f.vertical.level(), int) for f in t)

    for f in t:
        assert f.vertical.level_type() == "hybrid"
        assert isinstance(f.vertical, ParametricVertical)
        assert f.vertical.number_of_levels() == 3
        cA, cB = f.vertical.coefficients()
        np.testing.assert_array_equal(cA, AUX_A)
        np.testing.assert_array_equal(cB, AUX_B)


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize(
    "attrs,levels",
    [
        ({"levtype": "ml"}, [1, 2, 3]),  # the levels are still decoded from eta
        ({"standard_name": "model_level_number"}, [10, 20, 30]),  # the values are the model level numbers
    ],
)
def test_netcdf_hybrid_aux_eta_level_warning_hints(mode, attrs, levels, tmp_path):
    # both ways given in the warning silence it
    ds = _aux_eta_level_dataset()
    ds["level"].attrs.update(attrs)

    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        fl = _read(ds, mode, tmp_path)
        t = [f for f in fl if f.get("parameter.variable") == "t"]

    assert [f.vertical.level() for f in t] == levels
    assert {f.vertical.level_type() for f in t} == {"hybrid"}


def _aux_eta_levels_and_warnings(fl_factory):
    """Levels of ``t`` and messages of the warning about the level type, of the fieldlist of ``fl_factory``."""
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        t = [f for f in fl_factory() if f.get("parameter.variable") == "t"]

    messages = [
        str(w.message)
        for w in record
        if issubclass(w.category, UserWarning) and "is treated as model levels" in str(w.message)
    ]
    return [f.vertical.level() for f in t], messages


@pytest.mark.parametrize("mode", ["nc", "xr"])
@pytest.mark.parametrize(
    "name,attrs",
    [
        ("level", {"long_name": "pressure", "units": "hPa"}),
        ("plev", {"standard_name": "air_pressure", "units": "hPa"}),
    ],
)
def test_netcdf_hybrid_aux_eta_level_warning_pressure_metadata(mode, name, attrs, tmp_path):
    # the pressure metadata give the type 'pl', which comes before the levtype attribute: it cannot be
    # suggested, the metadata have to be corrected
    ds = _aux_eta_level_dataset(level_name=name)
    ds[name].attrs.update(attrs)

    def read(tag):
        d = tmp_path / tag
        d.mkdir()
        return _aux_eta_levels_and_warnings(lambda: _read(ds, mode, d))

    levels, messages = read("metadata")
    assert levels == [1, 2, 3]
    assert len(messages) == 1
    assert f"The vertical coordinate '{name}' has the type 'pl'" in messages[0]
    assert f"Correct the metadata that gives '{name}' the type 'pl' to silence this warning" in messages[0]
    assert "standard_name='model_level_number' if its values are the model level numbers" in messages[0]
    assert "levtype" not in messages[0]

    # the levtype attribute indeed does not change the type
    ds[name].attrs["levtype"] = "ml"
    levels, messages = read("levtype")
    assert levels == [1, 2, 3]
    assert len(messages) == 1

    # the standard name does, the values of the coordinate are then the model level numbers
    ds[name].attrs["standard_name"] = "model_level_number"
    levels, messages = read("standard_name")
    assert levels == [10, 20, 30]
    assert messages == []


def test_netcdf_hybrid_aux_eta_level_warning_flavour():
    # with a flavour all the level coordinates have the level type of the flavour: neither the levtype
    # attribute nor the standard name change it. A rule without constraint on the name matches both `level`
    # and `eta`
    def flavour(levtype):
        return {
            "rules": {"latitude": {"name": "lat"}, "longitude": {"name": "lon"}, "level": {"name": None}},
            "levtype": levtype,
        }

    ds = _aux_eta_level_dataset()
    ds["level"].attrs.update({"levtype": "ml", "standard_name": "model_level_number"})

    _, messages = _aux_eta_levels_and_warnings(lambda: from_object(ds).to_fieldlist(flavour=flavour("pl")))
    assert len(messages) == 1
    assert "The vertical coordinate 'level' has the type 'pl'" in messages[0]
    assert "Set the 'levtype' of the flavour to 'ml' to silence this warning." in messages[0]
    assert "model_level_number" not in messages[0]
    assert "attribute" not in messages[0]

    # the levtype of the flavour does
    ds = _aux_eta_level_dataset()
    levels, messages = _aux_eta_levels_and_warnings(lambda: from_object(ds).to_fieldlist(flavour=flavour("ml")))
    assert levels == [1, 2, 3]
    assert messages == []


def _positive_dataset(l137, positive):
    """Dataset of the full L137 model stored as a positive "up" model (level 1 at the surface)."""
    A, B = l137
    model = CLS.from_half_levels(A[::-1], B[::-1], positive="up")
    ds = model.encode()
    ds = ds.assign_coords(latitude=LAT, longitude=LON)
    ds["t"] = (("level", "latitude", "longitude"), _data(N, 3, 4))
    ds["eta"].attrs["positive"] = positive
    return ds


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_shared_coefficients_read_only(l137, mode, tmp_path):
    A, B = l137
    fl = _read(_l137_dataset(l137), mode, tmp_path)
    fields = list(fl)
    assert len(fields) == 2 * N

    cA, cB = fields[0].vertical.coefficients()

    # all the fields share the same arrays, which cannot be changed
    for f in fields:
        a, b = f.vertical.coefficients()
        assert a is cA
        assert b is cB

    for arr in (cA, cB):
        assert not arr.flags.writeable
        with pytest.raises(ValueError, match="read-only"):
            arr[1] = 99.0

    with pytest.raises(ValueError, match="read-only"):
        fields[3].vertical.coefficients()[0][1] = 99.0

    # the other fields (and the GRIB coefficients) are not affected
    for f in fields[::31]:
        a, b = f.vertical.coefficients()
        np.testing.assert_array_equal(a, A)
        np.testing.assert_array_equal(b, B)

    # the shared arrays are not the arrays owned by the model
    assert cA.dtype == np.float64
    assert not np.shares_memory(cA, A)


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_read_only_coefficients_usable(l137, mode, tmp_path):
    import pickle

    A, B = l137
    fl = _read(_l137_dataset(l137), mode, tmp_path)
    f = fl.sel({"vertical.level": 10})[0]
    v = f.vertical
    cA, cB = v.coefficients()
    assert not cA.flags.writeable

    # set, with and without changing the coefficients
    v2 = v.set(level=11)
    assert isinstance(v2, ParametricVertical)
    assert v2.level() == 11
    assert v2.coefficients()[0] is cA
    assert v2.coefficients()[1] is cB

    v3 = v.set(coefficients=(A * 2, B))
    np.testing.assert_array_equal(v3.coefficients()[0], A * 2)
    np.testing.assert_array_equal(cA, A)

    # to_dict
    d = v.to_dict()
    assert d["level"] == 10
    assert d["level_type"] == "hybrid"
    assert d["number_of_levels"] == N

    # pickle
    v4 = pickle.loads(pickle.dumps(v))
    assert isinstance(v4, ParametricVertical)
    assert v4.level() == 10
    assert v4.number_of_levels() == N
    np.testing.assert_array_equal(v4.coefficients()[0], A)
    np.testing.assert_array_equal(v4.coefficients()[1], B)

    # writing a GRIB field with the vertical to GRIB (concatenates the coefficients, no in-place write)
    r = from_source("file", earthkit_test_data_file("ml_data.grib")).to_fieldlist()[0]
    path = str(tmp_path / "out.grib")
    r.set(vertical=v).to_target("file", path)
    w = from_source("file", path).to_fieldlist()[0]
    assert w.vertical.number_of_levels() == N
    np.testing.assert_array_equal(w.vertical.coefficients()[0], A)
    np.testing.assert_array_equal(w.vertical.coefficients()[1], B)
    assert not cA.flags.writeable


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_positive_up(l137, mode, tmp_path, caplog):
    ds = _positive_dataset(l137, "up")
    assert ds["eta"].attrs["positive"] == "up"

    with caplog.at_level(logging.DEBUG):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl)

    # positive up is valid CF, so there is no warning (the coefficients are just not rebuilt)
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    assert len(fields) == N
    assert [f.vertical.level() for f in fields] == list(range(1, N + 1))
    for f in fields:
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None


@pytest.mark.parametrize("mode", ["nc", "xr"])
def test_netcdf_hybrid_positive_invalid(l137, mode, tmp_path, caplog):
    ds = _positive_dataset(l137, "sideways")

    with caplog.at_level(logging.WARNING):
        fl = _read(ds, mode, tmp_path)
        fields = list(fl)

    records = [r for r in caplog.records if r.levelno == logging.WARNING and "hybrid level coordinate" in r.message]
    assert len(records) == 1
    assert "sideways" in records[0].message

    # today's vertical: the coordinate value, no coefficients
    assert len(fields) == N
    assert [f.vertical.level() for f in fields] == list(range(1, N + 1))
    for f in fields:
        assert f.vertical.level_type() == "hybrid"
        assert type(f.vertical) is Vertical
        assert f.vertical.coefficients() is None
