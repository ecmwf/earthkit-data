#!/usr/bin/env python3

# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import subprocess
import sys

import eccodes
import numpy as np
import pytest
from eccodes import EncodingError

from earthkit.data import from_source
from earthkit.data.readers.grib.handle import GribCodesHandle, _marker_collides, marker_is_exact
from earthkit.data.utils.message import CodesHandle
from earthkit.data.utils.testing import earthkit_test_data_file

FMAX = CodesHandle.MISSING_VALUE


def _sample(name, packing=None):
    h = GribCodesHandle.from_sample(name)
    if packing:
        eccodes.codes_set(h._handle, "packingType", packing)
    return h


def _n(h):
    return int(eccodes.codes_get(h._handle, "numberOfDataPoints"))


def _key(h, key, default=None):
    try:
        return eccodes.codes_get(h._handle, key)
    except Exception:
        return default


def _ramp(n, dtype=np.float64):
    return np.linspace(200, 300, n, dtype=dtype)


def _missing_mask(size, position):
    mask = np.zeros(size, dtype=bool)
    mask[{"first": [0], "inside": [1, size // 2, size - 1], "all": slice(None)}[position]] = True
    return mask


def _factor(size):
    for f in range(2, 100):
        if size % f == 0:
            return (size // f, f)
    return (size, 1)


def _decode(message, missing_value=1e34):
    """Read a message with raw ecCodes, with its own missing value marker."""
    h = eccodes.codes_new_from_message(message)
    try:
        eccodes.codes_set(h, "missingValue", missing_value)
        v = np.asarray(eccodes.codes_get_values(h))
        bm = int(eccodes.codes_get(h, "bitmapPresent"))
        try:
            nm = int(eccodes.codes_get(h, "numberOfMissing"))
        except Exception:
            nm = 0
    finally:
        eccodes.codes_release(h)
    return v, bm, nm


def _check_missing_in_message(message, expected, atol=0.01):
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
    assert np.allclose(v[~mask], expected[~mask], atol=atol)


# --------------------------------------------------------------------------------------
# check_nans=False: pass-through, unchanged from before (design item 1)
# --------------------------------------------------------------------------------------


def test_set_values_check_nans_false_raw_nan_raises():
    # GRIB1 simple packing: raw NaN still fails inside ecCodes, as it always did
    h = _sample("GRIB1")
    v = _ramp(_n(h))
    v[0] = np.nan
    with pytest.raises(EncodingError):
        h.set_values(v)


@pytest.mark.parametrize("check_nans", [False, True])
@pytest.mark.parametrize("sample", ["GRIB1", "GRIB2"])
def test_set_values_check_nans_false_all_finite_passthrough(sample, check_nans):
    # all-finite values are written as they are; with check_nans=True the handle
    # settings (missingValue, bitmap) are left exactly as they were found
    h = _sample(sample)
    n = _n(h)
    v = _ramp(n)
    ref = v.copy()
    h.set_values(v, check_nans=check_nans)
    assert _key(h, "missingValue") == 9999  # the ecCodes sample default, untouched
    assert _key(h, "bitmapPresent") == 0
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 0 and nm == 0
    assert np.allclose(v_r, ref, atol=0.01)
    assert np.array_equal(v, ref)


# --------------------------------------------------------------------------------------
# check_nans=True: NaN become missing values (design items 2, 3)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("sample", ["GRIB1", "GRIB2"])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("shape", ["flat", "2d"])
@pytest.mark.parametrize("position", ["first", "inside", "all"])
def test_set_values_nan(sample, dtype, shape, position):
    h = _sample(sample)
    n = _n(h)
    v = _ramp(n, dtype)
    v[_missing_mask(n, position)] = np.nan
    if shape == "2d":
        v = v.reshape(_factor(n))
    ref = v.copy()

    h.set_values(v, check_nans=True)

    _check_missing_in_message(bytes(h.get_buffer()), ref.reshape(-1))
    # the caller's array is never modified, not even its shape
    assert np.array_equal(v, ref, equal_nan=True)
    assert v.shape == ref.shape


# --------------------------------------------------------------------------------------
# valid values equal to a missing value (design item: valid 9999 survives)
# --------------------------------------------------------------------------------------


def _bitmap_field():
    f = from_source("file", earthkit_test_data_file("test_single_with_missing.grib")).to_fieldlist()[0]
    assert f.get("metadata.bitmapPresent") == 1
    return GribCodesHandle.from_message(f.message())


def test_set_values_valid_9999_survives_on_bitmap_message():
    h = _bitmap_field()
    v = np.linspace(9000.0, 9999.0, _n(h))
    v[:2] = 9999.0  # valid values equal to the ecCodes default missing value
    v[5] = np.nan
    h.set_values(v, check_nans=True)
    # the two 9999 values survive and exactly one point is marked missing
    _check_missing_in_message(bytes(h.get_buffer()), v)


def test_set_values_missing_value_collision_warns(caplog):
    h = _bitmap_field()
    v = np.linspace(9000.0, 9999.0, _n(h))
    v[:2] = 9999.0
    v[5] = np.nan
    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True, missing_value=9999)
    assert "float32 max" in caplog.text
    # the requested marker collided with valid values: the fallback kept them
    _check_missing_in_message(bytes(h.get_buffer()), v)


def test_set_values_bitmap_message_all_finite_keeps_all_values():
    # a message with a bitmap, rewritten with all-finite values including 9999:
    # no point is marked missing by the bitmap rebuild
    h = _bitmap_field()
    v = np.linspace(9000.0, 9999.0, _n(h))
    v[:2] = 9999.0
    h.set_values(v, check_nans=True, missing_value=9999)  # marker falls back to float32 max
    v_r, _, nm = _decode(bytes(h.get_buffer()))
    assert nm == 0
    assert np.allclose(v_r, v, atol=0.01)


def test_set_values_valid_float32max_becomes_missing(caplog):
    h = _sample("GRIB2")
    v = _ramp(_n(h))
    v[7] = FMAX  # a valid value equal to the reader's missing value convention
    v[9] = np.nan
    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True)
    assert "float32 max" in caplog.text
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 1
    assert nm == 2  # the NaN and the float32 max value
    expected_missing = np.zeros(v.size, dtype=bool)
    expected_missing[[7, 9]] = True
    assert np.array_equal(v_r == 1e34, expected_missing)


# --------------------------------------------------------------------------------------
# the marker must reach ecCodes exactly, whatever the dtype of the values (NEP 50)
# --------------------------------------------------------------------------------------

# (dtype, missing_value, marker expected in the transient "missingValue" key). The
# markers which the array dtype cannot hold exactly (9999 in float16, which rounds to
# 10000, and 1234.56789 in float32) used to be rounded by np.where(): the replaced
# points then differed from the "missingValue" key ecCodes compares them with, and
# became valid data with numberOfMissing == 0.
_MARKER_DTYPES = [
    pytest.param(np.float16, 9999, 9999.0, id="f16-9999"),
    pytest.param(np.float16, None, FMAX, id="f16-default"),
    pytest.param(np.float32, 1234.56789, 1234.56789, id="f32-inexact"),
    pytest.param(np.float32, None, FMAX, id="f32-default"),
    pytest.param(np.float64, 1234.56789, 1234.56789, id="f64-inexact"),
]


@pytest.mark.parametrize("sample", ["GRIB1", "GRIB2"])
@pytest.mark.parametrize("dtype,missing_value,marker", _MARKER_DTYPES)
def test_set_values_marker_written_exactly(sample, dtype, missing_value, marker):
    h = _sample(sample)
    n = _n(h)
    v = _ramp(n, dtype)
    v[3] = np.nan
    # the values as ecCodes receives them: the dtype of the array, as doubles
    expected = v.astype(np.float64)

    h.set_values(v, check_nans=True, missing_value=missing_value)

    assert float(_key(h, "missingValue")) == float(marker)
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 1
    assert nm == 1
    # the NaN point is recorded as missing, and only that point
    assert v_r[3] == 1e34
    assert np.count_nonzero(v_r == 1e34) == 1
    # the valid values are unchanged, within the tolerance of the packing
    assert np.allclose(v_r[np.arange(n) != 3], expected[np.arange(n) != 3], atol=0.05)


def test_set_values_narrow_dtype_inexact_marker_is_no_collision():
    # a float32 value equal to the float32 rounding of the marker is NOT equal to the
    # exact double marker: no collision, the requested marker is kept and the value
    # survives as valid data. The collision check is the exact one, in float64.
    h = _sample("GRIB2")
    n = _n(h)
    v = _ramp(n, np.float32)
    v[5] = np.float32(1234.56789)  # == 1234.56787109375, rounds to the marker
    v[3] = np.nan
    expected = v.astype(np.float64)

    h.set_values(v, check_nans=True, missing_value=1234.56789)

    assert float(_key(h, "missingValue")) == 1234.56789
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 1
    assert nm == 1
    assert v_r[3] == 1e34
    assert not np.isnan(v_r[5])
    assert np.allclose(v_r[[4, 5, 6]], expected[[4, 5, 6]], atol=0.05)


def test_set_values_narrow_dtype_inexact_marker_is_no_collision_all_finite(caplog):
    # the same on the all-finite path of a message which already has a bitmap: the
    # bitmap is rebuilt against the marker, and the rounded value is not the marker
    h = _bitmap_field()
    n = _n(h)
    v = np.linspace(9000.0, 9999.0, n, dtype=np.float64).astype(np.float32)
    v[7] = np.float32(1234.56789)  # rounds to the marker in float32, is not the marker
    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True, missing_value=1234.56789)
    assert "equals a valid value" not in caplog.text
    assert float(_key(h, "missingValue")) == 1234.56789
    v_r, _, nm = _decode(bytes(h.get_buffer()))
    assert nm == 0
    assert np.allclose(v_r, v.astype(np.float64), atol=0.05)


def test_set_values_marker_collision_still_detected_in_exact_dtype(caplog):
    # the exact comparison still finds a real collision: a float32 array holding the
    # marker itself falls back to float32 max, with the warning
    h = _sample("GRIB2")
    v = _ramp(_n(h), np.float32)
    v[5] = np.float32(1234.5)  # exactly representable in float32
    v[3] = np.nan
    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True, missing_value=1234.5)
    assert "equals a valid value" in caplog.text
    assert float(_key(h, "missingValue")) == float(FMAX)
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 1
    assert nm == 1
    assert v_r[3] == 1e34
    assert not np.isnan(v_r[5])


# --------------------------------------------------------------------------------------
# integer and bool values: the marker is never cast into their dtype (review follow-up)
#
# An integer array holds no NaN, so into a message which already has a bitmap only the
# marker has to be chosen, and choosing it means looking for a collision. Casting the
# marker into the dtype of the array, which is how that lookup used to start, overflows
# for the encoder's default 9999 in an int8 or uint8 array, and for 1e39 in every integer
# dtype. It is also not the rule ecCodes applies: it receives the values as doubles and
# compares them in that domain, where the maximum of int64 is the double float(2**63) and
# the maximum of uint64 is float(2**64), markers those dtypes cannot hold. So the lookup
# is made in float64, without asking the dtype whether it could hold the marker.
# --------------------------------------------------------------------------------------

_INT_DTYPES = [
    pytest.param(dt, id=np.dtype(dt).name)
    for dt in (np.int8, np.uint8, np.int16, np.int32, np.int64, np.uint64, np.bool_)
]

# None is the reader's default (float32 max), 9999 is the encoder's default and overflows
# int8/uint8, 1e39 overflows every integer dtype and -1 the unsigned ones
_INT_MARKERS = [
    pytest.param(None, id="default"),
    pytest.param(9999, id="9999"),
    pytest.param(1e39, id="1e39"),
    pytest.param(-1, id="-1"),
]


def _ints(n, dtype):
    """A whole-number array of ``dtype`` holding neither 0 nor 1, so any marker can be used."""
    return (np.arange(n, dtype=np.int64) % 50 + 2).astype(dtype)


@pytest.mark.parametrize("dtype", _INT_DTYPES)
@pytest.mark.parametrize("missing_value", _INT_MARKERS)
def test_set_values_integer_array_into_bitmap_message(dtype, missing_value):
    # the marker is refused without a collision scan and the array is written as it is
    h = _bitmap_field()
    n = _n(h)
    v = _ints(n, dtype)

    h.set_values(v, check_nans=True, missing_value=missing_value)

    expected = float(FMAX) if missing_value is None else float(missing_value)
    assert float(_key(h, "missingValue")) == expected  # the requested marker, no false collision
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 1  # the message's own bitmap is kept
    assert nm == 0  # an integer array holds no NaN, so nothing is missing
    assert np.allclose(v_r, v.astype(np.float64), atol=0.01)


@pytest.mark.parametrize("dtype", _INT_DTYPES)
@pytest.mark.parametrize("missing_value", _INT_MARKERS)
def test_set_values_integer_array_into_sample_message(dtype, missing_value):
    # same into a message with no bitmap: the values are written, no bitmap is added
    h = _sample("GRIB2")
    n = _n(h)
    v = _ints(n, dtype)

    h.set_values(v, check_nans=True, missing_value=missing_value)

    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 0
    assert nm == 0
    assert np.allclose(v_r, v.astype(np.float64), atol=0.01)


@pytest.mark.parametrize("dtype", _INT_DTYPES)
def test_set_values_integer_array_is_never_copied_or_widened(dtype):
    # white box: an all-finite integer array reaches ecCodes as the caller's own buffer,
    # in its own dtype, whatever the marker: no np.where, no float64 promotion
    h = _bitmap_field()
    v = _ints(_n(h), dtype)
    for missing_value in (None, 9999, 1e39, -1):
        out, marker, has_nan = h._values_with_missing_values(v, missing_value)
        assert has_nan is False, missing_value
        assert out.dtype == v.dtype, missing_value
        assert np.shares_memory(out, v), missing_value  # the caller's array, not a copy
        assert np.array_equal(out, v), missing_value


@pytest.mark.parametrize("dtype", _INT_DTYPES)
def test_set_values_integer_array_encodes_the_check_nans_false_message(dtype):
    # what an integer array is encoded to does not depend on the missing-value handling:
    # the bytes are the ones of the raw pass-through, on every message family
    for build in (_bitmap_field, lambda: _sample("GRIB1"), lambda: _sample("GRIB2")):
        n = _n(build())
        v = _ints(n, dtype)
        raw = build()
        raw.set_values(v, check_nans=False)
        reference = bytes(raw.get_buffer())
        for missing_value in (None, 9999, 1e39):
            h = build()
            h.set_values(v, check_nans=True, missing_value=missing_value)
            assert bytes(h.get_buffer()) == reference, (np.dtype(dtype).name, missing_value)


@pytest.mark.parametrize("dtype", _INT_DTYPES)
def test_set_values_integer_value_equal_to_the_marker_falls_back(dtype, caplog):
    # the collision test stays exact when the dtype does hold the marker: 1 is in the
    # array, so it is found, the marker falls back to float32 max and the value survives
    h = _bitmap_field()
    n = _n(h)
    v = (np.arange(n, dtype=np.int64) % 10 + 1).astype(dtype)
    assert np.any(v == 1)

    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True, missing_value=1)

    assert "equals a valid value" in caplog.text
    assert float(_key(h, "missingValue")) == float(FMAX)
    v_r, _, nm = _decode(bytes(h.get_buffer()))
    assert nm == 0
    assert np.allclose(v_r, v.astype(np.float64), atol=0.01)


@pytest.mark.parametrize("dtype", _INT_DTYPES)
def test_marker_is_exact_never_raises(dtype):
    # a dtype which cannot hold the marker answers False: the cast rounds (9999 as float16
    # is 10000), overflows (1e39 as float32 is inf) or is impossible (9999 as int8). None
    # of the three raises, and no dtype/marker combination does.
    markers = [
        9999.0,
        1e39,
        float(FMAX),
        -1e39,
        -1.0,
        1.5,
        1.0,
        0.0,
        float(2**53),
        float(2**62),
        float(2**63),
        float(2**64 - 1),
    ]
    for marker in markers:
        assert marker_is_exact(marker, np.dtype(dtype)) in (True, False), marker


@pytest.mark.parametrize(
    "marker,dtype,expected",
    [
        pytest.param(9999.0, np.int8, False, id="9999-in-int8"),  # out of range
        pytest.param(9999.0, np.uint8, False, id="9999-in-uint8"),  # out of range
        pytest.param(1e39, np.int16, False, id="1e39-in-int16"),  # out of range
        pytest.param(1e39, np.int32, False, id="1e39-in-int32"),  # out of range
        pytest.param(1e39, np.int64, False, id="1e39-in-int64"),  # out of range
        pytest.param(1e39, np.uint64, False, id="1e39-in-uint64"),  # out of range
        pytest.param(-1.0, np.uint8, False, id="minus1-in-uint8"),  # out of range
        pytest.param(-1.0, np.uint64, False, id="minus1-in-uint64"),  # out of range
        pytest.param(1.5, np.int8, False, id="1.5-in-int8"),  # not a whole number
        pytest.param(9999.0, np.int16, True, id="9999-in-int16"),
        pytest.param(9999.0, np.int64, True, id="9999-in-int64"),
        pytest.param(-1.0, np.int8, True, id="minus1-in-int8"),
        pytest.param(1.0, np.bool_, True, id="1-in-bool"),
        pytest.param(9999.0, np.bool_, False, id="9999-in-bool"),  # rounds to True, i.e. 1
        pytest.param(float(FMAX), np.int64, False, id="float32max-in-int64"),  # out of range
    ],
)
def test_marker_is_exact_answers_for_every_dtype(marker, dtype, expected):
    assert marker_is_exact(marker, np.dtype(dtype)) is expected


@pytest.mark.parametrize("dtype", _INT_DTYPES)
def test_marker_collides_never_raises_for_integer_arrays(dtype):
    markers = [9999.0, 1e39, float(FMAX), -1e39, -1.0, 1.5, 1.0, 2.0, float(2**53), float(2**63)]
    v = _ints(12, dtype)
    for marker in markers:
        assert _marker_collides(v, marker) in (True, False), marker


@pytest.mark.parametrize(
    "values,marker,expected",
    [
        pytest.param(
            np.array([2**53 + 1, 2**53 + 3, 7], dtype=np.int64), float(2**53), True, id="int64-rounds-to-marker"
        ),
        pytest.param(np.array([2**53, 7], dtype=np.int64), float(2**53), True, id="int64-holds-marker"),
        pytest.param(np.array([2**63 - 1, 7], dtype=np.int64), float(2**63), True, id="int64max-codes-as-marker"),
        pytest.param(np.array([2**64 - 1, 7], dtype=np.uint64), float(2**64 - 1), True, id="uint64max-codes-as-marker"),
        pytest.param(np.array([1, 7], dtype=np.int8), 1e39, False, id="int8-marker-out-of-range"),
        pytest.param(np.array([1, 7], dtype=np.int32), -1.0, False, id="int32-negative-no-hit"),
        pytest.param(np.array([1, -7], dtype=np.int32), -1.0, False, id="int32-negative-other-sign"),
        pytest.param(np.array([True, False]), 1.0, True, id="bool-holds-1"),
        pytest.param(np.array([True, False]), 9999.0, False, id="bool-9999"),
    ],
)
def test_marker_collides_integer_arrays(values, marker, expected):
    # the collision test of an integer array is the float64 one, which is the domain
    # ecCodes rebuilds the bitmap in: an int64 above 2**53 codes as another integer, so
    # [2**53+1] against the marker 2**53 is not a false collision but the loss ecCodes
    # would really make. The maximum of the dtype is that same case one step further: it
    # codes as float(2**63), a marker int64 cannot hold, and the fact that it cannot hold
    # it is no reason to skip the scan. Which is why 1e39 in int8 answers False by
    # looking at the values, not at the range of the dtype, and why none of these raise.
    assert _marker_collides(values, marker) is expected


def test_set_values_int64_above_2_pow_53_keeps_the_values(caplog):
    # the consequence of that comparison, on a message: the collision is found, the
    # marker falls back to float32 max and no valid point is marked missing. Comparing
    # in the integer domain instead would keep the marker and lose the point, because
    # ecCodes rounds 2**53+1 to the marker when it rebuilds the bitmap.
    h = _bitmap_field()
    n = _n(h)
    v = np.array([2**53 + 1, 2**53 + 3] + [7] * (n - 2), dtype=np.int64)

    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True, missing_value=2**53)  # no error

    assert "equals a valid value" in caplog.text
    assert float(_key(h, "missingValue")) == float(FMAX)
    v_r, _, nm = _decode(bytes(h.get_buffer()))
    assert nm == 0  # nothing lost: the big values come back, at the resolution of the coding
    assert np.allclose(v_r[:2], [float(2**53 + 1), float(2**53 + 3)], rtol=1e-14, atol=0.0)
    assert np.allclose(v_r[2:], 7.0)


@pytest.mark.parametrize(
    "dtype,marker",
    [
        pytest.param(np.int64, float(2**63), id="int64max-2**63"),
        pytest.param(np.uint64, float(2**64), id="uint64max-2**64"),
    ],
)
def test_set_values_dtype_max_with_its_double_marker_keeps_the_values(dtype, marker, caplog):
    # the same, at the top of the dtype: the maximum of int64 converts to the double
    # float(2**63), which int64 cannot hold, and the maximum of uint64 to float(2**64).
    # Concluding from that range that no value can collide, as the collision test used to
    # for every integer dtype, leaves ecCodes marking the whole array missing.
    h = _bitmap_field()
    n = _n(h)
    v = np.full(n, np.iinfo(dtype).max, dtype=dtype)
    want = float(np.iinfo(dtype).max)

    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        h.set_values(v, check_nans=True, missing_value=marker)  # no error

    assert "equals a valid value" in caplog.text
    # the marker which moved cannot be read back from "missingValue" here: for a double of
    # this size that key answers 9223372036854775807 or float32 max depending on the values
    # around it, and it answers float32 max even when the huge marker was kept, as it did
    # before this fix. The warning and the bitmap are what show the collision was found.
    v_r, bm, nm = _decode(bytes(h.get_buffer()))
    assert bm == 1
    assert nm == 0
    assert np.isfinite(v_r).all()  # before the fix every one of these points was NaN
    assert np.allclose(v_r, want, rtol=1e-14, atol=0.0)


# --------------------------------------------------------------------------------------
# errors: +/-inf, spectral with NaN, wrong size, bad missing_value
# --------------------------------------------------------------------------------------

# (values, missing_value, sample, expected text fragment)
_ERROR_CASES = [
    pytest.param("inf", None, "GRIB2", "infinite", id="inf"),
    pytest.param("neginf", None, "GRIB2", "infinite", id="neginf"),
    pytest.param("inf_and_nan", None, "GRIB2", "infinite", id="inf-and-nan"),
    pytest.param("nan", None, "sh_pl_grib1", "spectral", id="spectral-grib1"),
    pytest.param("nan", None, "sh_pl_grib2", "spectral", id="spectral-grib2"),
    pytest.param("nan", np.nan, "GRIB2", "missing_value", id="missing-value-nan"),
    pytest.param("nan", np.inf, "GRIB2", "missing_value", id="missing-value-inf"),
    pytest.param("nan", -np.inf, "GRIB2", "missing_value", id="missing-value-neginf"),
    pytest.param("nan", "x", "GRIB2", "missing_value", id="missing-value-string"),
]


@pytest.mark.parametrize("values,missing_value,sample,text", _ERROR_CASES)
def test_set_values_errors_leave_handle_unchanged(values, missing_value, sample, text):
    h = _sample(sample)
    n = _n(h)
    v = _ramp(n)
    if "inf" in values:
        v[0] = np.inf if "neginf" not in values else -np.inf
    if "nan" in values:
        v[1] = np.nan
    before = bytes(h.get_buffer())

    with pytest.raises(ValueError) as ei:
        h.set_values(v, check_nans=True, missing_value=missing_value)
    assert text in str(ei.value)

    # nothing was written: not the values, not the missing value, not a bitmap
    assert bytes(h.get_buffer()) == before
    assert _key(h, "missingValue") == 9999
    assert _key(h, "bitmapPresent") == 0


def test_set_values_check_size_names_both_sizes():
    # the opt-in size check works with both check_nans modes and on every
    # template family; the error wins before any NaN handling or key change
    for sample in ("GRIB1", "GRIB2", "sh_pl_grib1", "sh_pl_grib2"):
        for check_nans in (False, True):
            for delta in (-1, 1):
                h = _sample(sample)
                n = _n(h)
                v = _ramp(n + delta)
                if check_nans:
                    v[0] = np.nan  # the size error must win over the NaN path
                before = bytes(h.get_buffer())
                with pytest.raises(ValueError) as ei:
                    h.set_values(v, check_nans=check_nans, check_size=True)
                assert f"Expected {n} values" in str(ei.value), (sample, check_nans, delta)
                assert str(n + delta) in str(ei.value)
                assert bytes(h.get_buffer()) == before


def test_set_values_check_size_passes_for_matching_size():
    h = _sample("GRIB2")
    n = _n(h)
    v = _ramp(n)
    v[2] = np.nan
    h.set_values(v, check_nans=True, check_size=True)  # no error
    _check_missing_in_message(bytes(h.get_buffer()), v)


@pytest.mark.parametrize("check_nans", [False, True])
def test_set_values_no_check_size_lets_values_resize_the_message(check_nans):
    # mirrors the encoder flow (T2): a sample template receives more values
    # than its current grid and ecCodes adapts the message; the encoder must
    # therefore not pass check_size. The full encoder-side flow is pinned by
    # tests/encoders/test_grib_encoder_args.py and test_grib_encoder_grid_spec_*.
    h = _sample("GRIB2")
    assert _n(h) == 496
    v = _ramp(4160)
    h.set_values(v, check_nans=check_nans)
    assert _n(h) == 4160
    v_r, _, _ = _decode(bytes(h.get_buffer()))
    assert v_r.size == 4160
    assert np.allclose(v_r, v, atol=0.5)


def test_set_values_spectral_without_nan_works():
    for sample in ("sh_pl_grib1", "sh_pl_grib2"):
        h = _sample(sample)
        n = _n(h)
        v = _ramp(n)
        h.set_values(v, check_nans=True)
        v_r, _, _ = _decode(bytes(h.get_buffer()))
        assert v_r.size == n


@pytest.mark.parametrize(
    "name",
    ["ll_10_20.grib", "test_single_with_missing.grib", "wave_spectra.grib"],
)
def test_is_spectral_no_false_positive(name):
    # "isGridded" must be 1 for every gridded message, including the wave
    # spectra grids, which are gridded representations of spectral data
    f = from_source("file", earthkit_test_data_file(name)).to_fieldlist()[0]
    h = GribCodesHandle.from_message(f.message())
    assert not h._is_spectral()
    # and writing NaN works on all of them (no spectral error)
    v = f.to_numpy(flatten=True).copy()
    v[0] = np.nan
    h.set_values(v, check_nans=True)
    assert _key(h, "bitmapPresent") == 1


# --------------------------------------------------------------------------------------
# complex packing: valid values in 9998.9-9999.1 survive when a bitmap is written
# (the guard of Design 4b is not needed; this test pins the outcome of the run)
# --------------------------------------------------------------------------------------


def _real_complex_message(packing="grid_complex"):
    """Build a GRIB2 message in which the complex packing is really applied.

    Setting ``packingType`` on a fresh sample and writing the values once is not
    enough: with the packing chosen before the values the sample's
    ``bitsPerValue`` can stay 0 and the values are lost, so the message is
    written, read back and written again (as tests/grib/test_grib_data.py does
    for complex packing with missing values).
    """
    h = eccodes.codes_grib_new_from_samples("GRIB2")
    try:
        n = int(eccodes.codes_get(h, "numberOfDataPoints"))
        eccodes.codes_set_values(h, _ramp(n))
        eccodes.codes_set(h, "packingType", packing)
        eccodes.codes_set(h, "bitsPerValue", 16)
        eccodes.codes_set_values(h, _ramp(n))
        message = bytes(eccodes.codes_get_message(h))
    finally:
        eccodes.codes_release(h)
    return message


def test_set_values_complex_packing_special_values_survive():
    # run evidence (notes followup-1276-core.md): when this code writes a bitmap
    # into a real grid_complex message, valid values inside the "undefined"
    # range 9998.9-9999.1 of the ecCodes packer survive, with the normal
    # quantisation error. grid_complex_spatial_differencing is not pinned here:
    # these sample messages lose precision even without specials (an ecCodes
    # issue, recorded for the lead).
    packing = "grid_complex"
    h = GribCodesHandle.from_message(_real_complex_message(packing))
    assert _key(h, "packingType") == packing
    n = _n(h)
    v = _ramp(n)
    # the ecCodes complex packer treats this range as "undefined"
    v[0], v[1], v[2] = 9999.0, 9998.95, 9999.05
    v[3] = np.nan
    h.set_values(v, check_nans=True)
    # complex packing quantises: the tolerance is the step of 16 bits over the range
    _check_missing_in_message(bytes(h.get_buffer()), v, atol=0.5)


# ±inf on grid_complex used to abort the interpreter inside ecCodes
# (assertion in grib_context.cc). With check_nans=True the guard raises a
# ValueError first; this runs in a subprocess so that a regression fails the
# test instead of killing the test runner.
_INF_COMPLEX_SCRIPT = """
import numpy as np
import eccodes
from earthkit.data.readers.grib.handle import GribCodesHandle

h = eccodes.codes_grib_new_from_samples("GRIB2")
n = int(eccodes.codes_get(h, "numberOfDataPoints"))
eccodes.codes_set_values(h, np.linspace(200, 300, n))
eccodes.codes_set(h, "packingType", "grid_complex")
eccodes.codes_set(h, "bitsPerValue", 16)
eccodes.codes_set_values(h, np.linspace(200, 300, n))
message = bytes(eccodes.codes_get_message(h))
eccodes.codes_release(h)

handle = GribCodesHandle.from_message(message)
values = np.linspace(200, 300, n)
values[0] = np.inf
try:
    handle.set_values(values, check_nans=True)
except ValueError as e:
    assert "infinite" in str(e), e
else:
    raise AssertionError("ValueError expected for +/-inf on grid_complex")
print("INF-COMPLEX-SUBPROCESS-OK")
"""


def test_set_values_inf_on_complex_packing_does_not_abort():
    proc = subprocess.run(
        [sys.executable, "-c", _INF_COMPLEX_SCRIPT],
        capture_output=True,
        text=True,
        timeout=300,
    )
    # a negative return code means the process was killed by a signal
    assert proc.returncode == 0, f"subprocess failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
    assert "INF-COMPLEX-SUBPROCESS-OK" in proc.stdout
