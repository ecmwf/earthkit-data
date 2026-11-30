#!/usr/bin/env python3

# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import copy
import os
import pickle
import shutil

import numpy as np
import pytest

from earthkit.data import FieldList, from_source
from earthkit.data.core.temporary import temp_file
from earthkit.data.utils.testing import earthkit_remote_test_data_file, earthkit_test_data_file

METADATA_KEYS = [
    "parameter.variable",
    "parameter.standard_name",
    "parameter.long_name",
    "parameter.units",
    "time.base_datetime",
    "time.valid_datetime",
    "time.step",
    "vertical.level",
    "vertical.level_type",
    "ensemble.member",
    "geography.grid_type",
]


def _pickle(data, representation):
    if representation == "file":
        with temp_file() as tmp:
            with open(tmp, "wb") as f:
                pickle.dump(data, f)

            with open(tmp, "rb") as f:
                data_res = pickle.load(f)
    elif representation == "memory":
        pickled_data = pickle.dumps(data)
        data_res = pickle.loads(pickled_data)
    else:
        raise ValueError(f"Invalid representation: {representation}")
    return data_res


def _projection(geography):
    r"""Return the projection, or the exception the grid refuses it with."""
    try:
        return geography.projection()
    except Exception as e:
        return e


def _check_field(f, f2, xy=False):
    # the values come back as they were, dtype and NaNs included
    assert f2.shape == f.shape
    assert f2.values.dtype == f.values.dtype
    assert np.allclose(f2.values, f.values, equal_nan=True)

    v = f.to_numpy()
    v2 = f2.to_numpy()
    assert v2.shape == v.shape
    assert np.allclose(v2, v, equal_nan=True)

    for key in METADATA_KEYS:
        assert f2.get(key) == f.get(key), key

    g = f.geography
    g2 = f2.geography

    assert g2.shape() == g.shape()
    # the coordinates of a grid whose points cannot be placed (past the limb
    # of a geostationary disk) are NaN: the restored geography holds its NaNs
    # at the very same points as the original, so the comparison says so too
    assert np.allclose(g2.latitudes(), g.latitudes(), equal_nan=True)
    assert np.allclose(g2.longitudes(), g.longitudes(), equal_nan=True)

    lat, lon = g.latlons()
    lat2, lon2 = g2.latlons()
    assert np.allclose(lat2, lat, equal_nan=True)
    assert np.allclose(lon2, lon, equal_nan=True)

    assert g2.grid_type() == g.grid_type()
    assert g2.grid_spec() == g.grid_spec()
    assert g2.bounding_box().as_tuple() == g.bounding_box().as_tuple()
    assert g2.unique_grid_id() == g.unique_grid_id()

    # the projection comes back as it was, the refusal to have one included
    # (the Projection objects are equal when their class and their parameters
    # are: the class has no __eq__ to compare them with directly)
    p = _projection(g)
    p2 = _projection(g2)
    assert type(p2) is type(p)
    if isinstance(p, Exception):
        assert str(p2) == str(p)
    elif p is not None:
        assert p2.parameters == p.parameters
        assert p2.globe == p.globe

    if xy:
        assert np.allclose(g2.x(), g.x(), equal_nan=True)
        assert np.allclose(g2.y(), g.y(), equal_nan=True)

        x, y = g.points()
        x2, y2 = g2.points()
        assert np.allclose(x2, x, equal_nan=True)
        assert np.allclose(y2, y, equal_nan=True)
    else:
        # the x/y the grid of the variable did not have the restored field
        # does not have either, and says so the same way
        with pytest.raises(NotImplementedError):
            g2.points()


@pytest.mark.parametrize("name", ["test_single.nc", "cordex.nc"])
@pytest.mark.parametrize("representation", ["file", "memory"])
def test_netcdf_serialise_field(name, representation):
    ds = from_source("file", earthkit_test_data_file(name)).to_fieldlist()
    f = ds[0]

    f2 = _pickle(f, representation)
    _check_field(f, f2, xy=(name == "cordex.nc"))


@pytest.mark.parametrize("name", ["test_single.nc", "cordex.nc"])
def test_netcdf_serialise_deepcopy(name):
    ds = from_source("file", earthkit_test_data_file(name)).to_fieldlist()
    f = ds[0]

    f2 = copy.deepcopy(f)
    _check_field(f, f2, xy=(name == "cordex.nc"))


@pytest.mark.parametrize("name", ["test_single.nc", "cordex.nc"])
def test_netcdf_serialise_all_fields(name):
    # every field of the variable comes back, and the fields of one variable
    # which shared one grid still agree on their values once each holds its own
    ds = from_source("file", earthkit_test_data_file(name)).to_fieldlist()
    fields = [pickle.loads(pickle.dumps(f)) for f in ds]

    for f, f2 in zip(ds, fields):
        _check_field(f, f2, xy=(name == "cordex.nc"))


@pytest.mark.parametrize("name", ["test_single.nc", "cordex.nc"])
def test_netcdf_serialise_repeated(name):
    # a field which came back from a pickle pickles again, and still answers
    # with its own values after the second trip
    ds = from_source("file", earthkit_test_data_file(name)).to_fieldlist()
    f = ds[0]

    f2 = pickle.loads(pickle.dumps(pickle.loads(pickle.dumps(f))))
    _check_field(f, f2, xy=(name == "cordex.nc"))


def test_netcdf_serialise_field_without_file(tmp_path):
    # the pickled field holds its own values, time, metadata and geography:
    # it neither keeps the Dataset and the file it was made of in the pickle,
    # nor reads them again when it is unpickled
    path = tmp_path / "test_single.nc"
    shutil.copy(earthkit_test_data_file("test_single.nc"), path)

    ds = from_source("file", str(path)).to_fieldlist()
    f = ds[0]

    data = pickle.dumps(f)
    assert str(path).encode() not in data
    assert b"test_single" not in data

    ref_values = f.values
    ref_lat = f.geography.latitudes()
    ref_lon = f.geography.longitudes()

    del ds, f
    os.remove(path)

    f2 = pickle.loads(data)
    assert np.allclose(f2.values, ref_values, equal_nan=True)
    assert np.allclose(f2.geography.latitudes(), ref_lat, equal_nan=True)
    assert np.allclose(f2.geography.longitudes(), ref_lon, equal_nan=True)
    assert f2.geography.grid_type() == "regular_ll"


def test_netcdf_serialise_fieldlist():
    # a FieldList built with ``FieldList.from_fields`` (a SimpleFieldList)
    # pickles through its fields: its state is the list of the fields
    # themselves, and each of them holds its own values and geography, so the
    # fieldlist which comes back needs neither the Dataset nor the file it was
    # made of. (The fieldlist a netCDF source makes for itself, such as the
    # NetCDFFieldListFromFile of ``from_source("file", ...).to_fieldlist()``,
    # does not pickle through its fields at all: it holds the open dataset and
    # the reader, and the weakref the reader keeps to the fieldlist makes
    # ``pickle.dumps`` raise a TypeError on it. That is the fieldlist's own
    # serialisation, out of the scope of the fields' one.)
    ds = from_source("file", earthkit_test_data_file("cordex.nc")).to_fieldlist()
    fl = FieldList.from_fields(list(ds))

    fl2 = pickle.loads(pickle.dumps(fl))

    assert len(fl2) == len(fl)
    for idx, (f, f2) in enumerate(zip(fl, fl2)):
        assert np.allclose(f2.values, f.values, equal_nan=True), idx
        assert f2.geography.unique_grid_id() == f.geography.unique_grid_id(), idx

    assert fl2.get("parameter.variable") == fl.get("parameter.variable")

    # the second field is the one at the later base date of the two
    base = fl[1].get("time.base_datetime")
    r = fl2.sel({"time.base_datetime": base})
    assert len(r) == 1
    assert r[0].get("time.base_datetime") == base


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
def test_netcdf_serialise_projected():
    # a projected x/y grid: the x, the y and the points of the projection
    # plane come back with the field, and the grid spec, the eckit grid and
    # the id built from it are the values the geography read, not a grid
    ds = from_source(
        "url",
        earthkit_remote_test_data_file("grids", "xr", "polar_stereo_north_amsr2.nc"),
    ).to_fieldlist()

    f = ds[0]
    f2 = pickle.loads(pickle.dumps(f))

    _check_field(f, f2, xy=True)
    assert f2.geography.grid_type() == "regular_xy"
    # the unpickled geography holds no earthkit-geo grid to build an eckit
    # grid from: it keeps the id the grid was identified by instead
    assert f2.geography.grid() is None


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
def test_netcdf_serialise_nan_coordinates():
    # a geostationary disk: 52 of its 121 points fall past the limb, where
    # earthkit-geo answers NaN coordinates (see test_netcdf_grid_xr.py, and
    # earthkit-geo test_cf_grid_mappings.py:297-343 for the count). Neither
    # the NaNs nor the places they sit in move through a pickle or a deepcopy,
    # and the box of the 69 valid points, the type, the absent spec and the
    # values come back with them
    ds = from_source(
        "url",
        earthkit_remote_test_data_file("grids", "xr", "gdal_geos_rad.nc"),
    ).to_fieldlist()

    f = ds[0]

    # the file holds its off-disc points as NaN before the round trip: the
    # check below is that they come back the same, not that the serialisation
    # fills the holes
    lat, lon = f.geography.latlons()
    nan = np.isnan(lat)
    assert int(nan.sum()) == 52, f"{int(nan.sum())} NaN points, expected the 52 past the limb"
    assert np.array_equal(nan, np.isnan(lon))
    assert f.geography.grid_spec() is None

    for f2 in (pickle.loads(pickle.dumps(f)), copy.deepcopy(f)):
        _check_field(f, f2, xy=True)

        lat2, lon2 = f2.geography.latlons()
        assert np.array_equal(nan, np.isnan(lat2))
        assert np.array_equal(nan, np.isnan(lon2))
        assert np.allclose(lat2, lat, equal_nan=True)
        assert np.allclose(lon2, lon, equal_nan=True)

        assert f2.geography.grid_spec() is None
        assert f2.geography.grid_type() == f.geography.grid_type()
        assert f2.geography.bounding_box().as_tuple() == f.geography.bounding_box().as_tuple()
        assert np.array_equal(f2.values, f.values, equal_nan=True)


@pytest.mark.parametrize("name", ["t2m_O32.nc", "cf_healpix_nested.nc"])
@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.cache
def test_netcdf_serialise_gridded(name):
    # a CF reduced Gaussian and a CF HEALPix field, whose geography is read
    # off the grid mapping rather than off the coordinates: the spec, the id
    # of the eckit grid it is built on and the points of the grid all come
    # back as values
    ds = from_source(
        "url",
        earthkit_remote_test_data_file("grids", "xr", name),
    ).to_fieldlist()

    f = ds[0]

    f2 = pickle.loads(pickle.dumps(f))
    _check_field(f, f2)

    assert f.geography.grid_spec() is not None
    assert f2.geography.grid() is None
    assert f2.geography.unique_grid_id() == f.geography.grid().uid

    f3 = copy.deepcopy(f)
    _check_field(f, f3)


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
