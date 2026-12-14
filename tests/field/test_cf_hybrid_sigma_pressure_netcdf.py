#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import warnings

import numpy as np
import pytest
import xarray as xr

import earthkit.data.field.cf  # noqa: F401
from earthkit.data import from_source
from earthkit.data.field.cf import AtmosphereHybridSigmaPressureCoordinate, decode_parametric_vertical
from earthkit.data.field.cf.hybrid_sigma_pressure import _as_levels
from earthkit.data.utils.testing import earthkit_test_data_file

HYBRID = "atmosphere_hybrid_sigma_pressure_coordinate"
CLS = AtmosphereHybridSigmaPressureCoordinate


@pytest.fixture(scope="module")
def l137():
    ds = from_source("file", earthkit_test_data_file("ml_data.grib")).to_fieldlist()
    A, B = ds[0].vertical.coefficients()
    return np.asarray(A), np.asarray(B)


@pytest.fixture(scope="module")
def full_model(l137):
    return CLS.from_half_levels(*l137, ps_name="sp")


def _assert_same(a, b, with_bounds=True):
    np.testing.assert_array_equal(a.ap, b.ap)
    np.testing.assert_array_equal(a.b, b.b)
    if with_bounds:
        np.testing.assert_array_equal(a.ap_bnds, b.ap_bnds)
        np.testing.assert_array_equal(a.b_bnds, b.b_bnds)
    else:
        assert b.ap_bnds is None
        assert b.b_bnds is None
    if a.levels is None:
        assert b.levels is None
    else:
        np.testing.assert_array_equal(a.levels, b.levels)
    assert a.ps_name == b.ps_name
    assert a.p0 == b.p0
    assert a.positive == b.positive


# ---------------------------------------------------------------------------
# encoding
# ---------------------------------------------------------------------------


def test_cf_hybrid_encode_layout(full_model):
    ds = full_model.encode()

    assert set(ds.variables) == {"level", "eta", "ap", "b", "ap_bnds", "b_bnds", "eta_bnds", "p0"}
    assert set(ds.coords) == {"level", "eta"}

    # integer model level numbers as dimension coordinate with exactly these attributes
    level = ds["level"]
    assert level.dims == ("level",)
    assert level.dtype == np.int64
    np.testing.assert_array_equal(level.values, np.arange(1, 138))
    assert level.attrs == {
        "standard_name": "model_level_number",
        "long_name": "model level number",
        "units": "1",
        "positive": "down",
    }
    assert "level" in ds.indexes

    # the parametric coordinate is an auxiliary coordinate
    eta = ds["eta"]
    assert eta.dims == ("level",)
    assert eta.dtype == np.float64
    assert "eta" not in ds.indexes
    np.testing.assert_array_equal(eta.values, full_model.ap / full_model.p0 + full_model.b)
    assert eta.attrs == {
        "standard_name": HYBRID,
        "long_name": "hybrid level",
        "units": "1",
        "positive": "down",
        "axis": "Z",
        "computed_standard_name": "air_pressure",
        "formula_terms": "ap: ap b: b ps: sp p0: p0",
        "bounds": "eta_bnds",
    }

    assert ds["p0"].dims == ()
    assert ds["p0"].values == 101325.0
    assert ds["p0"].attrs == {
        "units": "Pa",
        "standard_name": "reference_air_pressure_for_atmosphere_vertical_coordinate",
        "long_name": "vertical coordinate formula term: reference pressure",
    }

    assert ds["ap"].dims == ("level",)
    assert ds["ap"].attrs["units"] == "Pa"
    assert "ap" in ds["ap"].attrs["long_name"]
    assert ds["b"].dims == ("level",)
    assert ds["b"].attrs["units"] == "1"

    for v in ("ap_bnds", "b_bnds", "eta_bnds"):
        assert ds[v].dims == ("level", "bnds")
        assert ds[v].shape == (137, 2)
    assert ds["ap_bnds"].attrs["units"] == "Pa"
    assert ds["b_bnds"].attrs["units"] == "1"
    assert ds["eta_bnds"].attrs == {"formula_terms": "ap: ap_bnds b: b_bnds ps: sp p0: p0"}
    np.testing.assert_array_equal(ds["eta_bnds"].values, full_model.ap_bnds / full_model.p0 + full_model.b_bnds)

    # no bounds, formula terms or axis on the level coordinate, no level_bnds
    assert "level_bnds" not in ds.variables
    for key in ("bounds", "formula_terms", "axis", "computed_standard_name"):
        assert key not in ds["level"].attrs

    # ps is never written
    assert "sp" not in ds.variables


def test_cf_hybrid_encode_default_p0(l137):
    # the object created from the half levels writes 101325 Pa
    assert CLS.from_half_levels(*l137).encode()["p0"].values == 101325.0

    # the constructor default is kept
    m = CLS([1000.0, 2000.0], [0.1, 0.2], levels=[1, 2])
    ds = m.encode()
    assert ds["p0"].values == 100000.0
    np.testing.assert_allclose(ds["eta"].values, [0.11, 0.22])

    # and an explicit one
    ds = CLS.from_half_levels(*l137, p0=80000.0).encode()
    assert ds["p0"].values == 80000.0


def test_cf_hybrid_encode_names(full_model):
    ds = full_model.encode(
        level_dim="lev",
        names={
            "ap": "hyai",
            "b": "hybi",
            "ap_bnds": "hyai_bnds",
            "b_bnds": "hybi_bnds",
            "ps": "PS",
            "p0": "P0",
            "eta": "ETA",
            "eta_bnds": "lev_b",
            "bnds": "nv",
        },
    )
    assert set(ds.variables) == {"lev", "ETA", "hyai", "hybi", "hyai_bnds", "hybi_bnds", "lev_b", "P0"}
    assert ds["lev"].attrs["standard_name"] == "model_level_number"
    assert ds["ETA"].attrs["formula_terms"] == "ap: hyai b: hybi ps: PS p0: P0"
    assert ds["ETA"].attrs["bounds"] == "lev_b"
    assert ds["lev_b"].attrs["formula_terms"] == "ap: hyai_bnds b: hybi_bnds ps: PS p0: P0"
    assert ds["lev_b"].dims == ("lev", "nv")

    d = CLS.from_xarray(ds, "ETA")
    assert d.ps_name == "PS"
    assert d.p0 == full_model.p0
    np.testing.assert_array_equal(d.ap, full_model.ap)
    np.testing.assert_array_equal(d.b, full_model.b)
    np.testing.assert_array_equal(d.ap_bnds, full_model.ap_bnds)
    np.testing.assert_array_equal(d.levels, full_model.levels)


def test_cf_hybrid_encode_default_ps_name():
    m = CLS([1.0, 2.0], [0.5, 0.6], levels=[1, 2])
    assert m.encode()["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert m.encode(names={"ps": "lnsp"})["eta"].attrs["formula_terms"] == "ap: ap b: b ps: lnsp p0: p0"


def test_cf_hybrid_encode_invalid():
    m = CLS([1000.0, 2000.0], [0.5, 0.6], levels=[1, 2])
    with pytest.raises(TypeError):
        m.encode(coord_values="dimensionless")
    with pytest.raises(ValueError):
        m.encode(names={"xx": "a"})
    # the former names
    with pytest.raises(ValueError):
        m.encode(names={"level_bnds": "a"})
    with pytest.raises(ValueError):
        m.encode(names={"level_number": "a"})
    with pytest.raises(ValueError):
        m.encode(names={"ap": "b"})
    with pytest.raises(ValueError):
        m.encode(names={"ap": ""})
    with pytest.raises(ValueError):
        m.encode(level_dim="")

    # unknown levels
    m = CLS([1000.0, 2000.0], [0.5, 0.6])
    with pytest.raises(ValueError, match="unknown"):
        m.encode()

    # eta is not required to be monotonic
    m = CLS([1000.0, 2000.0, 1000.0], [0.5, 0.6, 0.5], levels=[1, 2, 3])
    ds = m.encode()
    np.testing.assert_array_equal(ds["eta"].values, m.ap / m.p0 + m.b)

    # no valid p0
    m = CLS([1000.0, 2000.0], [0.5, 0.6], levels=[1, 2], p0=0.0)
    with pytest.raises(ValueError, match="p0"):
        m.encode()


def test_cf_hybrid_encode_name_collisions():
    m = CLS([1000.0, 2000.0], [0.5, 0.6], ap_bnds=[[0, 1], [1, 2]], b_bnds=[[0, 1]] * 2, levels=[1, 2])

    # the ps name is only referred to but must not be the name of a written variable
    for name in ("ap", "b", "level", "ap_bnds", "b_bnds", "eta", "eta_bnds", "bnds", "p0"):
        with pytest.raises(ValueError):
            m.encode(names={"ps": name})

    # the same for the p0 name
    for name in ("ap", "b", "level", "ap_bnds", "b_bnds", "eta", "eta_bnds", "bnds", "ps"):
        with pytest.raises(ValueError):
            m.encode(names={"p0": name})

    # the same for the eta names
    for name in ("ap", "b", "level", "ap_bnds", "b_bnds", "eta_bnds", "bnds", "ps", "p0"):
        with pytest.raises(ValueError):
            m.encode(names={"eta": name})
    for name in ("ap", "b", "level", "ap_bnds", "b_bnds", "eta", "bnds", "ps", "p0"):
        with pytest.raises(ValueError):
            m.encode(names={"eta_bnds": name})

    # the level dim is the eta name
    with pytest.raises(ValueError):
        m.encode(level_dim="eta")

    # names that are not written do not collide
    m.encode(names={"ps": "model_level_number"})
    m_no_bnds = CLS([1000.0, 2000.0], [0.5, 0.6], levels=[1, 2])
    m_no_bnds.encode(names={"eta_bnds": "ap", "bnds": "ap", "ap_bnds": "b"})


def test_cf_hybrid_encode_no_bounds_model():
    m = CLS([1000.0, 2000.0], [0.1, 0.2], levels=[1, 2])
    ds = m.encode()
    assert "bounds" not in ds["eta"].attrs
    assert set(ds.variables) == {"level", "eta", "ap", "b", "p0"}


def _no_ps_model(**kwargs):
    return CLS([1000.0, 2000.0], [0.5, 0.6], ap_bnds=[[0, 1], [1, 2]], b_bnds=[[0, 1]] * 2, levels=[1, 2], **kwargs)


_NO_PS_WARNING = "surface pressure variable is unknown.*'ps' term is omitted.*names=.*None"


def test_cf_hybrid_encode_no_ps_name():
    # no ps term is written without a ps name, with a warning as an omitted term is zero in CF
    m = _no_ps_model(ps_name=None)
    with pytest.warns(UserWarning, match=_NO_PS_WARNING) as record:
        ds = m.encode()
    assert len(record) == 1
    # the warning points at the caller
    assert record[0].filename == __file__
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds p0: p0"
    assert CLS.from_xarray(ds, "eta").ps_name is None

    # the dataset is the same as with the explicit opt-out
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert m.encode(names={"ps": None}).identical(ds)

    # also when other names are given
    with pytest.warns(UserWarning, match=_NO_PS_WARNING):
        ds = m.encode(level_dim="lev", names={"eta": "z", "eta_bnds": "z_bnds"})
    assert ds["z"].attrs["formula_terms"] == "ap: ap b: b p0: p0"


def test_cf_hybrid_encode_no_ps_name_opt_out():
    # names={"ps": None} is the explicit choice to omit the ps term, without warning
    for ps_name in (None, "sp"):
        m = _no_ps_model(ps_name=ps_name)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            ds = m.encode(names={"ps": None})
        assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b p0: p0"
        assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds p0: p0"
        assert CLS.from_xarray(ds, "eta").ps_name is None


def test_cf_hybrid_encode_ps_name_no_warning():
    # a known ps name, from the object or given when encoding, does not warn
    with warnings.catch_warnings():
        warnings.simplefilter("error")

        # the default name
        ds = _no_ps_model().encode()
        assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"

        # the name of the object
        ds = _no_ps_model(ps_name="sp").encode()
        assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: sp p0: p0"
        assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: sp p0: p0"

        # the ps name given when encoding, whatever the one of the object
        for ps_name in (None, "sp"):
            ds = _no_ps_model(ps_name=ps_name).encode(names={"ps": "lnsp"})
            assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: lnsp p0: p0"
            assert "lnsp" not in ds.variables


def test_cf_hybrid_encode_no_ps_name_no_warning_on_error():
    # an encoding that fails does not warn
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="distinct"):
            _no_ps_model(ps_name=None).encode(names={"ap": "b"})
        with pytest.raises(ValueError, match="unknown"):
            CLS([1000.0, 2000.0], [0.5, 0.6], ps_name=None).encode()


# ---------------------------------------------------------------------------
# round trips
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("with_bounds", [True, False])
@pytest.mark.parametrize("to_file", [False, True])
def test_cf_hybrid_roundtrip_full(full_model, l137, with_bounds, to_file, tmp_path):
    A, B = l137
    model = full_model
    if not with_bounds:
        model = CLS(full_model.ap, full_model.b, levels=full_model.levels, p0=full_model.p0, ps_name="sp")
    ds = model.encode()

    if to_file:
        path = tmp_path / "hybrid.nc"
        ds.to_netcdf(path)
        ds = xr.open_dataset(path)
        assert ds["level"].dtype.kind == "i"

    for d in (CLS.from_xarray(ds, "eta"), decode_parametric_vertical(ds), decode_parametric_vertical(ds, "eta")):
        _assert_same(model, d, with_bounds=with_bounds)
        assert d.p0 == 101325.0
        assert d.positive == "down"
        np.testing.assert_array_equal(d.levels, np.arange(1, 138))

        if with_bounds:
            A2, B2 = d.half_level_coefficients()
            np.testing.assert_array_equal(A2, A)
            np.testing.assert_array_equal(B2, B)
        else:
            with pytest.raises(ValueError, match="no bounds"):
                d.half_level_coefficients()
            # the full level coefficients are decoded without the bounds
            np.testing.assert_array_equal(d.ap + d.b * 100000.0, full_model.ap + full_model.b * 100000.0)

    if to_file:
        ds.close()


@pytest.mark.parametrize("p0", [101325.0, 100000.0, 80000.0])
@pytest.mark.parametrize("to_file", [False, True])
def test_cf_hybrid_roundtrip_p0(l137, p0, to_file, tmp_path):
    # a p0 other than the default is written and restored
    m = CLS.from_half_levels(*l137, p0=p0)
    ds = m.encode()
    assert ds["p0"].values == p0
    np.testing.assert_array_equal(ds["eta"].values, m.ap / p0 + m.b)

    if to_file:
        ds.to_netcdf(tmp_path / "p0.nc")
        ds = xr.open_dataset(tmp_path / "p0.nc")

    d = CLS.from_xarray(ds, "eta")
    assert d.p0 == p0
    _assert_same(m, d)
    # the decoded coefficients and p0 give the dimensionless values and bounds of the dataset
    np.testing.assert_array_equal(d.ap / d.p0 + d.b, ds["eta"].values)
    np.testing.assert_array_equal(d.ap_bnds / d.p0 + d.b_bnds, ds["eta_bnds"].values)

    if to_file:
        ds.close()


def test_cf_hybrid_roundtrip_p0_small():
    m = CLS([1000.0, 2000.0], [0.1, 0.2], levels=[1, 2], p0=80000.0)
    ds = m.encode()
    np.testing.assert_allclose(ds["eta"].values, [0.1125, 0.225])
    d = CLS.from_xarray(ds, "eta")
    assert d.p0 == 80000.0
    np.testing.assert_array_equal(d.ap / d.p0 + d.b, ds["eta"].values)


def test_cf_hybrid_decode_without_p0_term_default():
    # a dataset without p0 term is decoded with the default of the ap form
    m = CLS([1000.0, 2000.0], [0.1, 0.2], levels=[1, 2], p0=80000.0)
    ds = m.encode().drop_vars("p0")
    ds["eta"].attrs["formula_terms"] = "ap: ap b: b ps: ps"
    d = CLS.from_xarray(ds, "eta")
    np.testing.assert_array_equal(d.ap, m.ap)
    assert d.p0 == 100000.0
    np.testing.assert_array_equal(d.levels, [1, 2])


def test_cf_hybrid_roundtrip_level_subset(l137, tmp_path):
    A, B = l137
    m = CLS.from_half_levels(A, B, levels=[137, 1, 50])

    ds = m.encode()
    np.testing.assert_array_equal(ds["level"].values, [1, 50, 137])
    np.testing.assert_array_equal(ds["ap"].values, m.ap[[1, 2, 0]])
    np.testing.assert_array_equal(ds["b"].values, m.b[[1, 2, 0]])
    np.testing.assert_array_equal(ds["ap_bnds"].values, m.ap_bnds[[1, 2, 0]])
    np.testing.assert_array_equal(ds["eta"].values, (m.ap / m.p0 + m.b)[[1, 2, 0]])

    ds.to_netcdf(tmp_path / "subset.nc")
    with xr.open_dataset(tmp_path / "subset.nc") as ds2:
        d = CLS.from_xarray(ds2, "eta")

    np.testing.assert_array_equal(d.levels, [1, 50, 137])
    np.testing.assert_array_equal(d.ap, m.ap[[1, 2, 0]])
    np.testing.assert_array_equal(d.b, m.b[[1, 2, 0]])
    np.testing.assert_array_equal(d.ap_bnds, m.ap_bnds[[1, 2, 0]])
    ps = np.array([100000.0, 95000.0])
    np.testing.assert_array_equal(d.ap[:, None] + d.b[:, None] * ps, (m.ap[:, None] + m.b[:, None] * ps)[[1, 2, 0]])
    with pytest.raises(ValueError, match="levels must be exactly"):
        d.half_level_coefficients()


def test_cf_hybrid_roundtrip_unknown_levels():
    # the level numbers are lost: they are not known after decoding
    m = CLS(
        [1000.0, 2000.0, 500.0],
        [0.5, 0.6, 0.7],
        ap_bnds=[[0, 1], [1, 2], [2, 3]],
        b_bnds=[[0, 1]] * 3,
        levels=[1, 2, 3],
    )
    ds = m.encode()
    ds["level"].attrs.clear()
    d = CLS.from_xarray(ds, "eta")
    assert d.levels is None
    np.testing.assert_array_equal(d.ap, m.ap)
    np.testing.assert_array_equal(d.b, m.b)
    np.testing.assert_array_equal(d.ap_bnds, m.ap_bnds)


def test_cf_hybrid_decode_levels_from_dim_coord(full_model):
    # the levels come from the variable with the model_level_number standard name, i.e. the dim coord
    ds = full_model.encode()
    ds = ds.assign_coords(level=("level", np.arange(101, 238), ds["level"].attrs))
    np.testing.assert_array_equal(CLS.from_xarray(ds, "eta").levels, np.arange(101, 238))


def test_cf_hybrid_decode_parametric_vertical(full_model, tmp_path):
    ds = full_model.encode()
    d = decode_parametric_vertical(ds)
    assert isinstance(d, CLS)
    _assert_same(full_model, d)

    ds.to_netcdf(tmp_path / "hybrid.nc")
    with xr.open_dataset(tmp_path / "hybrid.nc") as ds2:
        _assert_same(full_model, decode_parametric_vertical(ds2))
        _assert_same(full_model, decode_parametric_vertical(ds2, "eta"))

    # neither the level dim coord nor the bounds are a parametric coordinate
    with pytest.raises(ValueError):
        decode_parametric_vertical(ds, "level")
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "level")


@pytest.mark.parametrize("p0", [101325.0, 100000.0, 80000.0])
def test_cf_hybrid_decode_coords_all(l137, p0, tmp_path):
    # decode_coords="all" moves formula_terms and bounds from attrs to encoding
    A, B = l137
    m = CLS.from_half_levels(A, B, ps_name="sp", p0=p0)
    encoded = m.encode()
    # xarray only moves the attributes when all the variables of the formula terms are in the dataset
    encoded["sp"] = (("lat",), np.array([100000.0, 95000.0]), {"units": "Pa"})
    path = tmp_path / "coords_all.nc"
    encoded.to_netcdf(path)

    with xr.open_dataset(path, decode_coords="all") as ds1:
        datasets = {"open_dataset": ds1}
        with xr.open_dataset(path, decode_cf=False) as raw:
            datasets["decode_cf"] = xr.decode_cf(raw.load(), decode_coords="all")

        for name, ds in datasets.items():
            assert "formula_terms" not in ds["eta"].attrs, name
            assert "formula_terms" in ds["eta"].encoding, name

            for d in (
                CLS.from_xarray(ds, "eta"),
                decode_parametric_vertical(ds),
                decode_parametric_vertical(ds, "eta"),
            ):
                _assert_same(m, d)
                assert d.p0 == p0
                A2, B2 = d.half_level_coefficients()
                np.testing.assert_array_equal(A2, A)
                np.testing.assert_array_equal(B2, B)
                np.testing.assert_array_equal(d.ap / d.p0 + d.b, ds["eta"].values)
                np.testing.assert_array_equal(d.ap_bnds / d.p0 + d.b_bnds, ds["eta_bnds"].values)


def test_cf_hybrid_decode_formula_terms_in_encoding():
    # attributes only in encoding, for the coordinate and the bounds variable
    ds = _cmip6_dataset()
    for name in ("lev", "lev_bnds"):
        for key in ("formula_terms", "bounds"):
            if key in ds[name].attrs:
                ds[name].encoding[key] = ds[name].attrs.pop(key)

    d = decode_parametric_vertical(ds)
    expected = CLS.from_xarray(_cmip6_dataset(), "lev")
    _assert_same(expected, d)


# ---------------------------------------------------------------------------
# hand-built datasets
# ---------------------------------------------------------------------------


def _cmip6_dataset():
    # a complete model: zero pressure top (ap=0, b=0) and surface (ap=0, b=1)
    ap_bnds = np.array([[0.0, 1000.0], [1000.0, 3000.0], [3000.0, 0.0]])
    b_bnds = np.array([[0.0, 0.0], [0.0, 0.2], [0.2, 1.0]])
    ap = ap_bnds.mean(axis=1)
    b = b_bnds.mean(axis=1)
    lev = ap / 100000.0 + b
    lev_bnds = ap_bnds / 100000.0 + b_bnds
    return xr.Dataset(
        data_vars={
            "ap": ("lev", ap, {"long_name": "vertical coordinate formula term: ap(k)", "units": "Pa"}),
            "b": ("lev", b, {"long_name": "vertical coordinate formula term: b(k)"}),
            "ap_bnds": (("lev", "bnds"), ap_bnds, {"units": "Pa"}),
            "b_bnds": (("lev", "bnds"), b_bnds),
            "lev_bnds": (("lev", "bnds"), lev_bnds, {"formula_terms": "ap: ap_bnds b: b_bnds ps: ps"}),
            "ps": (("time", "lat", "lon"), np.full((2, 2, 3), 100000.0), {"units": "Pa"}),
        },
        coords={
            "lev": (
                "lev",
                lev,
                {
                    "standard_name": HYBRID,
                    "long_name": "hybrid sigma pressure coordinate",
                    "units": "1",
                    "axis": "Z",
                    "positive": "down",
                    "bounds": "lev_bnds",
                    "formula_terms": "ap: ap b: b ps: ps",
                },
            ),
            "time": ("time", [0, 1]),
            "lat": ("lat", [0.0, 1.0]),
            "lon": ("lon", [0.0, 1.0, 2.0]),
        },
    )


def test_cf_hybrid_decode_cmip6():
    ds = _cmip6_dataset()
    d = decode_parametric_vertical(ds)

    assert d.levels is None
    assert d.ps_name == "ps"
    assert d.p0 == 100000.0
    np.testing.assert_array_equal(d.ap, ds["ap"].values)
    np.testing.assert_array_equal(d.b, ds["b"].values)
    np.testing.assert_array_equal(d.ap_bnds, ds["ap_bnds"].values)
    np.testing.assert_array_equal(d.b_bnds, ds["b_bnds"].values)

    # the decoded coefficients and the default p0 give the values of the coordinate and of its bounds
    np.testing.assert_allclose(d.ap / d.p0 + d.b, ds["lev"].values)
    np.testing.assert_allclose(d.ap_bnds / d.p0 + d.b_bnds, ds["lev_bnds"].values)

    # bounds are contiguous, the half levels can be rebuilt
    A, B = d.half_level_coefficients()
    np.testing.assert_array_equal(A, [0.0, 1000.0, 3000.0, 0.0])
    np.testing.assert_array_equal(B, [0.0, 0.0, 0.2, 1.0])

    # the full level pressure is the mean of the pressure on the two half levels
    ps = ds["ps"].values[0, 0, 0]
    ph = A + B * ps
    np.testing.assert_allclose(d.ap + d.b * ps, (ph[:-1] + ph[1:]) / 2)


def test_cf_hybrid_decode_transposed_bounds():
    ds = _cmip6_dataset()
    ds["ap_bnds"] = ds["ap_bnds"].transpose("bnds", "lev")
    ds["b_bnds"] = ds["b_bnds"].transpose("bnds", "lev")
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap_bnds, _cmip6_dataset()["ap_bnds"].values)
    np.testing.assert_array_equal(d.b_bnds, _cmip6_dataset()["b_bnds"].values)


def test_cf_hybrid_decode_bounds_without_formula_terms(caplog):
    ds = _cmip6_dataset()
    del ds["lev_bnds"].attrs["formula_terms"]
    with caplog.at_level(logging.WARNING):
        d = CLS.from_xarray(ds, "lev")
    assert d.ap_bnds is None
    assert d.b_bnds is None
    assert "formula_terms" in caplog.text


@pytest.mark.parametrize("value", [np.array(["lev_bnds", "other"]), ["lev_bnds"], 3])
def test_cf_hybrid_decode_bounds_attribute_not_str(caplog, value):
    # a bounds attribute that is not a str is ignored with a warning, the decode does not fail
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")
    ds = _cmip6_dataset()
    ds["lev"].attrs["bounds"] = value
    with caplog.at_level(logging.WARNING):
        d = CLS.from_xarray(ds, "lev")
    assert d.ap_bnds is None
    assert d.b_bnds is None
    np.testing.assert_array_equal(d.ap, ref.ap)
    np.testing.assert_array_equal(d.b, ref.b)
    assert "is not a str" in caplog.text


def test_cf_hybrid_decode_bounds_mismatch():
    ds = _cmip6_dataset()
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds b: b_bnds ps: other"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds b: b_bnds"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    # bounds term not 2D, wrong size, missing variable
    ds = _cmip6_dataset()
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap b: b_bnds ps: ps"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds b: nothing ps: ps"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    # the bounds omit a term which is present in the coordinate
    ds = _cmip6_dataset()
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds ps: ps"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")


def _cesm_dataset(p0_value=100000.0, p0_units="Pa"):
    A = np.array([0.0, 0.01, 0.02, 0.0])
    B = np.array([0.0, 0.0, 0.5, 1.0])
    hyam = (A[:-1] + A[1:]) / 2
    hybm = (B[:-1] + B[1:]) / 2
    return xr.Dataset(
        data_vars={
            "hyam": ("lev", hyam, {"long_name": "hybrid A coefficient at layer midpoints"}),
            "hybm": ("lev", hybm, {"long_name": "hybrid B coefficient at layer midpoints"}),
            "P0": ((), p0_value, {"long_name": "reference pressure", "units": p0_units}),
            "PS": (("time", "lat"), np.full((1, 2), 100000.0), {"units": "Pa"}),
        },
        coords={
            "lev": (
                "lev",
                hyam + hybm,
                {
                    "standard_name": HYBRID,
                    "units": "level",
                    "positive": "down",
                    "formula_terms": "a: hyam b: hybm p0: P0 ps: PS",
                },
            )
        },
    )


@pytest.mark.parametrize("p0_value,p0_units", [(100000.0, "Pa"), (1000.0, "hPa")])
def test_cf_hybrid_decode_cesm(p0_value, p0_units):
    ds = _cesm_dataset(p0_value, p0_units)
    d = decode_parametric_vertical(ds)
    np.testing.assert_allclose(d.ap, ds["hyam"].values * 100000.0)
    np.testing.assert_array_equal(d.b, ds["hybm"].values)
    assert d.p0 == 100000.0
    assert d.ps_name == "PS"
    assert d.ap_bnds is None
    assert d.levels is None


def test_cf_hybrid_decode_cesm_bounds():
    ds = _cesm_dataset()
    hyai = np.array([[0.0, 0.01], [0.01, 0.02], [0.02, 0.0]])
    hybi = np.array([[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])
    ds["hyai"] = (("lev", "nbnd"), hyai)
    ds["hybi"] = (("nbnd", "lev"), hybi.T)
    ds["lev_bnds"] = (("lev", "nbnd"), hyai + hybi, {"formula_terms": "a: hyai b: hybi p0: P0 ps: PS"})
    ds["lev"].attrs["bounds"] = "lev_bnds"
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_allclose(d.ap_bnds, hyai * 100000.0)
    np.testing.assert_array_equal(d.b_bnds, hybi)


def test_cf_hybrid_decode_omitted_terms():
    ds = _cmip6_dataset()

    # no b, also in the bounds (the pressures of the vertices increase with the level number, which
    # decides the vertex order)
    ap_bnds = np.array([[0.0, 1000.0], [1000.0, 3000.0], [3000.0, 6000.0]])
    ds["ap_bnds"] = (("lev", "bnds"), ap_bnds, ds["ap_bnds"].attrs)
    ds["ap"] = ("lev", ap_bnds.mean(axis=1), ds["ap"].attrs)
    ds["lev"].attrs["formula_terms"] = "ap: ap ps: ps"
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds ps: ps"
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.b, np.zeros(3))
    np.testing.assert_array_equal(d.b_bnds, np.zeros((3, 2)))
    np.testing.assert_array_equal(d.ap, ds["ap"].values)
    np.testing.assert_array_equal(d.ap_bnds, ds["ap_bnds"].values)

    # no ap/a, also in the bounds
    ds = _cmip6_dataset()
    ds["lev"].attrs["formula_terms"] = "b: b ps: ps"
    ds["lev_bnds"].attrs["formula_terms"] = "b: b_bnds ps: ps"
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap, np.zeros(3))
    np.testing.assert_array_equal(d.ap_bnds, np.zeros((3, 2)))
    np.testing.assert_array_equal(d.b, ds["b"].values)

    # no ps
    ds = _cmip6_dataset()
    ds["lev"].attrs["formula_terms"] = "ap: ap b: b"
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds b: b_bnds"
    d = CLS.from_xarray(ds, "lev")
    assert d.ps_name is None

    # and it is not written when encoding a model without ps_name
    d = CLS(d.ap, d.b, ap_bnds=d.ap_bnds, b_bnds=d.b_bnds, levels=[1, 2, 3], ps_name=d.ps_name)
    with pytest.warns(UserWarning, match=_NO_PS_WARNING):
        ds = d.encode()
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds p0: p0"


def test_cf_hybrid_decode_a_without_p0():
    ds = _cesm_dataset()
    ds["lev"].attrs["formula_terms"] = "a: hyam b: hybm ps: PS"
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap, np.zeros(3))
    np.testing.assert_array_equal(d.b, ds["hybm"].values)

    # the reference pressure is unknown, it is not replaced by a default: the dimensionless values cannot be
    # computed, so the coordinate cannot be encoded (even when the level numbers are known)
    assert d.p0 == 0.0
    with pytest.raises(ValueError, match="p0"):
        CLS(d.ap, d.b, levels=[1, 2, 3], p0=d.p0).encode()


def test_cf_hybrid_decode_a_without_p0_bounds():
    ds = _cesm_dataset()
    hyai = np.array([[0.0, 0.01], [0.01, 0.02], [0.02, 0.0]])
    hybi = np.array([[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])
    ds["hyai"] = (("lev", "nbnd"), hyai)
    ds["hybi"] = (("lev", "nbnd"), hybi)
    ds["lev_bnds"] = (("lev", "nbnd"), hyai + hybi, {"formula_terms": "a: hyai b: hybi ps: PS"})
    ds["lev"].attrs["formula_terms"] = "a: hyam b: hybm ps: PS"
    ds["lev"].attrs["bounds"] = "lev_bnds"
    d = CLS.from_xarray(ds, "lev")
    assert d.p0 == 0.0
    np.testing.assert_array_equal(d.ap_bnds, np.zeros((3, 2)))
    np.testing.assert_array_equal(d.b_bnds, hybi)
    with pytest.raises(ValueError, match="p0"):
        CLS(d.ap, d.b, ap_bnds=d.ap_bnds, b_bnds=d.b_bnds, levels=[1, 2, 3], p0=d.p0).encode()


def test_cf_hybrid_decode_ap_with_p0_term():
    # a p0 term is valid in the ap form too
    ds = _cmip6_dataset()
    ds["p0"] = ((), 90000.0, {"units": "Pa"})
    ds["lev"].attrs["formula_terms"] = "ap: ap b: b ps: ps p0: p0"
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    d = CLS.from_xarray(ds, "lev")
    assert d.p0 == 90000.0
    np.testing.assert_array_equal(d.ap, ds["ap"].values)


def test_cf_hybrid_decode_ap_without_p0_default():
    # CMIP style: no p0 term, the default is kept
    d = CLS.from_xarray(_cmip6_dataset(), "lev")
    assert d.p0 == 100000.0


def test_cf_hybrid_decode_errors():
    # missing variable
    ds = _cmip6_dataset()
    ds["lev"].attrs["formula_terms"] = "ap: nothing b: b ps: ps"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    # units
    ds = _cmip6_dataset()
    ds["ap"].attrs["units"] = "K"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["b"].attrs["units"] = "Pa"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    ds = _cesm_dataset()
    ds["hyam"].attrs["units"] = "Pa"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    ds = _cesm_dataset(p0_units="K")
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    # a and ap
    ds = _cesm_dataset()
    ds["lev"].attrs["formula_terms"] = "a: hyam ap: hyam b: hybm p0: P0 ps: PS"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    # no formula_terms, unknown variable and term
    ds = _cmip6_dataset()
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "ap")
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "nothing")
    ds["lev"].attrs["formula_terms"] = "ap: ap b: b ps: ps zz: ps"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")

    # term not on the coordinate dimension
    ds = _cmip6_dataset()
    ds["lev"].attrs["formula_terms"] = "ap: ap b: ps ps: ps"
    with pytest.raises(ValueError):
        CLS.from_xarray(ds, "lev")


def test_cf_hybrid_decode_units_accepted():
    ds = _cmip6_dataset()
    ds["ap"].attrs.pop("units")
    ds["b"].attrs["units"] = ""
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap, ds["ap"].values)

    # the values converted to hPa give the same object
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")
    ds = _cmip6_dataset()
    ds["ap"] = ("lev", ds["ap"].values / 100.0, {"units": "hPa"})
    ds["ap_bnds"] = (("lev", "bnds"), ds["ap_bnds"].values / 100.0, {"units": "hPa"})
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_allclose(d.ap, ref.ap)
    np.testing.assert_allclose(d.ap_bnds, ref.ap_bnds)


def test_cf_hybrid_decode_levels():
    # level numbers from the coordinate values
    ds = _cmip6_dataset()
    ds["lev"].values[:] = [3.0, 1.0, 2.0]
    np.testing.assert_array_equal(CLS.from_xarray(ds, "lev").levels, [3, 1, 2])

    # not integers
    ds["lev"].values[:] = [3.0, 1.5, 2.0]
    assert CLS.from_xarray(ds, "lev").levels is None

    # < 1
    ds["lev"].values[:] = [3.0, 0.0, 2.0]
    assert CLS.from_xarray(ds, "lev").levels is None

    # explicit level number coordinate has priority
    ds = _cmip6_dataset()
    ds = ds.assign_coords(
        mln=("lev", [10, 20, 30], {"standard_name": "model_level_number"}),
    )
    np.testing.assert_array_equal(CLS.from_xarray(ds, "lev").levels, [10, 20, 30])


# ---------------------------------------------------------------------------
# positive
# ---------------------------------------------------------------------------

# synthetic 3 level model (4 half levels)
A3 = np.array([0.0, 2000.0, 1000.0, 0.0])
B3 = np.array([0.0, 0.0, 0.5, 1.0])

# a positive-up model: level 1 at the surface
A_UP = np.array([0.0, 0.0, 0.0])
B_UP = np.array([1.0, 0.5, 0.0])


@pytest.mark.parametrize("positive", ["down", "up"])
@pytest.mark.parametrize("to_file", [False, True])
def test_cf_hybrid_roundtrip_positive(l137, positive, to_file, tmp_path):
    A, B = l137
    if positive == "up":
        A, B = A[::-1], B[::-1]
    m = CLS.from_half_levels(A, B, positive=positive)
    ds = m.encode()
    assert ds["level"].attrs["positive"] == positive
    assert ds["eta"].attrs["positive"] == positive

    if to_file:
        ds.to_netcdf(tmp_path / "positive.nc")
        ds = xr.open_dataset(tmp_path / "positive.nc")

    d = CLS.from_xarray(ds, "eta")
    assert d.positive == positive
    _assert_same(m, d)
    assert decode_parametric_vertical(ds).positive == positive

    if positive == "down":
        A1, B1 = d.half_level_coefficients()
        np.testing.assert_array_equal(A1, A)
        np.testing.assert_array_equal(B1, B)
    else:
        with pytest.raises(ValueError, match="positive"):
            d.half_level_coefficients()
    np.testing.assert_array_equal(d.level_numbers(), np.arange(1, 138))

    if to_file:
        ds.close()


def test_cf_hybrid_decode_positive_attribute():
    ds = _cmip6_dataset()

    # missing: down
    del ds["lev"].attrs["positive"]
    assert CLS.from_xarray(ds, "lev").positive == "down"

    # case-insensitive
    for value, expected in (("UP", "up"), ("Down", "down"), ("up", "up")):
        ds["lev"].attrs["positive"] = value
        assert CLS.from_xarray(ds, "lev").positive == expected

    # in the encoding
    del ds["lev"].attrs["positive"]
    ds["lev"].encoding["positive"] = "up"
    assert CLS.from_xarray(ds, "lev").positive == "up"

    # invalid
    for bad in ("sideways", "", 1):
        ds = _cmip6_dataset()
        ds["lev"].attrs["positive"] = bad
        with pytest.raises(ValueError, match="positive"):
            CLS.from_xarray(ds, "lev")
        with pytest.raises(ValueError, match="positive"):
            decode_parametric_vertical(ds, "lev")


def test_cf_hybrid_encode_positive_up():
    m = CLS.from_half_levels(A_UP, B_UP, positive="up")
    ds = m.encode()
    assert ds["level"].attrs["positive"] == "up"
    assert ds["eta"].attrs["positive"] == "up"

    # the level numbers increase upwards, the eta values are not monotonic increasing with them, the bounds
    # are in level order
    np.testing.assert_array_equal(ds["level"].values, [1, 2])
    np.testing.assert_array_equal(ds["eta"].values, [0.75, 0.25])
    np.testing.assert_array_equal(ds["eta_bnds"].values, [[1.0, 0.5], [0.5, 0.0]])
    np.testing.assert_array_equal(ds["ap_bnds"].values, [[0.0, 0.0], [0.0, 0.0]])
    np.testing.assert_array_equal(ds["b_bnds"].values, [[1.0, 0.5], [0.5, 0.0]])
    np.testing.assert_array_equal(ds["b"].values, [0.75, 0.25])

    d = CLS.from_xarray(ds, "eta")
    assert d.positive == "up"
    _assert_same(m, d)
    np.testing.assert_array_equal(d.levels, [1, 2])
    np.testing.assert_array_equal(d.b_bnds, [[1.0, 0.5], [0.5, 0.0]])

    # the levels are written in ascending order whatever the array order
    m = CLS.from_half_levels(A_UP, B_UP, levels=[2, 1], positive="up")
    ds = m.encode()
    np.testing.assert_array_equal(ds["level"].values, [1, 2])
    np.testing.assert_array_equal(ds["b_bnds"].values, [[1.0, 0.5], [0.5, 0.0]])
    # the decoded arrays are in level order
    _assert_same(CLS.from_half_levels(A_UP, B_UP, positive="up"), CLS.from_xarray(ds, "eta"))


def test_cf_hybrid_positive_up_unknown_levels_level_numbers():
    m = CLS(
        [0.0, 0.0],
        [0.75, 0.25],
        ap_bnds=[[0.0, 0.0], [0.0, 0.0]],
        b_bnds=[[1.0, 0.5], [0.5, 0.0]],
        positive="up",
    )
    np.testing.assert_array_equal(m.level_numbers(), [1, 2])
    with pytest.raises(ValueError, match="positive"):
        m.half_level_coefficients()

    # the levels are unknown, the model cannot be encoded
    with pytest.raises(ValueError, match="unknown"):
        m.encode()

    # decoded from a dataset with unknown levels: the coordinate values increase upwards as CF requires
    ds = CLS.from_half_levels(A_UP, B_UP, positive="up").encode()
    ds["level"].attrs.clear()
    ds["eta"] = ("level", np.array([-0.75, -0.25]), ds["eta"].attrs)
    ds["eta_bnds"] = (("level", "bnds"), -ds["eta_bnds"].values, ds["eta_bnds"].attrs)
    d = CLS.from_xarray(ds, "eta")
    assert d.levels is None
    assert d.positive == "up"
    np.testing.assert_array_equal(d.level_numbers(), [1, 2])
    np.testing.assert_array_equal(d.b_bnds, [[1.0, 0.5], [0.5, 0.0]])


def test_cf_hybrid_encode_surface_first():
    # positive down, the arrays are stored surface-first: everything is written in level order
    m = CLS.from_half_levels(A3, B3, levels=[3, 2, 1])
    ds = m.encode()
    assert ds["level"].attrs["positive"] == "down"
    np.testing.assert_array_equal(ds["level"].values, [1, 2, 3])
    assert np.all(np.diff(ds["eta"].values) > 0)
    np.testing.assert_array_equal(ds["ap"].values, m.ap[::-1])
    np.testing.assert_array_equal(ds["ap_bnds"].values, m.ap_bnds[::-1])

    d = CLS.from_xarray(ds, "eta")
    np.testing.assert_array_equal(d.levels, [1, 2, 3])
    A, B = d.half_level_coefficients()
    np.testing.assert_array_equal(A, A3)
    np.testing.assert_array_equal(B, B3)


# ---------------------------------------------------------------------------
# CMIP6-style data: surface-first, either vertex order, no model_level_number
# ---------------------------------------------------------------------------


def _cmip6_l137_dataset(l137, flip="none", positive="down"):
    """Strict-CF dataset of the full L137 model with ``lev`` stored surface-first (IFS level 137 first).

    The coordinate values increase in the ``positive`` direction. ``flip`` selects the vertex order of
    the bounds: "none" is (upper, lower) i.e. (top, bottom), "all" is (lower, upper) and "alternate"
    mixes them cell by cell. The level bounds and the term bounds always use the same vertex order.
    """
    A, B = l137
    m = CLS.from_half_levels(A, B)
    p0 = 100000.0

    ap, b = m.ap[::-1], m.b[::-1]
    ap_bnds, b_bnds = m.ap_bnds[::-1], m.b_bnds[::-1]  # (upper, lower)
    sign = 1.0 if positive == "down" else -1.0
    lev = sign * (ap / p0 + b)
    lev_bnds = sign * (ap_bnds / p0 + b_bnds)

    if flip == "all":
        swap = np.ones(len(ap), dtype=bool)
    elif flip == "alternate":
        swap = np.arange(len(ap)) % 2 == 1
    else:
        swap = np.zeros(len(ap), dtype=bool)
    sw = swap[:, None]
    ap_bnds = np.where(sw, ap_bnds[:, ::-1], ap_bnds)
    b_bnds = np.where(sw, b_bnds[:, ::-1], b_bnds)
    lev_bnds = np.where(sw, lev_bnds[:, ::-1], lev_bnds)

    ds = xr.Dataset(
        data_vars={
            "ap": ("lev", ap, {"units": "Pa"}),
            "b": ("lev", b),
            "ap_bnds": (("lev", "bnds"), ap_bnds, {"units": "Pa"}),
            "b_bnds": (("lev", "bnds"), b_bnds),
            "lev_bnds": (("lev", "bnds"), lev_bnds, {"formula_terms": "ap: ap_bnds b: b_bnds ps: ps"}),
        },
        coords={
            "lev": (
                "lev",
                lev,
                {
                    "standard_name": HYBRID,
                    "units": "1",
                    "axis": "Z",
                    "positive": positive,
                    "bounds": "lev_bnds",
                    "formula_terms": "ap: ap b: b ps: ps",
                },
            )
        },
    )
    return ds, m


@pytest.mark.parametrize("flip", ["none", "all", "alternate"])
@pytest.mark.parametrize("to_file", [False, True])
def test_cf_hybrid_decode_cmip6_l137_surface_first(l137, flip, to_file, tmp_path):
    A, B = l137
    ds, m = _cmip6_l137_dataset(l137, flip=flip)
    # strictly increasing downwards: surface-first storage is in descending coordinate order
    assert np.all(np.diff(ds["lev"].values) < 0)

    if to_file:
        ds.to_netcdf(tmp_path / "cmip6.nc")
        ds = xr.open_dataset(tmp_path / "cmip6.nc")

    d = CLS.from_xarray(ds, "lev")
    assert d.positive == "down"
    assert d.levels is None

    # the arrays keep the order of the dataset, the bounds are in level order
    np.testing.assert_array_equal(d.ap, m.ap[::-1])
    np.testing.assert_array_equal(d.b, m.b[::-1])
    np.testing.assert_array_equal(d.ap_bnds, m.ap_bnds[::-1])
    np.testing.assert_array_equal(d.b_bnds, m.b_bnds[::-1])

    # the half levels are those of the GRIB, top-first
    A1, B1 = d.half_level_coefficients()
    np.testing.assert_array_equal(A1, A)
    np.testing.assert_array_equal(B1, B)

    # level numbers: array entry i is IFS level 137 - i
    ln = d.level_numbers()
    np.testing.assert_array_equal(ln, np.arange(137, 0, -1))
    np.testing.assert_array_equal(d.ap, m.ap[ln - 1])
    np.testing.assert_array_equal(d.b_bnds, m.b_bnds[ln - 1])
    assert d.levels is None

    # the level numbers are unknown, so it cannot be encoded
    with pytest.raises(ValueError, match="unknown"):
        d.encode()

    # it can be encoded with the level numbers: eta values increase with the level number
    d1 = CLS(d.ap, d.b, ap_bnds=d.ap_bnds, b_bnds=d.b_bnds, levels=ln, ps_name=d.ps_name)
    ds2 = d1.encode()
    np.testing.assert_array_equal(ds2["level"].values, np.arange(1, 138))
    assert np.all(np.diff(ds2["eta"].values) > 0)
    d2 = CLS.from_xarray(ds2, "eta")
    np.testing.assert_array_equal(d2.levels, np.arange(1, 138))
    np.testing.assert_array_equal(d2.half_level_coefficients()[0], A)

    if to_file:
        ds.close()


def test_cf_hybrid_decode_cmip6_l137_with_model_level_number(l137):
    ds, m = _cmip6_l137_dataset(l137)
    ds = ds.assign_coords(mln=("lev", np.arange(137, 0, -1), {"standard_name": "model_level_number"}))
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.levels, np.arange(137, 0, -1))
    np.testing.assert_array_equal(d.level_numbers(), np.arange(137, 0, -1))
    np.testing.assert_array_equal(d.half_level_coefficients()[0], l137[0])


@pytest.mark.parametrize("flip", ["none", "all", "alternate"])
def test_cf_hybrid_decode_l137_positive_up(l137, flip):
    A, B = l137
    # coordinate values increase upward: level 1 is the surface, which is stored first
    ds, m = _cmip6_l137_dataset(l137, flip=flip, positive="up")
    d = CLS.from_xarray(ds, "lev")
    assert d.positive == "up"
    assert d.levels is None

    m_up = CLS.from_half_levels(A[::-1], B[::-1], positive="up")
    np.testing.assert_array_equal(d.ap, m_up.ap)
    np.testing.assert_array_equal(d.b, m_up.b)
    np.testing.assert_array_equal(d.ap_bnds, m_up.ap_bnds)
    np.testing.assert_array_equal(d.b_bnds, m_up.b_bnds)
    np.testing.assert_array_equal(d.level_numbers(), np.arange(1, 138))

    # but the half levels are not rebuilt
    with pytest.raises(ValueError, match="positive"):
        d.half_level_coefficients()


def test_cf_hybrid_decode_bounds_level_order_errors():
    # the level bounds variable must be usable to order the vertices
    ds = _cmip6_dataset()
    ds["lev_bnds"] = (("lev", "bnds"), np.full((3, 2), np.nan), ds["lev_bnds"].attrs)
    with pytest.raises(ValueError, match="lev_bnds"):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["lev_bnds"] = ("lev", np.zeros(3), ds["lev_bnds"].attrs)
    with pytest.raises(ValueError, match="lev_bnds"):
        CLS.from_xarray(ds, "lev")


def _cmip6_model_dataset(A, B, surface_first, positive="down", p0=100000.0):
    """Strict-CF dataset without level numbers of the model with the half level coefficients ``A``, ``B``.

    ``A`` and ``B`` are ordered from the model top. The levels are stored surface-first or top-first and the
    coordinate values increase in the ``positive`` direction. The bounds are in level order.
    """
    m = CLS.from_half_levels(A, B)
    ap, b, ap_bnds, b_bnds = m.ap, m.b, m.ap_bnds, m.b_bnds  # top-first, (upper, lower)

    if positive == "up":
        # level 1 is the surface and the bounds are (lower, upper)
        ap, b, ap_bnds, b_bnds = ap[::-1], b[::-1], ap_bnds[::-1, ::-1], b_bnds[::-1, ::-1]

    # the arrays are in level order now: top-first for "down", surface-first for "up"
    if surface_first == (positive == "down"):
        ap, b, ap_bnds, b_bnds = ap[::-1], b[::-1], ap_bnds[::-1], b_bnds[::-1]

    sign = 1.0 if positive == "down" else -1.0
    return xr.Dataset(
        data_vars={
            "ap": ("lev", ap, {"units": "Pa"}),
            "b": ("lev", b),
            "ap_bnds": (("lev", "bnds"), ap_bnds, {"units": "Pa"}),
            "b_bnds": (("lev", "bnds"), b_bnds),
            "lev_bnds": (
                ("lev", "bnds"),
                sign * (ap_bnds / p0 + b_bnds),
                {"formula_terms": "ap: ap_bnds b: b_bnds ps: ps"},
            ),
        },
        coords={
            "lev": (
                "lev",
                sign * (ap / p0 + b),
                {
                    "standard_name": HYBRID,
                    "units": "1",
                    "axis": "Z",
                    "positive": positive,
                    "bounds": "lev_bnds",
                    "formula_terms": "ap: ap b: b ps: ps",
                },
            )
        },
    )


@pytest.mark.parametrize("positive", ["down", "up"])
@pytest.mark.parametrize("surface_first", [True, False])
@pytest.mark.parametrize("to_file", [False, True])
def test_cf_hybrid_decode_non_zero_top(surface_first, positive, to_file, tmp_path):
    # a complete model without level numbers whose top is at 50 Pa (b=0), like CMIP CanESM5
    A = np.array([50.0, 2000.0, 1000.0, 0.0])
    B = np.array([0.0, 0.0, 0.5, 1.0])
    ds = _cmip6_model_dataset(A, B, surface_first, positive)
    # the coordinate values increase in the positive direction: surface-first is descending for "down"
    # and top-first is descending for "up"
    descending = surface_first == (positive == "down")
    assert np.all(np.diff(ds["lev"].values) < 0) == descending
    assert np.all(np.diff(ds["lev"].values) > 0) == (not descending)

    if to_file:
        ds.to_netcdf(tmp_path / "top.nc")
        ds = xr.open_dataset(tmp_path / "top.nc")

    try:
        d = CLS.from_xarray(ds, "lev")
    finally:
        if to_file:
            ds.close()

    assert d.positive == positive
    assert d.levels is None

    # the level numbers increase in the positive direction: 1 is the top for "down", the surface for "up"
    in_level_order = surface_first == (positive == "up")
    expected = np.arange(1, 4) if in_level_order else np.arange(3, 0, -1)
    np.testing.assert_array_equal(d.level_numbers(), expected)

    if positive == "down":
        A1, B1 = d.half_level_coefficients()
        np.testing.assert_array_equal(A1, A)
        np.testing.assert_array_equal(B1, B)
        # array entry i is the model level expected[i]
        np.testing.assert_array_equal(d.ap, (A[:-1] + A[1:])[expected - 1] / 2)
        np.testing.assert_array_equal(d.b_bnds[:, 0], B[expected - 1])
    else:
        with pytest.raises(ValueError, match="positive"):
            d.half_level_coefficients()


@pytest.mark.parametrize("positive", ["down", "up"])
@pytest.mark.parametrize("surface_first", [True, False])
def test_cf_hybrid_decode_top_with_b_not_zero_no_level_numbers(surface_first, positive):
    A = np.array([50.0, 2000.0, 1000.0, 0.0])
    B = np.array([0.1, 0.1, 0.5, 1.0])
    d = CLS.from_xarray(_cmip6_model_dataset(A, B, surface_first, positive), "lev")
    assert d.level_numbers() is None
    # positive "up" is never rebuilt, whatever the top is
    with pytest.raises(ValueError, match="not a model top" if positive == "down" else "positive"):
        d.half_level_coefficients()


def test_cf_hybrid_decode_incomplete_not_rebuilt_and_no_level_numbers():
    # a prefix of the model with unknown levels (the half level at the end is not the surface)
    ds = _cmip6_dataset()
    ap_bnds = np.array([[0.0, 1000.0], [1000.0, 3000.0], [3000.0, 6000.0]])
    ds["ap_bnds"] = (("lev", "bnds"), ap_bnds, {"units": "Pa"})
    d = CLS.from_xarray(ds, "lev")
    assert d.level_numbers() is None
    with pytest.raises(ValueError, match="surface"):
        d.half_level_coefficients()


# ---------------------------------------------------------------------------
# vertex order of the bounds
# ---------------------------------------------------------------------------

# The two vertices of each bounds cell are put in level order from the pressures of the vertices
# (increasing for positive down, decreasing for positive up), not from the eta values, which need
# not be monotonic in the level number.


def _vertex_models(l137):
    A, B = l137
    return {
        # eta (p0=1000) is not monotonic: 0 .. 2, 2 .. 1.5, 1.5 .. 1
        "nonmonotonic_down": CLS.from_half_levels(A3, B3, p0=1000.0),
        "nonmonotonic_up": CLS.from_half_levels(A3[::-1], B3[::-1], p0=1000.0, positive="up"),
        "single_up": CLS.from_half_levels(A_UP, B_UP, levels=[2], positive="up"),
        "single_up_first": CLS.from_half_levels(A_UP, B_UP, levels=[1], positive="up"),
        "single_up_l137": CLS.from_half_levels(A[::-1], B[::-1], levels=[50], positive="up"),
        "single_down": CLS.from_half_levels(A3, B3, levels=[2], p0=1000.0),
        "single_down_l137": CLS.from_half_levels(A, B, levels=[50]),
        "subset_up_l137": CLS.from_half_levels(A[::-1], B[::-1], levels=[10, 11, 100], positive="up"),
    }


_VERTEX_CASES = [
    "nonmonotonic_down",
    "nonmonotonic_up",
    "single_up",
    "single_up_first",
    "single_up_l137",
    "single_down",
    "single_down_l137",
    "subset_up_l137",
]


def _roundtrip(ds, to_file, tmp_path):
    if to_file:
        ds.to_netcdf(tmp_path / "vertex.nc")
        ds = xr.open_dataset(tmp_path / "vertex.nc")
    try:
        return CLS.from_xarray(ds, "eta"), decode_parametric_vertical(ds)
    finally:
        if to_file:
            ds.close()


@pytest.mark.parametrize("to_file", [False, True])
@pytest.mark.parametrize("case", _VERTEX_CASES)
def test_cf_hybrid_vertex_order_roundtrip(l137, case, to_file, tmp_path):
    m = _vertex_models(l137)[case]
    ds = m.encode()
    for d in _roundtrip(ds, to_file, tmp_path):
        _assert_same(m, d)


@pytest.mark.parametrize("to_file", [False, True])
@pytest.mark.parametrize("case", _VERTEX_CASES)
def test_cf_hybrid_vertex_order_reversed(l137, case, to_file, tmp_path):
    # the vertices of each cell are stored in the opposite order: the decoder restores the level order
    m = _vertex_models(l137)[case]
    ds = m.encode()
    for name in ("ap_bnds", "b_bnds", "eta_bnds"):
        ds[name] = ds[name].copy(data=ds[name].values[:, ::-1])
    assert not np.array_equal(ds["eta_bnds"].values, m.encode()["eta_bnds"].values)

    for d in _roundtrip(ds, to_file, tmp_path):
        _assert_same(m, d)


def test_cf_hybrid_vertex_order_nonmonotonic_values(l137):
    m = _vertex_models(l137)["nonmonotonic_down"]
    ds = m.encode()
    np.testing.assert_array_equal(ds["eta"].values, [1.0, 1.75, 1.25])
    np.testing.assert_array_equal(ds["eta_bnds"].values, [[0.0, 2.0], [2.0, 1.5], [1.5, 1.0]])
    np.testing.assert_array_equal(ds["b_bnds"].values, [[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])

    d = CLS.from_xarray(ds, "eta")
    np.testing.assert_array_equal(d.b_bnds, [[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])
    np.testing.assert_array_equal(d.ap_bnds, [[0.0, 2000.0], [2000.0, 1000.0], [1000.0, 0.0]])
    A, B = d.half_level_coefficients()
    np.testing.assert_array_equal(A, A3)
    np.testing.assert_array_equal(B, B3)


def test_cf_hybrid_vertex_order_single_level_values():
    # positive up: the level lies between the lower (first) and the upper (second) half level
    m = CLS.from_half_levels(A_UP, B_UP, levels=[2], positive="up")
    d = CLS.from_xarray(m.encode(), "eta")
    np.testing.assert_array_equal(d.b_bnds, [[0.5, 0.0]])
    assert d.positive == "up"

    # positive down: (upper, lower)
    m = CLS.from_half_levels(A3, B3, levels=[3], p0=1000.0)
    d = CLS.from_xarray(m.encode(), "eta")
    np.testing.assert_array_equal(d.b_bnds, [[0.5, 1.0]])
    np.testing.assert_array_equal(d.ap_bnds, [[1000.0, 0.0]])


def test_cf_hybrid_vertex_order_tie_keeps_stored_order():
    # equal vertex pressures at 101325 Pa (25331.25 Pa for both): the stored order is kept
    for ap_bnds, b_bnds in (([[25331.25, 0.0]], [[0.0, 0.25]]), ([[0.0, 25331.25]], [[0.25, 0.0]])):
        for positive in ("down", "up"):
            m = CLS([12665.625], [0.125], ap_bnds=ap_bnds, b_bnds=b_bnds, levels=[1], positive=positive)
            d = CLS.from_xarray(m.encode(), "eta")
            np.testing.assert_array_equal(d.ap_bnds, ap_bnds)
            np.testing.assert_array_equal(d.b_bnds, b_bnds)


# ---------------------------------------------------------------------------
# scalar coordinate: one level, e.g. after selecting a level with isel()
# ---------------------------------------------------------------------------

# The object is always 1D: a scalar coordinate is read as one level (arrays of shape (1,), bounds (1, 2)).


def _one_level_model(m, k):
    """Return the model with only the level at array index ``k`` of ``m`` and the same attributes."""
    bnds = {} if m.ap_bnds is None else {"ap_bnds": m.ap_bnds[[k]], "b_bnds": m.b_bnds[[k]]}
    levels = None if m.levels is None else m.levels[[k]]
    return CLS(m.ap[[k]], m.b[[k]], levels=levels, p0=m.p0, ps_name=m.ps_name, positive=m.positive, **bnds)


def _assert_one_level(d, with_bounds=True):
    assert len(d) == 1
    assert d.ap.shape == (1,)
    assert d.b.shape == (1,)
    if with_bounds:
        assert d.ap_bnds.shape == (1, 2)
        assert d.b_bnds.shape == (1, 2)
    else:
        assert d.ap_bnds is None
        assert d.b_bnds is None


@pytest.mark.parametrize("with_bounds", [True, False])
@pytest.mark.parametrize("k", [0, 49, 136])
@pytest.mark.parametrize("to_file", [False, True])
def test_cf_hybrid_decode_scalar_coordinate(full_model, with_bounds, k, to_file, tmp_path):
    model = full_model
    if not with_bounds:
        model = CLS(full_model.ap, full_model.b, levels=full_model.levels, p0=full_model.p0, ps_name="sp")
    full = CLS.from_xarray(model.encode(), "eta")

    ds = model.encode().isel(level=k)
    assert ds["eta"].dims == ()
    assert ds["level"].dims == ()
    if with_bounds:
        assert ds["ap_bnds"].dims == ("bnds",)
        assert ds["eta_bnds"].dims == ("bnds",)

    if to_file:
        ds.to_netcdf(tmp_path / "scalar.nc")
        ds = xr.open_dataset(tmp_path / "scalar.nc")
        assert ds["eta"].dims == ()

    try:
        decoded = (CLS.from_xarray(ds, "eta"), decode_parametric_vertical(ds), decode_parametric_vertical(ds, "eta"))
    finally:
        if to_file:
            ds.close()

    expected = _one_level_model(model, k)
    for d in decoded:
        _assert_one_level(d, with_bounds)
        assert d.levels.shape == (1,)
        np.testing.assert_array_equal(d.levels, [k + 1])
        _assert_same(expected, d, with_bounds=with_bounds)

        # the values are those of the matching level of the full decode
        np.testing.assert_array_equal(d.ap, full.ap[[k]])
        np.testing.assert_array_equal(d.b, full.b[[k]])
        np.testing.assert_array_equal(d.levels, full.levels[[k]])
        if with_bounds:
            np.testing.assert_array_equal(d.ap_bnds, full.ap_bnds[[k]])
            np.testing.assert_array_equal(d.b_bnds, full.b_bnds[[k]])


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("case", _VERTEX_CASES)
def test_cf_hybrid_decode_scalar_coordinate_vertex_order(l137, case, reverse):
    # the vertices of the bounds are put in level order for a scalar coordinate as for a 1D one
    m = _vertex_models(l137)[case]
    ds = m.encode()
    if reverse:
        for name in ("ap_bnds", "b_bnds", "eta_bnds"):
            ds[name] = ds[name].copy(data=ds[name].values[:, ::-1])

    for k in range(len(m)):
        d = CLS.from_xarray(ds.isel(level=k), "eta")
        _assert_one_level(d)
        _assert_same(_one_level_model(m, k), d)


def test_cf_hybrid_decode_scalar_coordinate_without_level_numbers():
    ds = _cmip6_dataset().isel(lev=1)
    assert ds["lev"].dims == ()
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")

    # the coordinate value is not an integer >= 1, there is no model_level_number variable
    d = CLS.from_xarray(ds, "lev")
    _assert_one_level(d)
    assert d.levels is None
    np.testing.assert_array_equal(d._provisional, [1])
    np.testing.assert_array_equal(d.ap, ref.ap[[1]])
    np.testing.assert_array_equal(d.b, ref.b[[1]])
    np.testing.assert_array_equal(d.ap_bnds, ref.ap_bnds[[1]])
    np.testing.assert_array_equal(d.b_bnds, ref.b_bnds[[1]])
    assert decode_parametric_vertical(ds).levels is None

    # without bounds
    del ds["lev"].attrs["bounds"]
    d = CLS.from_xarray(ds, "lev")
    _assert_one_level(d, with_bounds=False)
    assert d.levels is None
    np.testing.assert_array_equal(d._provisional, [1])


@pytest.mark.parametrize("value,expected", [(3.0, [3]), (1.0, [1]), (2.5, None), (0.0, None), (-1.0, None)])
def test_cf_hybrid_decode_scalar_coordinate_levels_from_value(value, expected):
    ds = _cmip6_dataset().isel(lev=1)
    ds = ds.assign_coords(lev=((), value, ds["lev"].attrs))

    d = CLS.from_xarray(ds, "lev")
    _assert_one_level(d)
    if expected is None:
        assert d.levels is None
        np.testing.assert_array_equal(d._provisional, [1])
    else:
        assert d.levels.shape == (1,)
        np.testing.assert_array_equal(d.levels, expected)


def test_cf_hybrid_decode_scalar_coordinate_model_level_number():
    # a scalar model_level_number variable gives the level number, whatever the coordinate value
    ds = _cmip6_dataset().isel(lev=1)
    ds = ds.assign_coords(mln=((), 42, {"standard_name": "model_level_number"}))
    d = CLS.from_xarray(ds, "lev")
    assert d.levels.shape == (1,)
    np.testing.assert_array_equal(d.levels, [42])

    # a model_level_number variable of another layout is not the level number of a scalar coordinate
    ds = _cmip6_dataset().isel(lev=1)
    ds = ds.assign_coords(mln=("x", [42], {"standard_name": "model_level_number"}))
    assert CLS.from_xarray(ds, "lev").levels is None


def test_cf_hybrid_decode_scalar_coordinate_a_form():
    # the "a" form with p0 and bounds terms of a transposed layout: 1D of size 2 for a scalar coordinate
    ds = _cesm_dataset()
    hyai = np.array([[0.0, 0.01], [0.01, 0.02], [0.02, 0.0]])
    hybi = np.array([[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])
    ds["hyai"] = (("lev", "nbnd"), hyai)
    ds["hybi"] = (("nbnd", "lev"), hybi.T)
    ds["lev_bnds"] = (("lev", "nbnd"), hyai + hybi, {"formula_terms": "a: hyai b: hybi p0: P0 ps: PS"})
    ds["lev"].attrs["bounds"] = "lev_bnds"
    ref = CLS.from_xarray(ds, "lev")

    d = CLS.from_xarray(ds.isel(lev=1), "lev")
    _assert_one_level(d)
    assert d.p0 == ref.p0
    np.testing.assert_array_equal(d.ap, ref.ap[[1]])
    np.testing.assert_array_equal(d.b, ref.b[[1]])
    np.testing.assert_array_equal(d.ap_bnds, ref.ap_bnds[[1]])
    np.testing.assert_array_equal(d.b_bnds, ref.b_bnds[[1]])

    # omitted terms are zero arrays of the normalised shapes
    ds = ds.isel(lev=1)
    ds["lev"].attrs["formula_terms"] = "b: hybm ps: PS"
    ds["lev_bnds"].attrs["formula_terms"] = "b: hybi ps: PS"
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap, np.zeros(1))
    np.testing.assert_array_equal(d.ap_bnds, np.zeros((1, 2)))
    np.testing.assert_array_equal(d.b_bnds, ref.b_bnds[[1]])


@pytest.mark.parametrize(
    "name,dims,shape,match",
    [
        # a term variable of a scalar coordinate must be a scalar
        ("ap", ("x",), (1,), "must be a scalar, got dims"),
        ("b", ("x",), (2,), "must be a scalar, got dims"),
        ("b", ("x", "bnds"), (1, 2), "must be a scalar, got dims"),
        # a bounds term variable must be 1D of size 2
        ("ap_bnds", (), (), "must be 1D of size 2, got dims"),
        ("b_bnds", ("x", "bnds"), (1, 2), "must be 1D of size 2, got dims"),
        ("ap_bnds", ("x",), (3,), r"must have shape \(2,\)"),
    ],
)
def test_cf_hybrid_decode_scalar_coordinate_term_errors(name, dims, shape, match):
    ds = _cmip6_dataset().isel(lev=1)
    ds[name] = (dims, np.full(shape, 0.5), ds[name].attrs)

    with pytest.raises(ValueError, match=match):
        CLS.from_xarray(ds, "lev")
    with pytest.raises(ValueError, match=match):
        decode_parametric_vertical(ds, "lev")


@pytest.mark.parametrize(
    "dims,values,match",
    [
        ((), 0.5, "must be 1D of size 2, got dims"),
        (("x", "bnds"), [[0.0, 1.0]], "must be 1D of size 2, got dims"),
        (("x",), [0.0, 1.0, 2.0], r"must have shape \(2,\)"),
        (("bnds",), [np.nan, np.nan], "non-finite"),
    ],
)
def test_cf_hybrid_decode_scalar_coordinate_level_bounds_errors(dims, values, match):
    ds = _cmip6_dataset().isel(lev=1)
    ds["lev_bnds"] = (dims, np.array(values), ds["lev_bnds"].attrs)
    with pytest.raises(ValueError, match=match) as e:
        CLS.from_xarray(ds, "lev")
    assert "'lev_bnds'" in str(e.value)


def test_cf_hybrid_decode_1d_coordinate_layout_errors():
    # the layout of a 1D coordinate is not relaxed: the terms are 1D with the level dimension, the bounds 2D
    ds = _cmip6_dataset()
    ds["ap"] = ((), 1000.0, ds["ap"].attrs)
    with pytest.raises(ValueError, match="must be 1D with dimension 'lev', got dims"):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["ap_bnds"] = ("bnds", np.zeros(2), ds["ap_bnds"].attrs)
    with pytest.raises(ValueError, match="must be 2D with dimension 'lev', got dims"):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["lev_bnds"] = ("bnds", np.zeros(2), ds["lev_bnds"].attrs)
    with pytest.raises(ValueError, match="Level bounds variable 'lev_bnds' must be 2D with dimension 'lev'"):
        CLS.from_xarray(ds, "lev")

    ds = _cmip6_dataset()
    ds["lev_bnds"] = (("lev", "three"), np.zeros((3, 3)), ds["lev_bnds"].attrs)
    with pytest.raises(ValueError, match=r"must have shape \(3, 2\)"):
        CLS.from_xarray(ds, "lev")


def test_cf_hybrid_decode_coordinate_not_1d_or_scalar():
    ds = _cmip6_dataset()
    ds["lev2d"] = (("x", "lev"), np.zeros((2, 3)), ds["lev"].attrs)
    with pytest.raises(ValueError, match="must be 1D or scalar"):
        CLS.from_xarray(ds, "lev2d")
    with pytest.raises(ValueError, match="must be 1D or scalar"):
        decode_parametric_vertical(ds, "lev2d")


def test_cf_hybrid_object_is_strictly_1d():
    # a 0D input is not accepted by the constructor, only by the reading of a dataset
    with pytest.raises(ValueError, match="1D"):
        CLS(1000.0, 0.5)
    with pytest.raises(ValueError, match="1D"):
        CLS([1000.0], [0.5], levels=1)
    with pytest.raises(ValueError, match="1D"):
        CLS.from_half_levels([0.0, 0.0], [0.0, 1.0], levels=1)

    np.testing.assert_array_equal(_as_levels([3, 1, 2]), [3, 1, 2])
    for bad in (1, np.float64(2.0), [[1, 2]], [[1], [2]]):
        with pytest.raises(ValueError, match="1D"):
            _as_levels(bad)


# ---------------------------------------------------------------------------
# second method of CF 7.1.4: the bounds are given by the "bounds" attribute of the term variables
# ---------------------------------------------------------------------------

# The level bounds variable has no formula_terms (datasets before CF 1.7), the term variables ap/a and b have
# a bounds attribute. The result must be the same as with the formula_terms of the bounds variable.


def _second_method(ds, level_bnds, terms):
    """Return a copy of ``ds`` with the bounds given by the second method.

    The ``formula_terms`` of the variable ``level_bnds`` are removed and the ``bounds`` attribute of each
    term variable is set, ``terms`` maps the names of the term variables to those of their bounds.
    """
    ds = ds.copy(deep=True)
    del ds[level_bnds].attrs["formula_terms"]
    for name, bnds in terms.items():
        ds[name].attrs["bounds"] = bnds
    return ds


def _encoded_second_method(m):
    return _second_method(m.encode(), "eta_bnds", {"ap": "ap_bnds", "b": "b_bnds"})


def _cmip6_second_method():
    return _second_method(_cmip6_dataset(), "lev_bnds", {"ap": "ap_bnds", "b": "b_bnds"})


def _as_read(ds, mode, tmp_path):
    """Return ``ds`` as read by xarray: "memory" (as is), "file" or "coords_all" (``decode_coords="all"``)."""
    if mode == "memory":
        return ds

    # xarray only moves the attributes to the encoding when all the variables of the formula terms exist
    ds = ds.copy(deep=True)
    ds["sp"] = (("lat",), np.array([100000.0, 95000.0]), {"units": "Pa"})
    ds.to_netcdf(tmp_path / "second_method.nc")
    with xr.open_dataset(tmp_path / "second_method.nc", decode_coords="all" if mode == "coords_all" else True) as f:
        return f.load()


def _assert_second_method_ignored(caplog, ds, reason, ref):
    """Check that ``ds`` is decoded without bounds, with a warning that gives ``reason``, as ``ref`` otherwise.

    The second method is optional, so a problem with its variables is never an error.
    """
    for decode in (lambda: CLS.from_xarray(ds, "lev"), lambda: decode_parametric_vertical(ds, "lev")):
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            d = decode()
        assert d.ap_bnds is None
        assert d.b_bnds is None
        _assert_same(ref, d, with_bounds=False)
        assert "bounds are ignored" in caplog.text
        assert reason in caplog.text


@pytest.mark.parametrize("mode", ["memory", "file", "coords_all"])
def test_cf_hybrid_decode_second_method_bounds(full_model, mode, tmp_path):
    ds = _as_read(_encoded_second_method(full_model), mode, tmp_path)
    assert "formula_terms" not in ds["eta_bnds"].attrs
    assert "formula_terms" not in ds["eta_bnds"].encoding
    if mode == "coords_all":
        assert "bounds" not in ds["ap"].attrs
        assert ds["ap"].encoding["bounds"] == "ap_bnds"

    for d in (CLS.from_xarray(ds, "eta"), decode_parametric_vertical(ds), decode_parametric_vertical(ds, "eta")):
        _assert_same(full_model, d)
        assert d.ap_bnds.shape == (137, 2)
        A, B = d.half_level_coefficients()
        np.testing.assert_array_equal(A, full_model.half_level_coefficients()[0])
        np.testing.assert_array_equal(B, full_model.half_level_coefficients()[1])


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("case", _VERTEX_CASES)
def test_cf_hybrid_decode_second_method_vertex_order(l137, case, reverse):
    # the vertices of each cell are put in level order, whatever the order in the dataset
    m = _vertex_models(l137)[case]
    ds = _encoded_second_method(m)
    if reverse:
        for name in ("ap_bnds", "b_bnds", "eta_bnds"):
            ds[name] = ds[name].copy(data=ds[name].values[:, ::-1])
        assert not np.array_equal(ds["eta_bnds"].values, m.encode()["eta_bnds"].values)

    _assert_same(m, CLS.from_xarray(ds, "eta"))

    # the same for a scalar coordinate
    for k in range(len(m)):
        d = CLS.from_xarray(ds.isel(level=k), "eta")
        _assert_one_level(d)
        _assert_same(_one_level_model(m, k), d)


@pytest.mark.parametrize("k", [0, 49, 136])
@pytest.mark.parametrize("mode", ["memory", "file", "coords_all"])
def test_cf_hybrid_decode_second_method_scalar_coordinate(full_model, k, mode, tmp_path):
    ds = _as_read(_encoded_second_method(full_model).isel(level=k), mode, tmp_path)
    assert ds["eta"].dims == ()
    assert ds["ap_bnds"].dims == ("bnds",)

    for d in (CLS.from_xarray(ds, "eta"), decode_parametric_vertical(ds)):
        _assert_one_level(d)
        _assert_same(_one_level_model(full_model, k), d)


def test_cf_hybrid_decode_second_method_same_as_first():
    # the same values as with the formula_terms of the bounds variable, on the hand-built CMIP dataset
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")
    assert ref.ap_bnds is not None

    ds = _cmip6_second_method()
    assert "formula_terms" not in ds["lev_bnds"].attrs
    _assert_same(ref, CLS.from_xarray(ds, "lev"))

    # one level
    ref = CLS.from_xarray(_cmip6_dataset().isel(lev=1), "lev")
    d = CLS.from_xarray(ds.isel(lev=1), "lev")
    _assert_one_level(d)
    _assert_same(ref, d)

    # the bounds attributes only in the encoding, as xarray.open_dataset(decode_coords="all") does
    for name in ("ap", "b"):
        ds[name].encoding["bounds"] = ds[name].attrs.pop("bounds")
    _assert_same(CLS.from_xarray(_cmip6_dataset(), "lev"), CLS.from_xarray(ds, "lev"))


def test_cf_hybrid_decode_second_method_transposed_bounds():
    ds = _cmip6_second_method()
    ds["ap_bnds"] = ds["ap_bnds"].transpose("bnds", "lev")
    ds["b_bnds"] = ds["b_bnds"].transpose("bnds", "lev")
    _assert_same(CLS.from_xarray(_cmip6_dataset(), "lev"), CLS.from_xarray(ds, "lev"))


def test_cf_hybrid_decode_second_method_a_form():
    # the "a" form with p0 (CESM style): ap = a * p0
    ds = _cesm_dataset()
    hyai = np.array([[0.0, 0.01], [0.01, 0.02], [0.02, 0.0]])
    hybi = np.array([[0.0, 0.0], [0.0, 0.5], [0.5, 1.0]])
    ds["hyai"] = (("lev", "nbnd"), hyai)
    ds["hybi"] = (("nbnd", "lev"), hybi.T)
    ds["lev_bnds"] = (("lev", "nbnd"), hyai + hybi, {"formula_terms": "a: hyai b: hybi p0: P0 ps: PS"})
    ds["lev"].attrs["bounds"] = "lev_bnds"
    ref = CLS.from_xarray(ds, "lev")
    assert ref.ap_bnds is not None

    ds = _second_method(ds, "lev_bnds", {"hyam": "hyai", "hybm": "hybi"})
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_allclose(d.ap_bnds, hyai * 100000.0)
    np.testing.assert_array_equal(d.b_bnds, hybi)
    _assert_same(ref, d)

    # a p0 in hPa converts the bounds too
    ds["P0"] = ((), 1000.0, {"units": "hPa"})
    _assert_same(ref, CLS.from_xarray(ds, "lev"))
    d = CLS.from_xarray(ds.isel(lev=2), "lev")
    _assert_one_level(d)
    np.testing.assert_array_equal(d.ap_bnds, ref.ap_bnds[[2]])
    np.testing.assert_array_equal(d.b_bnds, ref.b_bnds[[2]])

    # without p0 ap is zero, also in the bounds
    ds["lev"].attrs["formula_terms"] = "a: hyam b: hybm ps: PS"
    d = CLS.from_xarray(ds, "lev")
    assert d.p0 == 0.0
    np.testing.assert_array_equal(d.ap_bnds, np.zeros((3, 2)))
    np.testing.assert_array_equal(d.b_bnds, hybi)


def test_cf_hybrid_decode_second_method_omitted_terms():
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")

    # no b: zero in the bounds too, the bounds of b are not needed
    ds = _cmip6_second_method()
    ds["lev"].attrs["formula_terms"] = "ap: ap ps: ps"
    del ds["b"].attrs["bounds"]
    ap_bnds = np.array([[0.0, 1000.0], [1000.0, 3000.0], [3000.0, 6000.0]])
    ds["ap_bnds"] = (("lev", "bnds"), ap_bnds, ds["ap_bnds"].attrs)
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap_bnds, ap_bnds)
    np.testing.assert_array_equal(d.b_bnds, np.zeros((3, 2)))

    # no ap: zero in the bounds too
    ds = _cmip6_second_method()
    ds["lev"].attrs["formula_terms"] = "b: b ps: ps"
    del ds["ap"].attrs["bounds"]
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_array_equal(d.ap_bnds, np.zeros((3, 2)))
    np.testing.assert_array_equal(d.b_bnds, ref.b_bnds)

    # the p0 term is the same as for the coordinate
    ds = _cmip6_second_method()
    ds["p0"] = ((), 90000.0, {"units": "Pa"})
    ds["lev"].attrs["formula_terms"] = "ap: ap b: b ps: ps p0: p0"
    d = CLS.from_xarray(ds, "lev")
    assert d.p0 == 90000.0
    np.testing.assert_array_equal(d.ap_bnds, ref.ap_bnds)


def test_cf_hybrid_decode_second_method_units_of_parent(caplog):
    # a bounds variable without units has those of its term variable (CF 7.1), a bounds variable with units its own
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")
    ds = _cmip6_second_method()
    ds["ap"] = ("lev", ds["ap"].values / 100.0, {**ds["ap"].attrs, "units": "hPa"})
    ds["ap_bnds"] = (("lev", "bnds"), ds["ap_bnds"].values / 100.0)
    d = CLS.from_xarray(ds, "lev")
    np.testing.assert_allclose(d.ap, ref.ap)
    np.testing.assert_allclose(d.ap_bnds, ref.ap_bnds)
    np.testing.assert_array_equal(d.b_bnds, ref.b_bnds)

    ds["ap_bnds"].attrs["units"] = "Pa"
    np.testing.assert_allclose(CLS.from_xarray(ds, "lev").ap_bnds, ref.ap_bnds / 100.0)

    # the units of the bounds variable are checked as those of any term: wrong units, no bounds and a warning
    ds = _cmip6_second_method()
    ds["b_bnds"].attrs["units"] = "Pa"
    _assert_second_method_ignored(caplog, ds, "'b_bnds' of formula term 'b' must be dimensionless, got units 'Pa'", ref)

    # nothing is inherited with the first method when the term variable does not refer to the bounds variable
    ds = _cmip6_dataset()
    ds["ap"].attrs["units"] = "hPa"
    del ds["ap_bnds"].attrs["units"]
    np.testing.assert_array_equal(CLS.from_xarray(ds, "lev").ap_bnds, ref.ap_bnds)


def test_cf_hybrid_decode_second_method_missing_term_bounds(caplog):
    # the bounds of a vertical term are missing: no bounds, a warning
    for removed in (("ap",), ("b",), ("ap", "b")):
        ds = _cmip6_second_method()
        for name in removed:
            del ds[name].attrs["bounds"]

        caplog.clear()
        with caplog.at_level(logging.WARNING):
            d = CLS.from_xarray(ds, "lev")
        assert d.ap_bnds is None
        assert d.b_bnds is None
        assert "formula_terms" in caplog.text
        assert "no bounds attribute" in caplog.text
        for name in removed:
            assert repr(name) in caplog.text
        np.testing.assert_array_equal(d.ap, _cmip6_dataset()["ap"].values)

    # the same for a scalar coordinate
    ds = _cmip6_second_method().isel(lev=1)
    del ds["b"].attrs["bounds"]
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        d = CLS.from_xarray(ds, "lev")
    _assert_one_level(d, with_bounds=False)
    assert "no bounds attribute" in caplog.text

    # a bounds attribute which is not a variable name is not a bounds variable
    for value in ("", np.array(["b_bnds"]), 3):
        ds = _cmip6_second_method()
        ds["b"].attrs["bounds"] = value
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            assert CLS.from_xarray(ds, "lev").b_bnds is None
        assert "no bounds attribute" in caplog.text

    # no vertical term at all
    ds = _cmip6_second_method()
    ds["lev"].attrs["formula_terms"] = "ps: ps"
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        assert CLS.from_xarray(ds, "lev").ap_bnds is None
    assert "no bounds attribute" in caplog.text


def test_cf_hybrid_decode_second_method_needs_level_bounds():
    # the bounds are those of the coordinate: without its bounds attribute (or with a variable that does not exist)
    # the term bounds are not used
    ds = _cmip6_second_method()
    del ds["lev"].attrs["bounds"]
    d = CLS.from_xarray(ds, "lev")
    assert d.ap_bnds is None
    assert d.b_bnds is None

    ds = _cmip6_second_method()
    ds["lev"].attrs["bounds"] = "nothing"
    assert CLS.from_xarray(ds, "lev").ap_bnds is None


def test_cf_hybrid_decode_second_method_invalid_is_ignored(caplog):
    # the second method is optional: the term bounds are validated as with the first method, but a problem gives
    # no bounds and a warning that names the variable and the reason, never an error (the reader would then drop
    # the whole coordinate, which it does not for a dataset without bounds)
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")

    def check(reason, **variables):
        ds = _cmip6_second_method()
        for name, (dims, values) in variables.items():
            ds[name] = (dims, np.array(values), ds[name].attrs)
        _assert_second_method_ignored(caplog, ds, reason, ref)

    # not 2D with the level dimension
    check(
        "Bounds variable 'ap_bnds' of formula term 'ap' must be 2D with dimension 'lev', got dims ('bnds',)",
        ap_bnds=(("bnds",), [0.0, 1.0]),
    )
    check(
        "Bounds variable 'b_bnds' of formula term 'b' must be 2D with dimension 'lev', got dims ('x', 'bnds')",
        b_bnds=(("x", "bnds"), np.zeros((3, 2))),
    )
    check(
        "Bounds variable 'ap_bnds' of formula term 'ap' must be 2D with dimension 'lev', got dims ('lev',)",
        ap_bnds=(("lev",), np.zeros(3)),
    )
    # wrong shape
    check(
        "Bounds variable 'b_bnds' of formula term 'b' must have shape (3, 2), got (3, 3)",
        b_bnds=(("lev", "three"), np.zeros((3, 3))),
    )
    # not finite, not numeric
    check(
        "Variable 'ap_bnds' of formula term 'ap' has missing or non-finite values",
        ap_bnds=(("lev", "bnds"), np.full((3, 2), np.nan)),
    )
    check("Variable 'b_bnds' of formula term 'b' is not numeric", b_bnds=(("lev", "bnds"), np.full((3, 2), "x")))
    # the level bounds variable is also validated
    check(
        "Level bounds variable 'lev_bnds' must be 2D with dimension 'lev', got dims ('bnds',)",
        lev_bnds=(("bnds",), [0.0, 1.0]),
    )

    # the variable of the bounds does not exist
    ds = _cmip6_second_method()
    ds["b"].attrs["bounds"] = "nothing"
    _assert_second_method_ignored(caplog, ds, "Variable 'nothing' of formula term 'b' not found in dataset", ref)

    # the bounds attribute is in the encoding
    ds = _cmip6_second_method()
    ds["ap"].encoding["bounds"] = ds["ap"].attrs.pop("bounds")
    ds["ap_bnds"] = (("bnds",), [0.0, 1.0], ds["ap_bnds"].attrs)
    _assert_second_method_ignored(caplog, ds, "Bounds variable 'ap_bnds' of formula term 'ap' must be 2D", ref)

    # scalar coordinate: the bounds terms must be 1D of size 2
    ref1 = CLS.from_xarray(_cmip6_dataset().isel(lev=1), "lev")
    ds = _cmip6_second_method().isel(lev=1)
    ds["ap_bnds"] = ((), 0.5, ds["ap_bnds"].attrs)
    _assert_second_method_ignored(
        caplog, ds, "Bounds variable 'ap_bnds' of formula term 'ap' must be 1D of size 2, got dims ()", ref1
    )

    ds = _cmip6_second_method().isel(lev=1)
    ds["b_bnds"] = (("x",), [0.0, 0.5, 1.0], ds["b_bnds"].attrs)
    _assert_second_method_ignored(
        caplog, ds, "Bounds variable 'b_bnds' of formula term 'b' must have shape (2,), got (3,)", ref1
    )

    ds = _cmip6_second_method().isel(lev=1)
    ds["lev_bnds"] = ((), 0.5)
    _assert_second_method_ignored(
        caplog, ds, "Level bounds variable 'lev_bnds' must be 1D of size 2, got dims ()", ref1
    )


def test_cf_hybrid_decode_both_methods(caplog):
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")

    # consistent: the same result, no warning
    ds = _cmip6_dataset()
    ds["ap"].attrs["bounds"] = "ap_bnds"
    ds["b"].attrs["bounds"] = "b_bnds"
    with caplog.at_level(logging.WARNING):
        d = CLS.from_xarray(ds, "lev")
    _assert_same(ref, d)
    assert caplog.text == ""

    # the formula_terms of the bounds variable are used, the attributes that differ are reported
    ds["ap"].attrs["bounds"] = "b_bnds"
    ds["b"].attrs["bounds"] = "ap_bnds"
    with caplog.at_level(logging.WARNING):
        d = CLS.from_xarray(ds, "lev")
    _assert_same(ref, d)
    assert caplog.text.count("differs from the") == 2
    assert "'ap'" in caplog.text
    assert "'b'" in caplog.text

    # the bounds attribute of only one of the terms
    ds = _cmip6_dataset()
    ds["ap"].attrs["bounds"] = "ap_bnds"
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        d = CLS.from_xarray(ds, "lev")
    _assert_same(ref, d)
    assert caplog.text == ""

    # the errors of the first method are kept (the second method only warns)
    ds = _cmip6_second_method()
    ds["lev_bnds"].attrs["formula_terms"] = "ap: ap_bnds b: b_bnds ps: other"
    with pytest.raises(ValueError, match="'ps' term of the bounds variable"):
        CLS.from_xarray(ds, "lev")

    for name, dims, values in (
        ("ap_bnds", ("bnds",), [0.0, 1.0]),
        ("b_bnds", ("lev", "three"), np.zeros((3, 3))),
        ("ap_bnds", ("lev", "bnds"), np.full((3, 2), np.nan)),
    ):
        ds = _cmip6_dataset()
        ds["ap"].attrs["bounds"] = "ap_bnds"
        ds["b"].attrs["bounds"] = "b_bnds"
        ds[name] = (dims, np.array(values), ds[name].attrs)
        with pytest.raises(ValueError, match=f"Bounds variable '{name}'|non-finite"):
            CLS.from_xarray(ds, "lev")
        with pytest.raises(ValueError, match=f"Bounds variable '{name}'|non-finite"):
            decode_parametric_vertical(ds, "lev")

    # a bounds attribute of a term variable that names a missing variable is not used with the first method
    ds = _cmip6_dataset()
    ds["b"].attrs["bounds"] = "nothing"
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        _assert_same(ref, CLS.from_xarray(ds, "lev"))
    assert caplog.text.count("differs from the") == 1


def test_cf_hybrid_decode_first_method_non_string_term_bounds_attribute(caplog):
    # a bounds attribute that is not a string (an array, a number) cannot name a variable: with the first method
    # it is ignored (not compared with the formula_terms of the bounds variable), the decode succeeds
    ref = CLS.from_xarray(_cmip6_dataset(), "lev")
    for value in (np.array(["ap_bnds", "b_bnds"]), np.array([1.0, 2.0]), 3, 2.5, ["ap_bnds"], b"ap_bnds"):
        ds = _cmip6_dataset()
        ds["ap"].attrs["bounds"] = value
        ds["b"].attrs["bounds"] = value
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            d = CLS.from_xarray(ds, "lev")
            d2 = decode_parametric_vertical(ds, "lev")
        _assert_same(ref, d)
        _assert_same(ref, d2)
        assert caplog.text == ""

    # also in the encoding
    ds = _cmip6_dataset()
    ds["ap"].encoding["bounds"] = np.array(["ap_bnds"])
    _assert_same(ref, CLS.from_xarray(ds, "lev"))
