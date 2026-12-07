#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Tests for the CF hybrid sigma-pressure parametric vertical coordinate added by the xr_engine."""

import contextlib
import copy
import datetime
import logging
import warnings

import numpy as np
import pytest
from xr_engine_fixtures import load_grib_data

import earthkit.data as ekd
from earthkit.data.field.cf import decode_parametric_vertical, parse_formula_terms

PARAMETRIC_LOGGER = "earthkit.data.xr_engine.parametric"

# standard names of the surface pressure variables. The one of sp is the cfName of ecCodes. lnsp has no
# standard name in GRIB: the one here is only given to some synthetic fields
SP = "surface_air_pressure"
LNSP = "logarithm_of_surface_air_pressure"

# start of the UserWarning emitted when no surface pressure variable is found
MISSING_PS = "No surface pressure variable found"

# attributes of the coordinate "ps" computed from lnsp (besides the comment)
PS_ATTRS = {"standard_name": SP, "units": "Pa", "long_name": "surface air pressure"}

# attributes of the integer level dimension coordinate
LEVEL_ATTRS = {
    "standard_name": "model_level_number",
    "long_name": "model level number",
    "units": "1",
    "positive": "down",
}

# attributes of the auxiliary parametric coordinate "eta"
CF_ATTRS = {
    "standard_name": "atmosphere_hybrid_sigma_pressure_coordinate",
    "units": "1",
    "positive": "down",
    "axis": "Z",
    "computed_standard_name": "air_pressure",
}

P0 = 101325.0

# synthetic half level coefficients, 11 model levels
A11 = np.linspace(0.0, 2000.0, 12) ** 1.1
B11 = np.linspace(0.0, 1.0, 12) ** 2
A11_OTHER = A11 + 1.0


def ml_fieldlist():
    ds, _ = load_grib_data("ml_data.grib", "file", folder="data")
    return ds


def ml_coefficients(fl):
    A, B = fl.sel({"parameter.variable": "t"})[0].vertical.coefficients()
    return np.asarray(A, dtype=np.float64), np.asarray(B, dtype=np.float64)


def synthetic_fieldlist(
    A=A11,
    B=B11,
    levels=range(1, 12),
    variables=("t",),
    members=(None,),
    level_type="hybrid",
    coefficients=True,
):
    fields = []
    for member in members:
        for variable in variables:
            for lev in levels:
                vertical = {"level": lev, "level_type": level_type}
                if coefficients and level_type == "hybrid":
                    vertical["coefficients"] = (A, B)

                kwargs = {}
                if member is not None:
                    kwargs["ensemble"] = {"member": member}

                fields.append(
                    ekd.Field.from_components(
                        values=np.array([lev, lev + 1, lev + 2], dtype=np.float64),
                        parameter={"variable": variable, "units": "K"},
                        vertical=vertical,
                        **kwargs,
                    )
                )
    return ekd.FieldList.from_fields(fields)


def synthetic_fields(
    variable,
    levels=range(1, 12),
    member=None,
    level_type="hybrid",
    standard_name=None,
    time=None,
    values=3,
):
    """Return the list of the fields of a variable, one for each level."""
    fields = []
    for lev in levels:
        vertical = {"level": lev, "level_type": level_type}
        if level_type == "hybrid":
            vertical["coefficients"] = (A11, B11)

        kwargs = {}
        if member is not None:
            kwargs["ensemble"] = {"member": member}
        if time is not None:
            kwargs["time"] = {"valid_datetime": time}

        parameter = {"variable": variable, "units": "K"}
        if standard_name is not None:
            parameter["standard_name"] = standard_name

        fields.append(
            ekd.Field.from_components(
                values=np.arange(values, dtype=np.float64) + lev,
                parameter=parameter,
                vertical=vertical,
                **kwargs,
            )
        )
    return fields


def synthetic_sp_fields(variable="sp", standard_name=SP, member=None, time=None, values=3):
    """Return the list with the single surface field of a surface pressure variable."""
    return synthetic_fields(
        variable, levels=[0], member=member, level_type="surface", standard_name=standard_name, time=time, values=values
    )


def combine(*fields):
    return ekd.FieldList.from_fields([f for x in fields for f in x])


def ml_t_fields():
    return list(ml_fieldlist().sel({"parameter.variable": "t"}))


def ml_lnsp_field():
    return next(f for f in ml_fieldlist() if f.get("parameter.variable") == "lnsp")


def ml_sp_field():
    """Return an sp field: the lnsp field of ml_data.grib with the paramId of sp."""
    sp = ml_lnsp_field().set({"metadata.paramId": 134})
    assert sp.get("parameter.variable") == "sp"
    assert sp.get("parameter.standard_name") == SP
    return sp


def ps_warnings(records):
    return [r for r in records if issubclass(r.category, UserWarning) and str(r.message).startswith(MISSING_PS)]


@contextlib.contextmanager
def no_ps_warning():
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        yield
    assert not ps_warnings(records)


def to_xarray_missing_ps(fl, count=1, **kwargs):
    """Call to_xarray(), which must emit ``count`` warnings about the missing surface pressure."""
    with pytest.warns(UserWarning, match=MISSING_PS) as records:
        ds = fl.to_xarray(**kwargs)
    assert len(ps_warnings(records)) == count
    return ds


def check_hybrid(ds, level, A, B, ref_levels=None):
    """Check the integer level and the CF hybrid auxiliary coordinate on dimension ``level``.

    The surface pressure term is only checked to be the same in ``eta`` and its bounds, see the
    ``check_ps_*`` functions. Return the final names of the terms.
    """
    levels = np.asarray(ds[level].values)
    if ref_levels is not None:
        assert levels.tolist() == list(ref_levels)

    # the dimension coordinate only has the integer model level numbers
    assert ds[level].dtype.kind == "i"
    assert ds[level].attrs == LEVEL_ATTRS
    assert level in ds.indexes

    # the parametric coordinate is an auxiliary coordinate
    eta_name = "eta"
    for name in ds.coords:
        if name != level and ds[name].attrs.get("standard_name") == CF_ATTRS["standard_name"]:
            eta_name = name
    eta = ds[eta_name]
    assert eta.dims == (level,)
    assert eta_name not in ds.indexes
    attrs = eta.attrs
    assert CF_ATTRS.items() <= attrs.items()
    assert attrs["long_name"]

    terms = parse_formula_terms(attrs["formula_terms"])
    assert set(terms) == {"ap", "b", "ps", "p0"}

    exp_ap_bnds = np.stack([A[levels - 1], A[levels]], axis=1)
    exp_b_bnds = np.stack([B[levels - 1], B[levels]], axis=1)

    ap = ds[terms["ap"]]
    assert ap.dims == (level,)
    np.testing.assert_allclose(ap.values, exp_ap_bnds.mean(axis=1))
    b = ds[terms["b"]]
    assert b.dims == (level,)
    np.testing.assert_allclose(b.values, exp_b_bnds.mean(axis=1))

    p0 = ds[terms["p0"]]
    assert p0.dims == ()
    assert float(p0) == P0

    # eta = ap/p0 + b
    np.testing.assert_allclose(eta.values, ap.values / P0 + b.values)

    # the bounds belong to eta, the level coordinate has none
    assert "bounds" not in ds[level].attrs
    assert "formula_terms" not in ds[level].attrs
    bnds = ds[attrs["bounds"]]
    assert len(bnds.dims) == 2 and bnds.dims[0] == level
    bdim = bnds.dims[1]
    assert bdim != level
    assert ds.sizes[bdim] == 2

    bterms = parse_formula_terms(bnds.attrs["formula_terms"])
    assert set(bterms) == {"ap", "b", "ps", "p0"}
    assert bterms["ps"] == terms["ps"]
    assert bterms["p0"] == terms["p0"]
    ap_bnds = ds[bterms["ap"]]
    b_bnds = ds[bterms["b"]]
    assert ap_bnds.dims == (level, bdim)
    assert b_bnds.dims == (level, bdim)
    np.testing.assert_allclose(ap_bnds.values, exp_ap_bnds)
    np.testing.assert_allclose(b_bnds.values, exp_b_bnds)
    np.testing.assert_allclose(bnds.values, ap_bnds.values / P0 + b_bnds.values)

    # all the added variables are coordinates. The surface pressure is not one of them: it is a data variable,
    # or a coordinate computed from a data variable, or it is missing
    added = {
        eta_name,
        *(v for k, v in terms.items() if k != "ps"),
        attrs["bounds"],
        *(v for k, v in bterms.items() if k != "ps"),
    }
    for name in added:
        assert name in ds.coords, name
        assert name not in ds.data_vars, name

    return {
        **terms,
        "eta": eta_name,
        "bounds": attrs["bounds"],
        "ap_bnds": bterms["ap"],
        "b_bnds": bterms["b"],
        "bnds": bdim,
    }


def check_ps_missing(ds, names):
    """The "ps" term refers to a variable that is not in the dataset (no variable, coordinate or dimension)."""
    ps = names["ps"]
    assert ps not in ds.variables
    assert ps not in ds.coords
    assert ps not in ds.data_vars
    assert ps not in ds.dims


def check_ps_sp(ds, names, sp="sp"):
    """The "ps" term refers to the surface pressure data variable ``sp``, nothing was added."""
    assert names["ps"] == sp
    assert sp in ds.data_vars
    assert sp not in ds.coords
    if sp != "ps":
        assert "ps" not in ds.variables


def check_ps_lnsp(ds, names, lnsp="lnsp", ps="ps"):
    """The "ps" term refers to the new coordinate ``ps`` = exp(lnsp)."""
    assert names["ps"] == ps
    assert ps in ds.coords
    assert ps not in ds.data_vars
    assert ps not in ds.indexes

    var = ds[ps]
    assert var.dims == ds[lnsp].dims
    assert var.dtype == ds[lnsp].dtype
    assert var.attrs == {**PS_ATTRS, "comment": f"computed as exp({lnsp})"}
    np.testing.assert_array_equal(var.values, np.exp(ds[lnsp].values))

    # lnsp is a data variable, it is not changed
    assert lnsp in ds.data_vars
    assert lnsp not in ds.coords


def check_no_hybrid(ds):
    for name in ("eta", "eta_bnds", "ap", "b", "p0", "ps", "ap_bnds", "b_bnds", "bnds"):
        assert name not in ds.variables, name
        assert name not in ds.dims, name
    for var in ds.variables.values():
        assert "formula_terms" not in var.attrs
        assert "bounds" not in var.attrs


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_level(allow_holes, lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    # lnsp is found: no warning
    with no_ps_warning():
        ds = fl.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["lnsp", "t"]
    assert ds["t"].dims == ("level", "latitude", "longitude")
    # lnsp is found with its metadata: the GRIB lnsp has no standard name
    assert "standard_name" not in ds["lnsp"].attrs

    names = check_hybrid(ds, "level", A, B)
    # the ps term refers to the coordinate ps = exp(lnsp)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("latitude", "longitude")
    assert names == {
        "ap": "ap",
        "b": "b",
        "ps": "ps",
        "p0": "p0",
        "eta": "eta",
        "bounds": "eta_bnds",
        "ap_bnds": "ap_bnds",
        "b_bnds": "b_bnds",
        "bnds": "bnds",
    }
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert ds["eta"].attrs["bounds"] == "eta_bnds"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    assert "level_bnds" not in ds.variables
    # the levels are still the model level numbers
    assert ds["level"].values.tolist() == list(
        fl.sel({"parameter.variable": "t"}).unique("vertical.level")["vertical.level"]
    )
    assert ds["level"].dtype.kind == "i"


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_level_per_type(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(level_dim_mode="level_per_type", lazy_load=lazy_load)

    assert "level" not in ds.dims
    assert sorted(ds.data_vars) == ["lnsp", "t"]
    names = check_hybrid(ds, "hybrid", A, B)
    check_ps_lnsp(ds, names)
    assert names["eta"] == "eta"
    assert names["bounds"] == "eta_bnds"
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert "hybrid_bnds" not in ds.variables


@pytest.mark.cache
def test_xr_engine_hybrid_level_and_type_skipped():
    ds = ml_fieldlist().to_xarray(level_dim_mode="level_and_type")
    assert "level_and_type" in ds.dims
    check_no_hybrid(ds)


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_release_source(lazy_load):
    fl = ml_fieldlist()
    fl_ref = ml_fieldlist()
    A, B = ml_coefficients(fl_ref)

    ds = fl.to_xarray(lazy_load=lazy_load, release_source=True)
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)

    ref = fl_ref.sel({"parameter.variable": "t"}).order_by("vertical.level").to_numpy()
    np.testing.assert_allclose(ds["t"].values, ref)


@pytest.mark.cache
@pytest.mark.parametrize("name", ["b", "ps", "eta"])
def test_xr_engine_hybrid_clash_variable(name):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(rename_variables={"t": name})

    assert name in ds.data_vars
    assert ds[name].dims == ("level", "latitude", "longitude")

    names = check_hybrid(ds, "level", A, B)
    assert names[name] == f"{name}_1"
    # ml_data.grib has lnsp, so the ps coordinate = exp(lnsp) is added, with the next free name when "ps"
    # is the name of the renamed t
    check_ps_lnsp(ds, names, ps="ps_1" if name == "ps" else "ps")
    if name == "eta":
        assert ds["eta_1"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
        assert ds["eta_1"].attrs["bounds"] == "eta_bnds"
    else:
        assert ds["eta"].attrs["formula_terms"] == (
            "ap: ap b: b_1 ps: ps p0: p0" if name == "b" else "ap: ap b: b ps: ps_1 p0: p0"
        )
    # the data variable keeps its name and data
    assert name not in ds.coords
    assert ds[name].attrs.get("standard_name") != CF_ATTRS["standard_name"]
    assert ds[name].attrs["standard_name"] == "air_temperature"


@pytest.mark.cache
@pytest.mark.parametrize("level_name", ["ap", "bnds", "eta"])
def test_xr_engine_hybrid_clash_level_dim(level_name):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(rename_dims={"level": level_name})

    assert level_name in ds.dims
    assert "level" not in ds.dims
    names = check_hybrid(ds, level_name, A, B)
    check_ps_lnsp(ds, names)
    # the level dimension is never used as the name of a term, bounds variable or bounds dimension
    assert level_name not in names.values()
    if level_name == "ap":
        assert names["ap"] == "ap_1"
    elif level_name == "eta":
        assert names["eta"] == "eta_1"
    else:
        assert names["bnds"] == "bnds_1"


@pytest.mark.cache
def test_xr_engine_hybrid_clash_level_dim_ps():
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    # the dimension is named like the new coordinate: the next free name is used
    ds = fl.to_xarray(rename_dims={"level": "ps"})

    assert "ps" in ds.dims
    names = check_hybrid(ds, "ps", A, B)
    check_ps_lnsp(ds, names, ps="ps_1")
    assert ds["ps"].dims == ("ps",)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps_1 p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps_1 p0: p0"


@pytest.mark.cache
def test_xr_engine_hybrid_rename_horizontal_dims():
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(rename_dims={"latitude": "lat", "longitude": "lon"})

    assert ds["t"].dims == ("level", "lat", "lon")
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("lat", "lon")
    assert dict(ds["ps"].sizes) == {"lat": 7, "lon": 5}


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_flatten_values(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(flatten_values=True, lazy_load=lazy_load)

    assert ds["t"].dims == ("level", "values")
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("values",)
    assert dict(ds["ps"].sizes) == {"values": 35}


@pytest.mark.cache
def test_xr_engine_hybrid_split_dims_variable():
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    # lnsp goes to another dataset than t, so t does not have a surface pressure
    with pytest.warns(UserWarning, match=MISSING_PS) as records:
        datasets, split_coords = fl.to_xarray(split_dims="parameter.variable")
    assert len(datasets) == 2

    by_var = {next(iter(ds.data_vars)): ds for ds in datasets}
    assert sorted(by_var) == ["lnsp", "t"]

    # lnsp has a single level that is squeezed, there is no hybrid coordinate in its dataset and no warning for it
    check_no_hybrid(by_var["lnsp"])
    # one warning for the only level dimension, the one of the dataset of t
    assert len(ps_warnings(records)) == 1
    names = check_hybrid(by_var["t"], "level", A, B)
    check_ps_missing(by_var["t"], names)
    assert names["ps"] == "ps"


@pytest.mark.parametrize("direct_backend", [True, False])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_split_dims_member(lazy_load, direct_backend):
    fl = synthetic_fieldlist(members=(0, 1))

    # a warning for the level dimension of each dataset
    with pytest.warns(UserWarning, match=MISSING_PS) as records:
        datasets, split_coords = fl.to_xarray(
            split_dims="ensemble.member", lazy_load=lazy_load, direct_backend=direct_backend
        )
    assert len(ps_warnings(records)) == 2
    assert len(datasets) == 2
    for ds in datasets:
        assert ds["t"].dims == ("level", "values")
        names = check_hybrid(ds, "level", A11, B11, ref_levels=range(1, 12))
        check_ps_missing(ds, names)


@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_synthetic(allow_holes, lazy_load):
    fl = synthetic_fieldlist(variables=("t", "q"), members=(0, 1))

    ds = to_xarray_missing_ps(fl, allow_holes=allow_holes, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["q", "t"]
    assert ds["t"].dims == ("member", "level", "values")
    names = check_hybrid(ds, "level", A11, B11, ref_levels=range(1, 12))
    check_ps_missing(ds, names)


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_synthetic_subset_of_levels(lazy_load):
    levels = [3, 5, 6, 10]
    fl = synthetic_fieldlist(levels=levels)

    ds = to_xarray_missing_ps(fl, lazy_load=lazy_load)
    names = check_hybrid(ds, "level", A11, B11, ref_levels=levels)
    check_ps_missing(ds, names)


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_single_level(lazy_load):
    fl = synthetic_fieldlist(levels=[4])

    # squeezed: no level dimension, so nothing is added
    ds = fl.to_xarray(lazy_load=lazy_load)
    assert "level" not in ds.dims
    check_no_hybrid(ds)

    # retained as a dimension
    ds = to_xarray_missing_ps(fl, lazy_load=lazy_load, ensure_dims=["level"])
    assert ds.sizes["level"] == 1
    names = check_hybrid(ds, "level", A11, B11, ref_levels=[4])
    check_ps_missing(ds, names)


def test_xr_engine_hybrid_no_coefficients():
    fl = synthetic_fieldlist(coefficients=False)

    ds = fl.to_xarray()

    assert ds.sizes["level"] == 11
    check_no_hybrid(ds)
    assert sorted(ds.coords) == ["level"]

    # the level is still an integer model level number
    assert ds["level"].dtype.kind == "i"
    assert ds["level"].values.tolist() == list(range(1, 12))
    assert ds["level"].attrs == LEVEL_ATTRS


def test_xr_engine_hybrid_pressure_levels():
    fl = synthetic_fieldlist(level_type="pressure", levels=[300, 500, 700])

    ds = fl.to_xarray()

    assert ds.sizes["level"] == 3
    check_no_hybrid(ds)
    assert sorted(ds.coords) == ["level"]

    from earthkit.data.field.component.level_type import get_level_type

    assert ds["level"].attrs == get_level_type("pressure").cf


def test_xr_engine_hybrid_mixed_level_types():
    fl = ekd.FieldList.from_fields(
        list(synthetic_fieldlist(variables=("t",), levels=range(1, 6)))
        + list(synthetic_fieldlist(variables=("u",), levels=range(1, 6), level_type="pressure"))
    )

    ds = fl.to_xarray()

    assert sorted(ds.data_vars) == ["t", "u"]
    assert ds.sizes["level"] == 5
    check_no_hybrid(ds)


def test_xr_engine_hybrid_different_coefficients(caplog):
    fl = ekd.FieldList.from_fields(
        list(synthetic_fieldlist(variables=("t",), A=A11, B=B11))
        + list(synthetic_fieldlist(variables=("q",), A=A11_OTHER, B=B11))
    )

    with caplog.at_level(logging.WARNING, logger=PARAMETRIC_LOGGER):
        with no_ps_warning():
            ds = fl.to_xarray()

    records = [r for r in caplog.records if r.name == PARAMETRIC_LOGGER and r.levelno == logging.WARNING]
    assert len(records) == 1
    assert "differ" in records[0].getMessage()

    assert sorted(ds.data_vars) == ["q", "t"]
    check_no_hybrid(ds)


def test_xr_engine_hybrid_same_coefficients_no_warning(caplog):
    fl = synthetic_fieldlist(variables=("t", "q"))

    with caplog.at_level(logging.DEBUG, logger=PARAMETRIC_LOGGER):
        ds = to_xarray_missing_ps(fl)

    # no warning in the log, the missing surface pressure is a UserWarning
    assert not [r for r in caplog.records if r.name == PARAMETRIC_LOGGER and r.levelno >= logging.WARNING]
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


def test_xr_engine_hybrid_levels_out_of_range(caplog):
    # level 20 does not exist in 11 level coefficients: skipped with a warning
    fl = synthetic_fieldlist(levels=[1, 5, 20])

    with caplog.at_level(logging.WARNING, logger=PARAMETRIC_LOGGER):
        # no coordinate is added, so there is no warning about the surface pressure either
        with no_ps_warning():
            ds = fl.to_xarray()

    assert [r for r in caplog.records if r.name == PARAMETRIC_LOGGER and r.levelno == logging.WARNING]
    check_no_hybrid(ds)
    assert ds["level"].values.tolist() == [1, 5, 20]


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_to_fieldlist(lazy_load):
    fl = ml_fieldlist()

    ds = fl.to_xarray(lazy_load=lazy_load)
    fl2 = ds.earthkit.to_fieldlist()

    # the coordinate ps = exp(lnsp) does not add any field
    assert len(fl2) == len(fl)
    assert fl2.unique("parameter.variable") == fl.unique("parameter.variable")
    for var in ("t", "lnsp"):
        assert fl2.sel({"parameter.variable": var}).unique("vertical.level") == fl.sel({
            "parameter.variable": var
        }).unique("vertical.level")
    np.testing.assert_allclose(
        fl2.sel({"parameter.variable": "t"}).order_by("vertical.level").to_numpy(),
        fl.sel({"parameter.variable": "t"}).order_by("vertical.level").to_numpy(),
    )


@pytest.mark.cache
@pytest.mark.parametrize("method", ["to_xarray", "accessor"])
def test_xr_engine_hybrid_netcdf_roundtrip(tmp_path, method):
    import xarray as xr

    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)
    path = str(tmp_path / "ml.nc")

    if method == "to_xarray":
        ds = fl.to_xarray(add_earthkit_attrs=False)
        ds.to_netcdf(path)
    else:
        ds = fl.to_xarray()
        ds.earthkit.to_netcdf(path, remove_earthkit_attrs=True)

    ds2 = xr.open_dataset(path)
    try:
        assert "ap" in ds2.variables and "ps" in ds2.variables
        assert ds2["level"].attrs == LEVEL_ATTRS
        assert CF_ATTRS.items() <= ds2["eta"].attrs.items()
        # the ps term refers to ps = exp(lnsp), which is written to the file
        assert parse_formula_terms(ds2["eta"].attrs["formula_terms"])["ps"] == "ps"
        np.testing.assert_allclose(ds2["ps"].values, np.exp(ds2["lnsp"].values))
        assert ds2["ps"].attrs["standard_name"] == SP

        model = decode_parametric_vertical(ds2)
        assert model.ps_name == "ps"
        levels = ds["level"].values
        np.testing.assert_allclose(model.ap, ds["ap"].values)
        np.testing.assert_allclose(model.b, ds["b"].values)
        np.testing.assert_allclose(model.ap, (A[levels - 1] + A[levels]) / 2)
        np.testing.assert_allclose(model.b, (B[levels - 1] + B[levels]) / 2)
        np.testing.assert_allclose(model.ap_bnds, ds["ap_bnds"].values)
        np.testing.assert_allclose(model.b_bnds, ds["b_bnds"].values)
        assert model.levels.tolist() == levels.tolist()
        assert model.p0 == P0
    finally:
        ds2.close()


@pytest.fixture
def read_counter(monkeypatch):
    """Count the reads of the lazily loaded data (the variable names of the TensorBackendArray objects read)."""
    from earthkit.data.xr_engine import builder

    reads = []
    original = builder.TensorBackendArray._raw_indexing_method

    def counted(self, key):
        reads.append(self._var_name)
        return original(self, key)

    monkeypatch.setattr(builder.TensorBackendArray, "_raw_indexing_method", counted)
    return reads


@pytest.fixture
def exp_spy(monkeypatch):
    """Spy on the exponential function used to compute ps from lnsp (the shape of each argument is recorded)."""
    from earthkit.data.xr_engine import parametric

    calls = []
    original = parametric._exp

    def spy(x):
        calls.append(np.shape(x))
        return original(x)

    monkeypatch.setattr(parametric, "_exp", spy)
    return calls


# ps = exp(lnsp)


@pytest.mark.cache
def test_xr_engine_hybrid_ps_lnsp_lazy(read_counter, exp_spy):
    fl = ml_fieldlist()
    lnsp = ml_lnsp_field().to_numpy()

    ds = fl.to_xarray(lazy_load=True)

    # nothing is read and nothing is computed when the dataset is built
    assert read_counter == []
    assert exp_spy == []

    names = check_hybrid(ds, "level", *ml_coefficients(fl))
    assert names["ps"] == "ps"
    assert ds["ps"].attrs == {**PS_ATTRS, "comment": "computed as exp(lnsp)"}
    assert ds["ps"].dtype == np.float64
    assert read_counter == []
    assert exp_spy == []

    # the values are computed when they are read
    values = ds["ps"].values
    assert len(read_counter) >= 1
    assert set(read_counter) == {"lnsp"}
    assert len(exp_spy) >= 1
    assert exp_spy[0] == (7, 5)
    np.testing.assert_array_equal(values, np.exp(lnsp))
    # lnsp is read again but not changed
    np.testing.assert_array_equal(ds["lnsp"].values, lnsp)


@pytest.mark.cache
def test_xr_engine_hybrid_ps_lnsp_eager(read_counter, exp_spy):
    fl = ml_fieldlist()
    lnsp = ml_lnsp_field().to_numpy()

    ds = fl.to_xarray(lazy_load=False)

    # the exponential is computed when the dataset is built, only once
    assert exp_spy == [(7, 5)]

    values = ds["ps"].values
    np.testing.assert_array_equal(values, np.exp(lnsp))
    np.testing.assert_array_equal(ds["lnsp"].values, lnsp)
    assert exp_spy == [(7, 5)]

    names = check_hybrid(ds, "level", *ml_coefficients(fl))
    check_ps_lnsp(ds, names)
    assert exp_spy == [(7, 5)]


@pytest.mark.cache
def test_xr_engine_hybrid_ps_lnsp_lazy_dask(read_counter):
    pytest.importorskip("dask")

    fl = ml_fieldlist()
    lnsp = ml_lnsp_field().to_numpy()

    ds = fl.to_xarray(lazy_load=True, chunks={})

    assert read_counter == []
    assert ds["ps"].chunks is not None
    assert ds["ps"].dtype == np.float64

    np.testing.assert_array_equal(ds["ps"].values, np.exp(lnsp))
    assert len(read_counter) >= 1


@pytest.mark.cache
def test_xr_engine_hybrid_ps_lnsp_lazy_not_available(monkeypatch, caplog, exp_spy):
    import xarray.coding.variables

    # the semi-private xarray function is missing: ps is computed when the dataset is built
    monkeypatch.delattr(xarray.coding.variables, "lazy_elemwise_func")

    fl = ml_fieldlist()
    lnsp = ml_lnsp_field().to_numpy()

    with caplog.at_level(logging.DEBUG, logger=PARAMETRIC_LOGGER):
        ds = fl.to_xarray(lazy_load=True)

    assert [r for r in caplog.records if r.name == PARAMETRIC_LOGGER and "lazily" in r.getMessage()]
    assert exp_spy == [(7, 5)]
    names = check_hybrid(ds, "level", *ml_coefficients(fl))
    check_ps_lnsp(ds, names)
    np.testing.assert_array_equal(ds["ps"].values, np.exp(lnsp))


@pytest.mark.cache
@pytest.mark.parametrize("profile", ["earthkit", "grib", "mars"])
def test_xr_engine_hybrid_ps_lnsp_profiles(profile):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(profile=profile)

    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)


# ps = sp


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_sp(lazy_load):
    t = ml_t_fields()
    sp = ml_sp_field()
    fl = combine(t, [sp])
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["sp", "t"]
    assert ds["sp"].dims == ("latitude", "longitude")
    assert ds["sp"].attrs["standard_name"] == SP
    names = check_hybrid(ds, "level", A, B)
    # the term refers to the sp variable, no variable is added
    check_ps_sp(ds, names)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: sp p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: sp p0: p0"
    assert "ps" not in ds.variables
    assert "ps_1" not in ds.variables
    np.testing.assert_array_equal(ds["sp"].values, sp.to_numpy())

    # sp is a data variable, so it is a field
    fl2 = ds.earthkit.to_fieldlist()
    assert len(fl2) == len(t) + 1


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("sp_first", [False, True])
def test_xr_engine_hybrid_ps_sp_and_lnsp(lazy_load, sp_first):
    t = ml_t_fields()
    lnsp = ml_lnsp_field()
    sp = ml_sp_field()
    fl = combine([sp], t, [lnsp]) if sp_first else combine(t, [lnsp], [sp])
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["lnsp", "sp", "t"]
    names = check_hybrid(ds, "level", A, B)
    # lnsp is preferred: ps = exp(lnsp), not the sp variable
    check_ps_lnsp(ds, names)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert ds["sp"].attrs["standard_name"] == SP
    assert not np.array_equal(ds["ps"].values, ds["sp"].values)


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_first_of_same_condition(lazy_load):
    # both variables match the same condition of the default value (the standard name of sp)
    fl = combine(
        synthetic_fields("t"),
        synthetic_sp_fields("sp_b"),
        synthetic_sp_fields("sp_a"),
    )

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    candidates = [v for v in ds.data_vars if v in ("sp_a", "sp_b")]
    assert len(candidates) == 2
    names = check_hybrid(ds, "level", A11, B11)
    # the first one in the dataset
    check_ps_sp(ds, names, sp=candidates[0])


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_first_of_same_condition_lnsp(lazy_load):
    # the standard name of lnsp is not in the default value: it is given in the surface_pressure option
    fl = combine(
        synthetic_fields("t"),
        synthetic_sp_fields("lnsp_b", standard_name=LNSP),
        synthetic_sp_fields("lnsp_a", standard_name=LNSP),
    )

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load, surface_pressure={"lnsp": {"parameter.standard_name": LNSP}})

    candidates = [v for v in ds.data_vars if v in ("lnsp_a", "lnsp_b")]
    assert len(candidates) == 2
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_lnsp(ds, names, lnsp=candidates[0])
    # the other one is not used
    assert "ps_1" not in ds.variables


# renamed variables


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_sp_renamed(lazy_load):
    fl = combine(ml_t_fields(), [ml_sp_field()])
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(rename_variables={"sp": "surface_pressure"}, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["surface_pressure", "t"]
    names = check_hybrid(ds, "level", A, B)
    check_ps_sp(ds, names, sp="surface_pressure")
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: surface_pressure p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: surface_pressure p0: p0"


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_lnsp_renamed(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = fl.to_xarray(rename_variables={"lnsp": "log_sp"}, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["log_sp", "t"]
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names, lnsp="log_sp")
    assert ds["ps"].attrs["comment"] == "computed as exp(log_sp)"


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_variable_key(lazy_load):
    # the variable names are made from a remapped key
    fl = combine(ml_t_fields(), [ml_sp_field()])
    A, B = ml_coefficients(fl)
    kwargs = dict(remapping={"vname": "{parameter.variable}_v"}, variable_key="vname", lazy_load=lazy_load)

    ds = fl.to_xarray(**kwargs)
    assert sorted(ds.data_vars) == ["sp_v", "t_v"]
    names = check_hybrid(ds, "level", A, B)
    check_ps_sp(ds, names, sp="sp_v")

    fl = combine(ml_t_fields(), [ml_lnsp_field()])
    ds = fl.to_xarray(**kwargs)
    assert sorted(ds.data_vars) == ["lnsp_v", "t_v"]
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names, lnsp="lnsp_v")


# no surface pressure: the ps term refers to a missing variable


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_missing_t_only(lazy_load):
    fl = ml_fieldlist().sel({"parameter.variable": "t"})
    A, B = ml_coefficients(fl)

    ds = to_xarray_missing_ps(fl, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["t"]
    names = check_hybrid(ds, "level", A, B)
    # no placeholder, no ps_1
    assert names["ps"] == "ps"
    check_ps_missing(ds, names)
    assert "ps_1" not in ds.variables
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"


@pytest.mark.cache
def test_xr_engine_hybrid_ps_missing_warning_message():
    fl = ml_fieldlist().sel({"parameter.variable": "t"})

    with pytest.warns(UserWarning) as records:
        fl.to_xarray()

    msgs = [str(r.message) for r in ps_warnings(records)]
    assert len(msgs) == 1
    # the message names the profile key and the level dimension, not the standard names
    assert "surface_pressure" in msgs[0]
    assert "'level'" in msgs[0]
    assert "'ps'" in msgs[0]
    assert "missing" in msgs[0]
    assert "standard_name" not in msgs[0]
    assert "surface_air_pressure" not in msgs[0]


@pytest.mark.cache
def test_xr_engine_hybrid_ps_missing_warning_message_renamed_level_dim():
    fl = ml_fieldlist().sel({"parameter.variable": "t"})

    with pytest.warns(UserWarning) as records:
        ds = fl.to_xarray(rename_dims={"level": "lev"})

    msgs = [str(r.message) for r in ps_warnings(records)]
    assert len(msgs) == 1
    assert "'lev'" in msgs[0]
    assert "surface_pressure" in msgs[0]
    check_ps_missing(ds, check_hybrid(ds, "lev", *ml_coefficients(fl)))


@pytest.mark.cache
def test_xr_engine_hybrid_ps_variable_without_standard_name():
    # variables with the name sp or lnsp are found without a standard name: lnsp is preferred
    A, B = A11, B11
    fl = combine(
        synthetic_fields("t"),
        synthetic_sp_fields("sp", standard_name=None),
        synthetic_sp_fields("lnsp", standard_name=None),
    )

    with no_ps_warning():
        ds = fl.to_xarray()

    assert sorted(ds.data_vars) == ["lnsp", "sp", "t"]
    assert "standard_name" not in ds["sp"].attrs
    assert "standard_name" not in ds["lnsp"].attrs
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)


@pytest.mark.parametrize("variable", ["sp", "msl"])
def test_xr_engine_hybrid_ps_other_standard_name(variable):
    # the standard name is not used for the search: the variable sp is found by its name (the default value)
    # even if it has the standard name of another variable, and msl is not found
    fl = combine(
        synthetic_fields("t"),
        synthetic_sp_fields(variable, standard_name="air_pressure_at_mean_sea_level"),
    )

    if variable == "sp":
        with no_ps_warning():
            ds = fl.to_xarray()
        names = check_hybrid(ds, "level", A11, B11)
        check_ps_sp(ds, names)
    else:
        ds = to_xarray_missing_ps(fl)
        names = check_hybrid(ds, "level", A11, B11)
        check_ps_missing(ds, names)


@pytest.mark.parametrize("variable", ["sp", "msl"])
def test_xr_engine_hybrid_ps_standard_name_of_sp(variable):
    # the standard name of sp is a condition of the default value, whatever the name of the variable
    fl = combine(synthetic_fields("t"), synthetic_sp_fields(variable, standard_name=SP))

    with no_ps_warning():
        ds = fl.to_xarray()

    names = check_hybrid(ds, "level", A11, B11)
    check_ps_sp(ds, names, sp=variable)


@pytest.mark.cache
@pytest.mark.parametrize(
    "kwargs",
    [
        {"variable_attrs": ["parameter.long_name"]},
        {"rename_attrs": {"standard_name": "cf_name"}},
    ],
)
def test_xr_engine_hybrid_ps_no_standard_name_attr(kwargs):
    # the surface pressure is found from the first field, whatever the attributes of the variables
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(**kwargs)

    assert sorted(ds.data_vars) == ["lnsp", "t"]
    assert "standard_name" not in ds["lnsp"].attrs
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)


@pytest.mark.cache
@pytest.mark.parametrize(
    "kwargs",
    [
        {"variable_attrs": ["parameter.long_name"]},
        {"rename_attrs": {"standard_name": "cf_name"}},
    ],
)
def test_xr_engine_hybrid_ps_sp_no_standard_name_attr(kwargs):
    fl = combine(ml_t_fields(), [ml_sp_field()])
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(**kwargs)

    assert sorted(ds.data_vars) == ["sp", "t"]
    assert "standard_name" not in ds["sp"].attrs
    names = check_hybrid(ds, "level", A, B)
    check_ps_sp(ds, names)


@pytest.mark.parametrize("sp_kind", ["sp", "lnsp"])
def test_xr_engine_hybrid_ps_missing_members_differ(sp_kind):
    # t has a member dimension, sp or lnsp has not
    standard_name = SP if sp_kind == "sp" else LNSP
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        synthetic_sp_fields(sp_kind, standard_name, member=0),
    )

    ds = to_xarray_missing_ps(fl)

    assert ds["t"].dims == ("member", "level", "values")
    assert ds[sp_kind].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


def test_xr_engine_hybrid_ps_missing_times_differ():
    # t has a time dimension, sp has not
    t0 = datetime.datetime(2020, 1, 1)
    t1 = datetime.datetime(2020, 1, 2)
    fl = combine(
        synthetic_fields("t", time=t0),
        synthetic_fields("t", time=t1),
        synthetic_sp_fields(time=t0),
    )

    ds = to_xarray_missing_ps(fl)

    assert ds["t"].dims == ("forecast_reference_time", "level", "values")
    assert ds["sp"].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


@pytest.mark.parametrize("sp_kind", ["sp", "lnsp"])
def test_xr_engine_hybrid_ps_dims_differ_other_way(sp_kind):
    # sp has a member dimension, t has not
    standard_name = SP if sp_kind == "sp" else LNSP
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields(sp_kind, standard_name, member=0),
        synthetic_sp_fields(sp_kind, standard_name, member=1),
    )

    ds = to_xarray_missing_ps(fl)

    assert ds["t"].dims == ("level", "values")
    assert ds[sp_kind].dims == ("member", "values")
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


@pytest.mark.cache
def test_xr_engine_hybrid_ps_missing_sp_in_other_dataset():
    fl = combine(ml_t_fields(), [ml_lnsp_field(), ml_sp_field()])
    A, B = ml_coefficients(fl)

    # t, lnsp and sp are in their own dataset: one warning, for the level dimension of the dataset of t
    with pytest.warns(UserWarning, match=MISSING_PS) as records:
        datasets, split_coords = fl.to_xarray(split_dims="parameter.variable")
    assert len(ps_warnings(records)) == 1
    assert len(datasets) == 3

    by_var = {next(iter(ds.data_vars)): ds for ds in datasets}
    assert sorted(by_var) == ["lnsp", "sp", "t"]
    for name in ("lnsp", "sp"):
        check_no_hybrid(by_var[name])
    names = check_hybrid(by_var["t"], "level", A, B)
    check_ps_missing(by_var["t"], names)


def test_xr_engine_hybrid_ps_members_values_differ():
    # the values of the member dimension of t and sp differ: the dataset cannot be built
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        synthetic_sp_fields(member=0),
        synthetic_sp_fields(member=2),
    )

    with pytest.raises(ValueError, match="inconsistent dimension"):
        fl.to_xarray()


def test_xr_engine_hybrid_ps_times_values_differ():
    t = [datetime.datetime(2020, 1, i) for i in (1, 2, 3)]
    fl = combine(
        synthetic_fields("t", time=t[0]),
        synthetic_fields("t", time=t[1]),
        synthetic_sp_fields(time=t[0]),
        synthetic_sp_fields(time=t[2]),
    )

    with pytest.raises(ValueError, match="inconsistent dimension"):
        fl.to_xarray()


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_single_member_differs(lazy_load):
    # Known limit: a dimension with a single value is squeezed, so t on member 0 and sp on member 1
    # have the same dimensions and sp is used
    fl = combine(synthetic_fields("t", member=0), synthetic_sp_fields(member=1))

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    assert ds["t"].dims == ("level", "values")
    assert ds["sp"].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_sp(ds, names)


@pytest.mark.parametrize("sp_kind", ["sp", "lnsp"])
def test_xr_engine_hybrid_ps_other_grid(sp_kind):
    # sp is on another grid than t: the dataset cannot be built
    standard_name = SP if sp_kind == "sp" else LNSP
    fl = combine(
        synthetic_fields("t", values=3),
        synthetic_sp_fields(sp_kind, standard_name, values=4),
    )

    with pytest.raises(ValueError, match="same grid geometry"):
        fl.to_xarray()


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_missing_name_used_variable_renamed(lazy_load):
    # no sp or lnsp, and the name ps is used by the renamed t: the term refers to the next free name,
    # which is not in the dataset
    fl = ml_fieldlist().sel({"parameter.variable": "t"})
    A, B = ml_coefficients(fl)

    ds = to_xarray_missing_ps(fl, rename_variables={"t": "ps"}, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["ps"]
    assert ds["ps"].dims == ("level", "latitude", "longitude")
    names = check_hybrid(ds, "level", A, B)
    assert names["ps"] == "ps_1"
    check_ps_missing(ds, names)
    assert "ps_1" not in ds.variables
    assert "ps_1" not in ds.dims
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps_1 p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps_1 p0: p0"
    # the data variable ps is not used as the surface pressure
    assert ds["ps"].attrs["standard_name"] == "air_temperature"


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_missing_name_used_other_variable(lazy_load):
    # a variable called ps with the dimensions of the surface pressure but without a surface pressure
    # standard name is not used
    fl = combine(
        synthetic_fields("t"),
        synthetic_sp_fields("ps", standard_name=None),
    )

    ds = to_xarray_missing_ps(fl, lazy_load=lazy_load)

    assert sorted(ds.data_vars) == ["ps", "t"]
    assert ds["ps"].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    assert names["ps"] == "ps_1"
    check_ps_missing(ds, names)
    assert "ps_1" not in ds.variables
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps_1 p0: p0"


def test_xr_engine_hybrid_ps_sp_named_ps():
    # an sp variable named ps is the surface pressure
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("ps"))

    with no_ps_warning():
        ds = fl.to_xarray()

    names = check_hybrid(ds, "level", A11, B11)
    check_ps_sp(ds, names, sp="ps")
    assert "ps_1" not in ds.variables


# several hybrid variables on the level dimension


@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("sp_kind", ["sp", "lnsp"])
def test_xr_engine_hybrid_ps_several_variables(sp_kind, lazy_load):
    standard_name = SP if sp_kind == "sp" else LNSP
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        synthetic_fields("q", member=0),
        synthetic_fields("q", member=1),
        synthetic_sp_fields(sp_kind, standard_name, member=0),
        synthetic_sp_fields(sp_kind, standard_name, member=1),
    )

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    assert ds["t"].dims == ds["q"].dims == ("member", "level", "values")
    assert ds[sp_kind].dims == ("member", "values")
    names = check_hybrid(ds, "level", A11, B11)
    if sp_kind == "sp":
        check_ps_sp(ds, names)
    else:
        check_ps_lnsp(ds, names, lnsp="lnsp")


@pytest.mark.parametrize("sp_kind", ["sp", "lnsp"])
def test_xr_engine_hybrid_ps_several_variables_one_matches(sp_kind):
    # sp matches t but not q (q has only one member, so it has no member dimension)
    standard_name = SP if sp_kind == "sp" else LNSP
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        synthetic_fields("q", member=0),
        synthetic_sp_fields(sp_kind, standard_name, member=0),
        synthetic_sp_fields(sp_kind, standard_name, member=1),
    )

    ds = to_xarray_missing_ps(fl)

    assert ds["t"].dims == ("member", "level", "values")
    assert ds["q"].dims == ("level", "values")
    assert ds[sp_kind].dims == ("member", "values")
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


@pytest.mark.parametrize("sp_kind", ["sp", "lnsp"])
def test_xr_engine_hybrid_ps_several_variables_other_one_matches(sp_kind):
    # sp matches q but not t
    standard_name = SP if sp_kind == "sp" else LNSP
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        synthetic_fields("q", member=0),
        synthetic_sp_fields(sp_kind, standard_name, member=0),
    )

    ds = to_xarray_missing_ps(fl)

    assert ds["t"].dims == ("member", "level", "values")
    assert ds["q"].dims == ("level", "values")
    assert ds[sp_kind].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


# round trip


@pytest.mark.cache
def test_xr_engine_hybrid_netcdf_roundtrip_sp(tmp_path):
    import xarray as xr

    fl = combine(ml_t_fields(), [ml_sp_field()])
    A, B = ml_coefficients(fl)
    path = str(tmp_path / "ml_sp.nc")

    ds = fl.to_xarray(add_earthkit_attrs=False)
    ds.to_netcdf(path)

    ds2 = xr.open_dataset(path)
    try:
        assert "ps" not in ds2.variables
        assert parse_formula_terms(ds2["eta"].attrs["formula_terms"])["ps"] == "sp"
        assert ds2["sp"].attrs["standard_name"] == SP
        model = decode_parametric_vertical(ds2)
        assert model.ps_name == "sp"
        np.testing.assert_allclose(model.ap, ds["ap"].values)
    finally:
        ds2.close()


@pytest.mark.cache
def test_xr_engine_hybrid_netcdf_roundtrip_missing_ps(tmp_path):
    import xarray as xr

    fl = ml_fieldlist().sel({"parameter.variable": "t"})
    path = str(tmp_path / "ml_t.nc")

    ds = to_xarray_missing_ps(fl, add_earthkit_attrs=False)
    ds.to_netcdf(path)

    ds2 = xr.open_dataset(path)
    try:
        # the term refers to a variable that is not in the file
        assert "ps" not in ds2.variables
        assert parse_formula_terms(ds2["eta"].attrs["formula_terms"])["ps"] == "ps"
        model = decode_parametric_vertical(ds2)
        assert model.ps_name == "ps"
        np.testing.assert_allclose(model.ap, ds["ap"].values)
    finally:
        ds2.close()


# lnsp is a surface variable: it never has a vertical dimension

# the names of the vertical dimensions in the modes of the level dimensions
VERTICAL_DIM_NAMES = {"level", "level_type", "hybrid", "level_and_type"}


def check_lnsp_surface(ds, lnsp="lnsp"):
    """Check that lnsp has no vertical dimension and that its values are not changed."""
    var = ds[lnsp]
    assert not set(var.dims) & VERTICAL_DIM_NAMES, var.dims
    assert var.dims[-2:] == ("latitude", "longitude")

    ref = ml_lnsp_field().to_numpy()
    np.testing.assert_array_equal(np.asarray(var.values).reshape(ref.shape), ref)


def check_t_values(ds):
    ref = ml_fieldlist().sel({"parameter.variable": "t"}).order_by("vertical.level").to_numpy()
    values = np.asarray(ds["t"].values)
    assert values.size == ref.size
    np.testing.assert_array_equal(values.reshape(ref.shape), ref)


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_lnsp_surface_default(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    assert ds["lnsp"].dims == ("latitude", "longitude")
    assert ds["t"].dims == ("level", "latitude", "longitude")
    check_lnsp_surface(ds)
    check_t_values(ds)
    # the attribute is the one of the field, it is not changed
    assert ds["lnsp"].attrs["level_type"] == "hybrid"
    assert "level" not in ds["lnsp"].attrs
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)

    # the fields are not changed
    fl2 = ds.earthkit.to_fieldlist()
    f = fl2.sel({"parameter.variable": "lnsp"})[0]
    assert f.get("vertical.level_type") == "hybrid"
    assert f.get("vertical.level") == 1


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_lnsp_surface_level_per_type(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(level_dim_mode="level_per_type", lazy_load=lazy_load)

    assert ds["lnsp"].dims == ("latitude", "longitude")
    assert ds["t"].dims == ("hybrid", "latitude", "longitude")
    assert "level" not in ds.dims
    assert "level_type" not in ds.variables
    check_lnsp_surface(ds)
    check_t_values(ds)
    names = check_hybrid(ds, "hybrid", A, B)
    check_ps_lnsp(ds, names)


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_lnsp_surface_level_and_type(lazy_load):
    ds = ml_fieldlist().to_xarray(level_dim_mode="level_and_type", squeeze=False, lazy_load=lazy_load)

    assert ds["t"].dims == ("forecast_reference_time", "step", "level_and_type", "latitude", "longitude")
    assert ds["t"].sizes["level_and_type"] == 35
    # lnsp does not have the combined level and level type, even with squeeze=False
    assert ds["lnsp"].dims == ("forecast_reference_time", "step", "latitude", "longitude")
    check_lnsp_surface(ds)
    # the values of the dimension only come from the fields of t
    assert all(v.endswith("hybrid") for v in ds["level_and_type"].values.tolist())
    check_no_hybrid(ds)


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize(
    "kwargs,level_type_dim",
    [
        ({"squeeze": False}, True),
        ({"ensure_dims": ["level", "level_type"]}, True),
        ({"ensure_dims": ["level"]}, False),
        ({"ensure_dims": ["level_type"]}, True),
    ],
)
def test_xr_engine_lnsp_surface_keep_dims(kwargs, level_type_dim, lazy_load):
    # t keeps its level and level type dimensions, lnsp has none
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load, **kwargs)

    t_dims = ds["t"].dims
    assert t_dims[-2:] == ("latitude", "longitude")
    assert "level" in t_dims
    assert ds.sizes["level"] == 35
    assert ("level_type" in t_dims) == level_type_dim
    if "level_type" in t_dims:
        assert ds["level_type"].values.tolist() == ["hybrid"]
    else:
        assert "level_type" not in ds.variables
    check_lnsp_surface(ds)
    check_t_values(ds)
    # the level type dimension of t is not a dimension of ps
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)
    assert "level_type" not in ds["ps"].dims
    assert "level" not in ds["ps"].dims


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_lnsp_surface_allow_holes(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(allow_holes=True, lazy_load=lazy_load)

    # lnsp does not add "surface" to the level types of the global tensor
    assert "level_type" not in ds.variables
    assert "level_type" not in ds.dims
    assert ds["t"].dims == ("level", "latitude", "longitude")
    check_lnsp_surface(ds)
    check_t_values(ds)
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_lnsp_surface_allow_holes_no_squeeze(lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(allow_holes=True, squeeze=False, lazy_load=lazy_load)

    assert ds["level_type"].values.tolist() == ["hybrid"]
    assert ds.sizes["level"] == 35
    assert ds["t"].dims == ("forecast_reference_time", "step", "level", "level_type", "latitude", "longitude")
    assert ds["lnsp"].dims == ("forecast_reference_time", "step", "latitude", "longitude")
    check_lnsp_surface(ds)
    # there is no slab of t for a "surface" level type, filled with NaN
    assert not np.isnan(ds["t"].values).any()
    check_t_values(ds)
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("forecast_reference_time", "step", "latitude", "longitude")


@pytest.mark.cache
def test_xr_engine_lnsp_surface_allow_holes_fill_metadata():
    # a user patch gives the level 0 to the fields without a level, e.g. lnsp: the level 0 is not
    # a level of the dataset, whose levels are the ones of t
    fl = ml_fieldlist()
    ds = fl.to_xarray(allow_holes=True, fill_metadata={"vertical.level": 0})

    levels = list(fl.sel({"parameter.variable": "t"}).unique("vertical.level")["vertical.level"])
    assert len(levels) == 35
    assert ds["level"].values.tolist() == levels
    assert ds["t"].dims == ("level", "latitude", "longitude")
    assert not np.isnan(ds["t"].values).any()
    assert "level_type" not in ds.variables
    check_lnsp_surface(ds)
    check_t_values(ds)


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_lnsp_surface_dims_as_attrs(lazy_load):
    ds = ml_fieldlist().to_xarray(dims_as_attrs=["level", "level_type"], lazy_load=lazy_load)

    check_lnsp_surface(ds)
    # no attribute from the dimension "level" for lnsp
    assert "level" not in ds["lnsp"].attrs
    assert "vertical.level" not in ds["lnsp"].attrs
    # the level type of lnsp is not an attribute of the dimension, only the one of the field
    assert ds["lnsp"].attrs["level_type"] == "hybrid"
    assert ds["t"].dims == ("level", "latitude", "longitude")
    assert ds["t"].attrs["level_type"] == "hybrid"


@pytest.mark.cache
def test_xr_engine_lnsp_surface_dims_as_attrs_no_squeeze():
    fl = ml_fieldlist()

    with no_ps_warning():
        ds = fl.to_xarray(dims_as_attrs=["level", "level_type"], squeeze=False)

    check_lnsp_surface(ds)
    assert "level" not in ds["lnsp"].attrs
    assert ds["t"].dims == ("forecast_reference_time", "step", "level", "latitude", "longitude")
    assert "level_type" not in ds.variables
    names = check_hybrid(ds, "level", *ml_coefficients(fl))
    check_ps_lnsp(ds, names)


@pytest.mark.cache
@pytest.mark.parametrize("kwargs", [{}, {"squeeze": False}, {"allow_holes": True, "squeeze": False}])
def test_xr_engine_lnsp_surface_user_remapping(kwargs):
    # the variable names are made from a remapped key: lnsp is found from the field, not from the variable key
    fl = ml_fieldlist()

    with no_ps_warning():
        ds = fl.to_xarray(remapping={"vname": "{parameter.variable}_v"}, variable_key="vname", **kwargs)

    assert sorted(ds.data_vars) == ["lnsp_v", "t_v"]
    assert "level" in ds["t_v"].dims
    check_lnsp_surface(ds, lnsp="lnsp_v")
    names = check_hybrid(ds, "level", *ml_coefficients(fl))
    check_ps_lnsp(ds, names, lnsp="lnsp_v")


@pytest.mark.cache
def test_xr_engine_lnsp_surface_split_level_type():
    fl = ml_fieldlist()

    # the dataset of t has no surface pressure
    with pytest.warns(UserWarning, match=MISSING_PS):
        datasets, split_coords = fl.to_xarray(split_dims=["vertical.level_type"])

    assert len(datasets) == 2
    by_type = {c["vertical.level_type"]: ds for ds, c in zip(datasets, split_coords)}
    assert sorted(by_type) == ["hybrid", "surface"]

    assert sorted(by_type["hybrid"].data_vars) == ["t"]
    assert by_type["hybrid"]["t"].dims == ("level", "latitude", "longitude")
    check_t_values(by_type["hybrid"])

    assert sorted(by_type["surface"].data_vars) == ["lnsp"]
    assert by_type["surface"]["lnsp"].dims == ("latitude", "longitude")
    check_lnsp_surface(by_type["surface"])
    check_no_hybrid(by_type["surface"])


@pytest.mark.cache
@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"squeeze": False},
        {"ensure_dims": ["level", "level_type"]},
        {"level_dim_mode": "level_per_type", "squeeze": False},
        {"level_dim_mode": "level_and_type", "squeeze": False},
        {"allow_holes": True},
        {"allow_holes": True, "squeeze": False},
        {"dims_as_attrs": ["level", "level_type"]},
    ],
)
def test_xr_engine_lnsp_surface_only_lnsp(kwargs):
    # the dataset only has lnsp
    fl = ml_fieldlist().sel({"parameter.variable": "lnsp"})
    assert len(fl) == 1

    ds = fl.to_xarray(**kwargs)

    assert list(ds.data_vars) == ["lnsp"]
    check_lnsp_surface(ds)
    assert not set(ds.dims) & VERTICAL_DIM_NAMES
    assert not set(ds.variables) & VERTICAL_DIM_NAMES
    assert "level" not in ds["lnsp"].attrs
    check_no_hybrid(ds)


def test_xr_engine_lnsp_surface_override_getter():
    from earthkit.data.xr_engine.level import override_lnsp_vertical

    def make_get(variable, calls):
        values = {"parameter.variable": variable, "vertical.level_type": "hybrid", "vertical.level": 1, "other": 5}

        def get(key, default=None, **kwargs):
            calls.append(key)
            return values.get(key, default)

        return get

    # lnsp: the vertical keys are overridden
    calls = []
    get = override_lnsp_vertical(make_get("lnsp", calls))
    assert get("vertical.level_type") == "surface"
    assert get("vertical.level", default=0, astype=int) is None
    assert get("other") == 5
    assert get("parameter.variable") == "lnsp"
    assert calls == ["parameter.variable", "parameter.variable", "other", "parameter.variable"]

    # another variable is not changed, and parameter.variable is only read for the vertical keys
    calls = []
    get = override_lnsp_vertical(make_get("t", calls))
    assert get("vertical.level_type") == "hybrid"
    assert get("vertical.level") == 1
    assert get("other") == 5
    assert calls == ["parameter.variable", "vertical.level_type", "parameter.variable", "vertical.level", "other"]


@pytest.mark.cache
def test_xr_engine_lnsp_surface_remapping_object():
    from earthkit.data.core.order import Patch, Remapping
    from earthkit.data.xr_engine.profile import RemappingBuilder

    fl = ml_fieldlist()
    lnsp = ml_lnsp_field()
    t = ml_t_fields()[0]
    assert t.get("vertical.level") == 1

    # the inner remapping is empty but the object must be used by sel() and order_by()
    remapping = RemappingBuilder(None).build()
    assert isinstance(remapping, Patch)
    assert remapping
    assert remapping.lists == {}
    assert remapping.as_dict() == {}

    assert lnsp.get("vertical.level_type", remapping=remapping) == "surface"
    assert lnsp.get("vertical.level", remapping=remapping) is None
    assert t.get("vertical.level_type", remapping=remapping) == "hybrid"
    assert t.get("vertical.level", remapping=remapping) == 1

    sel = fl.sel({"vertical.level_type": "surface"}, remapping=remapping)
    assert len(sel) == 1
    assert sel[0].get("parameter.variable") == "lnsp"
    assert len(fl.sel({"vertical.level_type": "hybrid"}, remapping=remapping)) == 35
    # the raw fields are not changed
    assert len(fl.sel({"vertical.level_type": "hybrid"})) == 36

    ordered = fl.order_by({"vertical.level_type": ["surface", "hybrid"]}, remapping=remapping)
    assert ordered[0].get("parameter.variable") == "lnsp"

    # a user remapping is used innermost: the compound key sees the overridden values
    remapping = RemappingBuilder({"lt": "{vertical.level_type}{vertical.level}"}).build()
    assert isinstance(remapping, Patch)
    assert remapping
    assert list(remapping.lists) == ["lt"]
    assert remapping.components("lt") == ["vertical.level_type", "vertical.level"]
    assert remapping.as_dict() == {"lt": "{vertical.level_type}{vertical.level}"}
    assert lnsp.get("lt", remapping=remapping) == "surface"
    assert t.get("lt", remapping=remapping) == "hybrid1"

    # the user patches are applied after the override, the remapping definitions are still available
    patch = {"vertical.level": lambda x: x if x is not None else 0}
    remapping = RemappingBuilder({"lt": "{vertical.level_type}{vertical.level}"}, patch).build()
    assert isinstance(remapping.proc, Patch)
    assert not isinstance(remapping.proc, Remapping)
    assert list(remapping.lists) == ["lt"]
    assert remapping.components("lt") == ["vertical.level_type", "vertical.level"]
    assert lnsp.get("vertical.level", remapping=remapping) == 0
    assert lnsp.get("vertical.level_type", remapping=remapping) == "surface"
    assert lnsp.get("lt", remapping=remapping) == "surface"
    assert t.get("vertical.level", remapping=remapping) == 1


# ps = exp(lnsp) when the hybrid level variables keep a level type dimension

KEEP_LEVEL_TYPE = [
    {"squeeze": False},
    {"ensure_dims": ["level_type"]},
    {"ensure_dims": ["level", "level_type"]},
]


def synthetic_members_with_lnsp(lnsp_members=(0, 1)):
    return combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        *(synthetic_sp_fields("lnsp", LNSP, member=m) for m in lnsp_members),
    )


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("kwargs", KEEP_LEVEL_TYPE)
@pytest.mark.parametrize("profile", ["earthkit", "grib", "mars"])
def test_xr_engine_hybrid_ps_lnsp_level_type_dim(profile, kwargs, lazy_load):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(profile=profile, lazy_load=lazy_load, **kwargs)

    # t has a level type dimension with one value (the mars profile uses the mars level type), lnsp has not
    assert "level_type" in ds["t"].dims
    assert ds["level_type"].values.tolist() == ["ml" if profile == "mars" else "hybrid"]
    assert "level_type" not in ds["lnsp"].dims
    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ds["lnsp"].dims
    assert "level_type" not in ds["ps"].dims
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"


@pytest.mark.cache
def test_xr_engine_hybrid_ps_lnsp_level_type_dim_values():
    ds = ml_fieldlist().to_xarray(squeeze=False)

    assert ds["ps"].dims == ("forecast_reference_time", "step", "latitude", "longitude")
    lnsp = ml_lnsp_field().to_numpy()
    np.testing.assert_allclose(ds["ps"].values.reshape(lnsp.shape), np.exp(lnsp))


@pytest.mark.cache
def test_xr_engine_hybrid_ps_lnsp_level_type_dim_renamed():
    # the level type dimension is found from the dimensions of the profile, not from its name
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(squeeze=False, rename_dims={"level_type": "ltype", "level": "lev"})

    assert ds["t"].dims == ("forecast_reference_time", "step", "lev", "ltype", "latitude", "longitude")
    assert "level_type" not in ds.variables
    names = check_hybrid(ds, "lev", A, B)
    check_ps_lnsp(ds, names)
    assert "ltype" not in ds["ps"].dims


@pytest.mark.cache
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_lnsp_level_per_type_no_squeeze(lazy_load):
    # in this mode the level type is not a dimension
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(level_dim_mode="level_per_type", squeeze=False, lazy_load=lazy_load)

    assert ds["t"].dims == ("forecast_reference_time", "step", "hybrid", "latitude", "longitude")
    names = check_hybrid(ds, "hybrid", A, B)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("forecast_reference_time", "step", "latitude", "longitude")


@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("kwargs", KEEP_LEVEL_TYPE[1:])
def test_xr_engine_hybrid_ps_lnsp_level_type_dim_synthetic(kwargs, lazy_load):
    with no_ps_warning():
        ds = synthetic_members_with_lnsp().to_xarray(lazy_load=lazy_load, **kwargs)

    assert ds["t"].dims == ("member", "level", "level_type", "values")
    assert ds["lnsp"].dims == ("member", "values")
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("member", "values")


def test_xr_engine_hybrid_ps_lnsp_level_type_dim_synthetic_renamed():
    with no_ps_warning():
        ds = synthetic_members_with_lnsp().to_xarray(ensure_dims=["level_type"], rename_dims={"level_type": "ltype"})

    assert ds["t"].dims == ("member", "level", "ltype", "values")
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_lnsp(ds, names)
    assert ds["ps"].dims == ("member", "values")


def test_xr_engine_hybrid_ps_missing_members_differ_level_type_dim():
    # t has a member dimension and a level type dimension, lnsp has no member dimension: only the level
    # type dimension is ignored
    ds = to_xarray_missing_ps(synthetic_members_with_lnsp(lnsp_members=(0,)), ensure_dims=["level_type"])

    assert ds["t"].dims == ("member", "level", "level_type", "values")
    assert ds["lnsp"].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_missing(ds, names)


# the surface_pressure option of the profile


def to_xarray_route(fl, route, **kwargs):
    if route == "to_xarray":
        return fl.to_xarray(**kwargs)

    import xarray as xr

    return xr.open_dataset(fl, engine="earthkit", **kwargs)


def sp_field_with_units(units, member, variable="sp"):
    return ekd.Field.from_components(
        values=np.arange(3, dtype=np.float64),
        parameter={"variable": variable, "units": units},
        vertical={"level": 0, "level_type": "surface"},
        ensemble={"member": member},
    )


@pytest.mark.cache
@pytest.mark.parametrize(
    "value,expected",
    [
        # the default: lnsp, then sp
        (None, "lnsp"),
        ({"lnsp": {"metadata.paramId": 152}, "sp": {"metadata.paramId": 134}}, "lnsp"),
        # the kinds are tried in the order of the value
        ({"sp": {"metadata.paramId": 134}, "lnsp": {"metadata.paramId": 152}}, "sp"),
        ({"sp": {"metadata.paramId": 134}}, "sp"),
        ({"lnsp": {"metadata.paramId": 152}}, "lnsp"),
    ],
)
def test_xr_engine_hybrid_ps_option_kind_order(value, expected):
    fl = combine(ml_t_fields(), [ml_lnsp_field(), ml_sp_field()])
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = fl.to_xarray(surface_pressure=value)

    assert sorted(ds.data_vars) == ["lnsp", "sp", "t"]
    names = check_hybrid(ds, "level", A, B)
    if expected == "sp":
        check_ps_sp(ds, names)
        assert "ps" not in ds.variables
    else:
        check_ps_lnsp(ds, names)


@pytest.mark.cache
def test_xr_engine_hybrid_ps_option_only_sp_ignores_lnsp():
    # the file only has lnsp, which is not looked for
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    ds = to_xarray_missing_ps(fl, surface_pressure={"sp": {"metadata.paramId": 134}})

    assert sorted(ds.data_vars) == ["lnsp", "t"]
    names = check_hybrid(ds, "level", A, B)
    check_ps_missing(ds, names)
    assert names["ps"] == "ps"


@pytest.mark.cache
def test_xr_engine_hybrid_ps_option_only_lnsp_ignores_sp():
    fl = combine(ml_t_fields(), [ml_sp_field()])
    A, B = ml_coefficients(fl)

    ds = to_xarray_missing_ps(fl, surface_pressure={"lnsp": {"metadata.paramId": 152}})

    assert sorted(ds.data_vars) == ["sp", "t"]
    names = check_hybrid(ds, "level", A, B)
    check_ps_missing(ds, names)


@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("kind", ["lnsp", "sp"])
def test_xr_engine_hybrid_ps_option_custom_condition(kind, lazy_load):
    # a variable that is not found by the default value
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("my_ps", standard_name=None))

    ds = to_xarray_missing_ps(fl, lazy_load=lazy_load)
    check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load, surface_pressure={kind: {"parameter.variable": "my_ps"}})

    names = check_hybrid(ds, "level", A11, B11)
    if kind == "sp":
        check_ps_sp(ds, names, sp="my_ps")
    else:
        check_ps_lnsp(ds, names, lnsp="my_ps")


@pytest.mark.parametrize("conditions_order", ["ab", "ba"])
@pytest.mark.parametrize("present", [("p_a", "p_b"), ("p_b", "p_a"), ("p_a",), ("p_b",)])
def test_xr_engine_hybrid_ps_option_alternatives(present, conditions_order):
    fl = combine(synthetic_fields("t"), *(synthetic_sp_fields(v, standard_name=None) for v in present))
    conditions = [{"parameter.variable": f"p_{x}"} for x in conditions_order]

    with no_ps_warning():
        ds = fl.to_xarray(surface_pressure={"sp": conditions})

    # the first condition of the list that matches a variable, whatever the order of the variables
    expected = next(c["parameter.variable"] for c in conditions if c["parameter.variable"] in present)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_sp(ds, names, sp=expected)


def test_xr_engine_hybrid_ps_option_and_condition():
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("sp", standard_name=None))
    # the units of the synthetic fields are K, there is no paramId
    ok = {"parameter.variable": "sp", "parameter.units": "K"}

    with no_ps_warning():
        ds = fl.to_xarray(surface_pressure={"sp": ok})
    check_ps_sp(ds, check_hybrid(ds, "level", A11, B11))

    # one wrong value or one missing key in the condition: it does not match
    for wrong in (
        {"parameter.variable": "sp", "parameter.units": "Pa"},
        {"parameter.variable": "other", "parameter.units": "K"},
        {"parameter.variable": "sp", "metadata.paramId": 134},
    ):
        ds = to_xarray_missing_ps(fl, surface_pressure={"sp": wrong})
        check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))

        # but another alternative can
        with no_ps_warning():
            ds = fl.to_xarray(surface_pressure={"sp": [wrong, ok]})
        check_ps_sp(ds, check_hybrid(ds, "level", A11, B11))


def test_xr_engine_hybrid_ps_option_first_field_only():
    # the units of sp are Pa for the first member, hPa for the second one
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_fields("t", member=1),
        [sp_field_with_units("Pa", 0), sp_field_with_units("hPa", 1)],
    )

    with no_ps_warning():
        ds = fl.to_xarray(surface_pressure={"sp": {"parameter.units": "Pa", "parameter.variable": "sp"}})

    assert ds["sp"].dims == ("member", "values")
    check_ps_sp(ds, check_hybrid(ds, "level", A11, B11))

    # the other fields of the variable are not looked at
    ds = to_xarray_missing_ps(fl, surface_pressure={"sp": {"parameter.units": "hPa", "parameter.variable": "sp"}})
    check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))


def test_xr_engine_hybrid_ps_option_condition_key_not_remapped():
    # the fields are read as they are: the keys of the remapping are not available
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("sp", standard_name=None))
    remapping = {"vname": "{parameter.variable}_v"}

    ds = to_xarray_missing_ps(fl, remapping=remapping, surface_pressure={"sp": {"vname": "sp_v"}})
    check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))

    with no_ps_warning():
        ds = fl.to_xarray(
            remapping=remapping, variable_key="vname", surface_pressure={"sp": {"parameter.variable": "sp"}}
        )
    assert sorted(ds.data_vars) == ["sp_v", "t_v"]
    check_ps_sp(ds, check_hybrid(ds, "level", A11, B11), sp="sp_v")


@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_hybrid_ps_dims_skip_to_next_kind(lazy_load):
    # lnsp has the metadata of the first kind but a member dimension that t has not: it is skipped and sp is used
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields("lnsp", member=0),
        synthetic_sp_fields("lnsp", member=1),
        synthetic_sp_fields("sp", member=0),
    )

    with no_ps_warning():
        ds = fl.to_xarray(lazy_load=lazy_load)

    assert ds["t"].dims == ("level", "values")
    assert ds["lnsp"].dims == ("member", "values")
    assert ds["sp"].dims == ("values",)
    names = check_hybrid(ds, "level", A11, B11)
    check_ps_sp(ds, names)
    assert "ps" not in ds.variables


def test_xr_engine_hybrid_ps_dims_skip_to_next_condition():
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields("p_a", member=0),
        synthetic_sp_fields("p_a", member=1),
        synthetic_sp_fields("p_b", member=0),
    )

    with no_ps_warning():
        ds = fl.to_xarray(surface_pressure={"sp": [{"parameter.variable": "p_a"}, {"parameter.variable": "p_b"}]})

    assert ds["p_a"].dims == ("member", "values")
    assert ds["p_b"].dims == ("values",)
    check_ps_sp(ds, check_hybrid(ds, "level", A11, B11), sp="p_b")


def test_xr_engine_hybrid_ps_dims_skip_to_next_variable():
    # the first variable of the dataset that matches the condition has the wrong dimensions. The condition
    # is also true for t, which has the level dimension
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields("p_a", member=0),
        synthetic_sp_fields("p_a", member=1),
        synthetic_sp_fields("p_b", member=0),
    )

    with no_ps_warning():
        ds = fl.to_xarray(surface_pressure={"sp": {"parameter.units": "K"}})

    variables = list(ds.data_vars)
    assert variables.index("p_a") < variables.index("p_b")
    assert ds["p_a"].dims == ("member", "values")
    assert ds["p_b"].dims == ("values",)
    check_ps_sp(ds, check_hybrid(ds, "level", A11, B11), sp="p_b")


def test_xr_engine_hybrid_ps_dims_nothing_matches():
    # all the variables with the metadata have the wrong dimensions
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields("lnsp", member=0),
        synthetic_sp_fields("lnsp", member=1),
        synthetic_sp_fields("sp", member=0),
        synthetic_sp_fields("sp", member=1),
    )

    ds = to_xarray_missing_ps(fl)

    check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))


@pytest.mark.cache
@pytest.mark.parametrize("route", ["to_xarray", "open_dataset"])
@pytest.mark.parametrize("value", [False, {}, []])
def test_xr_engine_hybrid_ps_option_disabled(value, route):
    # lnsp is in the file but it is not looked for, and there is no warning
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        ds = to_xarray_route(fl, route, surface_pressure=value)

    assert not [r for r in records if issubclass(r.category, UserWarning) and "surface_pressure" in str(r.message)]
    assert not ps_warnings(records)
    assert sorted(ds.data_vars) == ["lnsp", "t"]
    names = check_hybrid(ds, "level", A, B)
    # the ps term refers to a variable that is not in the dataset
    assert names["ps"] == "ps"
    check_ps_missing(ds, names)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"


@pytest.mark.parametrize("route", ["to_xarray", "open_dataset"])
@pytest.mark.parametrize("value", [False, {}, []])
def test_xr_engine_hybrid_ps_option_disabled_name_used(value, route):
    # no warning, and the free name is used for the ps term
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("ps"))

    with no_ps_warning():
        ds = to_xarray_route(fl, route, surface_pressure=value)

    assert sorted(ds.data_vars) == ["ps", "t"]
    names = check_hybrid(ds, "level", A11, B11)
    assert names["ps"] == "ps_1"
    check_ps_missing(ds, names)


@pytest.mark.cache
@pytest.mark.parametrize("route", ["to_xarray", "open_dataset"])
def test_xr_engine_hybrid_ps_option_none_is_default(route):
    fl = ml_fieldlist()
    A, B = ml_coefficients(fl)

    with no_ps_warning():
        ds = to_xarray_route(fl, route, surface_pressure=None)

    names = check_hybrid(ds, "level", A, B)
    check_ps_lnsp(ds, names)


@pytest.mark.parametrize("direct_backend", [True, False])
@pytest.mark.parametrize("kind", ["lnsp", "sp"])
def test_xr_engine_hybrid_ps_option_split_dims(kind, direct_backend):
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields("my_ps", member=0),
        synthetic_fields("t", member=1),
        synthetic_sp_fields("my_ps", member=1),
    )
    value = {kind: [{"parameter.variable": "my_ps"}, {"parameter.variable": "other"}]}
    ref = copy.deepcopy(value)

    # the same value is used twice: it is not modified
    for _ in range(2):
        with no_ps_warning():
            datasets, split_coords = fl.to_xarray(
                split_dims="ensemble.member", surface_pressure=value, direct_backend=direct_backend
            )

        assert len(datasets) == 2
        for ds in datasets:
            assert ds["t"].dims == ("level", "values")
            names = check_hybrid(ds, "level", A11, B11, ref_levels=range(1, 12))
            if kind == "sp":
                check_ps_sp(ds, names, sp="my_ps")
            else:
                check_ps_lnsp(ds, names, lnsp="my_ps")

        assert value == ref


@pytest.mark.parametrize("direct_backend", [True, False])
def test_xr_engine_hybrid_ps_option_split_dims_not_found(direct_backend):
    fl = combine(
        synthetic_fields("t", member=0),
        synthetic_sp_fields("my_ps", member=0),
        synthetic_fields("t", member=1),
        synthetic_sp_fields("my_ps", member=1),
    )

    # one warning for the level dimension of each dataset
    with pytest.warns(UserWarning, match=MISSING_PS) as records:
        datasets, split_coords = fl.to_xarray(
            split_dims="ensemble.member",
            surface_pressure={"sp": {"parameter.variable": "x"}},
            direct_backend=direct_backend,
        )
    assert len(datasets) == 2
    assert len(ps_warnings(records)) == 2
    for ds in datasets:
        check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))

    # disabled: no warning
    with no_ps_warning():
        datasets, split_coords = fl.to_xarray(
            split_dims="ensemble.member", surface_pressure=False, direct_backend=direct_backend
        )
    assert len(datasets) == 2
    for ds in datasets:
        check_ps_missing(ds, check_hybrid(ds, "level", A11, B11))


@pytest.fixture
def collected(monkeypatch):
    """Record the outputs of collect_level_dims() (the metadata read from the first field of the variables)."""
    from earthkit.data.xr_engine import builder

    results = []
    original = builder.collect_level_dims

    def spy(*args, **kwargs):
        r = original(*args, **kwargs)
        results.append(r)
        return r

    monkeypatch.setattr(builder, "collect_level_dims", spy)
    return results


def test_xr_engine_hybrid_ps_metadata_collected(collected):
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("sp", standard_name=SP))

    with no_ps_warning():
        ds = fl.to_xarray(rename_variables={"t": "temperature", "sp": "surface_pressure"})

    # the metadata of the first field of every variable (also the ones without a level dimension), with the keys
    # of the default value, the names and the order of the dataset
    assert len(collected) == 1
    variables = collected[0].variables
    assert [x.name for x in variables] == list(ds.data_vars)
    assert {x.name: x.metadata for x in variables} == {
        "temperature": {"metadata.paramId": None, "parameter.variable": "t", "parameter.standard_name": None},
        "surface_pressure": {"metadata.paramId": None, "parameter.variable": "sp", "parameter.standard_name": SP},
    }


def test_xr_engine_hybrid_ps_metadata_collected_custom_keys(collected):
    fl = combine(synthetic_fields("t"), synthetic_sp_fields("sp"))

    ds = fl.to_xarray(surface_pressure={"sp": [{"parameter.variable": "sp"}, {"parameter.units": "K", "foo": 1}]})

    assert len(collected) == 1
    variables = collected[0].variables
    assert [x.name for x in variables] == list(ds.data_vars)
    assert {x.name: x.metadata for x in variables} == {
        "t": {"parameter.variable": "t", "parameter.units": "K", "foo": None},
        "sp": {"parameter.variable": "sp", "parameter.units": "K", "foo": None},
    }


@pytest.mark.parametrize(
    "fl,kwargs",
    [
        # the metadata is not read when there is no hybrid level dimension
        (synthetic_fieldlist(level_type="pressure", levels=[300, 500, 700]), {}),
        (synthetic_fieldlist(levels=[4]), {}),
        # or when the surface pressure is not looked for
        (synthetic_fieldlist(), {"surface_pressure": False}),
        (synthetic_fieldlist(), {"surface_pressure": {}}),
    ],
)
def test_xr_engine_hybrid_ps_metadata_not_collected(collected, fl, kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fl.to_xarray(**kwargs)

    assert len(collected) == 1
    assert collected[0].variables == []


def test_xr_engine_hybrid_find_surface_pressure_ignore_dims():
    import xarray as xr

    from earthkit.data.xr_engine.parametric import _find_surface_pressure, _VarMetadata

    ds = xr.Dataset({
        "t": (("step", "level", "level_type", "x"), np.zeros((2, 3, 1, 4))),
        "sp_x": (("x",), np.zeros(4)),
        "lnsp": (("step", "x"), np.zeros((2, 4))),
        "sp": (("step", "x"), np.zeros((2, 4))),
    })
    variables = [
        _VarMetadata("t", {"parameter.variable": "t"}),
        _VarMetadata("sp_x", {"parameter.variable": "sp"}),
        _VarMetadata("lnsp", {"parameter.variable": "lnsp"}),
        _VarMetadata("sp", {"parameter.variable": "sp"}),
    ]
    surface_pressure = [("lnsp", [{"parameter.variable": "lnsp"}]), ("sp", [{"parameter.variable": "sp"}])]
    var_dims = [ds["t"].dims]

    def find(var_dims, ignore_dims, surface_pressure=surface_pressure):
        return _find_surface_pressure(ds, "level", var_dims, ignore_dims, variables, surface_pressure)

    # the level type dimension is only ignored when it is given
    assert find(var_dims, ()) is None
    assert find(var_dims, ["level_type"]) == ("lnsp", "lnsp")
    assert find(var_dims, {"level_type", "other"}) == ("lnsp", "lnsp")
    # the other dimensions are not ignored
    assert find(var_dims, ["x"]) is None
    # lnsp has the metadata of the first kind but not the dimensions, sp and sp_x have the metadata of the
    # second kind but only sp_x has the dimensions
    assert find(var_dims, ["step", "level_type"]) == ("sp", "sp_x")

    # the order of the dimensions matters
    assert find([("level", "x", "step", "level_type")], ["level_type"]) is None

    # the hybrid variables have different dimensions
    assert find([("step", "level", "level_type", "x"), ("level", "level_type", "x")], ["level_type"]) is None

    # the order of the kinds is the one of the option
    assert find(var_dims, ["level_type"], surface_pressure[::-1]) == ("sp", "sp")
    # a variable that matches the metadata of the condition but not the dimensions is skipped: sp_x is before sp
    assert find(var_dims, ["level_type"], surface_pressure[1:]) == ("sp", "sp")

    # the conditions of a kind are tried in order, and all the keys of a condition must match
    conditions = [{"parameter.variable": "sp", "metadata.paramId": 134}, {"parameter.variable": "lnsp"}]
    assert find(var_dims, ["level_type"], [("sp", conditions)]) == ("sp", "lnsp")
    assert find(var_dims, ["level_type"], [("sp", conditions[::-1])]) == ("sp", "lnsp")
    assert find(var_dims, ["level_type"], [("sp", conditions[:1])]) is None
    # a key that is missing in the metadata does not match
    assert find(var_dims, ["level_type"], [("sp", [{"parameter.variable": "sp", "foo": None}])]) == ("sp", "sp")
    assert find(var_dims, ["level_type"], [("sp", [{"parameter.variable": "sp", "foo": 1}])]) is None
    # no condition
    assert find(var_dims, ["level_type"], []) is None
