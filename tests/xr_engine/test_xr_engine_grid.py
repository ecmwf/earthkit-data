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

import numpy as np
import pytest
import yaml

from earthkit.data import from_source
from earthkit.data.utils import ensure_iterable
from earthkit.data.utils.testing import IN_GITHUB, earthkit_remote_test_data_file, earthkit_test_data_file
from earthkit.data.xr_engine.grid import Grid, TensorGrid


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
