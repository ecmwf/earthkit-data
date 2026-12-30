#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import numpy as np
import pytest
import xarray as xr

from earthkit.data.field.cf import (
    AtmosphereHybridSigmaPressureCoordinate,
    add_parametric_vertical,
    decode_parametric_vertical,
    merge_parametric_vertical,
)

CLS = AtmosphereHybridSigmaPressureCoordinate

A = np.array([0.0, 5000.0, 4000.0, 1000.0, 0.0])
B = np.array([0.0, 0.0, 0.2, 0.7, 1.0])

STD_NAMES = {"ap", "b", "p0", "ap_bnds", "b_bnds", "eta", "eta_bnds"}

LEVEL_ATTRS = {
    "standard_name": "model_level_number",
    "long_name": "model level number",
    "units": "1",
    "positive": "down",
}

PS_ATTRS = {"standard_name": "surface_air_pressure", "units": "Pa", "long_name": "surface air pressure"}


@pytest.fixture
def model():
    return CLS.from_half_levels(A, B)


def _target(levels=(1, 2, 3, 4), level_dim="level", ps="ps"):
    """Return a dataset with the data variable ``t`` and, when ``ps`` is not None, the surface pressure coordinate."""
    levels = list(levels)
    shape = (len(levels), 2, 3)
    t = xr.DataArray(
        np.arange(np.prod(shape), dtype=np.float64).reshape(shape),
        dims=(level_dim, "lat", "lon"),
        coords={level_dim: np.array(levels, dtype=np.int64), "lat": [10.0, 20.0], "lon": [0.0, 1.0, 2.0]},
        attrs={"units": "K"},
    )
    ds = xr.Dataset({"t": t})
    if ps is not None:
        ds = ds.assign_coords({ps: (("lat", "lon"), np.full((2, 3), 1e5), PS_ATTRS)})
    return ds


def _check_model(ds, model, coord_name="eta"):
    """Decode the dataset and compare the result with the model."""
    d = decode_parametric_vertical(ds, coord_name)
    np.testing.assert_array_equal(d.ap, model.ap)
    np.testing.assert_array_equal(d.b, model.b)
    np.testing.assert_array_equal(d.ap_bnds, model.ap_bnds)
    np.testing.assert_array_equal(d.b_bnds, model.b_bnds)
    np.testing.assert_array_equal(d.levels, model.levels)
    assert d.p0 == model.p0
    assert d.positive == model.positive


def test_cf_merge_no_clash(model):
    target = _target()
    ds = add_parametric_vertical(target, model, "level")

    assert set(ds.variables) == set(target.variables) | STD_NAMES
    assert list(ds.data_vars) == ["t"]
    assert set(ds.coords) == set(target.coords) | STD_NAMES

    # the level dimension coordinate only gets the model level number attributes
    assert ds["level"].attrs == LEVEL_ATTRS
    assert ds["level"].dtype.kind == "i"
    np.testing.assert_array_equal(ds["level"].values, [1, 2, 3, 4])

    attrs = ds["eta"].attrs
    assert attrs["standard_name"] == "atmosphere_hybrid_sigma_pressure_coordinate"
    assert attrs["long_name"] == "hybrid level"
    assert attrs["units"] == "1"
    assert attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert attrs["bounds"] == "eta_bnds"
    assert attrs["axis"] == "Z"
    assert attrs["positive"] == "down"
    assert attrs["computed_standard_name"] == "air_pressure"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"

    assert ds["eta"].dims == ("level",)
    np.testing.assert_array_equal(ds["eta"].values, model.ap / 101325.0 + model.b)
    assert ds["p0"].values == 101325.0
    assert ds["ap"].dims == ("level",)
    assert ds["ap_bnds"].dims == ("level", "bnds")
    assert ds["eta_bnds"].dims == ("level", "bnds")
    np.testing.assert_array_equal(ds["eta_bnds"].values, model.ap_bnds / 101325.0 + model.b_bnds)
    assert ds["p0"].dims == ()

    # the surface pressure is only referred to, it is not changed
    assert ds["ps"].variable.identical(target["ps"].variable)

    # the data is not changed
    assert ds["t"].variable.identical(target["t"].variable)
    _check_model(ds, model)
    _check_model(ds, model, coord_name=None)


def test_cf_merge_target_not_modified(model):
    target = _target()
    target["level"].attrs["foo"] = "bar"
    ref = target.copy(deep=True)

    ds = add_parametric_vertical(target, model, "level")

    assert target.identical(ref)
    assert "standard_name" not in target["level"].attrs
    # existing attributes are kept
    assert ds["level"].attrs["foo"] == "bar"
    assert ds["level"].attrs["standard_name"] == "model_level_number"
    assert "formula_terms" not in ds["level"].attrs
    assert ds["eta"].attrs["formula_terms"]


@pytest.mark.parametrize("func", ["add", "merge"])
def test_cf_merge_target_level_attrs_not_shared(model, func):
    # the attributes of the level coordinate of the caller's dataset are not changed in place and are
    # not shared with the result
    target = _target()
    target["level"].attrs.update({"foo": "bar", "units": "level"})
    target["level"].encoding["dtype"] = "int32"

    var = target.variables["level"]
    attrs = var.attrs
    encoding = var.encoding
    attrs_ref = dict(attrs)
    encoding_ref = dict(encoding)
    ref = target.copy(deep=True)

    if func == "add":
        ds = add_parametric_vertical(target, model, "level")
    else:
        encoded = model.encode(level_dim="level")
        ds = merge_parametric_vertical(target, encoded, "level")
        # the encoded dataset is not changed either
        assert encoded.identical(model.encode(level_dim="level"))

    # the caller's dataset is the same, the very dict objects included
    assert target.variables["level"] is var
    assert var.attrs is attrs
    assert var.encoding is encoding
    assert attrs == attrs_ref
    assert list(attrs) == list(attrs_ref)
    assert encoding == encoding_ref
    assert target.identical(ref)
    assert list(target.variables) == list(ref.variables)
    assert target.attrs == ref.attrs

    # the result has the merged attributes: the existing ones first, then those of the encoded
    # coordinate, which take precedence
    assert ds["level"].attrs == {"foo": "bar", **LEVEL_ATTRS}
    assert list(ds["level"].attrs) == ["foo", "units", "standard_name", "long_name", "positive"]
    assert ds["level"].encoding == encoding_ref
    assert ds["level"].dtype == target["level"].dtype
    np.testing.assert_array_equal(ds["level"].values, target["level"].values)

    # and own dicts
    assert ds.variables["level"] is not var
    assert ds["level"].attrs is not attrs
    assert ds["level"].encoding is not encoding

    # changing the result does not change the caller's dataset
    ds["level"].attrs["new"] = 1
    ds["level"].encoding["new"] = 1
    assert attrs == attrs_ref
    assert encoding == encoding_ref
    assert target.identical(ref)


def test_cf_merge_target_level_index_and_order(model):
    # the coordinate order and the index of the level coordinate are kept
    target = _target()
    ds = add_parametric_vertical(target, model, "level")

    assert list(ds.variables)[: len(target.variables)] == list(target.variables)
    assert list(ds.coords)[: len(target.coords)] == list(target.coords)
    assert list(ds.data_vars) == list(target.data_vars)
    assert set(ds.xindexes) == set(target.xindexes)
    assert ds.xindexes["level"].index.equals(target.xindexes["level"].index)
    assert ds.xindexes["level"] is not target.xindexes["level"]
    # the index still works
    assert ds.sel(level=3)["t"].variable.identical(target.sel(level=3)["t"].variable)


def test_cf_merge_target_level_without_index(model):
    # a level coordinate without an index does not get one
    target = _target().drop_indexes("level")
    assert "level" not in target.xindexes
    ref = target.copy(deep=True)

    ds = add_parametric_vertical(target, model, "level")

    assert target.identical(ref)
    assert "level" not in ds.xindexes
    assert set(ds.xindexes) == set(target.xindexes)
    assert ds["level"].attrs == LEVEL_ATTRS
    assert "level" in ds.coords


def test_cf_merge_ps_by_name_only(model):
    # the surface pressure is never added, it is only referred to by name
    ds = add_parametric_vertical(_target(ps=None), model, "level")
    assert "ps" not in ds.variables
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"

    # an existing ps is simply referred to
    target = _target()
    ds = add_parametric_vertical(target, model, "level")
    assert ds["ps"].variable.identical(target["ps"].variable)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"

    # another ps name
    m = CLS.from_half_levels(A, B, ps_name="sp")
    target = _target(ps="sp")
    ds = add_parametric_vertical(target, m, "level")
    assert ds["sp"].variable.identical(target["sp"].variable)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: sp p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: sp p0: p0"

    # no ps name: the ps term is omitted and encode() warns about it (the merge cannot give names={"ps": None})
    m = CLS.from_half_levels(A, B, ps_name=None)
    with pytest.warns(UserWarning, match="surface pressure variable is unknown"):
        ds = add_parametric_vertical(_target(ps=None), m, "level")
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds p0: p0"


def test_cf_merge_clash_different_content(model):
    target = _target()
    target = target.assign_coords(ap=("level", np.arange(4.0)), ap_bnds=("lat", [1.0, 2.0]))
    ds = add_parametric_vertical(target, model, "level")

    # the clashing variables are not touched
    assert ds["ap"].variable.identical(target["ap"].variable)
    assert ds["ap_bnds"].variable.identical(target["ap_bnds"].variable)

    np.testing.assert_array_equal(ds["ap_1"].values, model.ap)
    np.testing.assert_array_equal(ds["ap_bnds_1"].values, model.ap_bnds)
    assert ds["ap_bnds_1"].dims == ("level", "bnds")
    assert {"b", "b_bnds", "p0", "ps", "eta", "eta_bnds"} <= set(ds.variables)

    assert ds["eta"].attrs["formula_terms"] == "ap: ap_1 b: b ps: ps p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds_1 b: b_bnds ps: ps p0: p0"
    assert ds["eta"].attrs["bounds"] == "eta_bnds"

    # the model is decoded from the renamed variables
    _check_model(ds, model)
    assert list(ds.data_vars) == ["t"]


def test_cf_merge_clash_eta(model):
    # eta and eta_bnds of another vertical coordinate are already in the target
    target = _target()
    target = target.assign_coords(
        eta=("lat", [1.0, 2.0], {"long_name": "something else"}), eta_bnds=("lon", [1.0, 2.0, 3.0])
    )
    ds = add_parametric_vertical(target, model, "level")

    assert ds["eta"].variable.identical(target["eta"].variable)
    assert ds["eta_bnds"].variable.identical(target["eta_bnds"].variable)

    np.testing.assert_array_equal(ds["eta_1"].values, model.ap / model.p0 + model.b)
    np.testing.assert_array_equal(ds["eta_bnds_1"].values, model.ap_bnds / model.p0 + model.b_bnds)
    assert ds["eta_1"].dims == ("level",)
    assert ds["eta_bnds_1"].dims == ("level", "bnds")

    # the attributes refer to the final names
    assert ds["eta_1"].attrs["standard_name"] == "atmosphere_hybrid_sigma_pressure_coordinate"
    assert ds["eta_1"].attrs["bounds"] == "eta_bnds_1"
    assert ds["eta_1"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert ds["eta_bnds_1"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    assert ds["level"].attrs == LEVEL_ATTRS

    _check_model(ds, model, coord_name="eta_1")
    assert list(ds.data_vars) == ["t"]

    # only eta clashes
    target = _target().assign_coords(eta=("lat", [1.0, 2.0]))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["eta_1"].attrs["bounds"] == "eta_bnds"
    _check_model(ds, model, coord_name="eta_1")


def test_cf_merge_clash_second_model(model):
    # two level dimensions with different models in the same dataset
    t1 = _target(level_dim="level")
    t2 = xr.Dataset({"u": (("lev2", "lat"), np.zeros((2, 2)))}, coords={"lev2": [1, 2], "lat": t1["lat"].values})
    target = xr.merge([t1, t2])

    m2 = CLS.from_half_levels(A[:3], B[:3], p0=80000.0)
    ds = add_parametric_vertical(target, model, "level")
    ds = add_parametric_vertical(ds, m2, "lev2")

    assert ds["level"].attrs == LEVEL_ATTRS
    assert ds["lev2"].attrs == LEVEL_ATTRS
    assert ds["eta"].dims == ("level",)
    assert ds["eta_1"].dims == ("lev2",)
    assert ds["eta_1"].attrs["bounds"] == "eta_bnds_1"
    assert ds["eta_bnds_1"].dims == ("lev2", "bnds")
    assert ds["p0"].values == 101325.0
    assert ds["p0_1"].values == 80000.0
    assert ds["eta_1"].attrs["formula_terms"] == "ap: ap_1 b: b_1 ps: ps p0: p0_1"
    _check_model(ds, model, coord_name="eta")

    d = decode_parametric_vertical(ds, "eta_1")
    assert d.p0 == 80000.0
    np.testing.assert_array_equal(d.ap, m2.ap)
    np.testing.assert_array_equal(d.levels, [1, 2])
    np.testing.assert_array_equal(ds["eta_1"].values, m2.ap / 80000.0 + m2.b)


def test_cf_merge_clash_with_dim_and_chain(model):
    # a dim named ap_1 and a variable named ap: both are taken
    target = _target()
    target["x"] = (("ap_1",), np.zeros(2))
    target = target.assign_coords(ap=("lat", [1.0, 2.0]))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["ap_2"].dims == ("level",)
    np.testing.assert_array_equal(ds["ap_2"].values, model.ap)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap_2 b: b ps: ps p0: p0"

    # ap and ap_1 variables of different content
    target = _target()
    target = target.assign_coords(ap=("lat", [1.0, 2.0]), ap_1=("lon", [1.0, 2.0, 3.0]))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["eta"].attrs["formula_terms"] == "ap: ap_2 b: b ps: ps p0: p0"


def test_cf_merge_clash_identical_content(model):
    enc = model.encode()
    target = _target()
    target = target.assign_coords(ap=enc["ap"].variable, b=enc["b"].variable, p0=enc["p0"].variable)

    ds = add_parametric_vertical(target, model, "level")

    # reused, no copies
    assert not [n for n in ds.variables if n.endswith("_1")]
    assert ds["ap"].variable.identical(target["ap"].variable)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    assert set(ds.variables) == set(target.variables) | {"ap_bnds", "b_bnds", "eta", "eta_bnds"}
    _check_model(ds, model)

    # the same name and values but different attrs is not identical
    target2 = _target().assign_coords(ap=("level", model.ap, {"units": "hPa"}))
    ds = add_parametric_vertical(target2, model, "level")
    assert "ap_1" in ds.variables
    assert ds["eta"].attrs["formula_terms"] == "ap: ap_1 b: b ps: ps p0: p0"


@pytest.mark.parametrize("ps", ["ps", None])
def test_cf_merge_twice(model, ps):
    first = add_parametric_vertical(_target(ps=ps), model, "level")
    second = add_parametric_vertical(first, model, "level")

    assert set(second.variables) == set(first.variables)
    assert second.identical(first)
    assert not [n for n in second.variables if n.endswith("_1")]


def test_cf_merge_bnds_dim(model):
    # a dim of a different size is taken
    target = _target()
    target["x"] = (("bnds",), np.zeros(3))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["ap_bnds"].dims == ("level", "bnds_1")
    assert ds["eta_bnds"].dims == ("level", "bnds_1")
    assert ds.sizes["bnds"] == 3
    assert ds.sizes["bnds_1"] == 2
    _check_model(ds, model)

    # a variable called bnds is taken as well
    target = _target().assign_coords(bnds=("lat", [1.0, 2.0]))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["ap_bnds"].dims == ("level", "bnds_1")

    # an existing dim of size 2 is reused
    target = _target()
    target["x"] = (("bnds",), np.zeros(2))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["ap_bnds"].dims == ("level", "bnds")
    assert "bnds_1" not in ds.dims
    assert ds.sizes["bnds"] == 2
    _check_model(ds, model)

    # an existing dim of size 2 that is also a variable name of another kind is not reused for the bnds
    target = _target()
    target["x"] = (("bnds_1",), np.zeros(2))
    target["y"] = (("bnds",), np.zeros(5))
    ds = add_parametric_vertical(target, model, "level")
    assert ds["ap_bnds"].dims == ("level", "bnds_1")


def test_cf_merge_level_dim_ap(model):
    target = _target(level_dim="ap")
    ds = add_parametric_vertical(target, model, "ap")

    assert ds["t"].variable.identical(target["t"].variable)
    assert ds["ap"].dims == ("ap",)
    np.testing.assert_array_equal(ds["ap"].values, [1, 2, 3, 4])
    assert ds["ap"].attrs == LEVEL_ATTRS
    np.testing.assert_array_equal(ds["ap_1"].values, model.ap)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap_1 b: b ps: ps p0: p0"
    assert ds["eta"].attrs["bounds"] == "eta_bnds"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    assert ds["eta_bnds"].dims == ("ap", "bnds")
    np.testing.assert_array_equal(ds["ap_bnds"].values, model.ap_bnds)
    _check_model(ds, model)


def test_cf_merge_level_dim_b_and_p0(model):
    for name in ("b", "p0"):
        target = _target(level_dim=name)
        ds = add_parametric_vertical(target, model, name)
        assert f"{name}_1" in ds.variables
        assert ds[name].dims == (name,)
        assert ds[name].attrs == LEVEL_ATTRS
        assert f"{name}: {name}_1" in ds["eta"].attrs["formula_terms"]
        _check_model(ds, model)


def test_cf_merge_level_dim_eta(model):
    # the level dim is never used for another variable
    target = _target(level_dim="eta")
    ds = add_parametric_vertical(target, model, "eta")

    assert ds["eta"].dims == ("eta",)
    np.testing.assert_array_equal(ds["eta"].values, [1, 2, 3, 4])
    assert ds["eta"].attrs == LEVEL_ATTRS
    assert ds["eta_1"].dims == ("eta",)
    assert ds["eta_1"].attrs["bounds"] == "eta_bnds"
    assert ds["eta_bnds"].dims == ("eta", "bnds")
    _check_model(ds, model, coord_name="eta_1")


def test_cf_merge_level_dim_ps(model):
    # ps is only referred to by name but it is the level dim
    target = _target(level_dim="ps", ps=None)
    with pytest.raises(ValueError):
        add_parametric_vertical(target, model, "ps")

    # not a problem for another ps name
    m = CLS.from_half_levels(A, B, ps_name="sp")
    target = _target(level_dim="ps", ps="sp")
    ds = add_parametric_vertical(target, m, "ps")
    assert ds["ps"].dims == ("ps",)
    assert ds["ps"].attrs == LEVEL_ATTRS
    assert ds["sp"].variable.identical(target["sp"].variable)
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: sp p0: p0"
    assert ds["eta_bnds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: sp p0: p0"
    _check_model(ds, m)


def test_cf_merge_level_dim_bnds(model):
    m = CLS.from_half_levels(A[:3], B[:3])  # exactly two levels
    assert len(m) == 2
    target = _target(levels=(1, 2), level_dim="bnds")

    ds = add_parametric_vertical(target, m, "bnds")

    assert ds.sizes["bnds"] == 2
    assert ds.sizes["bnds_1"] == 2
    assert ds["ap"].dims == ("bnds",)
    assert ds["ap_bnds"].dims == ("bnds", "bnds_1")
    assert ds["eta_bnds"].dims == ("bnds", "bnds_1")
    assert ds["bnds"].attrs == LEVEL_ATTRS
    assert ds["eta"].attrs["bounds"] == "eta_bnds"
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"

    sub = ds.isel(bnds=[0])
    assert sub["eta_bnds"].shape == (1, 2)
    assert sub["ap_bnds"].shape == (1, 2)
    assert sub["ap"].shape == (1,)

    d = decode_parametric_vertical(ds, "eta")
    np.testing.assert_array_equal(d.ap, m.ap)
    np.testing.assert_array_equal(d.b, m.b)
    np.testing.assert_array_equal(d.ap_bnds, m.ap_bnds)
    np.testing.assert_array_equal(d.b_bnds, m.b_bnds)

    # the bounds dim of another size can be reused as bnds only when it is not the level dim
    d = decode_parametric_vertical(sub, "eta")
    np.testing.assert_array_equal(d.ap_bnds, m.ap_bnds[:1])


def test_cf_merge_level_order_descending(model):
    target = _target(levels=(4, 3, 2, 1))
    ds = add_parametric_vertical(target, model, "level")

    np.testing.assert_array_equal(ds["level"].values, [4, 3, 2, 1])
    np.testing.assert_array_equal(ds["ap"].values, model.ap[::-1])
    np.testing.assert_array_equal(ds["b"].values, model.b[::-1])
    np.testing.assert_array_equal(ds["ap_bnds"].values, model.ap_bnds[::-1])
    np.testing.assert_array_equal(ds["b_bnds"].values, model.b_bnds[::-1])
    np.testing.assert_array_equal(ds["eta"].values, model.encode()["eta"].values[::-1])
    np.testing.assert_array_equal(ds["eta_bnds"].values, model.encode()["eta_bnds"].values[::-1])
    assert ds["t"].variable.identical(target["t"].variable)

    # each ap value matches its level
    for lev, ap in zip(ds["level"].values, ds["ap"].values):
        assert ap == model.ap[list(model.levels).index(lev)]

    d = decode_parametric_vertical(ds, "eta")
    np.testing.assert_array_equal(d.levels, [4, 3, 2, 1])
    np.testing.assert_array_equal(d.ap, model.ap[::-1])
    np.testing.assert_array_equal(d.ap_bnds, model.ap_bnds[::-1])

    # an identical variable in another order is not identical: it must be renamed
    target = _target(levels=(4, 3, 2, 1)).assign_coords(ap=("level", model.ap))
    ds = add_parametric_vertical(target, model, "level")
    assert "ap_1" in ds.variables
    np.testing.assert_array_equal(ds["ap_1"].values, model.ap[::-1])


def test_cf_merge_level_mismatch(model):
    for levels in ([1, 2, 3], [1, 2, 3, 4, 5], [1, 2, 3, 5], [0, 1, 2, 3]):
        with pytest.raises(ValueError, match="level"):
            add_parametric_vertical(_target(levels=levels), model, "level")

    # missing level coordinate
    with pytest.raises(ValueError):
        add_parametric_vertical(_target(), model, "lev")
    target = _target().drop_vars("level")
    with pytest.raises(ValueError):
        add_parametric_vertical(target, model, "level")

    # not a parametric coordinate
    with pytest.raises(ValueError):
        merge_parametric_vertical(_target(), _target(), "level")

    # the parametric coordinate is not on the level dimension
    enc = model.encode()
    with pytest.raises(ValueError):
        merge_parametric_vertical(_target(), enc, "level", coord_name="ap_bnds")
    with pytest.raises(ValueError):
        merge_parametric_vertical(_target(), enc, "level", coord_name="level")

    # a dimension of the encoded variables is not in the target
    enc = model.encode().assign(x=(("lat", "foo"), np.zeros((2, 3))))
    with pytest.raises(ValueError, match="foo"):
        merge_parametric_vertical(_target(), enc, "level")
    enc = model.encode().assign(x=(("lat", "lon"), np.zeros((4, 3))))
    with pytest.raises(ValueError, match="size"):
        merge_parametric_vertical(_target(), enc, "level")


def test_cf_merge_data_vars_unchanged(model):
    target = _target()
    ds = add_parametric_vertical(target, model, "level")
    assert list(ds.data_vars) == list(target.data_vars)
    assert set(ds.coords) == set(target.coords) | STD_NAMES

    enc = model.encode()
    ds = merge_parametric_vertical(target, enc, "level")
    assert list(ds.data_vars) == ["t"]
    assert set(ds.coords) == set(target.coords) | STD_NAMES
    assert ds["eta"].attrs["formula_terms"] == "ap: ap b: b ps: ps p0: p0"


def test_cf_merge_preferred_names(model):
    enc = model.encode()
    target = _target()
    ds = merge_parametric_vertical(
        target,
        enc,
        "level",
        preferred_names={
            "ap": "hyam",
            "b": "hybm",
            "bnds": "nv",
            "eta_bnds": "eta_bounds",
            "eta": "lev",
            "unknown": "x",
        },
    )
    assert "ap" not in ds.variables
    assert "eta" not in ds.variables
    np.testing.assert_array_equal(ds["hyam"].values, model.ap)
    np.testing.assert_array_equal(ds["hybm"].values, model.b)
    assert ds["ap_bnds"].dims == ("level", "nv")
    assert ds["lev"].attrs["formula_terms"] == "ap: hyam b: hybm ps: ps p0: p0"
    assert ds["lev"].attrs["bounds"] == "eta_bounds"
    assert ds["eta_bounds"].attrs["formula_terms"] == "ap: ap_bnds b: b_bnds ps: ps p0: p0"
    _check_model(ds, model, coord_name="lev")

    # a preferred name that is taken is numbered
    target = _target().assign_coords(hyam=("lat", [1.0, 2.0]))
    ds = merge_parametric_vertical(target, enc, "level", preferred_names={"ap": "hyam"})
    assert ds["eta"].attrs["formula_terms"].startswith("ap: hyam_1 ")

    # the level dim is never used for another variable
    ds = merge_parametric_vertical(_target(), enc, "level", preferred_names={"ap": "level"})
    assert ds["eta"].attrs["formula_terms"].startswith("ap: level_1 ")
    assert ds["level"].dims == ("level",)


def test_cf_merge_coord_name(model):
    # the parametric coordinate has another name in the encoded dataset
    enc = model.encode(names={"eta": "z", "eta_bnds": "z_bnds"})
    ds = merge_parametric_vertical(_target(), enc, "level", coord_name="z")
    assert ds["z"].attrs["bounds"] == "z_bnds"
    _check_model(ds, model, coord_name="z")

    # the default name is eta
    with pytest.raises(ValueError):
        merge_parametric_vertical(_target(), enc, "level")


@pytest.mark.parametrize("p0", [101325.0, 100000.0, 80000.0])
def test_cf_merge_p0(p0):
    m = CLS.from_half_levels(A, B, p0=p0)
    ds = add_parametric_vertical(_target(), m, "level")

    assert ds["p0"].values == p0
    np.testing.assert_array_equal(ds["eta"].values, m.ap / p0 + m.b)
    np.testing.assert_array_equal(ds["eta_bnds"].values, m.ap_bnds / p0 + m.b_bnds)
    _check_model(ds, m)


def test_cf_merge_model_without_bounds(model):
    # no bounds are added when the model has none
    m = CLS(model.ap, model.b, levels=model.levels)
    assert m.ap_bnds is None
    ds = add_parametric_vertical(_target(), m, "level")
    assert set(ds.variables) == set(_target().variables) | {"ap", "b", "p0", "eta"}
    assert "bounds" not in ds["eta"].attrs
    assert "bnds" not in ds.dims
    d = decode_parametric_vertical(ds, "eta")
    assert d.ap_bnds is None
    np.testing.assert_array_equal(d.ap, model.ap)
    np.testing.assert_array_equal(d.levels, model.levels)


@pytest.mark.parametrize("level_dim", ["level", "ap", "ps", "bnds"])
@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("with_clash", [False, True])
def test_cf_merge_netcdf_roundtrip(level_dim, descending, with_clash, tmp_path):
    levels = (4, 3, 2, 1) if descending else (1, 2, 3, 4)
    # the surface pressure cannot have the name of the level dimension
    ps_name = "sp" if level_dim == "ps" else "ps"
    model = CLS.from_half_levels(A, B, ps_name=ps_name)
    target = _target(levels, level_dim=level_dim, ps=ps_name)
    if with_clash:
        target = target.assign_coords(b=("lat", [1.0, 2.0]), ap_bnds=("lon", [1.0, 2.0, 3.0]))

    ds = add_parametric_vertical(target, model, level_dim)

    path = tmp_path / "merged.nc"
    ds.to_netcdf(path)

    with xr.open_dataset(path) as ds1:
        assert list(ds1.data_vars) == ["t"]
        assert ds1[level_dim].attrs["standard_name"] == "model_level_number"
        assert ds1["eta"].attrs["standard_name"] == "atmosphere_hybrid_sigma_pressure_coordinate"
        d = decode_parametric_vertical(ds1, "eta")
        order = slice(None, None, -1) if descending else slice(None)
        np.testing.assert_array_equal(d.ap, model.ap[order])
        np.testing.assert_array_equal(d.b, model.b[order])
        np.testing.assert_array_equal(d.ap_bnds, model.ap_bnds[order])
        np.testing.assert_array_equal(d.b_bnds, model.b_bnds[order])
        np.testing.assert_array_equal(d.levels, model.levels[order])
        assert d.p0 == model.p0
        assert d.positive == "down"
        assert d.ps_name == ps_name
        ps = ds1[d.ps_name]
        assert ps.dims == ("lat", "lon")
        np.testing.assert_array_equal(ps.values, target[ps_name].values)

        # automatic search of the coordinate
        d2 = decode_parametric_vertical(ds1)
        np.testing.assert_array_equal(d2.ap, d.ap)

    # decoding the netcdf file with decode_coords="all"
    with xr.open_dataset(path, decode_coords="all") as ds2:
        d = decode_parametric_vertical(ds2, "eta")
        np.testing.assert_array_equal(d.ap, model.ap[order])
        d = decode_parametric_vertical(ds2)
        np.testing.assert_array_equal(d.ap, model.ap[order])
