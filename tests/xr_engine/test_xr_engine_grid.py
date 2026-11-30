#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import os
import pickle

import numpy as np
import pytest
import xarray as xr
import yaml

import earthkit.data as ekd
from earthkit.data import from_source
from earthkit.data.field.xarray.geography import XArrayGeography
from earthkit.data.utils import ensure_iterable
from earthkit.data.utils.testing import IN_GITHUB, earthkit_remote_test_data_file, earthkit_test_data_file
from earthkit.data.xr_engine.grid import Grid, NonGrid, TensorGrid


def to_tuple(x):
    return tuple(ensure_iterable(x))


def grid_list(files=None):
    with open(earthkit_test_data_file(os.path.join("xr_engine", "xr_grid.yaml")), "r") as f:
        r = yaml.safe_load(f)

    files = [] if files is None else files
    for item in r:
        if not files or item["file"] in files:
            yield (item["file"], item["dims"], item["coords"], item["distinct_ll"])


@pytest.mark.cache
@pytest.mark.skipif(IN_GITHUB, reason="Skipping test on GitHub CI")
# @pytest.mark.parametrize("allow_holes", [False, True])
# @pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize("allow_holes", [False])
@pytest.mark.parametrize("lazy_load", [True])
@pytest.mark.parametrize(
    "file,dims,coords,distinct_ll",
    # grid_list(files=["eORCA025_T.grib"]),
    grid_list(),
)
def test_xr_engine_grid_core(allow_holes, lazy_load, file, dims, coords, distinct_ll):
    ds = from_source("url", earthkit_remote_test_data_file("xr_engine", "grid", file)).to_fieldlist()

    a = ds.to_xarray(profile="mars", allow_holes=allow_holes, lazy_load=lazy_load)
    assert a is not None

    for k, v in dims.items():
        assert a.dims[k] == v

    for k, v in coords.items():
        assert a.coords[k].dims == to_tuple(v[0])
        assert a.coords[k].shape == to_tuple(v[1])

    first_da = next(iter(a.data_vars.values()))

    assert first_da.dims[-(len(dims)) :] == tuple(dims.keys())

    if "latitude" in a.coords and "longitude" in a.coords:
        if distinct_ll:
            lat, lon = ds[0].metadata(("distinctLatitudes", "distinctLongitudes"))
        else:
            lat, lon = ds[0].geography.latlons()

        assert np.allclose(a.latitude.values, lat)
        assert np.allclose(a.longitude.values, lon)


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
@pytest.mark.parametrize(
    "add_geo_coords",
    [False, True],
)
def test_xr_engine_add_geo_coords(allow_holes, lazy_load, add_geo_coords):
    ds = from_source("url", earthkit_remote_test_data_file("xr_engine", "grid", "reduced_gg_O32.grib1")).to_fieldlist()

    a = ds.to_xarray(profile="mars", add_geo_coords=add_geo_coords, allow_holes=allow_holes, lazy_load=lazy_load)

    assert list(a.sizes.keys())[-1] == "values"

    if add_geo_coords:
        assert "latitude" in a.coords
        assert "longitude" in a.coords
    else:
        assert "latitude" not in a.coords
        assert "longitude" not in a.coords


@pytest.mark.cache
@pytest.mark.skipif(IN_GITHUB, reason="Skipping test on GitHub CI")
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_gridspec(allow_holes, lazy_load):
    ds = from_source("url", earthkit_remote_test_data_file("xr_engine", "grid", "reduced_gg_O32.grib1")).to_fieldlist()

    r = ds.to_xarray(profile="mars", allow_holes=allow_holes, lazy_load=lazy_load)

    gs = r["r"].earthkit.grid_spec
    # assert gs["type"] == "reduced_gg"
    assert gs["grid"] == "O32"

    gs = r["t"].earthkit.grid_spec
    # assert gs["type"] == "reduced_gg"
    assert gs["grid"] == "O32"

    gs = r.earthkit.grid_spec
    #  assert gs["type"] == "reduced_gg"
    assert gs["grid"] == "O32"


@pytest.mark.cache
@pytest.mark.parametrize("allow_holes", [False, True])
@pytest.mark.parametrize("lazy_load", [True, False])
def test_xr_engine_different_grids(allow_holes, lazy_load):
    url = earthkit_remote_test_data_file("xr_engine", "grid", "different_grid_resolutions.grib")
    ds = from_source("url", url).to_fieldlist()
    with pytest.raises(ValueError, match="Fields do not have the same grid geometry"):
        ds.to_xarray(allow_holes=allow_holes, lazy_load=lazy_load)


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
def test_xr_engine_grid_regular_xy():
    # A netCDF field on a projected grid with only x/y coordinates reports the
    # earthkit-geo grid type "regular_xy": Grid.make has no special case for
    # it and keeps the generic Grid, whose lat/lon come from the geography and
    # so describe the projection plane mesh on the field's own (y, x) dims.
    ds = from_source(
        "url",
        earthkit_remote_test_data_file("grids", "xr", "polar_stereo_north_amsr2.nc"),
    ).to_fieldlist()

    f = ds[0]
    assert f.geography.grid_type() == "regular_xy"

    grid = Grid.make(f)
    assert type(grid) is Grid
    assert grid.is_spectral() is False

    lat, lon = grid.latlons(f.shape)
    assert lat.shape == (1792, 1216)
    assert lon.shape == (1792, 1216)
    assert np.allclose(lat, f.geography.latitudes())
    assert np.allclose(lon, f.geography.longitudes())

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 1792, "x": 1216}
    assert set(coords) == {"latitude", "longitude"}
    assert coords_dim["latitude"] == ("y", "x")
    assert coords_dim["longitude"] == ("y", "x")


# ---------------------------------------------------------------------------
# Fields built from 1D latitude/longitude axes.
#
# An earthkit-geo meshed grid which no regular gridspec describes (e.g. a
# Gaussian latitude axis) has no grid type; its distinct latitudes and
# longitudes are the two axes the mesh is built of, and such a field keeps
# its 1D "latitude"/"longitude" layout in to_xarray(). Every other field,
# and every field whose points are not held on 1D axes, must keep the layout
# it had before: the dims/coords asserted as "unchanged" below are the ones
# measured against the unmodified code.
# ---------------------------------------------------------------------------

_LAT_ATTRS = {"units": "degrees_north", "standard_name": "latitude"}
_LON_ATTRS = {"units": "degrees_east", "standard_name": "longitude"}


def _gaussian_axes():
    # Gaussian N8: 16 Gaussian latitudes and 32 longitudes every 11.25 degrees
    x, _ = np.polynomial.legendre.leggauss(16)
    lat = np.degrees(np.arcsin(x))[::-1]
    lon = np.arange(32) * 11.25
    return lat, lon


def _gaussian_dataset(lat=None, lon=None, dims=("latitude", "longitude")):
    if lat is None or lon is None:
        lat, lon = _gaussian_axes()
    return xr.Dataset(
        {"t2m": (dims, np.random.default_rng(42).random((len(lat), len(lon))))},
        coords={
            "latitude": (dims[0], lat, _LAT_ATTRS),
            "longitude": (dims[1], lon, _LON_ATTRS),
        },
    )


def _check_1d_layout(out, lat, lon):
    """The 1D latitude/longitude layout to_xarray() must keep for a meshed field."""
    assert out.sizes["latitude"] == len(lat)
    assert out.sizes["longitude"] == len(lon)
    assert out["t2m"].dims == ("latitude", "longitude")
    assert out.latitude.dims == ("latitude",)
    assert out.longitude.dims == ("longitude",)
    assert np.allclose(out.latitude.values, lat, equal_nan=True)
    assert np.allclose(out.longitude.values, lon, equal_nan=True)


def test_xr_engine_grid_meshed_gaussian_1d_axes():
    # (a) Gaussian N8 on 1D lat/lon axes: grid type None, the 1D axes are the
    # geography's distinct latitudes/longitudes and the field keeps the 1D
    # latitude/longitude layout.
    lat, lon = _gaussian_axes()
    ds = _gaussian_dataset()

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]

    assert f.geography.grid_type() is None
    assert np.allclose(f.geography.distinct_latitudes(), lat)
    assert np.allclose(f.geography.distinct_longitudes(), lon)
    assert f.geography.distinct_latitudes(dtype=np.float32).dtype == np.float32
    assert f.geography.distinct_longitudes(dtype="float32").dtype == np.float32

    # the engine lays it out on the 1D lat/lon dims, on the axes as the
    # geography knows them, and not as a NonGrid without any coordinates
    grid = Grid.make(f)
    assert not isinstance(grid, NonGrid)
    d_lat, d_lon = grid.distinct_latlons(f.shape)
    assert np.allclose(d_lat, lat)
    assert np.allclose(d_lon, lon)

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"latitude": 16, "longitude": 32}
    assert coords_dim == {"latitude": ("latitude",), "longitude": ("longitude",)}
    assert np.allclose(coords["latitude"], lat)
    assert np.allclose(coords["longitude"], lon)

    _check_1d_layout(fl.to_xarray(), lat, lon)


def test_xr_engine_grid_gaussian_2d_coords_unchanged():
    # (b) the same Gaussian N8 given as 2D lat/lon coordinates is "unstructured"
    # and has no distinct latitudes/longitudes: its layout, the field on y/x
    # with 2D lat/lon coordinates on them, does not change.
    lat, lon = _gaussian_axes()
    lon2d, lat2d = np.meshgrid(lon, lat)
    ds = xr.Dataset(
        {"t2m": (("y", "x"), np.random.default_rng(42).random((16, 32)))},
        coords={
            "latitude": (("y", "x"), lat2d, _LAT_ATTRS),
            "longitude": (("y", "x"), lon2d, _LON_ATTRS),
        },
    )

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]

    assert f.geography.grid_type() == "unstructured"
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 16, "x": 32}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}
    assert np.allclose(coords["latitude"], lat2d)
    assert np.allclose(coords["longitude"], lon2d)

    out = fl.to_xarray()
    assert out.sizes == {"y": 16, "x": 32}
    assert out["t2m"].dims == ("y", "x")
    assert out.latitude.dims == ("y", "x")
    assert out.longitude.dims == ("y", "x")


def test_xr_engine_grid_curvilinear_2d_unchanged():
    # (c) a curvilinear grid held as 2D lat/lon coordinates stays on y/x with
    # the 2D coordinates on them.
    lat = np.linspace(30.0, 40.0, 16)
    lon = np.linspace(-10.0, 20.0, 32)
    LON, LAT = np.meshgrid(lon, lat)
    LAT = LAT + 0.5 * np.sin(np.radians(LON * 8))
    LON = LON + 0.5 * np.cos(np.radians(LAT * 8))
    ds = xr.Dataset(
        {"t2m": (("y", "x"), np.random.default_rng(42).random((16, 32)))},
        coords={
            "latitude": (("y", "x"), LAT, _LAT_ATTRS),
            "longitude": (("y", "x"), LON, _LON_ATTRS),
        },
    )

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]

    assert f.geography.grid_type() == "unstructured"
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 16, "x": 32}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}

    out = fl.to_xarray()
    assert out.sizes == {"y": 16, "x": 32}
    assert out["t2m"].dims == ("y", "x")
    assert out.latitude.dims == ("y", "x")
    assert np.allclose(out.latitude.values, LAT)
    assert out.longitude.dims == ("y", "x")
    assert np.allclose(out.longitude.values, LON)


def test_xr_engine_grid_flattened_values_unchanged():
    # (d) a field already flattened onto a single 1D "values" dimension with
    # its points as 1D lat/lon coordinates over it stays a "values" field with
    # the 1D coordinates on it.
    n = 48
    rng = np.random.default_rng(42)
    ds = xr.Dataset(
        {"t2m": (("values",), rng.random(n))},
        coords={
            "latitude": ("values", rng.uniform(-90.0, 90.0, n), _LAT_ATTRS),
            "longitude": ("values", rng.uniform(0.0, 360.0, n), _LON_ATTRS),
        },
    )

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]

    assert f.geography.grid_type() == "unstructured"
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"values": n}
    assert coords_dim == {"latitude": ("values",), "longitude": ("values",)}

    out = fl.to_xarray()
    assert out.sizes == {"values": n}
    assert out["t2m"].dims == ("values",)
    assert out.latitude.dims == ("values",)
    assert out.longitude.dims == ("values",)


def test_xr_engine_grid_plain_xy_unchanged():
    # (e) a field with plain x/y coordinates and no lat/lon has no grid type
    # and no distinct latitudes/longitudes: it stays a NonGrid at the engine
    # level and keeps its y/x layout.
    ds = xr.Dataset(
        {"t2m": (("y", "x"), np.random.default_rng(42).random((4, 5)))},
        coords={"y": ("y", np.arange(4.0)), "x": ("x", np.arange(5.0))},
    )

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]

    assert f.geography.grid_type() is None
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None

    assert isinstance(Grid.make(f), NonGrid)

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {}
    assert coords == {}
    assert coords_dim == {}

    out = fl.to_xarray()
    assert out.sizes == {"y": 4, "x": 5}
    assert out["t2m"].dims == ("y", "x")
    assert "latitude" not in out.coords
    assert "longitude" not in out.coords


def test_xr_engine_grid_meshed_nan_axis():
    # (f) a meshed field whose 1D latitude axis holds a NaN/fill value: its
    # to_xarray layout, the 1D lat/lon dims holding the NaN, does not change;
    # the axis keeps the NaN the way the field's points do.
    lat, lon = _gaussian_axes()
    lat = lat.copy()
    lat[3] = np.nan
    ds = _gaussian_dataset(lat, lon)

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]

    assert f.geography.grid_type() is None

    d_lat = np.asarray(f.geography.distinct_latitudes())
    assert np.isnan(d_lat[3])
    assert np.allclose(d_lat, lat, equal_nan=True)
    assert np.allclose(f.geography.distinct_longitudes(), lon)

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"latitude": 16, "longitude": 32}
    assert coords_dim == {"latitude": ("latitude",), "longitude": ("longitude",)}
    assert np.allclose(coords["latitude"], lat, equal_nan=True)
    assert np.allclose(coords["longitude"], lon)

    _check_1d_layout(fl.to_xarray(), lat, lon)


def test_xr_engine_grid_meshed_grid_type_none_pickle():
    # (g) the Gaussian field's grid type is None before and after a pickle
    # round trip and in geography.to_dict(); the distinct latitudes/longitudes
    # survive the round trip, and the restored field keeps the 1D layout.
    lat, lon = _gaussian_axes()
    ds = _gaussian_dataset()

    f = ekd.from_object(ds).to_fieldlist()[0]

    assert f.geography.grid_type() is None
    assert f.geography.to_dict()["grid_type"] is None

    f2 = pickle.loads(pickle.dumps(f))

    assert f2.geography.grid_type() is None
    assert f2.geography.to_dict()["grid_type"] is None
    assert np.allclose(f2.geography.distinct_latitudes(), lat)
    assert np.allclose(f2.geography.distinct_longitudes(), lon)

    assert not isinstance(Grid.make(f2), NonGrid)
    dims, coords, coords_dim = TensorGrid.build(f2, False)
    assert dims == {"latitude": 16, "longitude": 32}
    assert coords_dim == {"latitude": ("latitude",), "longitude": ("longitude",)}
    assert np.allclose(coords["latitude"], lat)
    assert np.allclose(coords["longitude"], lon)


def test_xr_engine_grid_old_pickle_state_without_distinct_latlons():
    # a state pickled before the distinct latitudes/longitudes existed has no
    # "distinct_latlons" key: the restored geography answers None for them and
    # keeps everything else it saved
    lat, lon = _gaussian_axes()
    ds = _gaussian_dataset()

    f = ekd.from_object(ds).to_fieldlist()[0]
    state = f.geography.__getstate__()
    assert "distinct_latlons" in state
    del state["distinct_latlons"]

    g = XArrayGeography.__new__(XArrayGeography)
    g.__setstate__(state)

    assert g.distinct_latitudes() is None
    assert g.distinct_longitudes() is None
    assert g.grid_type() is None
    assert np.allclose(np.asarray(g.latitudes()).flatten(), np.repeat(lat, len(lon)))


def test_xr_engine_grid_distinct_latlons_missing_attribute(monkeypatch):
    # an earthkit-geo older than the distinct_latlons property (1.2.0 says
    # "regular-ll" instead of None anyway, but defensively): the geography
    # answers None for the distinct latitudes/longitudes and the field keeps
    # the NonGrid layout it had
    from earthkit.geo.grids.xarray import XarrayGrid as GeoXarrayGrid

    lat, lon = _gaussian_axes()
    ds = _gaussian_dataset()

    fl = ekd.from_object(ds).to_fieldlist()
    f = fl[0]
    assert f.geography.distinct_latitudes() is not None

    monkeypatch.delattr(GeoXarrayGrid, "distinct_latlons")

    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None
    assert isinstance(Grid.make(f), NonGrid)

    # the to_xarray layout of the field is the source's and does not change
    out = fl.to_xarray()
    _check_1d_layout(out, lat, lon)
