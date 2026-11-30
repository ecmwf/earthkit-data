#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import numpy as np
import pytest

from earthkit.data import from_object, from_source
from earthkit.data.utils import projections
from earthkit.data.utils.testing import (
    earthkit_examples_file,
    earthkit_remote_examples_file,
    earthkit_remote_test_data_file,
    earthkit_test_data_file,
)


def check_array(v, shape=None, first=None, last=None, meanv=None, eps=1e-3):
    assert v.shape == shape
    assert np.isclose(v[0], first, eps)
    assert np.isclose(v[-1], last, eps)
    assert np.isclose(v.mean(), meanv, eps)


@pytest.mark.skip(reason="To be seen if this case should be supported")
@pytest.mark.parametrize(
    "dtype,expected_dtype",
    [(None, np.float64), (np.float32, np.float32), (np.float64, np.float64)],
)
def test_netcdf_points_1(dtype, expected_dtype):
    ds = from_source("file", earthkit_test_data_file("test_single.nc")).to_fieldlist()

    eps = 1e-5

    x, y = ds[0].geography.points(flatten=True, dtype=dtype)
    assert isinstance(x, np.ndarray)
    assert isinstance(y, np.ndarray)
    assert x.dtype == expected_dtype
    assert y.dtype == expected_dtype
    check_array(
        x,
        (84,),
        first=0.0,
        last=330.0,
        meanv=165.0,
        eps=eps,
    )
    check_array(
        y,
        (84,),
        first=90,
        last=-90,
        meanv=0,
        eps=eps,
    )

    # fieldlist
    x, y = ds.geography.points(flatten=True, dtype=dtype)
    assert isinstance(x, np.ndarray)
    assert isinstance(y, np.ndarray)
    assert x.dtype == expected_dtype
    assert y.dtype == expected_dtype


@pytest.mark.skip(reason="To be seen if this case should be supported")
def test_netcdf_points_2():
    ds = from_source("file", earthkit_examples_file("test.nc")).to_fieldlist()

    assert len(ds) == 2

    import xarray as xr

    xr_ds = xr.open_dataset(earthkit_examples_file("test.nc"))

    for f in ds:
        x, y = f.geography.points()
        assert isinstance(x, np.ndarray)
        assert isinstance(y, np.ndarray)

        # x
        assert isinstance(x, np.ndarray)
        assert x.shape == (8, 13)
        for xi in x:
            assert np.allclose(xi, np.arange(-20, 40 + 5, 5))

        # y
        assert isinstance(y, np.ndarray)
        assert y.shape == (8, 13)
        for i, yi in enumerate(y):
            assert np.allclose(yi, np.ones(13) * (70 - i * 5))

        ref = xr_ds[f.get("parameter.variable")].sel(latitude=57, longitude=-7).values

        x_idx = 5
        y_idx = 4
        assert np.isclose(f.to_numpy()[y_idx, x_idx], ref)
        assert np.isclose(x[y_idx, x_idx], -7)
        assert np.isclose(y[y_idx, x_idx], 57)


def test_netcdf_latlon_core():
    ds = from_source("file", earthkit_examples_file("test.nc")).to_fieldlist()

    assert len(ds) == 2

    import xarray as xr

    xr_ds = xr.open_dataset(earthkit_examples_file("test.nc"))

    for f in ds:
        assert f.geography.shape() == (8, 13)
        assert ds.geography.shape() == (8, 13)
        assert f.shape == (8, 13)
        assert f.geography.to_dict()["grid_type"] == "regular_ll"

        lat, lon = f.geography.latlons()

        # lon
        assert isinstance(lon, np.ndarray)
        assert lon.shape == (8, 13)
        for x in lon:
            assert np.allclose(x, np.arange(-20, 40 + 5, 5))

        # lat
        assert isinstance(lat, np.ndarray)
        assert lat.shape == (8, 13)
        for i, y in enumerate(lat):
            assert np.allclose(y, np.ones(13) * (70 - i * 5))

        ref = xr_ds[f.get("parameter.variable")].sel(latitude=50, longitude=-5).values

        x_idx = 3
        y_idx = 4
        assert np.isclose(f.to_numpy()[y_idx, x_idx], ref)
        assert np.isclose(lon[y_idx, x_idx], -5)
        assert np.isclose(lat[y_idx, x_idx], 50)


def test_netcdf_bbox():
    ds = from_source("file", earthkit_examples_file("test.nc")).to_fieldlist()
    bb = ds.geography.bounding_box()
    assert bb.as_tuple() == (70, -20, 35, 40)


def test_netcdf_area():
    ds = from_source("file", earthkit_examples_file("test.nc")).to_fieldlist()
    ref = [70, -20, 35, 40]
    assert np.allclose(np.asarray(ds[0].geography.area()), np.asarray(ref))


def test_netcdf_proj_string_non_cf():
    f = from_source("file", earthkit_examples_file("test.nc")).to_fieldlist()
    assert f[0].geography.projection() is None


@pytest.mark.cache
def test_netcdf_projection_laea():
    f = from_source("url", earthkit_remote_examples_file("efas.nc")).to_fieldlist()
    projection = f[0].geography.projection()
    assert isinstance(projection, projections.LambertAzimuthalEqualArea)
    assert projection.parameters == {
        "central_latitude": 52.0,
        "central_longitude": 10.0,
        "false_northing": 3210000.0,
        "false_easting": 4321000.0,
    }
    assert projection.globe == {
        "ellipse": "GRS80",
    }


@pytest.mark.cache
def test_netcdf_proj_string_laea():
    f = from_source("url", earthkit_remote_examples_file("efas.nc")).to_fieldlist()
    r = f[0].geography.projection()
    assert (
        r.to_proj_string() == "+proj=laea +lat_0=52 +lon_0=10 +x_0=4321000 +y_0=3210000 +ellps=GRS80 +units=m +no_defs"
    )


@pytest.mark.cache
def test_netcdf_to_points_laea():
    ds = from_source("url", earthkit_remote_examples_file("efas.nc")).to_fieldlist()

    assert len(ds) == 3

    pos = [(0, 0), (0, -1), (-1, 0), (-1, -1)]

    # we must check multiple fields
    for idx in range(2):
        x, y = ds[idx].geography.points()
        assert isinstance(x, np.ndarray)
        assert isinstance(y, np.ndarray)

        # lon
        assert x.shape == (950, 1000)

        ref = np.array([2502500.0, 7497500.0, 2502500.0, 7497500.0])
        for i, point in enumerate(pos):
            assert np.allclose(x[point], ref[i]), f"{i=}, {point=}"

        # lat
        assert y.shape == (950, 1000)

        ref = np.array([5497500.0, 5497500.0, 752500.0, 752500.0])
        for i, point in enumerate(pos):
            assert np.allclose(y[point], ref[i]), f"{i=}, {point=}"


@pytest.mark.cache
def test_netcdf_latlon_laea():
    ds = from_source("url", earthkit_remote_examples_file("efas.nc")).to_fieldlist()

    assert len(ds) == 3

    pos = [(0, 0), (0, -1), (-1, 0), (-1, -1)]

    # we must check multiple fields
    for idx in range(2):
        assert ds[idx].geography.shape() == (950, 1000)
        assert ds[idx].shape == (950, 1000)
        assert ds[idx].geography.to_dict()["grid_type"] == "unstructured"

        lat, lon = ds[idx].geography.latlons()

        # lon
        assert isinstance(lon, np.ndarray)
        assert lon.shape == (950, 1000)

        ref = np.array([
            -35.034023999999995,
            73.93767587613708,
            -8.229274420493763,
            41.13970495087975,
        ])
        for i, point in enumerate(pos):
            assert np.isclose(lon[point], ref[i]), f"{i=}, {point=}"

        # lat
        assert isinstance(lat, np.ndarray)
        assert lat.shape == (950, 1000)

        ref = np.array([
            66.9821429989222,
            58.24673887576243,
            27.802844211251625,
            23.942342882929605,
        ])
        for i, point in enumerate(pos):
            assert np.isclose(lat[point], ref[i]), f"{i=}, {point=}"


@pytest.mark.parametrize("lat_name,lon_name", [("lat", "lon"), ("latitude", "longitude")])
def test_netcdf_geography_2d_1(lat_name, lon_name):
    # Dimensions:  (level: 2, lat: 3, lon: 3)
    # Coordinates:
    #   * level    (level) int64 16B 700 500
    #   * lat      (lat) int64 24B 50 40 30
    #   * lon      (lon) int64 24B 0 10 20
    # Data variables:
    #     a        (level, lat, lon) int64 144B 11 12 13 21 22 23 ... 25 26 34 35 36

    import xarray as xr

    dims = {"level": 2, lat_name: 3, lon_name: 3}
    coords = {
        "level": np.array([700, 500]),
        lat_name: np.array([50, 40, 30]),
        lon_name: np.array([0, 10, 20]),
    }

    lats = [[50, 50, 50], [40, 40, 40], [30, 30, 30]]
    lons = [[0, 10, 20], [0, 10, 20], [0, 10, 20]]

    data = np.array([
        [[11, 12, 13], [21, 22, 23], [31, 32, 33]],
        [[14, 15, 16], [24, 25, 26], [34, 35, 36]],
    ])

    a = xr.Variable(dims, data)
    v = {"a": a}
    ds_in = xr.Dataset(v, coords=coords)

    ds = from_object(ds_in).to_fieldlist()
    assert len(ds) == 2
    assert np.allclose(ds.get("vertical.level"), coords["level"])

    for lat, lon in [ds[0].geography.latlons(), ds.geography.latlons()]:
        assert lat.shape == (3, 3)
        assert lon.shape == (3, 3)
        assert np.allclose(lat, lats)
        assert np.allclose(lon, lons)


@pytest.mark.parametrize("lat_name,lon_name", [("lat", "lon"), ("latitude", "longitude")])
def test_netcdf_geography_2d_2(lat_name, lon_name):
    # Dimensions:  (level: 2, y: 3, x: 2)
    # Coordinates:
    #   * level    (level) int64 16B 700 500
    #     lat      (y, x) int64 48B 50 50 40 40 30 30
    #     lon      (y, x) int64 48B 0 10 0 10 0 10
    # Dimensions without coordinates: y, x
    # Data variables:
    #     a        (level, y, x) int64 96B 11 12 21 22 31 32 14 15 24 25 34 35

    import xarray as xr

    dims = {"level": 2, "y": 3, "x": 2}
    coords = {
        "level": np.array([700, 500]),
        lat_name: (["y", "x"], np.array([[50, 50], [40, 40], [30, 30]])),
        lon_name: (["y", "x"], np.array([[0, 10], [0, 10], [0, 10]])),
    }

    data = np.array([
        [[11, 12], [21, 22], [31, 32]],
        [[14, 15], [24, 25], [34, 35]],
    ])

    a = xr.Variable(dims, data)
    v = {"a": a}
    ds_in = xr.Dataset(v, coords=coords)

    ds = from_object(ds_in).to_fieldlist()
    assert len(ds) == 2
    assert np.allclose(ds.get("vertical.level"), coords["level"])

    for lat, lon in [ds[0].geography.latlons(), ds.geography.latlons()]:
        assert lat.shape == (3, 2)
        assert lon.shape == (3, 2)
        assert np.allclose(lat, coords[lat_name][1])
        assert np.allclose(lon, coords[lon_name][1])


@pytest.mark.skip(reason="To be seen if lat-lon as variables have to be supported")
@pytest.mark.parametrize("lat_name,lon_name", [("lat", "lon"), ("latitude", "longitude")])
def test_netcdf_geography_2d_3(lat_name, lon_name):
    # Dimensions:  (level: 2, y: 3, x: 2)
    # Coordinates:
    #   * level    (level) int64 16B 700 500
    # Dimensions without coordinates: y, x
    # Data variables:
    #     a        (level, y, x) int64 96B 11 12 21 22 31 32 14 15 24 25 34 35
    #     lat      (y, x) int64 48B 50 50 40 40 30 30
    #     lon      (y, x) int64 48B 0 10 0 10 0 10

    import xarray as xr

    dims = {"level": 2, "y": 3, "x": 2}
    coords = {
        "level": np.array([700, 500]),
    }

    data = np.array([
        [[11, 12], [21, 22], [31, 32]],
        [[14, 15], [24, 25], [34, 35]],
    ])

    a = xr.Variable(dims, data)
    lat = xr.Variable({"y": 3, "x": 3}, np.array([[50, 50], [40, 40], [30, 30]]))
    lon = xr.Variable({"y": 3, "x": 3}, np.array([[0, 10], [0, 10], [0, 10]]))
    v = {"a": a, lat_name: lat, lon_name: lon}
    ds_in = xr.Dataset(v, coords=coords)

    ds = from_object(ds_in).to_fieldlist()
    assert len(ds) == 2
    assert np.allclose(ds.get("vertical.level"), coords["level"])

    for lat, lon in [ds[0].geography.latlons(), ds.geography.latlons()]:
        assert lat.shape == (3, 2)
        assert lon.shape == (3, 2)
        assert np.allclose(lat, lat.data)
        assert np.allclose(lon, lon.data)


@pytest.mark.parametrize("lat_name,lon_name", [("lat", "lon"), ("latitude", "longitude")])
def test_netcdf_geography_1d_1(lat_name, lon_name):
    # Dimensions:  (level: 2, values: 9)
    # Coordinates:
    #   * level    (level) int64 16B 700 500
    #     lat      (values) int64 72B 50 50 50 40 40 40 30 30 30
    #     lon      (values) int64 72B 0 10 20 0 10 20 0 10 20
    # Dimensions without coordinates: values
    # Data variables:
    #     a        (level, values) int64 144B 11 12 13 21 22 23 ... 24 25 26 34 35 36

    import xarray as xr

    dims = {"level": 2, "values": 9}
    coords = {
        "level": np.array([700, 500]),
        lat_name: ("values", np.array([50, 50, 50, 40, 40, 40, 30, 30, 30])),
        lon_name: ("values", np.array([0, 10, 20, 0, 10, 20, 0, 10, 20])),
    }

    data = np.array([
        [11, 12, 13, 21, 22, 23, 31, 32, 33],
        [14, 15, 16, 24, 25, 26, 34, 35, 36],
    ])

    a = xr.Variable(dims, data)
    v = {"a": a}
    ds_in = xr.Dataset(v, coords=coords)

    ds = from_object(ds_in).to_fieldlist()
    assert len(ds) == 2
    assert np.allclose(ds.get("vertical.level"), coords["level"])

    for lat, lon in [ds[0].geography.latlons(), ds.geography.latlons()]:
        assert lat.shape == (9,)
        assert lon.shape == (9,)
        assert np.allclose(lat, coords[lat_name][1])
        assert np.allclose(lon, coords[lon_name][1])


@pytest.mark.parametrize("extra_after", [True, False])
def test_netcdf_geography_1d_singleton_dim(extra_after):
    # the geography of a 1D point grid is the point dimension of the grid, not
    # the last dimension of the selection: a second, singleton dimension the
    # fields were not split by keeps the field the grid's points wherever it
    # sits
    #
    # Dimensions without coordinates: points, extra
    # Coordinates:
    #     lat      (points) 50 40 30
    #     lon      (points) 0 10 20
    # Data variables:
    #     a        (points, extra) or (extra, points)

    import xarray as xr

    lat = np.array([50, 40, 30])
    lon = np.array([0, 10, 20])
    values = np.array([11, 12, 13])

    dims = ("points", "extra") if extra_after else ("extra", "points")
    ds_in = xr.Dataset(
        {"a": xr.Variable(dims, values.reshape((3, 1) if extra_after else (1, 3)))},
        coords={"lat": ("points", lat), "lon": ("points", lon)},
    )

    ds = from_object(ds_in).to_fieldlist()
    assert len(ds) == 1

    f = ds[0]

    # the shape is the point dimension of the grid, not the shape of the
    # selection, and the values number the points in the order of that dimension
    assert f.geography.shape() == (3,)
    assert f.shape == (3,)
    assert np.allclose(f.geography.latitudes(), lat)
    assert np.allclose(f.geography.longitudes(), lon)

    lat_, lon_ = f.geography.latlons()
    assert lat_.shape == (3,)
    assert np.allclose(lat_, lat)
    assert np.allclose(lon_, lon)

    # the field's values are the points of the grid, flat or in the geography's
    # shape, whichever way they are asked for
    assert np.allclose(f.values, values)
    assert f.to_numpy().shape == (3,)
    assert np.allclose(f.to_numpy(), values)

    north, west, south, east = f.geography.bounding_box().as_tuple()
    assert (north, west, south, east) == (50, 0, 30, 20)


@pytest.mark.skip(reason="To be seen if lat-lon as variables have to be supported")
@pytest.mark.parametrize("lat_name,lon_name", [("lat", "lon"), ("latitude", "longitude")])
def test_netcdf_geography_1d_2(lat_name, lon_name):
    # Dimensions:  (level: 2, values: 9)
    # Coordinates:
    # * level    (level) int64 16B 700 500
    # Dimensions without coordinates: values
    # Data variables:
    #     a        (level, values) int64 144B 11 12 13 21 22 23 ... 24 25 26 34 35 36
    #     lat      (values) int64 72B 50 50 50 40 40 40 30 30 30
    #     lon      (values) int64 72B 0 10 20 0 10 20 0 10 20

    import xarray as xr

    dims = {"level": 2, "values": 9}
    coords = {
        "level": np.array([700, 500]),
    }

    data = np.array([
        [11, 12, 13, 21, 22, 23, 31, 32, 33],
        [14, 15, 16, 24, 25, 26, 34, 35, 36],
    ])

    a = xr.Variable(dims, data)
    lat = xr.Variable({"values": 9}, np.array([50, 50, 50, 40, 40, 40, 30, 30, 30]))
    lon = xr.Variable({"values": 9}, np.array([0, 10, 20, 0, 10, 20, 0, 10, 20]))

    v = {"a": a, lat_name: lat, lon_name: lon}
    ds_in = xr.Dataset(v, coords=coords)

    ds = from_object(ds_in)
    assert len(ds) == 2
    assert np.allclose(ds.get("vertical.level"), coords["level"])

    for lat, lon in [ds[0].geography.latlons(), ds.geography.latlons()]:
        assert lat.shape == (9,)
        assert lon.shape == (9,)
        assert np.allclose(lat, lat.data)
        assert np.allclose(lon, lon.data)


def test_netcdf_geography_cordex():
    ds = from_source("file", earthkit_test_data_file("cordex.nc")).to_fieldlist()

    assert len(ds) == 2

    pos = [(0, 0), (0, -1), (-1, 0), (-1, -1)]

    assert ds.geography.shape() == (19, 15)

    # we must check multiple fields
    for idx in range(2):
        assert ds[idx].geography.shape() == (19, 15)
        assert ds[idx].shape == (19, 15)
        assert ds[idx].geography.to_dict()["grid_type"] == "unstructured"

        lat, lon = ds[idx].geography.latlons()

        # lon
        assert isinstance(lon, np.ndarray)
        assert lon.shape == (19, 15)

        ref = np.array([
            10.598002,
            12.565728,
            10.328211,
            12.366973,
        ])
        for i, point in enumerate(pos):
            assert np.isclose(lon[point], ref[i]), f"{i=}, {point=}"

        # lat
        assert isinstance(lat, np.ndarray)
        assert lat.shape == (19, 15)

        ref = np.array([
            39.901478,
            40.034794,
            41.870953,
            42.009117,
        ])
        for i, point in enumerate(pos):
            assert np.isclose(lat[point], ref[i]), f"{i=}, {point=}"


def test_netcdf_grid_type_latlon():
    # A projected or rotated grid which also holds its own lat/lon keeps the
    # earthkit-geo type of that lat/lon grid: the lat/lon grid wins over the
    # x/y grid, so these report the same as before the x/y grids were typed.
    ds = from_source("file", earthkit_examples_file("test.nc")).to_fieldlist()
    assert ds[0].geography.grid_type() == "regular_ll"

    ds = from_source("file", earthkit_test_data_file("cordex.nc")).to_fieldlist()
    assert ds[0].geography.grid_type() == "unstructured"


def test_netcdf_grid_type_latlon_without_spec():
    # The type of a regular lat/lon grid held as its two 1D axes is the eckit-geo
    # type of the grid of the spec earthkit-geo fits to them, "regular_ll", and
    # None when its axes fit no spec at all: the grid is then no eckit-geo grid,
    # and answers None for the spec and the grid built from it as well. It is not
    # called "unstructured", which is a one-dimensional list of points and would
    # hide the two dimensions of the mesh the axes still hold.
    import xarray as xr

    lat = np.array([10.0, 20.0, 40.0])
    lon = np.array([0.0, 10.0, 20.0, 30.0])

    ds_in = xr.Dataset(
        coords=dict(
            lat=("lat", lat),
            lon=("lon", lon),
        ),
    )
    ds_in["a"] = xr.DataArray(np.arange(12.0).reshape(3, 4), dims=("lat", "lon"))

    ds = from_object(ds_in).to_fieldlist()
    f = ds[0]

    assert f.geography.shape() == (3, 4)
    assert f.geography.grid_type() is None
    assert f.geography.to_dict()["grid_type"] is None
    assert f.geography.grid_spec() is None
    assert f.geography.grid() is None
    assert f.geography.unique_grid_id() == f"{f.geography.shape()}"

    # the points are still the mesh of the two axes, and the field is still a
    # two-dimensional grid of them, not a list of points
    lat_g, lon_g = f.geography.latlons()
    assert lat_g.shape == (3, 4)
    assert np.allclose(lat_g, np.repeat(lat, len(lon)).reshape(3, 4))
    assert np.allclose(lon_g, np.tile(lon, len(lat)).reshape(3, 4))


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
def test_netcdf_grid_type_xy_only_projected():
    # A projected grid held only as its 1D x/y coordinates, with no lat/lon
    # variables of its own: the grid type is the eckit-geo type earthkit-geo
    # detects for it, "regular_xy" for this regular mesh of the projection
    # plane (it used to be None, which only the lat/lon grid could give).
    ds = from_source(
        "url",
        earthkit_remote_test_data_file("grids", "xr", "polar_stereo_north_amsr2.nc"),
    ).to_fieldlist()

    assert len(ds) == 1

    f = ds[0]
    assert f.geography.shape() == (1792, 1216)
    assert f.geography.grid_type() == "regular_xy"
    assert f.geography.to_dict()["grid_type"] == "regular_xy"
    assert f.get("geography.grid_type") == "regular_xy"

    lat, lon = f.geography.latlons()

    assert isinstance(lat, np.ndarray)
    assert isinstance(lon, np.ndarray)
    assert lat.shape == (1792, 1216)
    assert lon.shape == (1792, 1216)

    pos = [(0, 0), (0, -1), (-1, 0), (-1, -1)]

    ref = np.array([33.9555563174833, 34.376025260359775, 31.010026816571774, 31.39475521463545])
    for i, point in enumerate(pos):
        assert np.isclose(lat[point], ref[i]), f"{i=}, {point=}"

    ref = np.array([-80.733592444807, -9.978773626906701, 168.34239461727978, 102.34687929056817])
    for i, point in enumerate(pos):
        assert np.isclose(lon[point], ref[i]), f"{i=}, {point=}"

    # the field list still converts back to xarray
    xr_ds = ds.to_xarray()
    assert set(["z", "x", "y"]).issubset(set(xr_ds.variables))
    assert xr_ds["z"].shape == (1792, 1216)


# the CF reduced Gaussian files of the test data server: the data variable is
# indexed by a "reduced_gaussian_index" dimension and describes its grid with a
# "reduced_gaussian" grid mapping, and holds no latitudes or longitudes of its
# own. The reader detects the grid the way earthkit-geo's loader does, out of the
# mapping, and makes one field of the whole set of points the file's index
# numbers, in the order of that index. The points of the global grids are the
# eckit grid's ones, which for an area crossing the Greenwich meridian run from
# negative to positive longitudes; a subset which is neither the global grid nor
# one of its areas is held as the unstructured scatter of its points.
#
#   file, points, grid_type, (first lat, first lon), (last lat, last lon),
#   bounding box (north, west, south, east)
CF_REDUCED_GAUSSIAN_FILES = [
    (
        "t2m_O32.nc",
        5248,
        "reduced_gg",
        (87.86379883923259, 0.0),
        (-87.86379883923259, 342.0),
        (87.86379883923259, 0.0, -87.86379883923259, 357.5),
    ),
    (
        "t2m_N16.nc",
        1688,
        "reduced_gg",
        (85.76058712044379, 0.0),
        (-85.76058712044379, 342.0),
        (85.76058712044379, 0.0, -85.76058712044379, 354.375),
    ),
    (
        "t2m_O32_area_east.nc",
        75,
        "reduced_gg",
        (59.9970201084913, 12.0),
        (32.091943881744, 39.6),
        (59.9970201084913, 10.0, 32.091943881744, 40.0),
    ),
    (
        "t2m_O32_area_cross0.nc",
        123,
        "reduced_gg",
        (59.9970201084913, 0.0),
        (32.091943881744, -3.5999999999999996),
        (59.9970201084913, -10.0, 32.091943881744, 40.0),
    ),
    (
        "t2m_N80_area_cross0.nc",
        947,
        "reduced_gg",
        (59.99951849704043, 0.0),
        (30.8409554950018, -1.1999999999999984),
        (59.99951849704043, -10.0, 30.8409554950018, 40.0),
    ),
    (
        "t2m_O32_selective.nc",
        852,
        "unstructured",
        (20.929574254489516, 142.75862068965517),
        (-43.25419466535094, 291.42857142857144),
        (20.929574254489516, 0.0, -43.25419466535094, 357.5),
    ),
    (
        "t2m_N80_selective.nc",
        5155,
        "unstructured",
        (25.23351383632434, 248.625),
        (-45.42027862654826, 289.6875),
        (25.23351383632434, 0.0, -45.42027862654826, 358.875),
    ),
]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
@pytest.mark.parametrize("name,points,grid_type,first,last,bbox", CF_REDUCED_GAUSSIAN_FILES)
def test_netcdf_cf_reduced_gaussian(name, points, grid_type, first, last, bbox):
    path = earthkit_remote_test_data_file("grids", "xr", name)

    ds = from_source("url", path).to_fieldlist()

    # the point index is geography: not a dimension to make a field per value of
    assert len(ds) == 1

    f = ds[0]
    assert f.geography.shape() == (points,)
    assert f.shape == (points,)
    assert f.geography.grid_type() == grid_type
    assert f.geography.to_dict()["grid_type"] == grid_type

    lat, lon = f.geography.latlons()
    assert lat.shape == (points,)
    assert lon.shape == (points,)

    # the points are the ones of the grid earthkit-geo detects for the mapping,
    # in the order the file's index numbers them
    assert np.isclose(lat[0], first[0])
    assert np.isclose(lon[0], first[1])
    assert np.isclose(lat[-1], last[0])
    assert np.isclose(lon[-1], last[1])

    north, west, south, east = f.geography.area()
    assert np.isclose(north, bbox[0])
    assert np.isclose(west, bbox[1])
    assert np.isclose(south, bbox[2])
    assert np.isclose(east, bbox[3])

    # the values number the points of the grid: the field holds the file's values,
    # in the order of the file's index
    values = ds.to_xarray()["air_temperature"].values
    assert np.allclose(f.to_numpy(flatten=True), values.reshape(-1))

    # and the field still converts back to xarray
    out = f.to_xarray()
    assert out["air_temperature"].shape == (points,)


# the CF HEALPix files of the server: the cells of the data variable are numbered
# by a "healpix_index" dimension and a "healpix" grid mapping. The file also holds
# the centre of every cell as a 1D latitude and longitude, but the mapping says
# more about the grid the data sits on, so the reader takes the grid from the
# mapping, as earthkit-geo's loader does: the field is the whole sphere of the
# mapping, 12 x 4**2 cells at refinement level 2, and its grid type is the eckit
# type of a HEALPix grid rather than the "unstructured" one the coordinates alone
# would give. The mapping's grid is also what the field's gridspec, eckit grid
# and unique grid id come from.
@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
@pytest.mark.parametrize(
    "name,first,spec",
    [
        ("cf_healpix_ring.nc", 78.28406, {"grid": "H4"}),
        ("cf_healpix_nested.nc", 9.59407, {"grid": "H4", "order": "nested"}),
    ],
)
def test_netcdf_cf_healpix(name, first, spec):
    path = earthkit_remote_test_data_file("grids", "xr", name)

    ds = from_source("url", path).to_fieldlist()

    assert len(ds) == 1

    f = ds[0]
    assert f.geography.shape() == (192,)
    assert f.shape == (192,)
    assert f.geography.grid_type() == "HEALPix"

    # the points are readable more than once, as for any other grid
    lat, lon = f.geography.latlons()
    assert lat.shape == (192,)
    assert lon.shape == (192,)
    assert np.isclose(lat[0], first)
    assert np.allclose(f.geography.latitudes(), lat)

    # the cell centres of the eckit HEALPix grid are the ones the file holds, and
    # the values number them in the order of the file's index
    xr_ds = ds.to_xarray()
    assert np.allclose(lat, xr_ds["latitude"].values)
    assert np.allclose(lon % 360.0, xr_ds["longitude"].values % 360.0)

    assert np.allclose(f.to_numpy(flatten=True), xr_ds["air_temperature"].values)

    # the whole sphere of the mapping, as the eckit grid that describes it holds it
    north, west, south, east = f.geography.area()
    assert np.isclose(north, 78.28414760510762)
    assert np.isclose(west, 0.0)
    assert np.isclose(south, -78.28414760510762)
    assert np.isclose(east, 348.75)

    assert f.geography.grid_spec() == spec
    grid = f.geography.grid()
    assert grid is not None
    assert f.geography.unique_grid_id() == grid.uid


# the geography of an xarray field is hybrid: its latitudes, longitudes, x, y,
# projection and shape come from the xarray grid, but its grid spec is the one
# earthkit-geo detects for the variable, and its eckit grid and unique grid id
# are built from that spec (see
# :attr:`earthkit.data.readers.xarray.grid_adapter.XarrayGrid.grid_spec`). A
# spec which does not number the field's values in the order of the data — the
# one of a wrapped regular lat/lon grid, which reports a ``repeated_lon_dim``,
# or of a reduced Gaussian sub-area crossing the Greenwich meridian, which
# reports a ``point_order`` — is therefore suppressed, and so is the grid and
# the id built from it: the field then has no spec, no grid, and keeps the
# shape as its unique grid id.
GRID_SPEC_FILES = [
    # a global reduced Gaussian grid: the spec of its grid mapping
    ("t2m_O32.nc", {"grid": "O32"}),
    # a HEALPix grid: the spec of its grid mapping
    ("cf_healpix_nested.nc", {"grid": "H4", "order": "nested"}),
    # a selective sub-area of a reduced Gaussian grid: earthkit-geo detects no
    # grid spec at all, the points are an unstructured scatter
    ("t2m_O32_selective.nc", None),
    # a reduced Gaussian sub-area crossing the Greenwich meridian: its spec
    # would number the points in the eckit order, not the one of the file
    ("t2m_O32_area_cross0.nc", None),
    # a regular lat/lon grid holding both edges of the globe: the last column
    # of its longitudes repeats the first, and the spec would count it once
    ("lai_subarea_latlon_1_per_30_jminus.nc", None),
]


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
@pytest.mark.parametrize("name,spec", GRID_SPEC_FILES)
def test_netcdf_grid_spec(name, spec):
    path = earthkit_remote_test_data_file("grids", "xr", name)

    ds = from_source("url", path).to_fieldlist()

    f = ds[0]
    assert f.geography.grid_spec() == spec

    grid = f.geography.grid()
    if spec is None:
        assert grid is None
        assert f.geography.unique_grid_id() == f"{f.geography.shape()}"
    else:
        assert grid is not None
        uid = f.geography.unique_grid_id()
        assert uid == grid.uid
        assert uid != f"{f.geography.shape()}"

        # the spec is the grid's own: modifying it leaves the grid unchanged
        f.geography.grid_spec()["grid"] = "not the spec"
        assert f.geography.grid_spec() == spec


def test_netcdf_grid_spec_regular_latlon():
    # a plain regular lat/lon field of the local test data: a spec, an eckit
    # grid and an id as much as a reduced Gaussian one has, and the eckit grid
    # is made once and read again from the cache
    ds = from_source("file", earthkit_test_data_file("test_single.nc")).to_fieldlist()

    f = ds[0]
    assert f.geography.grid_spec() == {"grid": [30.0, 30.0], "area": [90.0, 0.0, -90.0, 330.0]}

    grid = f.geography.grid()
    assert grid is not None
    assert f.geography.grid() is grid
    assert f.geography.unique_grid_id() == grid.uid


def test_netcdf_grid_spec_shared_by_variable():
    # the fields of one variable share one earthkit-geo grid, so they share the
    # one eckit grid built from its spec: it is cached on the grid, not on the
    # field. (efas.nc has three fields but one per variable; this makes the two
    # fields of one variable the same way.)
    import xarray as xr

    dims = {"level": 2, "lat": 3, "lon": 3}
    coords = {
        "level": np.array([700.0, 500.0]),
        "lat": np.array([50.0, 40.0, 30.0]),
        "lon": np.array([0.0, 10.0, 20.0]),
    }
    data = np.arange(18.0).reshape(2, 3, 3)

    ds = from_object(xr.Dataset({"a": xr.Variable(dims, data)}, coords=coords)).to_fieldlist()
    assert len(ds) == 2

    grid = ds[0].geography.grid()
    assert grid is not None
    assert ds[1].geography.grid() is grid
    assert ds[0].geography.unique_grid_id() == ds[1].geography.unique_grid_id()


def test_netcdf_grid_spec_without_eckit_grid(monkeypatch):
    # without eckit grid support there is no eckit grid and the unique grid id
    # falls back to the shape, but the spec earthkit-geo detected is still the
    # field's own
    from earthkit.data.utils.grid import ECKIT_GRID_SUPPORT

    monkeypatch.setattr(ECKIT_GRID_SUPPORT, "has_grid", False)

    ds = from_source("file", earthkit_test_data_file("test_single.nc")).to_fieldlist()

    f = ds[0]
    assert f.geography.grid_spec() == {"grid": [30.0, 30.0], "area": [90.0, 0.0, -90.0, 330.0]}
    assert f.geography.grid() is None
    assert f.geography.unique_grid_id() == f"{f.geography.shape()}"


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    # test_datetime()
    main(__file__)
