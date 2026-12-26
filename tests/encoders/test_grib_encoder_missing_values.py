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

import eccodes
import numpy as np
import pytest
from eccodes import EncodingError

from earthkit.data import create_encoder, from_source
from earthkit.data.utils.message import CodesHandle
from earthkit.data.utils.testing import earthkit_examples_file, earthkit_test_data_file

FMAX = CodesHandle.MISSING_VALUE


def _ramp(n):
    return np.linspace(200, 300, n)


def _field_with_nan():
    """Array-backed field from test.grib with a NaN at index 0."""
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[0] = np.nan
    return f.set(values=v), v


def _decode_missing(message, missing_value=1e34):
    """Read a message with raw ecCodes, marking the missing points with our own value.

    Returns (values, bitmapPresent, numberOfMissing); the missing points are NaN
    in the returned values.
    """
    h = eccodes.codes_new_from_message(bytes(message))
    try:
        eccodes.codes_set(h, "missingValue", missing_value)
        v = np.asarray(eccodes.codes_get_values(h))
        bm = int(eccodes.codes_get(h, "bitmapPresent"))
        try:
            nm = int(eccodes.codes_get(h, "numberOfMissing"))
        except Exception:
            nm = -1
    finally:
        eccodes.codes_release(h)
    v = np.where(v == missing_value, np.nan, v)
    # ecCodes replaces the stored value at bitmap positions by its own notion of
    # the missing value; the NaNs in the returned array follow the bitmap, not
    # the marker passed in.
    try:
        hb = eccodes.codes_new_from_message(bytes(message))
        bitmap = np.asarray(eccodes.codes_getbitmap(hb), dtype=bool)
        eccodes.codes_release(hb)
        v = np.where(bitmap, np.nan, v)
    except Exception:
        pass
    return v, bm, nm


def _missing_positions(message):
    v, _, _ = _decode_missing(message)
    return np.flatnonzero(np.isnan(v))


# --------------------------------------------------------------------------------------
# item 2: check_nans and missing_value are honoured for the values carried by a template
# --------------------------------------------------------------------------------------


def test_grib_encoder_template_check_nans_false():
    # check_nans=False is passed down to the template's own values: the raw NaN
    # reaches ecCodes and fails exactly as it does for the values argument
    f, _ = _field_with_nan()
    with pytest.raises(EncodingError):
        create_encoder("grib").encode(template=f, check_nans=False)


def test_grib_encoder_template_missing_value():
    # a missing_value given to encode() is used as the marker for the values
    # carried by the template
    f, v = _field_with_nan()
    r = create_encoder("grib").encode(template=f, missing_value=1234)
    assert r.get("metadata.missingValue") == 1234

    vv, bm, nm = _decode_missing(r.to_bytes())
    assert bm == 1
    assert nm == 1
    assert np.isnan(vv[0])
    assert np.allclose(vv[1:], v[1:], atol=0.01)


def test_grib_encoder_template_missing_value_collision():
    # a valid value equal to the requested marker survives: the marker falls
    # back to the largest float32 value
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[2] = 1234.0
    v[0] = np.nan

    for r in (
        create_encoder("grib").encode(template=f.set(values=v.copy()), missing_value=1234),
        create_encoder("grib").encode(values=v.copy(), template=f, missing_value=1234),
    ):
        assert r.get("metadata.missingValue") == FMAX

        vv, bm, nm = _decode_missing(r.to_bytes())
        assert bm == 1
        assert nm == 1
        assert np.isnan(vv[0])
        assert not np.isnan(vv[2])
        assert np.allclose(vv[[1, 2, 3]], v[[1, 2, 3]], atol=0.5)


# --------------------------------------------------------------------------------------
# item 2b: a template given to the constructor follows the same rules as one given
# to encode(): the handle built at construction time must not freeze the options
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ["constructor", "encode()"])
def test_grib_encoder_template_route_check_nans_false(route):
    # check_nans=False reaches the values carried by a constructor template too: the
    # raw NaN gets to ecCodes and fails exactly as on the per-call template route
    f, _ = _field_with_nan()
    if route == "constructor":
        with pytest.raises(EncodingError):
            create_encoder("grib", template=f).encode(check_nans=False)
    else:
        with pytest.raises(EncodingError):
            create_encoder("grib").encode(template=f, check_nans=False)


@pytest.mark.parametrize("route", ["constructor", "encode()"])
def test_grib_encoder_template_route_missing_value(route):
    # and the missing_value of encode() is the marker used for those values
    f, v = _field_with_nan()
    if route == "constructor":
        r = create_encoder("grib", template=f).encode(missing_value=1234)
    else:
        r = create_encoder("grib").encode(template=f, missing_value=1234)
    assert r.get("metadata.missingValue") == 1234

    vv, bm, nm = _decode_missing(r.to_bytes())
    assert bm == 1
    assert nm == 1
    assert np.isnan(vv[0])
    assert np.allclose(vv[1:], v[1:], atol=0.01)


@pytest.mark.parametrize("route", ["constructor", "encode()"])
def test_grib_encoder_template_route_missing_value_collision(route):
    # the valid-value rule of the marker holds on the constructor route as well
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[2] = 1234.0
    v[0] = np.nan
    field = f.set(values=v)
    if route == "constructor":
        r = create_encoder("grib", template=field).encode(missing_value=1234)
    else:
        r = create_encoder("grib").encode(template=field, missing_value=1234)

    assert r.get("metadata.missingValue") == FMAX
    vv, bm, nm = _decode_missing(r.to_bytes())
    assert bm == 1
    assert nm == 1
    assert np.isnan(vv[0])
    assert not np.isnan(vv[2])


def test_grib_encoder_template_routes_equal_bytes():
    # with the options the constructor itself uses, both routes write the same message
    f, _ = _field_with_nan()
    assert (
        create_encoder("grib", template=f).encode().to_bytes() == create_encoder("grib").encode(template=f).to_bytes()
    )
    # also when the values come from the encode() call
    v = f.to_numpy(flatten=True).copy()
    v[7] = np.nan
    assert (
        create_encoder("grib", template=f).encode(values=v.copy()).to_bytes()
        == create_encoder("grib").encode(values=v.copy(), template=f).to_bytes()
    )


# --------------------------------------------------------------------------------------
# item 3: valid 9999 survives on every encoder path
# --------------------------------------------------------------------------------------


def _nan_and_9999_field():
    """Array-backed field of test.grib with two valid 9999 values and a NaN at index 5."""
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[:2] = 9999.0
    v[5] = np.nan
    return f.set(values=v), v


@pytest.mark.parametrize(
    "route",
    [
        "encode(field)",
        "encode(data=field)",
        "encode(values=v, template=f)",
        "to_target(file) array-backed",
        "to_target(file) file-backed",
    ],
)
def test_grib_encoder_valid_9999_survives(route, tmp_path):
    f, v = _nan_and_9999_field()

    if route == "encode(field)":
        b = create_encoder("grib").encode(f).to_bytes()
    elif route == "encode(data=field)":
        b = create_encoder("grib").encode(data=f).to_bytes()
    elif route == "encode(values=v, template=f)":
        b = create_encoder("grib").encode(values=v.copy(), template=f).to_bytes()
    elif route == "to_target(file) array-backed":
        path = tmp_path / "out.grib"
        f.to_target("file", str(path))
        b = path.read_bytes()
    else:
        # write the message once, read it back as a file-backed field and
        # re-encode it with a metadata change (so that the values go through
        # the encoder, not through a copy of the untouched message)
        src = tmp_path / "src.grib"
        src.write_bytes(create_encoder("grib").encode(template=f).to_bytes())
        fb = from_source("file", str(src)).to_fieldlist()[0]
        assert np.count_nonzero(np.isnan(fb.to_numpy(flatten=True))) == 1
        path = tmp_path / "out.grib"
        fb.to_target("file", str(path), metadata={"step": 6})
        b = path.read_bytes()

    vv, bm, nm = _decode_missing(b)
    assert bm == 1
    assert nm == 1
    # only the NaN is missing, the two valid 9999 values survived
    assert _missing_positions(b).tolist() == [5]
    assert np.allclose(vv[:2], 9999.0, atol=0.5)
    assert np.allclose(vv[6:8], v[6:8], atol=0.5)


@pytest.mark.parametrize("with_template", [False, True])
def test_grib_encoder_valid_missing_value_survives(with_template):
    # the same with an explicit missing_value which collides with a valid value
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[7] = -999.0
    v[5] = np.nan

    if with_template:
        r = create_encoder("grib").encode(template=f.set(values=v.copy()), missing_value=-999)
    else:
        r = create_encoder("grib").encode(values=v.copy(), template=f, missing_value=-999)

    assert r.get("metadata.missingValue") == FMAX
    b = r.to_bytes()
    vv, bm, nm = _decode_missing(b)
    assert bm == 1
    assert nm == 1
    assert _missing_positions(b).tolist() == [5]
    assert np.allclose(vv[7], -999.0, atol=0.5)


def test_grib_encoder_complex_packing_specials_survive():
    # with the complex packing family ecCodes treats 9998.9-9999.1 as "undefined",
    # but when this code writes a bitmap those values survive (run evidence:
    # .ecmwf-multi-agents/notes/followup-1276-core.md section 5). The message is
    # built with the write/read/write pattern of tests/grib/test_grib_data.py,
    # grid_complex_spatial_differencing is deliberately not used: its sample
    # messages are lossy even without special values.
    h = eccodes.codes_grib_new_from_samples("GRIB2")
    try:
        n = int(eccodes.codes_get(h, "numberOfDataPoints"))
        eccodes.codes_set_values(h, _ramp(n))
        eccodes.codes_set(h, "packingType", "grid_complex")
        eccodes.codes_set(h, "bitsPerValue", 16)
        eccodes.codes_set_values(h, _ramp(n))
        message = bytes(eccodes.codes_get_message(h))
    finally:
        eccodes.codes_release(h)

    fld = from_source("memory", message).to_fieldlist()[0]
    assert fld.get("metadata.packingType") == "grid_complex"

    v = _ramp(n)
    v[0], v[1], v[2] = 9999.0, 9998.95, 9999.05
    v[5] = np.nan

    r = create_encoder("grib").encode(values=v.copy(), template=fld)
    b = r.to_bytes()
    vv, bm, nm = _decode_missing(b)
    assert bm == 1
    assert nm == 1
    assert _missing_positions(b).tolist() == [5]
    # the complex packing quantises: the tolerance is the step of 16 bits over the range
    assert np.allclose(vv[[0, 1, 2]], v[[0, 1, 2]], atol=0.5)
    assert np.allclose(vv[6:10], v[6:10], atol=0.5)


# --------------------------------------------------------------------------------------
# item 5: Field.message() and encode(template=) agree for array-backed fields with NaN
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("clash", [False, True])
def test_grib_encoder_message_equals_template_encode(clash):
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[5] = np.nan
    if clash:
        # valid 9999 forces the encoder's default marker to fall back to float32 max,
        # exactly like the marker of message() (which has no explicit missing value)
        v[:2] = 9999.0
    f = f.set(values=v)

    assert create_encoder("grib").encode(template=f).to_bytes() == f.message()


# --------------------------------------------------------------------------------------
# item 8: the set(<raw GRIB metadata>) and sync() routes re-encode through the encoder
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ["set raw metadata", "sync"])
def test_grib_encoder_set_raw_or_sync_valid_9999(route):
    # Field.set() with a raw GRIB key and Field.sync() re-encode the field with
    # the GribEncoder() defaults (core/field.py:_update_grib_handle); the missing
    # mask and the valid 9999 values must survive and message()/encode() must agree
    base = from_source("file", earthkit_test_data_file("test_single_with_missing.grib")).to_fieldlist()[0]
    v = base.to_numpy(flatten=True).copy()
    v[:2] = 9999.0
    v[5] = np.nan
    f = base.set(values=v)
    # 38 missing points in the source + the NaN written above
    n_missing = 39

    if route == "set raw metadata":
        f1 = f.set(**{"metadata.step": 6})
        assert f1.get("metadata.step") == 6
    else:
        f1 = f.set({"parameter.variable": "t", "vertical.level": 700}).sync()
        assert f1.get("metadata.shortName") == "t"

    # message() and encode() keep the same missing mask and the valid 9999 values
    for b in (f1.message(), create_encoder("grib").encode(template=f1).to_bytes()):
        vv, bm, nm = _decode_missing(b)
        assert bm == 1
        assert nm == n_missing
        assert np.isnan(vv[5])
        assert np.allclose(vv[:2], 9999.0, atol=0.5)

    # and they are the same bytes
    assert f1.message() == create_encoder("grib").encode(template=f1).to_bytes()


@pytest.mark.parametrize("route", ["set raw metadata", "sync"])
def test_grib_encoder_set_raw_or_sync_handle_backed(route):
    # A handle-backed field whose values all equal the default marker candidate
    # (9999) plus one NaN: re-encoding it via set()/sync() must not mark every
    # point missing. The marker has to fall back to float32 max, the valid 9999
    # values survive (exactly, thanks to the constant packing) and only the NaN
    # point becomes missing. message() and encode(template=) must agree.
    f0 = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    n = f0.to_numpy(flatten=True).size
    v = np.full(n, 9999.0)
    v[5] = np.nan
    message = create_encoder("grib").encode(template=f0.set(values=v)).to_bytes()

    fb = from_source("memory", message).to_fieldlist()[0]
    vv, bm0, nm0 = _decode_missing(message, missing_value=FMAX)
    assert bm0 == 1
    assert nm0 == 1
    assert np.all(vv[~np.isnan(vv)] == 9999.0)

    if route == "set raw metadata":
        f1 = fb.set(**{"metadata.step": 6})
        assert f1.get("metadata.step") == 6
    else:
        f1 = fb.set({"parameter.variable": "t", "vertical.level": 700}).sync()
        assert f1.get("metadata.shortName") == "t"

    for b in (f1.message(), create_encoder("grib").encode(template=f1).to_bytes()):
        _, bm, nm = _decode_missing(b, missing_value=FMAX)
        assert bm == 1
        assert nm == 1

    assert f1.message() == create_encoder("grib").encode(template=f1).to_bytes()


# --------------------------------------------------------------------------------------
# item 9 + inf/spectral errors: bad markers and bad values raise a ValueError
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("missing_value", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
def test_grib_encoder_bad_missing_value_raises(missing_value):
    f, v = _field_with_nan()
    with pytest.raises(ValueError, match="missing_value"):
        create_encoder("grib").encode(values=v.copy(), template=f, missing_value=missing_value)
    with pytest.raises(ValueError, match="missing_value"):
        create_encoder("grib").encode(template=f, missing_value=missing_value)


@pytest.mark.parametrize("value", [np.inf, -np.inf], ids=["inf", "-inf"])
@pytest.mark.parametrize("route", ["values", "template"])
def test_grib_encoder_inf_values_raise(value, route):
    f = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()[0]
    v = f.to_numpy(flatten=True) + 1
    v[3] = value

    with pytest.raises(ValueError, match="infinite"):
        if route == "values":
            create_encoder("grib").encode(values=v.copy(), template=f)
        else:
            create_encoder("grib").encode(template=f.set(values=v.copy()))


@pytest.mark.parametrize("sample", ["sh_pl_grib1", "sh_pl_grib2"])
def test_grib_encoder_spectral_with_nan_raises(sample):
    # spectral (spherical harmonics) messages have no bitmap: NaN cannot be encoded
    h = eccodes.codes_grib_new_from_samples(sample)
    try:
        n = int(eccodes.codes_get(h, "numberOfDataPoints"))
    finally:
        eccodes.codes_release(h)
    v = np.zeros(n)
    v[10] = np.nan

    with pytest.raises(ValueError, match="spectral"):
        create_encoder("grib").encode(values=v, template=sample, metadata=dict(date=20240101))


# --------------------------------------------------------------------------------------
# integer values into a template which has a bitmap: the encoder default marker (9999)
# is out of range for int8/uint8 and must not raise (review follow-up)
# --------------------------------------------------------------------------------------


def _bitmap_template():
    f = from_source("file", earthkit_test_data_file("test_single_with_missing.grib")).to_fieldlist()[0]
    assert f.get("metadata.bitmapPresent") == 1
    return f


@pytest.mark.parametrize("dtype", [np.int8, np.uint8, np.int16, np.int32, np.int64, np.bool_])
def test_grib_encoder_integer_values_into_bitmap_template(dtype):
    f = _bitmap_template()
    n = f.to_numpy(flatten=True).size
    v = np.ones(n, dtype=dtype)

    message = create_encoder("grib").encode(values=v, template=f).to_bytes()

    v_r, bm, nm = _decode_missing(message)
    assert bm == 1  # the template's bitmap is still there
    assert nm == 0  # and no value of this array is missing
    assert np.allclose(v_r, 1.0)


@pytest.mark.parametrize("dtype", [np.int8, np.int32])
@pytest.mark.parametrize("missing_value", [9999, 1e39])
def test_grib_encoder_integer_values_marker_out_of_range(dtype, missing_value):
    # both markers are out of the range of int8, and 1e39 out of every integer dtype:
    # the dtype cannot hold the marker, so none of its values can equal it
    f = _bitmap_template()
    n = f.to_numpy(flatten=True).size
    v = np.ones(n, dtype=dtype)

    message = create_encoder("grib").encode(values=v, template=f, missing_value=missing_value).to_bytes()

    v_r, bm, nm = _decode_missing(message)
    assert bm == 1
    assert nm == 0
    assert np.allclose(v_r, 1.0)


def test_grib_encoder_integer_value_equal_to_the_marker_survives():
    # the collision rule is not relaxed for integers: an int which equals the marker is
    # a real collision, and the fallback to float32 max is what keeps the value valid
    f = _bitmap_template()
    n = f.to_numpy(flatten=True).size
    v = np.ones(n, dtype=np.int8)

    message = create_encoder("grib").encode(values=v, template=f, missing_value=1).to_bytes()

    v_r, bm, nm = _decode_missing(message)
    assert bm == 1
    assert nm == 0
    assert np.allclose(v_r, 1.0)


@pytest.mark.parametrize(
    "dtype,marker",
    [
        pytest.param(np.int64, float(2**63), id="int64max-2**63"),
        pytest.param(np.uint64, float(2**64), id="uint64max-2**64"),
    ],
)
def test_grib_encoder_integer_max_with_its_double_marker_survives(dtype, marker, caplog):
    # the values at the top of the dtype convert to exactly these doubles, which the dtype
    # itself cannot hold: comparing them in that domain, as ecCodes does when it rebuilds
    # the bitmap, finds the collision and moves the marker instead of losing the array.
    f = _bitmap_template()
    n = f.to_numpy(flatten=True).size
    v = np.full(n, np.iinfo(dtype).max, dtype=dtype)
    want = float(np.iinfo(dtype).max)

    with caplog.at_level(logging.WARNING, logger="earthkit.data.readers.grib.handle"):
        message = create_encoder("grib").encode(values=v, template=f, missing_value=marker).to_bytes()

    assert "equals a valid value" in caplog.text
    v_r, bm, nm = _decode_missing(message)
    assert bm == 1
    assert nm == 0
    assert np.isfinite(v_r).all()  # before the fix, every point of the array was NaN
    assert np.allclose(v_r, want, rtol=1e-14, atol=0.0)
