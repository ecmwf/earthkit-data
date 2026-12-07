#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import pytest

from earthkit.data import from_source
from earthkit.data.utils.testing import NO_IRIS, earthkit_examples_file


@pytest.mark.skipif(NO_IRIS, reason="Iris or ncdata not installed")
def test_hl_pp_file():
    ds = from_source("file", earthkit_examples_file("air_temp.pp"))
    assert ds._TYPE_NAME == "PP"
    assert ds.is_stream() is False
    assert "xarray" in ds.available_types
    assert isinstance(ds.path, str)

    a = ds.to_xarray()
    assert "air_temperature" in a.data_vars

    # also check the data itself to guard against a damaged example file
    assert a["air_temperature"].shape == (73, 96)
    assert a["air_temperature"].values.astype("float64").mean() == pytest.approx(279.94516760682404, abs=1e-6)
