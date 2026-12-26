#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#


import pickle

import eccodes
import numpy as np
import pytest
from grib_fixtures import (
    FL_ARRAYS,  # noqa: E402
    FL_FILE,  # noqa: E402
    FL_TYPES,  # noqa: E402
    load_grib_data,  # noqa: E402
)

from earthkit.data.readers.grib.handle import GribCodesHandle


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


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_grib_message_array_field_with_missing(dtype):
    # the values are the same as in the file, but they are stored in an array and not in the
    # GRIB handle
    f, _ = load_grib_data("test_single_with_missing.grib", "array", folder="data", dtype=dtype)
    f = f[0]
    v_ref = f.to_numpy(flatten=True)
    assert v_ref.dtype == np.dtype(dtype)
    assert np.count_nonzero(np.isnan(v_ref)) == 38

    _check_missing_in_message(f.message(), v_ref)


@pytest.mark.parametrize("fl_type", FL_FILE)
def test_grib_message_set_values_equal_to_default_missing_value(fl_type):
    # the message has a bitmap, and 9999 is the default missing value in ecCodes
    f, _ = load_grib_data("test_single_with_missing.grib", fl_type, folder="data")
    f = f[0]
    assert f.get("metadata.bitmapPresent") == 1

    v = np.linspace(9000.0, 9999.0, f.to_numpy(flatten=True).size)
    v[:2] = 9999.0
    v[5] = np.nan
    _check_missing_in_message(f.set(values=v).message(), v)


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_message_repeated_calls(fl_type):
    # two calls return the same bytes and leave the handle of the field untouched
    f, _ = load_grib_data("test_single_with_missing.grib", fl_type, folder="data")
    f = f[0]
    v = f.to_numpy(flatten=True)
    assert np.count_nonzero(np.isnan(v)) == 38

    handle = f._get_grib().handle
    buffer = handle.get_buffer()
    missing_value = handle.get("missingValue")
    bitmap_present = handle.get("bitmapPresent")

    m = f.message()
    assert f.message() == m
    assert f.get("metadata.message") == m

    # the message is generated from a clone of the handle, the original is not modified
    assert handle.get_buffer() == buffer
    assert handle.get("missingValue") == missing_value
    assert handle.get("bitmapPresent") == bitmap_present

    # and the message still holds the values of the field
    _check_missing_in_message(m, v)


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_message_get_equals_message(fl_type):
    # get("metadata.message") is the same as message(), for every field flavour, also when
    # the values are stored in an array instead of the handle
    f, _ = load_grib_data("test_single_with_missing.grib", fl_type, folder="data")
    for field in f:
        assert field.get("metadata.message") == field.message()

    v = f[0].to_numpy(flatten=True) + 1
    f1 = f[0].set(values=v)
    m = f1.get("metadata.message")
    assert m == f1.message()
    _check_missing_in_message(m, v)


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_message_deflate(fl_type):
    # message(deflate=True) is a headers-only message: it holds the metadata of the field,
    # but no values. It works for array backed fields as well.
    f, _ = load_grib_data("test_single_with_missing.grib", fl_type, folder="data")
    f = f[0]
    n = f.to_numpy(flatten=True).size

    m = f._get_grib().message(deflate=True)
    assert m[:4] == b"GRIB"
    assert len(m) < len(f.message())

    handle = GribCodesHandle.from_message(m)
    assert handle.get("shortName") == f.get("metadata.shortName")
    assert handle.get("gridType") == f.get("metadata.gridType")
    assert handle.get("numberOfDataPoints") == n

    # the values are not in the message: replacing them leaves it unchanged,
    # while the non deflated message changes
    f1 = f.set(values=np.linspace(1.0, 2.0, n))
    assert f1._get_grib().message(deflate=True) == m
    assert f1.message() != m


@pytest.mark.parametrize("fl_type", FL_TYPES)
def test_grib_message_set_values_wrong_size(fl_type):
    # a wrong number of values is caught when the message is generated
    f, _ = load_grib_data("test.grib", fl_type)
    v = f[0].to_numpy(flatten=True)

    f1 = f[0].set(values=np.concatenate([v, [0.0]]))
    assert f1.to_numpy(flatten=True).size == v.size + 1

    with pytest.raises(ValueError) as excinfo:
        f1.message()
    msg = str(excinfo.value)
    assert str(v.size) in msg
    assert str(v.size + 1) in msg

    # the same check is done when the message is requested through get()
    with pytest.raises(ValueError):
        f1.get("metadata.message")


@pytest.mark.parametrize("fl_type", FL_TYPES)
@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_grib_message_set_values_with_inf(fl_type, sign):
    # GRIB cannot store infinite values
    f, _ = load_grib_data("test.grib", fl_type)
    v = f[0].to_numpy(flatten=True) + 1
    v[0] = sign * np.inf

    f1 = f[0].set(values=v)
    with pytest.raises(ValueError, match="infinite"):
        f1.message()

    with pytest.raises(ValueError, match="infinite"):
        f1.get("metadata.message")

    # the source field is not modified
    assert np.count_nonzero(np.isinf(f[0].to_numpy())) == 0


@pytest.mark.parametrize("fl_type", FL_ARRAYS)
def test_grib_message_array_missing_values_pickle(fl_type):
    # pickling an array backed fieldlist with missing values keeps the NaN
    f, _ = load_grib_data("test_single_with_missing.grib", fl_type, folder="data")
    v = f[0].to_numpy(flatten=True)
    assert np.count_nonzero(np.isnan(v)) == 38

    f2 = pickle.loads(pickle.dumps(f))
    assert np.array_equal(f2[0].to_numpy(flatten=True), v, equal_nan=True)

    # the values are still encoded as missing values in the message
    _check_missing_in_message(f2[0].message(), v)
