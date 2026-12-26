#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#


import eccodes
import numpy as np
import pytest
from grib_fixtures import (
    FL_FILE,  # noqa: E402
    load_grib_data,  # noqa: E402
)

from earthkit.data import from_source
from earthkit.data.readers.grib.handle import GribCodesHandle
from earthkit.data.utils.testing import earthkit_test_data_file


@pytest.mark.parametrize("fl_type", FL_FILE)
def test_grib_message_core(fl_type):
    f, _ = load_grib_data("test.grib", fl_type)
    v = f[0].message()
    assert len(v) == 316
    assert v[:4] == b"GRIB"
    v = f[1].message()
    assert len(v) == 316
    assert v[:4] == b"GRIB"


@pytest.mark.parametrize("fl_type", FL_FILE)
def test_grib_message_change_values(fl_type):
    f, _ = load_grib_data("test.grib", fl_type)
    m = f[0].message()
    handle = GribCodesHandle.from_message(m)
    assert handle.get("shortName") == "2t"

    # modify the values
    f1 = f[0].set(values=f[0].values + 1)
    m1 = f1.message()
    assert m1[:4] == b"GRIB"
    handle1 = GribCodesHandle.from_message(m1)
    assert handle1.get("shortName") == "2t"
    assert np.allclose(handle1.get_values(), f[0].values + 1)

    # the original field/handle is not modified
    assert np.allclose(f[0].values, handle.get_values())
    assert np.allclose(handle.get_values(), f[0].values)


@pytest.mark.parametrize("fl_type", FL_FILE)
def test_grib_message_change_values_and_metadata(fl_type):
    f, _ = load_grib_data("test.grib", fl_type)
    m = f[0].message()
    handle = GribCodesHandle.from_message(m)
    assert handle.get("shortName") == "2t"

    # modify the values and the metadata. The grib handle in the field
    # becomes out of sync with the field metadata, and the message cannot be generated.
    f1 = f[0].set({"parameter.variable": "msl"}, values=f[0].values + 1)
    m1 = f1.message()
    assert m1 is None

    # the handle is no longer valid
    assert f1._get_grib(strict=True) is None

    # the original handle is still kept, but we need to use strict=False to get
    #  it, as the metadata is now inconsistent with the handle
    md = f1._get_grib(strict=False)
    assert md is not None
    assert md.get("shortName") == "2t"
    assert np.allclose(md.handle.get_values(), f[0].values)


def _missing_mask(size, position):
    mask = np.zeros(size, dtype=bool)
    mask[{"first": [0], "inside": [1, size // 2, size - 1], "all": slice(None)}[position]] = True
    return mask


def _check_missing_in_message(message, expected):
    # read with ecCodes only, to check what is really stored in the message
    missing_value = 1e34
    h = eccodes.codes_new_from_message(message)
    try:
        eccodes.codes_set(h, "missingValue", missing_value)
        v = eccodes.codes_get_values(h)
        assert eccodes.codes_get(h, "bitmapPresent") == 1
    finally:
        eccodes.codes_release(h)

    mask = np.isnan(expected)
    assert np.array_equal(v == missing_value, mask)
    assert np.allclose(v[~mask], expected[~mask], atol=0.01)


@pytest.mark.parametrize("fl_type", FL_FILE)
@pytest.mark.parametrize("position", ["first", "inside", "all"])
def test_grib_message_set_values_with_nan(fl_type, position):
    f, _ = load_grib_data("test.grib", fl_type)
    assert f[0].get("metadata.bitmapPresent") == 0

    v = f[0].to_numpy(flatten=True) + 1
    v[_missing_mask(v.size, position)] = np.nan
    v_ref = v.copy()

    f1 = f[0].set(values=v)
    _check_missing_in_message(f1.message(), v_ref)

    # neither the input array nor the fields are modified
    assert np.array_equal(v, v_ref, equal_nan=True)
    assert np.array_equal(f1.to_numpy(flatten=True), v_ref, equal_nan=True)
    assert np.count_nonzero(np.isnan(f[0].to_numpy())) == 0


@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_grib_message_array_field_with_missing(dtype):
    f = from_source("file", earthkit_test_data_file("test_single_with_missing.grib")).to_fieldlist()
    v_ref = f[0].to_numpy(flatten=True)
    assert np.count_nonzero(np.isnan(v_ref)) == 38

    # the values are the same, but they are stored in an array and not in the GRIB handle
    f1 = f.to_fieldlist(array_namespace="numpy", dtype=dtype)
    _check_missing_in_message(f1[0].message(), v_ref)


def test_grib_message_set_values_equal_to_default_missing_value():
    # the message has a bitmap, and 9999 is the default missing value in ecCodes
    f = from_source("file", earthkit_test_data_file("test_single_with_missing.grib")).to_fieldlist()[0]
    assert f.get("metadata.bitmapPresent") == 1

    v = np.linspace(9000.0, 9999.0, f.to_numpy(flatten=True).size)
    v[:2] = 9999.0
    v[5] = np.nan
    _check_missing_in_message(f.set(values=v).message(), v)
