#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#
import logging
import zipfile

import numpy as np
import pytest

from earthkit.data import from_source
from earthkit.data.readers.unknown import UnknownReader
from earthkit.data.utils.bbox import BoundingBox
from earthkit.data.utils.testing import NO_GEOPANDAS, earthkit_test_data_file

# The tests reading the shapefile itself need geopandas; the ones looking at the readers only do
# not, so the mark is per test and not for the whole module.
needs_geopandas = pytest.mark.skipif(NO_GEOPANDAS, reason="geopandas is not installed")

SHAPEFILE_ZIP = "NUTS_RG_20M_2021_3035.shp.zip"

# The extensions of the files a shapefile is made of, apart from the .shp one. Only the .shp has
# a reader of its own: the others are given to the unknown reader.
SIDE_FILES = [".dbf", ".shx", ".prj"]


def side_file(extension, target):
    """The ``extension`` member of the shapefile archive, extracted into ``target`` on its own."""
    with zipfile.ZipFile(earthkit_test_data_file(SHAPEFILE_ZIP)) as z:
        names = [n for n in z.namelist() if n.endswith(extension)]
        assert names, f"{SHAPEFILE_ZIP} has no {extension} member"
        return z.extract(names[0], target)


@needs_geopandas
def test_shapefile():
    ds = from_source("file", earthkit_test_data_file(SHAPEFILE_ZIP)).to_featurelist()
    assert len(ds) == 2010

    # slicing
    r = ds[1]
    assert r.NUTS_ID == "HR"
    assert r.NAME_LATN == "Hrvatska"
    assert len(r.geometry.geoms) == 16

    # iteration
    cnt = 0
    for f in ds:
        assert isinstance(f.NUTS_ID, str)
        cnt += 1

    assert cnt == 2010

    # conversion
    gpf = ds.to_pandas()
    assert len(gpf) == 2010
    r = gpf.iloc[1]
    assert r.NUTS_ID == "HR"
    assert r.NAME_LATN == "Hrvatska"
    assert len(r.geometry.geoms) == 16

    gpf = ds.to_geopandas()
    assert len(gpf) == 2010
    r = gpf.iloc[1]
    assert r.NUTS_ID == "HR"
    assert r.NAME_LATN == "Hrvatska"
    assert len(r.geometry.geoms) == 16

    v = ds.to_numpy()
    assert v.shape == (2010, 10)

    v = ds.to_numpy(flatten=True)
    assert v.shape == (2010 * 10,)


@needs_geopandas
def test_shapefile_bounding_box():
    ds = from_source("file", earthkit_test_data_file(SHAPEFILE_ZIP)).to_featurelist()

    ref = BoundingBox(north=84.73, west=44.83, south=24.6, east=324.42)
    bb = ds.bounding_box()
    assert np.allclose(np.array(bb.as_list()), np.array(ref.as_list()))


def test_invalid_kwargs():
    with pytest.warns(UserWarning):
        from_source("file", earthkit_test_data_file(SHAPEFILE_ZIP), grib_handle_policy="cache")


@pytest.mark.parametrize("extension", SIDE_FILES)
def test_side_file_logs_no_warning(extension, tmp_path, caplog):
    # A shapefile is a group of files, but only the .shp one has a reader: the shapefile reader
    # hands the others to the unknown reader, which must not warn about a file the user did not
    # ask for. None of this needs geopandas.
    path = side_file(extension, tmp_path)

    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source("file", path)

    assert ds._TYPE_NAME == "Unknown"
    assert isinstance(ds._reader, UnknownReader)
    assert [r.getMessage() for r in caplog.records if "Unknown file type" in r.getMessage()] == []


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
