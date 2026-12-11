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
from types import SimpleNamespace

import numpy as np
import pytest
import xarray as xr
import yaml

import earthkit.data as ekd
from earthkit.data import from_source
from earthkit.data.field.xarray.geography import XArrayGeography
from earthkit.data.readers.xarray.fieldlist import XArrayFieldList
from earthkit.data.utils import ensure_iterable
from earthkit.data.utils.testing import IN_GITHUB, earthkit_remote_test_data_file, earthkit_test_data_file
from earthkit.data.xr_engine.grid import Grid, NonGrid, RectifiedLLGrid, RegularLLGrid, TensorGrid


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


def _irregular_axes():
    # 16 latitudes spaced by arcsin of a uniform grid: no regular lat/lon and
    # no Gaussian grid has them, so earthkit-geo finds no gridspec (grid type
    # None); 32 longitudes every 11.25 degrees
    lat = np.degrees(np.arcsin(np.linspace(-0.95, 0.95, 16)))[::-1]
    lon = np.arange(32) * 11.25
    return lat, lon


def _gaussian_dataset(lat=None, lon=None, dims=("latitude", "longitude")):
    # Gaussian N8 axes unless others are given
    if lat is None or lon is None:
        lat, lon = _gaussian_axes()
    return xr.Dataset(
        {"t2m": (dims, np.random.default_rng(42).random((len(lat), len(lon))))},
        coords={
            "latitude": (dims[0], lat, _LAT_ATTRS),
            "longitude": (dims[1], lon, _LON_ATTRS),
        },
    )


def _engine_output(ds, name="t2m"):
    """Run an xarray dataset through the earthkit xarray engine.

    ``XArrayFieldList.to_xarray()`` just returns the dataset the fieldlist was
    made from, whatever the engine. Selecting the variable gives a fieldlist
    of fields held by an index, and its ``to_xarray(engine="earthkit")`` is
    built by the engine (``TensorGrid.build``/``Grid.make``), so the output
    tested is the engine's layout.

    Return the fieldlist of the variable, its first field and the engine output.
    """
    fl = ekd.from_object(ds).to_fieldlist()
    assert isinstance(fl, XArrayFieldList)
    sub = fl.sel({"parameter.variable": name})
    assert not isinstance(sub, XArrayFieldList)
    assert len(sub) == 1
    out = sub.to_xarray(engine="earthkit")
    assert out is not ds
    assert name in out.data_vars
    return sub, sub[0], out


def _check_1d_layout(out, lat, lon, name="t2m"):
    """The 1D latitude/longitude layout the engine gives a meshed field."""
    assert out.sizes["latitude"] == len(lat)
    assert out.sizes["longitude"] == len(lon)
    assert out[name].dims == ("latitude", "longitude")
    assert out.latitude.dims == ("latitude",)
    assert out.longitude.dims == ("longitude",)
    assert np.allclose(out.latitude.values, lat, equal_nan=True)
    assert np.allclose(out.longitude.values, lon, equal_nan=True)


def _check_yx_layout(out, lat, lon, name="t2m"):
    """The y/x layout the engine gives 2D data which is not a mesh of 1D axes."""
    assert out.sizes == {"y": lat.shape[0], "x": lat.shape[1]}
    assert out[name].dims == ("y", "x")
    assert out.latitude.dims == ("y", "x")
    assert out.longitude.dims == ("y", "x")
    assert np.allclose(out.latitude.values, lat, equal_nan=True)
    assert np.allclose(out.longitude.values, lon, equal_nan=True)


def test_xr_engine_grid_synthetic_goes_through_engine(monkeypatch):
    # the helper used by the tests below runs the engine: the field's grid is
    # made by TensorGrid.build -> Grid.make, and the output is not the source
    # dataset (what XArrayFieldList.to_xarray() returns)
    lat, lon = _irregular_axes()
    ds = _gaussian_dataset(lat, lon)

    built = []
    made = []
    orig_build = TensorGrid.build
    orig_make = Grid.make

    def build(*args, **kwargs):
        built.append(args)
        return orig_build(*args, **kwargs)

    def make(field):
        made.append(field)
        return orig_make(field)

    monkeypatch.setattr(TensorGrid, "build", staticmethod(build))
    monkeypatch.setattr(Grid, "make", staticmethod(make))

    # the source fieldlist does not go through the engine ...
    fl = ekd.from_object(ds).to_fieldlist()
    assert fl.to_xarray(engine="earthkit") is ds
    assert built == []
    assert made == []

    # ... the one the helper makes does
    _, f, out = _engine_output(ds)
    assert len(built) == 1
    assert len(made) >= 1
    assert out is not ds
    _check_1d_layout(out, lat, lon)


def test_xr_engine_grid_meshed_irregular_1d_axes():
    # (a) an irregular latitude axis on 1D lat/lon axes: grid type None, the
    # 1D axes are the geography's distinct latitudes/longitudes and the field
    # keeps the 1D latitude/longitude layout.
    lat, lon = _irregular_axes()
    ds = _gaussian_dataset(lat, lon)

    fl, f, out = _engine_output(ds)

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

    _check_1d_layout(out, lat, lon)


def test_xr_engine_grid_gaussian_2d_coords_unchanged():
    # (b) the same Gaussian N8 given as 2D lat/lon coordinates has no grid type
    # (no eckit grid describes 2D data of that kind) and no distinct
    # latitudes/longitudes: its layout, the field on y/x with 2D lat/lon
    # coordinates on them, does not change.
    lat, lon = _gaussian_axes()
    lon2d, lat2d = np.meshgrid(lon, lat)
    ds = xr.Dataset(
        {"t2m": (("y", "x"), np.random.default_rng(42).random((16, 32)))},
        coords={
            "latitude": (("y", "x"), lat2d, _LAT_ATTRS),
            "longitude": (("y", "x"), lon2d, _LON_ATTRS),
        },
    )

    fl, f, out = _engine_output(ds)

    # was "unstructured"; the base Grid still lays it out on y/x
    assert f.geography.grid_type() is None
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None
    assert type(Grid.make(f)) is Grid

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 16, "x": 32}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}
    assert np.allclose(coords["latitude"], lat2d)
    assert np.allclose(coords["longitude"], lon2d)

    _check_yx_layout(out, lat2d, lon2d)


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

    fl, f, out = _engine_output(ds)

    # was "unstructured"; the base Grid still lays it out on y/x
    assert f.geography.grid_type() is None
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None
    assert type(Grid.make(f)) is Grid

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 16, "x": 32}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}

    _check_yx_layout(out, LAT, LON)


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

    fl, f, out = _engine_output(ds)

    assert f.geography.grid_type() == "unstructured"
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"values": n}
    assert coords_dim == {"latitude": ("values",), "longitude": ("values",)}

    assert out.sizes == {"values": n}
    assert out["t2m"].dims == ("values",)
    assert out.latitude.dims == ("values",)
    assert out.longitude.dims == ("values",)
    assert np.allclose(out.latitude.values, ds.latitude.values)
    assert np.allclose(out.longitude.values, ds.longitude.values)


def test_xr_engine_grid_plain_xy_unchanged():
    # (e) a field with plain x/y coordinates and no lat/lon has no grid type
    # and no distinct latitudes/longitudes: it stays a NonGrid, which the
    # engine lays out without grid dims and without lat/lon coordinates.
    ds = xr.Dataset(
        {"t2m": (("y", "x"), np.random.default_rng(42).random((4, 5)))},
        coords={"y": ("y", np.arange(4.0)), "x": ("x", np.arange(5.0))},
    )

    fl, f, out = _engine_output(ds)

    assert f.geography.grid_type() is None
    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None

    assert isinstance(Grid.make(f), NonGrid)

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {}
    assert coords == {}
    assert coords_dim == {}

    # the engine lays a NonGrid out with no grid dims and no lat/lon (the same
    # as for a GeoTIFF field)
    assert out.sizes == {}
    assert out["t2m"].dims == ()
    assert "latitude" not in out.coords
    assert "longitude" not in out.coords


def test_xr_engine_grid_meshed_nan_axis():
    # (f) a meshed field whose 1D latitude axis holds a NaN/fill value: its
    # to_xarray layout, the 1D lat/lon dims holding the NaN, does not change;
    # the axis keeps the NaN the way the field's points do.
    lat, lon = _irregular_axes()
    lat = lat.copy()
    lat[3] = np.nan
    ds = _gaussian_dataset(lat, lon)

    fl, f, out = _engine_output(ds)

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

    _check_1d_layout(out, lat, lon)


def test_xr_engine_grid_meshed_grid_type_none_pickle():
    # (g) the irregular mesh field's grid type is None before and after a
    # pickle round trip and in geography.to_dict(); the distinct
    # latitudes/longitudes survive the round trip, and the restored field keeps
    # the 1D layout.
    lat, lon = _irregular_axes()
    ds = _gaussian_dataset(lat, lon)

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
    lat, lon = _irregular_axes()
    ds = _gaussian_dataset(lat, lon)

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

    # Grid.make only reads the field's geography: a restored geography with
    # points but without the axes and with no grid type routes to the base
    # Grid, as in the missing-attribute case below
    assert type(Grid.make(SimpleNamespace(geography=g))) is Grid


def test_xr_engine_grid_distinct_latlons_missing_attribute(monkeypatch):
    # an earthkit-geo older than the distinct_latlons property (1.2.0 says
    # "regular-ll" instead of None anyway, but defensively): the geography
    # answers None for the distinct latitudes/longitudes, while its grid type
    # is None and its points are there.
    # NOTE: deliberate change of expectation (it was NonGrid): an xarray field
    # without grid type and without axes but with working latitudes/longitudes
    # is laid out by the base Grid, with lat/lon on the y/x dims (the layout
    # such fields had when earthkit-geo called them "unstructured").
    from earthkit.geo.grids.xarray import XarrayGrid as GeoXarrayGrid

    lat, lon = _irregular_axes()
    ds = _gaussian_dataset(lat, lon)

    _, f, _ = _engine_output(ds)
    assert f.geography.distinct_latitudes() is not None

    monkeypatch.delattr(GeoXarrayGrid, "distinct_latlons")

    # a field made after the property went away
    fl, f, out = _engine_output(ds)

    assert f.geography.distinct_latitudes() is None
    assert f.geography.distinct_longitudes() is None
    assert type(Grid.make(f)) is Grid

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 16, "x": 32}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}
    assert coords["latitude"].shape == (16, 32)

    # the engine lays the points out on y/x: 2D lat/lon, not 1D axes
    lat2d, lon2d = np.meshgrid(lat, lon, indexing="ij")
    _check_yx_layout(out, lat2d, lon2d)


# ---------------------------------------------------------------------------
# Grid types earthkit-geo gives xarray data since it names the eckit grid:
# the layout of to_xarray(engine="earthkit") must not change with them.
# ---------------------------------------------------------------------------


def _rotated_dataset():
    # a CF rotated lat/lon grid: data on 1D rlat/rlon, with the 2D lat/lon
    # coordinates of the rotated grid and the grid mapping variable
    from eckit.geo import Grid as EckitGrid

    mapping = {
        "grid_mapping_name": "rotated_latitude_longitude",
        "grid_north_pole_latitude": 40.0,
        "grid_north_pole_longitude": -170.0,
    }
    rlat = np.array([30.0, 20.0, 10.0])
    rlon = np.array([-20.0, -10.0, 0.0, 10.0])
    spec = {
        "grid": [10.0, 10.0],
        "area": [rlat[0], rlon[0], rlat[-1], rlon[-1]],
        "projection": {"type": "rotation", "south_pole": [10.0, -40.0]},
    }
    lat, lon = (np.asarray(a, dtype=np.float64) for a in EckitGrid(spec).to_latlons())
    lat = lat.reshape(3, 4)
    lon = lon.reshape(3, 4)

    ds = xr.Dataset(
        {
            "a": xr.Variable(
                ["rlat", "rlon"],
                np.arange(12, dtype=np.float64).reshape(3, 4),
                attrs={"grid_mapping": "mapping"},
            )
        },
        coords={
            "rlat": (["rlat"], rlat, {"standard_name": "grid_latitude", "units": "degrees"}),
            "rlon": (["rlon"], rlon, {"standard_name": "grid_longitude", "units": "degrees"}),
            "latitude": (["rlat", "rlon"], lat, _LAT_ATTRS),
            "longitude": (["rlat", "rlon"], lon, _LON_ATTRS),
        },
    )
    ds["mapping"] = xr.DataArray(0.0, attrs=mapping)
    return ds, lat, lon


def test_xr_engine_grid_rotated_2d_unchanged():
    # a rotated grid reports the eckit type "regular_ll" but has no 1D axes:
    # RegularLLGrid would take lat[::nx] of it, so it stays on the base Grid
    # with the 2D lat/lon coordinates on its own (rlat, rlon) shape
    ds, lat, lon = _rotated_dataset()

    fl, f, out = _engine_output(ds, "a")

    assert f.geography.grid_type() == "regular_ll"
    assert f.geography.distinct_latitudes() is None
    assert type(Grid.make(f)) is Grid

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 3, "x": 4}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}
    assert np.allclose(coords["latitude"], lat)
    assert np.allclose(coords["longitude"], lon)

    # the engine output is on y/x (not the source rlat/rlon), with the 2D
    # lat/lon of the rotated grid on them
    assert "rlat" not in out.dims
    assert "rlon" not in out.dims
    _check_yx_layout(out, lat, lon, name="a")


def test_xr_engine_grid_rectilinear_2d_coords_unchanged():
    # unrotated 2D lat/lon coordinates which are a regular lat/lon mesh get a
    # regular_ll spec, but the field has no 1D axes: it stays on y/x
    lat = np.linspace(30.0, 40.0, 6)
    lon = np.linspace(-10.0, 20.0, 8)
    lon2d, lat2d = np.meshgrid(lon, lat)
    ds = xr.Dataset(
        {"t2m": (("y", "x"), np.random.default_rng(42).random((6, 8)))},
        coords={
            "latitude": (("y", "x"), lat2d, _LAT_ATTRS),
            "longitude": (("y", "x"), lon2d, _LON_ATTRS),
        },
    )

    fl, f, out = _engine_output(ds)

    assert f.geography.grid_type() == "regular_ll"
    assert f.geography.distinct_latitudes() is None
    assert type(Grid.make(f)) is Grid

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"y": 6, "x": 8}
    assert coords_dim == {"latitude": ("y", "x"), "longitude": ("y", "x")}

    _check_yx_layout(out, lat2d, lon2d)


@pytest.mark.parametrize("south_to_north", [False, True])
@pytest.mark.parametrize("lon_start", [0.0, -180.0])
def test_xr_engine_grid_regular_gg_1d_axes(south_to_north, lon_start):
    # a global Gaussian F8 mesh on 1D axes reports "regular_gg" and has its 1D
    # axes, which the field keeps as its latitude/longitude dims, with the
    # values of the axes of the source, north to south or south to north
    lat, lon = _gaussian_axes()
    lon = lon + lon_start
    if south_to_north:
        lat = lat[::-1].copy()

    ds = _gaussian_dataset(lat, lon)
    fl, f, out = _engine_output(ds)

    assert f.geography.grid_type() == "regular_gg"
    assert f.geography.grid_spec()["grid"] == "F8"
    assert isinstance(Grid.make(f), RectifiedLLGrid)

    dims, coords, coords_dim = TensorGrid.build(f, False)
    assert dims == {"latitude": 16, "longitude": 32}
    assert coords_dim == {"latitude": ("latitude",), "longitude": ("longitude",)}

    _check_1d_layout(out, lat, lon)


def test_xr_engine_grid_regular_ll_1d_axes():
    # a regular lat/lon mesh on 1D axes keeps its 1D layout
    lat = np.linspace(90.0, -90.0, 19)
    lon = np.arange(0.0, 360.0, 20.0)
    ds = _gaussian_dataset(lat, lon)
    fl, f, out = _engine_output(ds)

    assert f.geography.grid_type() == "regular_ll"
    assert isinstance(Grid.make(f), RegularLLGrid)

    _check_1d_layout(out, lat, lon)


def test_xr_engine_grid_geotiff_not_changed():
    # a GeoTIFF field has no grid type and no distinct latitudes/longitudes
    # but working latitudes: only xarray geographies get the base Grid for
    # that, a GeoTIFF is a NonGrid as it was
    ds = from_source("file", earthkit_test_data_file("dgm50hs_col_32_368_5616_nw.tif")).to_fieldlist()
    f = ds[0]

    assert not isinstance(f.geography, XArrayGeography)
    assert f.geography.grid_type() is None
    assert f.geography.latitudes() is not None
    assert isinstance(Grid.make(f), NonGrid)
