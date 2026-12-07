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
from earthkit.utils.array import convert as array_convert
from grib_fixtures import (
    FL_NUMPY,  # noqa: E402
    FL_TYPES,  # noqa: E402
    load_grib_data,  # noqa: E402
)

import earthkit.data
from earthkit.data import concat
from earthkit.data.utils import projections
from earthkit.data.utils.testing import (
    IN_GITHUB,
    NO_ECCODES_GRID,
    NO_ECKIT_GRID,
    NO_GEO,
    check_array,
    check_array_type,
    earthkit_remote_test_data_file,
    earthkit_test_data_file,
)


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("index", [0, None])
def test_grib_latlon_single_1(fl_type, index):
    f, array_backend = load_grib_data("test_single.grib", fl_type, folder="data")

    array_namespace = array_backend.array_namespace
    dtype = "float64"
    if array_backend.dtype is not None:
        dtype = array_backend.dtype

    eps = 1e-5
    g = f[index] if index is not None else f
    lat = g.geography.latitudes().flatten()
    lon = g.geography.longitudes().flatten()

    # TODO: make geography array backend aware
    check_array_type(lat, array_namespace, dtype=dtype)
    check_array_type(lon, array_namespace, dtype=dtype)
    check_array(
        array_convert(lon, array_namespace="numpy"),
        (84,),
        first=0.0,
        last=330.0,
        meanv=165.0,
        eps=eps,
    )
    check_array(
        array_convert(lat, array_namespace="numpy"),
        (84,),
        first=90,
        last=-90,
        meanv=0,
        eps=eps,
    )


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("index", [0, None])
def test_grib_latlon_single_shape(fl_type, index):
    f, array_backend = load_grib_data("test_single.grib", fl_type, folder="data")

    array_namespace = array_backend.array_namespace
    dtype = "float64"
    if array_backend.dtype is not None:
        dtype = array_backend.dtype

    if index is not None:
        g = f[index]
        lat = g.geography.latitudes()
        lon = g.geography.longitudes()
    else:
        g = f
        lat = g.geography.latitudes()
        lon = g.geography.longitudes()

    # TODO: make geography array backend aware
    check_array_type(lon, array_namespace, dtype=dtype)
    check_array_type(lat, array_namespace, dtype=dtype)

    # x
    assert lon.shape == (7, 12)
    for x in lon:
        assert np.allclose(array_convert(x, array_namespace="numpy"), np.linspace(0, 330, 12))

    # y
    assert lon.shape == (7, 12)
    for i, y in enumerate(lat):
        assert np.allclose(array_convert(y, array_namespace="numpy"), np.ones(12) * (90 - i * 30))


@pytest.mark.parametrize("fl_type", FL_NUMPY)
@pytest.mark.parametrize("dtype", [np.float64])
def test_grib_latlon_multi(fl_type, dtype):
    ds, _ = load_grib_data("test.grib", fl_type)

    f = ds[0]
    # flatten=True, dtype=dtype
    lat_ref = f.geography.latitudes()
    lon_ref = f.geography.longitudes()

    # flatten=True, dtype=dtype
    lat = ds.geography.latitudes()
    lon = ds.geography.longitudes()

    assert np.allclose(lat, lat_ref)
    assert np.allclose(lon, lon_ref)
    assert lat.dtype == dtype
    assert lon.dtype == dtype


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_latlon_multi_non_shared_grid(fl_type):
    f1, _ = load_grib_data("test.grib", fl_type)
    f2, _ = load_grib_data("test4.grib", fl_type)
    f = concat(f1, f2)

    with pytest.raises(ValueError):
        f.geography.latitudes()

    with pytest.raises(ValueError):
        f.geography.longitudes()


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("index", [0, None])
def test_grib_points_single_flatten(fl_type, index):
    f, array_backend = load_grib_data("test_single.grib", fl_type, folder="data")

    array_namespace = array_backend.array_namespace
    dtype = "float64"
    if array_backend.dtype is not None:
        dtype = array_backend.dtype

    eps = 1e-5
    if index is not None:
        g = f[index]
        x = g.geography.x().flatten()
        y = g.geography.y().flatten()
    else:
        g = f
        x = g.geography.x().flatten()
        y = g.geography.y().flatten()

    check_array_type(x, array_namespace, dtype=dtype)
    check_array_type(y, array_namespace, dtype=dtype)
    check_array(
        array_convert(x, array_namespace="numpy"),
        (84,),
        first=0.0,
        last=330.0,
        meanv=165.0,
        eps=eps,
    )
    check_array(
        array_convert(y, array_namespace="numpy"),
        (84,),
        first=90,
        last=-90,
        meanv=0,
        eps=eps,
    )


@pytest.mark.parametrize("fl_type", FL_NUMPY)
def test_grib_points_multi(fl_type):
    ds, _ = load_grib_data("test.grib", fl_type)
    f = ds[0]

    # flatten=True, dtype=dtype
    x_ref = f.geography.x().flatten()
    y_ref = f.geography.y().flatten()

    # flatten=True, dtype=dtype
    x = ds.geography.x().flatten()
    y = ds.geography.y().flatten()

    assert np.allclose(x, x_ref)
    assert np.allclose(y, y_ref)


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_points_multi_non_shared_grid(fl_type):
    f1, _ = load_grib_data("test.grib", fl_type)
    f2, _ = load_grib_data("test4.grib", fl_type)
    f = concat(f1, f2)

    with pytest.raises(ValueError):
        f.geography.x()

    with pytest.raises(ValueError):
        f.geography.y()


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("index", [0, None])
def test_grib_points_single(fl_type, index):
    f, array_backend = load_grib_data("test_single.grib", fl_type, folder="data")

    array_namespace = array_backend.array_namespace
    dtype = "float64"
    if array_backend.dtype is not None:
        dtype = array_backend.dtype

    eps = 1e-5
    g = f[index] if index is not None else f
    x, y = g.geography.points(flatten=True, dtype=dtype)

    check_array_type(x, array_namespace, dtype=dtype)
    check_array_type(y, array_namespace, dtype=dtype)
    check_array(
        array_convert(x, array_namespace="numpy"),
        (84,),
        first=0.0,
        last=330.0,
        meanv=165.0,
        eps=eps,
    )
    check_array(
        array_convert(y, array_namespace="numpy"),
        (84,),
        first=90,
        last=-90,
        meanv=0,
        eps=eps,
    )


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_points_unsupported_grid(fl_type):
    f, _ = load_grib_data("mercator.grib", fl_type, folder="data")
    with pytest.raises(ValueError):
        f[0].geography.points()


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_bbox(fl_type):
    ds, _ = load_grib_data("test.grib", fl_type)
    print(ds[0].geography.grid_spec())
    bb = ds[0].geography.bounding_box()
    assert bb.as_tuple() == (70, -20, 35, 40)


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_bbox_2(fl_type):
    ds, _ = load_grib_data("test.grib", fl_type)
    bb = ds.geography.bounding_box()
    assert bb.as_tuple() == (70, -20, 35, 40)


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("index", [0, None])
def test_grib_projection_ll(fl_type, index):
    f, _ = load_grib_data("test.grib", fl_type)

    if index is not None:
        g = f[index]
        proj = g.geography.projection()
    else:
        g = f
        proj = g.geography.projection()
    assert isinstance(proj, (projections.EquidistantCylindrical, projections.LongLat))


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_projection_mercator(fl_type):
    f, _ = load_grib_data("mercator.grib", fl_type, folder="data")
    projection = f[0].geography.projection()
    assert isinstance(projection, projections.Mercator)
    # With eckit-geo (forced by earthkit.data) ecCodes reports this grid as
    # "+proj=merc +lat_ts=20 +R=6371200", so only the non-default Mercator
    # parameter is listed. The others keep their projection defaults.
    assert projection.parameters == {"true_scale_latitude": 20.0}
    assert projection.globe == dict()


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize(
    "filename,expected_shape, expected_lat, expected_lon, expected_area, expected_bbox",
    [
        (
            "mercator.grib",
            (
                225,
                339,
            ),
            [16.9775, 16.9775, 16.9775, 16.9775],
            # with eckit-geo the longitudes are returned in [-180, 180)
            [-68.0278, -68.0158374, -68.0038748, -67.9919122],
            [19.5221, 291.9722, 16.9775, 296.0156],
            [19.5221, -68.0278, 16.9775, -63.9844],
        ),
        (
            "rgg_small_subarea_cellarea_ref.grib",
            (340,),
            [89.87647835, 89.80635732, 89.73614327, 89.66589394],
            [45.0, 38.57142857, 45.0, 40.0],
            [89.877, 36.233, 84.815, 46.185],
            [89.877, 36.233, 84.815, 46.185],
        ),
        (
            "rotated_N32_subarea.grib",
            (225,),
            [85.489232, 84.81188, 83.171928, 81.086144],
            [140.0, 110.950144, 92.460416, 82.07156],
            [26.511, 0.0, -12.558, 39.375],
            [26.511, 0.0, -12.558, 39.375],
        ),
        (
            "rotated_wind_20x20.grib",
            (9, 18),
            [30.0, 29.351052, 27.504876, 24.734374],
            [140.0, 136.09296, 132.770576, 130.469424],
            [80.0, 0.0, -80.0, 340.0],
            [80.0, 0.0, -80.0, 340.0],
        ),
        (
            "ll_10_20.grib",
            (
                9,
                36,
            ),
            [80.0, 80.0, 80.0, 80.0],
            [0.0, 10.0, 20.0, 30.0],
            [80.0, 0.0, -80.0, 350.0],
            [80.0, 0.0, -80.0, 350.0],
        ),
        (
            "shifted_ll_subarea.grib",
            (11, 19),
            [73.0, 73.0, 73.0, 73.0],
            [-27.0, -23.0, -19.0, -15.0],
            [73, -27, 33, 45],
            [73, -27, 33, 45],
        ),
        (
            "shifted_ll_3x3_subarea.grib",
            (19, 29),
            [79.0, 79.0, 79.0, 79.0],
            [-25.0, -22.0, -19.0, -16.0],
            [79, -25, 25, 59],
            [79, -25, 25, 59],
        ),
        # TODO: enable this test when support for the SN scanning is fixed in eccodes
        # (
        #     "ll_sn_scanning_mode.grib",
        #     (37, 72),
        #     [-90., -90., -90., -90.],
        #     [ 0.,  5., 10., 15.],
        #     [90.,   0.,  -90., 355.],
        #     [90.,   0.,  -90., 355.],
        # ),
    ],
)
def test_grib_latlon_various_grids_1(
    fl_type, filename, expected_shape, expected_lat, expected_lon, expected_area, expected_bbox
):
    ds, _ = load_grib_data(filename, fl_type, folder="data")

    lat, lon = ds[0].geography.latlons()
    assert lat.shape == expected_shape
    assert lon.shape == expected_shape
    assert np.allclose(lat.flatten()[:4], expected_lat)
    assert np.allclose(lon.flatten()[:4], expected_lon)
    assert np.allclose(np.asarray(ds[0].geography.area()), np.asarray(expected_area))
    assert np.allclose(np.asarray(ds[0].geography.bounding_box().as_tuple()), np.asarray(expected_bbox))


@pytest.mark.skipif(IN_GITHUB, reason="Skipping test on GitHub CI")
@pytest.mark.parametrize(
    "filename,expected_shape, expected_lat, expected_lon, expected_area",
    [
        (
            "icon_ch1.grib2",
            (1147980,),
            [50.24130630493164, 50.23910903930664, 50.23666763305664, 50.22787857055664],
            [17.71062114, 17.6892742, 17.70257141, 17.70474524],
            [50.6, -0.9, 41.9, 17.8],
        ),
        (
            "eORCA025_T.grib",
            (
                1207,
                1442,
            ),
            [-89.5, -89.5, -89.5, -89.5],
            [72.75, 73.0, 73.25, 73.5],
            [90.0, 0.0, -90.0, 360.0],
        ),
    ],
)
def test_grib_latlon_various_grids_2(filename, expected_shape, expected_lat, expected_lon, expected_area):
    fl = earthkit.data.from_source("url", earthkit_remote_test_data_file("xr_engine/grid", filename)).to_fieldlist()

    lat, lon = fl[0].geography.latlons()
    assert lat.shape == expected_shape
    assert lon.shape == expected_shape
    assert np.allclose(lat.flatten()[:4], expected_lat)
    assert np.allclose(lon.flatten()[:4], expected_lon)
    assert np.allclose(np.asarray(fl[0].geography.area()), np.asarray(expected_area))


@pytest.mark.skip(
    "This test is currently failing because the GRIB field geography is handled by ecCodes and not earthkit-geo. "
)
@pytest.mark.skipif(NO_ECCODES_GRID, reason="No eckit-geo support in eccodes")
@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize(
    "filename,shape,grid_spec,area,grid_type",
    [
        (
            "ll_10_20.grib",
            (
                9,
                36,
            ),
            {"grid": "regular_ll"},
            (90.0, 0.0, -90.0, 360.0),
            "regular-ll",
        ),
    ],
)
def test_grib_eckit_grid_object(fl_type, filename, shape, grid_spec, area, grid_type):
    ds, _ = load_grib_data(filename, fl_type, folder="data")
    grid = ds[0].geography.grid()
    assert grid
    assert grid.shape == shape
    assert grid.bounding_box() == area

    # TODO: this does not work in eckit-geo Grid
    # grid.type == grid_type
    assert ds[0].geography.shape() == shape
    assert ds[0].geography.area() == area
    lat, lon = ds[0].geography.latlons()
    assert lat.shape == shape
    assert lon.shape == shape


@pytest.mark.skipif(NO_GEO, reason="No earthkit-geo support")
def test_grib_grid_points_rotated_ll():
    ds = earthkit.data.from_source("file", earthkit_test_data_file("rotated_wind_20x20.grib")).to_fieldlist()

    # grid points
    res = ds[0].geography.grid_points()
    ref1 = np.array([30.0, 29.351052, 27.504876, 24.734374]), np.array([140.0, 136.09296, 132.770576, 130.469424])

    ref2 = (
        np.array([-17.968188, -14.787578, -12.22927, -10.573044]),
        np.array([-50.356844, -48.94784, -46.558096, -43.46374]),
    )

    assert np.allclose(res[0][:4], ref1[0])
    assert np.allclose(res[1][:4], ref1[1])
    assert np.allclose(res[0][-4:], ref2[0])
    assert np.allclose(res[1][-4:], ref2[1])

    # unrotated grid points
    ds1 = earthkit.data.from_source("file", earthkit_test_data_file("wind_20x20.grib")).to_fieldlist()

    res = ds[0].geography.grid_points_unrotated()
    ref = ds1[0].geography.grid_points_unrotated()
    assert np.allclose(res[0], ref[0])
    assert np.allclose(res[1], ref[1])


@pytest.mark.skipif(NO_GEO, reason="No earthkit-geo support")
def test_grib_grid_points_rotated_rgg():
    ds = earthkit.data.from_source("file", earthkit_test_data_file("rotated_N32_subarea.grib")).to_fieldlist()

    # grid points
    res = ds[0].grid_points()

    # front
    ref1 = np.array([85.489232, 84.81188, 83.171928, 81.086144]), np.array([140.0, 110.950144, 92.460416, 82.07156])

    # back
    ref2 = np.array([44.011184, 42.14694, 40.199948, 38.1796]), np.array([4.244462, 7.003924, 9.575494, 11.973933])

    assert np.allclose(res[0][:4], ref1[0])
    assert np.allclose(res[1][:4], ref1[1])
    assert np.allclose(res[0][-4:], ref2[0])
    assert np.allclose(res[1][-4:], ref2[1])

    # unrotated grid points
    res = ds[0].geography.grid_points_unrotated()

    # front
    ref1 = (
        np.array([26.510768, 26.51076943, 26.5107701, 26.51076846]),
        np.array([1.28492181e-15, 2.81250046e00, 5.62500163e00, 8.43749805e00]),
    )

    # back
    ref2 = (
        np.array([-12.55775535, -12.55775697, -12.55775699, -12.5577565]),
        np.array([30.93749931, 33.75000128, 36.56250084, 39.37500023]),
    )

    assert np.allclose(res[0][:4], ref1[0])
    assert np.allclose(res[1][:4], ref1[1])
    assert np.allclose(res[0][-4:], ref2[0])
    assert np.allclose(res[1][-4:], ref2[1])


# Projected grids. For each file the grid specification ecCodes generates for it is listed
# together with the tolerance the latitudes/longitudes computed from it have to match the
# ones ecCodes generates for the field.
#
# A projected specification is only usable when it names the shape of the earth of its
# projection (the "figure" key). This is the case for all the specifications below, and
# their positions match the ecCodes ones exactly (the largest measured difference of the
# two computations for these samples is 0.0 deg; the tolerance allows for some freedom in
# the arithmetic).
#
# The "lambert_12x10.grib1", "polar_stereographic_12x10.grib1" and
# "lambert_azimuthal_equal_area_12x10.grib2" samples were made from production messages by
# only reducing the extent of the grid (Ni, Nj), so their grid definition keys, projection
# and values are the ones of the original first sub-block.
PROJECTED_GRID_SPECS = [
    (
        "mercator.grib",
        "mercator",
        (225, 339),
        {
            "false": [7108383.475, -1800563.621],
            "order": "i+-j+",
            "projection": {"figure": "wgs84_sphere", "lat_ts": 20, "reverse": True, "type": "merc"},
            "x": [0, 422500, 1250],
            "y": [0, 280000, 1250],
        },
        1e-9,
    ),
    (
        "lambert_12x10.grib1",
        "lambert",
        (10, 12),
        {
            "false": [289299.535, 207955.983],
            "order": "i+j+",
            "projection": {
                "figure": "iau1965",
                "lat_0": 49.833,
                "lat_1": 49.833,
                "lat_2": 51.167,
                "lon_0": 4.359,
                "reverse": True,
                "type": "lcc",
            },
            "x": [0, 11000, 1000],
            "y": [0, 9000, 1000],
        },
        1e-9,
    ),
    (
        "lambert_azimuthal_equal_area_12x10.grib2",
        "lambert_azimuthal_equal_area",
        (10, 12),
        {
            "false": [1818500.021, -2287499.955],
            "projection": {"figure": "grs80", "lat_0": 52, "lon_0": 10, "reverse": True, "type": "laea"},
            "x": [0, 55000, 5000],
            "y": [0, -45000, -5000],
        },
        1e-9,
    ),
]

# Projected grids whose specification has no earth figure: GRIB1 messages with a custom
# radiusOfTheEarth (shapeOfTheEarth = 0), which ecCodes cannot name. eckit.geo.Grid() would
# build them on its own default figure and shift the positions against the field by about
# 6e-4 in a relative way, up to 0.031 deg for the sample below, so grid_spec() reports these
# grids as unspecified although ecCodes does generate a (figureless) specification for them.
# The rule looks at the figure alone: a figureless grid is reported as unspecified even when
# the default figure happens to be the right one for it.
PROJECTED_GRID_SPECS_NO_FIGURE = [
    ("polar_stereographic_12x10.grib1", "polar_stereographic", (10, 12)),
]


@pytest.mark.skipif(NO_ECCODES_GRID or NO_ECKIT_GRID, reason="No eckit-geo grid support in eccodes")
@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("filename,grid_type,shape,expected_spec,atol", PROJECTED_GRID_SPECS)
def test_grib_grid_spec_projected(fl_type, filename, grid_type, shape, expected_spec, atol, capfd):
    r"""Test that the grid specification of a projected grid is returned and usable."""
    from eckit.geo import Grid

    ds, _ = load_grib_data(filename, fl_type, folder="data")
    f = ds[0]

    assert f.geography.grid_type() == grid_type
    assert f.geography.shape() == shape

    capfd.readouterr()

    spec = f.geography.grid_spec()
    assert isinstance(spec, dict), type(spec)
    assert spec == expected_spec

    # the specification must describe the grid of the field
    grid = Grid(spec)
    assert grid.type == "regular_xy"
    assert grid.shape == shape
    lat, lon = f.geography.latlons()
    lat = array_convert(lat, array_namespace="numpy")
    lon = array_convert(lon, array_namespace="numpy")
    grid_lat, grid_lon = (np.asarray(v).reshape(shape) for v in grid.to_latlons())
    assert np.allclose(grid_lat, lat, rtol=0, atol=atol)
    dlon = np.abs((grid_lon - lon + 180) % 360 - 180)
    assert dlon.max() <= atol

    # reading the grid specification must not make eccodes/eckit print errors
    captured = capfd.readouterr()
    assert "ECCODES ERROR" not in captured.err
    assert "GridSpec: geo::Exception" not in captured.err


@pytest.mark.skipif(NO_ECCODES_GRID or NO_ECKIT_GRID, reason="No eckit-geo grid support in eccodes")
@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("filename,grid_type,shape", PROJECTED_GRID_SPECS_NO_FIGURE)
def test_grib_grid_spec_projected_no_figure(fl_type, filename, grid_type, shape, capfd):
    r"""Test that a projected grid whose specification has no earth figure is reported as unspecified."""
    ds, _ = load_grib_data(filename, fl_type, folder="data")
    f = ds[0]

    assert f.geography.grid_type() == grid_type
    assert f.geography.shape() == shape

    capfd.readouterr()

    assert f.geography.grid_spec() is None

    # asking for the grid specification must not make eccodes/eckit print errors
    captured = capfd.readouterr()
    assert "ECCODES ERROR" not in captured.err
    assert "GridSpec: geo::Exception" not in captured.err


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_healpix_grid(fl_type):
    ds, _ = load_grib_data("healpix_H8.grib2", fl_type, folder="data")

    f = ds[0]
    assert f.geography.shape() == (768,)
    r = f.geography.to_dict()
    assert r["shape"] == (768,)
    assert r["grid_type"] == "healpix"


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_custom_unstructured_grid(fl_type):
    ds, _ = load_grib_data("unstructured_6_points.grib2", fl_type, folder="data")

    lats = np.array([40.0, 40.0, 40.0, 30.0, 30.0, 30.0])
    lons = np.array([10.0, 20.0, 30.0, 5.0, 25.0, 35.0])
    points_num = len(lats)

    ref_vals = np.array([288.44410706, 286.67457581, 281.93043518, 303.16481018, 292.76637268, 293.47926331])

    # Note: ecCodes cannot generate a gridSpec for these kind of grids and
    # cannot get the latitudes and longitudes either (these cannot be stored in
    # the GRIB message, and has to be provided manually!).
    # These GRIB grids are represented by an EmptyGeography component.
    f = ds[0]
    assert f.geography.shape() == (points_num,)
    r = f.geography.to_dict()
    assert r["shape"] == (points_num,)
    assert r["grid_type"] == "unstructured_grid"
    assert np.allclose(f.values, ref_vals)
    assert f.geography.latitudes() is None
    assert f.geography.longitudes() is None

    # we set the the gridSpec manually. With this all the geography functionality should work as expected.
    gs = {"latitudes": lats, "longitudes": lons}

    f_gs = f.set({"geography.grid_spec": gs})
    assert f_gs.geography.shape() == (points_num,)
    r = f_gs.geography.to_dict()
    assert r["shape"] == (points_num,)
    assert r["grid_type"] in ["unstructured_ll", "unstructured"]
    assert np.allclose(f_gs.geography.latitudes(), lats)
    assert np.allclose(f_gs.geography.longitudes(), lons)
    assert np.allclose(f_gs.values, ref_vals)


@pytest.mark.skipif(IN_GITHUB, reason="Skipping test on GitHub CI")
@pytest.mark.parametrize("flatten,dtype", [(False, None), (True, None), (False, "float32"), (True, "float32")])
def test_grib_spectral_no_latlons(flatten, dtype):
    # Spectral grids have no coordinates. latlons() must return (None, None)
    # independently of "flatten" and "dtype".
    ds = earthkit.data.from_source(
        "url", earthkit_remote_test_data_file("xr_engine", "grid", "sh_t32.grib1")
    ).to_fieldlist()

    f = ds[0]
    assert f.geography.shape() == (1122,)
    assert f.geography.latitudes() is None
    assert f.geography.longitudes() is None
    assert f.geography.latlons(flatten=flatten, dtype=dtype) == (None, None)


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_custom_unstructured_grid_no_grid_uid_error(fl_type, capfd):
    # The GRIB message has an all-zero uuidOfHGrid. Asking ecCodes for the gridSpec
    # makes ecCodes/eckit print errors to stderr, so we must not do it.
    ds, _ = load_grib_data("unstructured_6_points.grib2", fl_type, folder="data")

    lats = np.array([40.0, 40.0, 40.0, 30.0, 30.0, 30.0])
    lons = np.array([10.0, 20.0, 30.0, 5.0, 25.0, 35.0])
    points_num = len(lats)

    capfd.readouterr()

    f = ds[0]
    assert f.geography.shape() == (points_num,)
    assert f.geography.to_dict()["shape"] == (points_num,)

    f_gs = f.set({"geography.grid_spec": {"latitudes": lats, "longitudes": lons}})
    assert f_gs.geography.shape() == (points_num,)
    assert f_gs.geography.to_dict()["shape"] == (points_num,)

    captured = capfd.readouterr()
    assert "GridUnknownError" not in captured.err
    assert "GridSpec: geo::Exception" not in captured.err


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main()
