#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Final behaviour matrix for the GRIB missing value handling.

Every route which encodes values into a GRIB message ends up in the single NaN path,
:meth:`GribCodesHandle.set_values`. This module pins what comes out of it for the cross
product of

* edition and packing, built from the ecCodes ``GRIB1``/``GRIB2`` samples (a packing which
  this ecCodes cannot build, or which does not round trip, is skipped with the reason
  measured while building it),
* NaN position (first, inside, all, none), dtype (float32/float64) and shape (flat, 2-D),
  with two *valid* 9999 values mixed in,
* the routes :meth:`Field.message`, ``create_encoder("grib").encode(template=...)``,
  ``encode(data=...)``, ``encode(values=..., template=...)`` and :meth:`Field.to_target`
  with the file target.

For each of them the NaN mask read back is exact, the valid values round trip within the
tolerance implied by the message's ``bitsPerValue``, a valid 9999 is not marked missing, and
all the routes write the same bytes (except for the documented all-NaN GRIB1 case, where the
decoded data are compared instead). The error cases (+/-inf, NaN in a spectral message, a
wrong number of values, a non-finite ``missing_value``) raise :exc:`ValueError` and leave the
field, its message and the caller's array untouched.

Read back uses raw ecCodes (``missingValue`` set to a sentinel far from every valid value,
plus the bitmap), so that only what is really stored in the message is judged. The two
ecCodes limits recorded in ``.ecmwf-multi-agents/notes/followup-1276-core.md`` section 5 are
part of the expectations: without a bitmap the complex packings drop the values in the
"undefined" range 9998.9-9999.1 (identical on develop), which
:meth:`_in_range_lost` states as the expected outcome of the affected cells while
``test_grib_missing_values_matrix_in_range_values`` xfails exactly their loss with
``strict=True`` and ``raises=AssertionError``, so that nothing else in those cells can hide
behind it. And ``grid_complex_spatial_differencing`` sample messages are lossy even without
special values, so only the NaN mask is checked for that variant.
"""

import functools
import pickle
import subprocess
import sys

import eccodes
import numpy as np
import pytest

from earthkit.data import create_encoder, from_source
from earthkit.data.readers.grib.handle import GribCodesHandle
from earthkit.data.utils.message import CodesHandle

FMAX = CodesHandle.MISSING_VALUE

# read-back marker: no valid value built here is anywhere near it
SENTINEL = 1e34

# every packing this ecCodes knows about, tried for both editions. A variant ecCodes cannot
# build (because the packing does not exist for that edition, or the message comes back with
# another packingType) is skipped with the reason measured while building it: see _build().
_PACKINGS = (
    "grid_simple",
    "grid_ccsds",
    "grid_complex",
    "grid_complex_spatial_differencing",
    "grid_second_order",
    "grid_ieee",
    "grid_jpeg",
    "grid_png",
)

_SHORT = {
    "grid_simple": "simple",
    "grid_ccsds": "ccsds",
    "grid_complex": "complex",
    "grid_complex_spatial_differencing": "complex-sd",
    "grid_second_order": "second-order",
    "grid_ieee": "ieee",
    "grid_jpeg": "jpeg",
    "grid_png": "png",
}

# (name, ecCodes sample, packingType) for every variant of the matrix
_VARIANTS = [
    (f"{'g1' if sample == 'GRIB1' else 'g2'}-{_SHORT[packing]}", sample, packing)
    for sample in ("GRIB1", "GRIB2")
    for packing in _PACKINGS
]

# the complex packings treat 9998.9-9999.1 as "undefined" when no bitmap is written
_COMPLEX = {"grid_complex", "grid_complex_spatial_differencing"}

# these sample messages lose precision even without special values: mask only, no values
_MASK_ONLY = {"grid_complex_spatial_differencing"}

# second order packing with a NaN first was seen to abort ecCodes in an earlier run
_ABORT_PRONE = {"grid_second_order"}

# where the two valid 9999 values go, when those points are not NaN
_SPECIAL = (2, 3)

_POSITIONS = ("none", "first", "inside", "all")

_NO_BITMAP_SPECIALS = (
    "ecCodes, not this code: without a bitmap the complex packings treat 9998.9-9999.1 as "
    '"undefined" and drop those valid values (missingValueManagementUsed=1), so they read '
    "back as missing. Identical on develop; see .ecmwf-multi-agents/notes/followup-1276-core.md "
    "section 5. This xfail covers ONLY that loss: the missing record, the absence of a bitmap, "
    "the out-of-range values and the byte identity of the routes for the same cells are pinned "
    "without any xfail by test_grib_missing_values_matrix and "
    "test_grib_missing_values_matrix_round_trip, which expect the two points as the `lost` set "
    "of _check_message()/_check_mask(). An ecCodes which stops dropping them turns this into an "
    "XPASS failure and makes those two fail as well: all three need updating together."
)

_ABORT_REASON = (
    "NaN first under grid_second_order is pinned in a subprocess "
    "(test_grib_missing_values_matrix_no_abort): an earlier ecCodes aborted the interpreter "
    "while packing a huge value, and a regression must not kill the test runner"
)


# --------------------------------------------------------------------------------------
# building the input messages and reading them back
# --------------------------------------------------------------------------------------


def _lookup(name):
    for n, sample, packing in _VARIANTS:
        if n == name:
            return sample, packing
    raise KeyError(name)


def _sample_points(sample):
    h = eccodes.codes_grib_new_from_samples(sample)
    try:
        return int(eccodes.codes_get(h, "numberOfDataPoints"))
    finally:
        eccodes.codes_release(h)


@functools.lru_cache(maxsize=None)
def _points(name):
    return _sample_points(_lookup(name)[0])


@functools.lru_cache(maxsize=None)
def _packing(name):
    return _lookup(name)[1]


@functools.lru_cache(maxsize=None)
def _edition(name):
    return 1 if _lookup(name)[0] == "GRIB1" else 2


def _ramp(n, dtype=np.float64):
    """A smooth ramp, far away from any missing value marker."""
    return np.linspace(200.0, 300.0, n, dtype=np.float64).astype(dtype)


def _make_message(sample, packing):
    """Write a sample message with ``packing`` really applied, or raise.

    Setting ``packingType`` on a fresh sample is not enough: with the packing chosen before
    the values the sample's ``bitsPerValue`` can stay 0 and the values are lost, so the
    message is written, re-packed and written again, as
    ``tests/grib/test_grib_data.py:_make_complex_missing_message`` does.
    """
    h = eccodes.codes_grib_new_from_samples(sample)
    try:
        n = int(eccodes.codes_get(h, "numberOfDataPoints"))
        ramp = _ramp(n)
        eccodes.codes_set_values(h, ramp)
        eccodes.codes_set(h, "packingType", packing)
        eccodes.codes_set(h, "bitsPerValue", 16)
        eccodes.codes_set_values(h, ramp)
        message = bytes(eccodes.codes_get_message(h))
    finally:
        eccodes.codes_release(h)
    return message, ramp


@functools.lru_cache(maxsize=None)
def _build(name):
    """Return ``(message, None)`` for a usable variant, ``(None, reason)`` otherwise."""
    sample, packing = _lookup(name)
    try:
        message, ramp = _make_message(sample, packing)
    except Exception as e:
        return None, f"{sample} cannot create packingType={packing}: {type(e).__name__}: {e}"
    try:
        values, _, _, bits, got = _decode(message)
    except Exception as e:
        return None, f"{sample} {packing} messages do not decode: {type(e).__name__}: {e}"
    if got != packing:
        return None, f"{sample} does not support packingType={packing}: the message reports {got}"
    err = float(np.max(np.abs(values - ramp)))
    span = float(ramp[-1] - ramp[0])
    if not np.isfinite(err) or err > 0.05 * span:
        return None, f"{sample} {packing} does not round trip (max error {err}, bitsPerValue={bits})"
    return message, None


def _message(name):
    message, reason = _build(name)
    assert message is not None, reason
    return message


def _decode(message):
    """Read a message with raw ecCodes.

    Returns ``(values, bitmapPresent, numberOfMissing, bitsPerValue, packingType)`` where the
    missing points are NaN. ``missingValue`` is set to a sentinel which no valid value of
    this module equals, so a point holding the message's own marker shows up as a wrong
    number instead of silently passing as missing; the bitmap is applied as well.
    """
    data = bytes(message)
    h = eccodes.codes_new_from_message(data)
    try:
        eccodes.codes_set(h, "missingValue", SENTINEL)
        values = np.asarray(eccodes.codes_get_values(h), dtype=np.float64)
        bitmap_present = int(eccodes.codes_get(h, "bitmapPresent"))
        try:
            n_missing = int(eccodes.codes_get(h, "numberOfMissing"))
        except Exception:
            n_missing = 0
        try:
            bits = int(eccodes.codes_get(h, "bitsPerValue"))
        except Exception:
            bits = 0
        packing = eccodes.codes_get(h, "packingType")
    finally:
        eccodes.codes_release(h)

    try:  # the bitmap is the authoritative record of the missing points
        h = eccodes.codes_new_from_message(data)
        try:
            bitmap = np.asarray(eccodes.codes_getbitmap(h), dtype=bool)
        finally:
            eccodes.codes_release(h)
        if bitmap.size == values.size:
            values[bitmap] = np.nan
    except Exception:
        pass

    values[values == SENTINEL] = np.nan
    return values, bitmap_present, n_missing, bits, packing


def _decode_with_earthkit(message):
    """Read a message through earthkit's own handle: what a user gets back."""
    h = GribCodesHandle.from_message(bytes(message))
    try:
        n_missing = int(h.get("numberOfMissing", ktype=int))
    except Exception:
        n_missing = 0
    return h.get_values(), int(h.get("bitmapPresent", default=0)), n_missing


# --------------------------------------------------------------------------------------
# values, routes and assertions
# --------------------------------------------------------------------------------------


def _missing_mask(n, position):
    mask = np.zeros(n, dtype=bool)
    mask[{"first": [0], "inside": [1, n // 2, n - 1], "all": slice(None), "none": []}[position]] = True
    return mask


def _shape(n):
    for f in range(2, 100):
        if n % f == 0:
            return (n // f, f)
    return (n, 1)


def _values(n, dtype, position):
    """The value array for one matrix cell, with the valid 9999 points mixed in."""
    mask = _missing_mask(n, position)
    v = _ramp(n, dtype)
    idx = [i for i in _SPECIAL if not mask[i]]
    if idx:
        v[idx] = 9999.0
    v[mask] = np.nan
    return v, np.array(idx, dtype=int)


def _routes(field, template, target):
    """Encode one field into its own message through every write route."""
    out = {
        "message": field.message(),
        "encode(template)": create_encoder("grib").encode(template=field).to_bytes(),
        "encode(data)": create_encoder("grib").encode(data=field).to_bytes(),
        "encode(values,template)": create_encoder("grib")
        .encode(values=field.to_numpy(flatten=True).copy(), template=template)
        .to_bytes(),
    }
    field.to_target("file", str(target))
    out["to_target(file)"] = target.read_bytes()
    return out


_ROUTES = (
    "message",
    "encode(template)",
    "encode(data)",
    "encode(values,template)",
    "to_target(file)",
)


def _attempt(route, field, template, target, values, **kwargs):
    """Call one write route. Used by the error tests, which check each of them separately."""
    if route == "message":
        return field.message()
    if route == "encode(template)":
        return create_encoder("grib").encode(template=field, **kwargs).to_bytes()
    if route == "encode(data)":
        return create_encoder("grib").encode(data=field, **kwargs).to_bytes()
    if route == "encode(values,template)":
        return create_encoder("grib").encode(values=values, template=template, **kwargs).to_bytes()
    if route == "to_target(file)":
        field.to_target("file", str(target), **kwargs)
        return target.read_bytes()
    raise AssertionError(f"unknown route {route}")


def _tolerance(packing, bits, expected):
    """The error the packing is allowed to make, from the message's ``bitsPerValue``."""
    valid = expected[~np.isnan(expected)]
    if valid.size == 0:
        return 0.0  # never used: a message without a valid value has nothing to compare
    span = float(valid.max() - valid.min())
    top = float(np.abs(valid).max())
    if packing == "grid_ieee":
        # no quantisation at all, only the float32 the message stores
        return max(1e-5 * top, 1e-6)
    if bits <= 0:
        return 1e-2 * span  # packing without a bitsPerValue: 1% of the range
    step = span / float(2**bits - 1)
    return max(4.0 * step, 1e-6)


def _with_lost(mask, lost):
    """The missing-value record a message is expected to hold, with the known loss.

    ``mask`` is what the values themselves say must be missing; ``lost`` are the valid
    points (see `_in_range_lost`) which this ecCodes *additionally* records as missing.
    Every other point is asserted exactly: a regression which loses anything else, or
    which writes a bitmap, still fails.
    """
    if len(lost) == 0:
        return mask
    missing = mask.copy()
    missing[np.asarray(lost, dtype=int)] = True
    return missing


def _in_range_lost(name, position, special_idx):
    """The points of a matrix cell this ecCodes is known to drop without a bitmap.

    The complex packings treat 9998.9-9999.1 as "undefined" when the message carries no
    bitmap, so the two valid 9999 points of a *no-NaN* cell read back as missing
    (``numberOfMissing`` 2, no bitmap). With a NaN in the array a bitmap is written and
    those values survive, which the first/inside/all cells pin. That the in-range values
    are not stored is the only thing
    `test_grib_missing_values_matrix_in_range_values` xfails: it is asserted here as the
    expected outcome, so an unrelated regression in one of these cells cannot hide.
    """
    if position == "none" and _packing(name) in _COMPLEX:
        return np.asarray(special_idx, dtype=int)
    return np.zeros(0, dtype=int)


def _check_mask(name, route, message, expected, lost=()):
    """Assert the missing-value record of a message: mask, bitmapPresent, numberOfMissing."""
    values, bitmap_present, n_missing, _, _ = _decode(message)
    mask = np.isnan(expected)
    missing = _with_lost(mask, lost)
    assert values.size == mask.size, f"{name}/{route}: {values.size} values"
    assert np.array_equal(np.isnan(values), missing), (
        f"{name}/{route}: missing {np.flatnonzero(np.isnan(values))[:8]} expected {np.flatnonzero(missing)[:8]}"
    )
    # the bitmap record is the one of the values alone: the known loss is recorded by
    # the complex packer's own value management, not by a section 0 bitmap
    assert bitmap_present == int(mask.any()), f"{name}/{route}: bitmapPresent"
    assert n_missing == int(missing.sum()), f"{name}/{route}: numberOfMissing"


def _check_message(name, route, message, expected, special_idx, lost=()):
    """Assert what a written message really holds: the NaN mask and the valid values."""
    values, bitmap_present, n_missing, bits, packing = _decode(message)
    mask = np.isnan(expected)
    missing = _with_lost(mask, lost)

    assert values.size == expected.size, f"{name}/{route}: {values.size} values"
    assert np.array_equal(np.isnan(values), missing), (
        f"{name}/{route}: missing {np.flatnonzero(np.isnan(values))[:8]} expected {np.flatnonzero(missing)[:8]}"
    )
    assert bitmap_present == int(mask.any()), f"{name}/{route}: bitmapPresent"
    assert n_missing == int(missing.sum()), f"{name}/{route}: numberOfMissing"

    if packing in _MASK_ONLY or mask.all():
        return  # a lossy packing, or a message whose every value is missing
    atol = _tolerance(packing, bits, expected)
    assert np.allclose(values[~missing], expected[~missing], atol=atol, rtol=0.0), (
        f"{name}/{route}: max value error {float(np.max(np.abs(values[~missing] - expected[~missing])))} > {atol}"
    )
    kept = np.asarray([i for i in special_idx if not missing[i]], dtype=int)
    if kept.size:
        # a valid value equal to ecCodes' default missing value is not marked missing
        # (except the points of the known loss above, which are checked by their own test)
        assert np.allclose(values[kept], 9999.0, atol=atol, rtol=0.0), f"{name}/{route}: 9999"


def _variant_params(names):
    """Params for the variants of ``names``, with a clear skip for the unusable ones."""
    out = []
    for name in names:
        message, reason = _build(name)
        if message is None:
            out.append(pytest.param(None, id=f"{name}-unavailable", marks=pytest.mark.skip(reason=reason)))
        else:
            out.append(pytest.param(name, id=name))
    return out


def _field(name):
    return from_source("memory", _message(name)).to_fieldlist()[0]


# --------------------------------------------------------------------------------------
# the matrix
# --------------------------------------------------------------------------------------


def _matrix_params():
    params = []
    for name, _, packing in _VARIANTS:
        message, reason = _build(name)
        if message is None:
            params.append(pytest.param(None, id=f"{name}-unavailable", marks=pytest.mark.skip(reason=reason)))
            continue
        for position in _POSITIONS:
            for dtype in (np.float32, np.float64):
                for shape in ("flat", "2d"):
                    marks = []
                    if position == "first" and packing in _ABORT_PRONE:
                        marks.append(pytest.mark.skip(reason=_ABORT_REASON))
                    params.append(
                        pytest.param(
                            (name, position, dtype, shape),
                            id=f"{name}-{position}-{np.dtype(dtype).name}-{shape}",
                            marks=marks,
                        )
                    )
    return params


@pytest.mark.parametrize("case", _matrix_params())
def test_grib_missing_values_matrix(case, tmp_path):
    """NaN mask, valid 9999 values and byte identity across every write route."""
    assert case is not None  # the unavailable variants are skipped by their mark
    name, position, dtype, shape = case
    n = _points(name)

    v, special_idx = _values(n, dtype, position)
    # the cells whose in-range values this ecCodes drops are checked against the
    # measured outcome; the values themselves are pinned by their own strict xfail
    lost = _in_range_lost(name, position, special_idx)
    expected = v.astype(np.float64).reshape(-1)
    ref = v.copy()
    if shape == "2d":
        v = v.reshape(_shape(n))

    f0 = _field(name)
    assert np.count_nonzero(np.isnan(f0.to_numpy(flatten=True))) == 0
    before = f0.message()
    f = f0.set(values=v)

    routes = _routes(f, f0, tmp_path / "out.grib")
    assert tuple(routes) == _ROUTES

    for route, message in routes.items():
        _check_message(name, route, message, expected, special_idx, lost)

    if _edition(name) == 1 and position == "all":
        # Known and accepted: GRIB1 stores the marker as the message's referenceValue, and the
        # routes use different ones (float32 max for message(), the encoder default 9999). What
        # they hold is the same, and that is what the checks above compare.
        pass
    else:
        reference = bytes(routes["message"])
        for route, message in routes.items():
            assert bytes(message) == reference, f"{name}/{position}: {route} is not Field.message()"

    # the caller's array is never modified, not even its shape, and the field keeps its values
    assert np.array_equal(v, ref.reshape(v.shape), equal_nan=True)
    assert np.array_equal(f.to_numpy(flatten=True), expected, equal_nan=True)
    # and the field the values came from is untouched
    assert f0.message() == before


# --------------------------------------------------------------------------------------
# the one known loss of the complex packings, as a narrow strict xfail
# --------------------------------------------------------------------------------------


def _in_range_params():
    """The cells in which a bitmap is not written and the complex packers lose values.

    The matrix cells with no NaN of the two complex packings (both dtypes and shapes),
    plus the array-backed fieldlist message of the round-trip family. Everything else
    those cells used to xfail is checked, without any xfail, by
    `test_grib_missing_values_matrix` and `test_grib_missing_values_matrix_round_trip`.
    """
    out = []
    for name, _, packing in _VARIANTS:
        if packing not in _COMPLEX:
            continue
        for dtype in (np.float32, np.float64):
            for shape in ("flat", "2d"):
                out.append(pytest.param((name, dtype, shape, "field"), id=f"{name}-{np.dtype(dtype).name}-{shape}"))
        if name == "g2-complex":
            # the message of test_grib_missing_values_matrix_round_trip's array-backed
            # fieldlist, the one cell that family used to xfail
            out.append(pytest.param((name, np.float64, "flat", "array-fl"), id=f"{name}-array-fieldlist"))
    return out


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=_NO_BITMAP_SPECIALS)
@pytest.mark.parametrize("case", _in_range_params())
def test_grib_missing_values_matrix_in_range_values(case):
    """A message written without a bitmap stores the valid values in 9998.9-9999.1."""
    name, dtype, shape, kind = case
    message, reason = _build(name)
    if message is None:
        pytest.skip(reason)  # the packings which cannot be built are skipped everywhere
    n = _points(name)
    v, special_idx = _values(n, dtype, "none")
    expected = v.astype(np.float64).reshape(-1)
    if shape == "2d":
        v = v.reshape(_shape(n))

    if kind == "array-fl":
        fl = from_source("memory", message).to_fieldlist().to_fieldlist(array_namespace="numpy")
        written = fl[0].set(values=v).message()
    else:
        written = _field(name).set(values=v).message()

    values, _, _, bits, packing = _decode(written)
    assert packing in _COMPLEX, f"{name}: not a complex packing any more"
    got = values[special_idx]
    want = expected[special_idx]
    # this is the only thing which is expected to fail: the two in-range points come back
    # as missing instead of as the valid numbers they were written as
    assert not np.isnan(got).any(), (
        f"{name}/{kind}: the valid in-range values {want.tolist()} are not stored in the "
        f"message, they read back as missing ({got.tolist()})"
    )
    # and once they are stored they must also be the right numbers. The cap is what makes
    # this a check of the value and not of the packing: the message of these cells can
    # have a bitsPerValue so small that the step of the packing is larger than 9999 itself
    # (the array-backed fieldlist one has bitsPerValue=1), so the tolerance of
    # `test_grib_missing_values_matrix` alone would let any finite value pass.
    atol = min(_tolerance(packing, bits, expected), 0.01 * float(np.max(np.abs(want))))
    assert np.allclose(got, want, atol=atol, rtol=0.0), (
        f"{name}/{kind}: the in-range values are stored but wrong, "
        f"{got.tolist()} instead of {want.tolist()} (atol {atol})"
    )


# --------------------------------------------------------------------------------------
# error cases
# --------------------------------------------------------------------------------------


def _bad_field(name, kind):
    """A field whose values must be rejected, next to the untouched field and the array."""
    f0 = _field(name)
    v = _ramp(_points(name))
    if kind == "inf":
        v[3] = np.inf
    elif kind == "neginf":
        v[3] = -np.inf
    elif kind == "inf_and_nan":
        v[3] = np.inf
        v[_points(name) // 2] = np.nan
    elif kind == "nan":
        v[_points(name) // 2] = np.nan
    else:
        raise AssertionError(kind)
    return f0, f0.set(values=v), v


@pytest.mark.parametrize("route", _ROUTES)
@pytest.mark.parametrize("kind", ["inf", "neginf", "inf-and-nan"])
@pytest.mark.parametrize("name", _variant_params(["g1-simple", "g2-simple", "g2-ccsds", "g2-ieee"]))
def test_grib_missing_values_matrix_inf(name, kind, route, tmp_path):
    # +/-inf cannot be stored in GRIB: a clear ValueError comes out of every route. The
    # complex packings are not listed here: handing them a non-finite value aborts the
    # interpreter inside ecCodes, so the guarded routes are pinned in a subprocess below.
    kind = kind.replace("-", "_")
    f0, f, v = _bad_field(name, kind)
    ref = v.copy()
    before = f0.message()
    target = tmp_path / f"{route}.grib"

    for _ in range(2):  # the failure is repeatable and leaves nothing behind
        with pytest.raises(ValueError) as ei:
            _attempt(route, f, f0, target, v.copy())
        assert "infinite" in str(ei.value), str(ei.value)

    assert np.array_equal(v, ref, equal_nan=True)
    assert np.array_equal(f.to_numpy(flatten=True), ref, equal_nan=True)
    assert f0.message() == before
    assert not target.exists()


@pytest.mark.parametrize("route", _ROUTES)
@pytest.mark.parametrize("sample", ["sh_pl_grib1", "sh_pl_grib2"])
def test_grib_missing_values_matrix_spectral(sample, route, tmp_path):
    # a spectral (spherical harmonics) data section has no bitmap, so NaN cannot be encoded.
    # The sample is the message the field comes from, and, for the values route, also the
    # encoder template given by name.
    n = _sample_points(sample)
    h = eccodes.codes_grib_new_from_samples(sample)
    try:
        message = bytes(eccodes.codes_get_message(h))
    finally:
        eccodes.codes_release(h)

    f0 = from_source("memory", message).to_fieldlist()[0]
    assert int(f0.get("metadata.isGridded")) == 0

    v = _ramp(n)
    v[n // 2] = np.nan
    f = f0.set(values=v)
    ref = v.copy()
    before = f0.message()
    target = tmp_path / f"{route}.grib"

    for _ in range(2):
        with pytest.raises(ValueError) as ei:
            _attempt(route, f, f0, target, v.copy())
        assert "spectral" in str(ei.value), str(ei.value)

    with pytest.raises(ValueError, match="spectral"):
        create_encoder("grib").encode(values=v.copy(), template=sample, metadata=dict(date=20240101))

    assert np.array_equal(v, ref, equal_nan=True)
    assert np.array_equal(f.to_numpy(flatten=True), ref, equal_nan=True)
    assert f0.message() == before


@pytest.mark.parametrize("route", [r for r in _ROUTES if r != "message"])
@pytest.mark.parametrize("missing_value", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
@pytest.mark.parametrize("name", _variant_params(["g2-simple"]))
def test_grib_missing_values_matrix_bad_missing_value(name, missing_value, route, tmp_path):
    # the marker itself must be a finite number or None. Field.message() has no marker
    # argument, so it is not part of this matrix.
    f0, f, v = _bad_field(name, "nan")
    ref = v.copy()
    before = f0.message()
    target = tmp_path / f"{route}.grib"

    for _ in range(2):
        with pytest.raises(ValueError) as ei:
            _attempt(route, f, f0, target, v.copy(), missing_value=missing_value)
        assert "missing_value" in str(ei.value), str(ei.value)

    assert np.array_equal(v, ref, equal_nan=True)
    assert np.array_equal(f.to_numpy(flatten=True), ref, equal_nan=True)
    assert f0.message() == before


@pytest.mark.parametrize("delta", [-1, 1])
@pytest.mark.parametrize("name", _variant_params(["g1-simple", "g2-simple", "g2-complex"]))
def test_grib_missing_values_matrix_wrong_size(name, delta):
    # Only Field.message() checks the size: it writes a field's own values back into that
    # field's own message, where a mismatch is a bug of the caller. The encoder must not
    # check it, because there the values may define the grid of a sample template.
    n = _points(name)
    f0 = _field(name)
    before = f0.message()

    v = _ramp(n + delta)
    v[0] = np.nan  # the size error wins over the NaN path
    f = f0.set(values=v)

    for _ in range(2):
        with pytest.raises(ValueError) as ei:
            f.message()
        assert f"Expected {n} values" in str(ei.value), str(ei.value)
        assert str(n + delta) in str(ei.value)
        # get("metadata.message") goes through Field.message() and raises the same error
        with pytest.raises(ValueError, match=f"Expected {n} values"):
            f.get("metadata.message")

    assert f.to_numpy(flatten=True).size == n + delta
    assert np.array_equal(f.to_numpy(flatten=True), v, equal_nan=True)
    assert f0.message() == before


# --------------------------------------------------------------------------------------
# routes which could abort the interpreter, in a subprocess
# --------------------------------------------------------------------------------------

_SUBPROCESS_SCRIPT = """
import os
import sys
import tempfile

import eccodes
import numpy as np

from earthkit.data import create_encoder, from_source
from earthkit.data.readers.grib.handle import GribCodesHandle

# the scratch files go to a temporary directory, never to the current working directory
_TMP = tempfile.mkdtemp(prefix="ek-grib-missing-")

EDITION, MODE = sys.argv[1], sys.argv[2]
SAMPLE = "GRIB1" if EDITION == "1" else "GRIB2"
PACKING = "grid_second_order" if MODE == "second-order-nan-first" else "grid_complex"


def build():
    h = eccodes.codes_grib_new_from_samples(SAMPLE)
    n = int(eccodes.codes_get(h, "numberOfDataPoints"))
    ramp = np.linspace(200, 300, n)
    eccodes.codes_set_values(h, ramp)
    eccodes.codes_set(h, "packingType", PACKING)
    eccodes.codes_set(h, "bitsPerValue", 16)
    eccodes.codes_set_values(h, ramp)
    message = bytes(eccodes.codes_get_message(h))
    eccodes.codes_release(h)
    return message


def check(message, expected):
    values = GribCodesHandle.from_message(bytes(message)).get_values()
    assert values.size == expected.size, (values.size, expected.size)
    got = np.flatnonzero(np.isnan(values))
    want = np.flatnonzero(np.isnan(expected))
    assert np.array_equal(got, want), (got[:8], want[:8])
    assert np.allclose(values[~np.isnan(expected)], expected[~np.isnan(expected)], atol=1.0)


def encode_all(field, template, n):
    out = {
        "message": field.message(),
        "template": create_encoder("grib").encode(template=field).to_bytes(),
        "data": create_encoder("grib").encode(data=field).to_bytes(),
        "values": create_encoder("grib")
        .encode(values=field.to_numpy(flatten=True).copy(), template=template)
        .to_bytes(),
    }
    field.to_target("file", os.path.join(_TMP, "second-order.grib"))
    with open(os.path.join(_TMP, "second-order.grib"), "rb") as fp:
        out["target"] = fp.read()
    return out


base = from_source("memory", build()).to_fieldlist()[0]
n = int(np.asarray(base.to_numpy(flatten=True)).size)

if MODE == "second-order-nan-first":
    # NaN is replaced by the marker before ecCodes sees it: packing float32 max into a
    # second order grid is what aborted the interpreter in an earlier ecCodes run
    values = np.linspace(200, 300, n)
    values[0] = np.nan
    for route, message in encode_all(base.set(values=values.copy()), base, n).items():
        check(message, values)
    print("SECOND-ORDER-NAN-FIRST-SUBPROCESS-OK")
else:
    for bad in (np.inf, -np.inf):
        values = np.linspace(200, 300, n)
        values[3] = bad
        field = base.set(values=values.copy())
        for route, call in (
            ("message", lambda: field.message()),
            ("template", lambda: create_encoder("grib").encode(template=field).to_bytes()),
            ("data", lambda: create_encoder("grib").encode(data=field).to_bytes()),
            ("values", lambda: create_encoder("grib").encode(values=values.copy(), template=base)),
            ("target", lambda: field.to_target("file", os.path.join(_TMP, "inf.grib"))),
        ):
            try:
                call()
            except ValueError as e:
                assert "infinite" in str(e), (route, e)
            else:
                raise AssertionError(f"ValueError expected for inf on {PACKING} via {route}")
        # the source field and the caller's array are untouched by the rejection
        assert np.count_nonzero(np.isnan(np.asarray(base.to_numpy(flatten=True)))) == 0
        assert np.isinf(values[3]) and np.count_nonzero(np.isinf(values)) == 1
    print("INF-COMPLEX-SUBPROCESS-OK")
"""

_MARKERS = {
    "second-order-nan-first": "SECOND-ORDER-NAN-FIRST-SUBPROCESS-OK",
    "inf-complex": "INF-COMPLEX-SUBPROCESS-OK",
}


@pytest.mark.parametrize(
    "mode,edition",
    [
        pytest.param("second-order-nan-first", "1", id="g1-second-order-nan-first"),
        pytest.param("second-order-nan-first", "2", id="g2-second-order-nan-first"),
        # grid_complex only exists for GRIB2: the abort-prone non-finite case of this ecCodes
        # build is the complex family, which GRIB1 cannot create at all
        pytest.param("inf-complex", "2", id="g2-inf-complex"),
    ],
)
def test_grib_missing_values_matrix_no_abort(mode, edition):
    proc = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_SCRIPT, edition, mode],
        capture_output=True,
        text=True,
        timeout=600,
    )
    # a negative return code means the process was killed by a signal
    assert proc.returncode == 0, f"subprocess failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
    assert _MARKERS[mode] in proc.stdout, f"{_MARKERS[mode]!r} missing:\n{proc.stdout}\n{proc.stderr}"


# --------------------------------------------------------------------------------------
# round trips
# --------------------------------------------------------------------------------------


def _round_trip_params():
    out = []
    for name in ("g1-simple", "g2-simple", "g2-complex", "g2-ieee"):
        message, reason = _build(name)
        if message is None:
            out.append(pytest.param((None, None), id=f"{name}-unavailable", marks=pytest.mark.skip(reason=reason)))
            continue
        for position in _POSITIONS:
            out.append(pytest.param((name, position), id=f"{name}-{position}"))
    return out


@pytest.mark.parametrize("case", _round_trip_params())
def test_grib_missing_values_matrix_round_trip(case):
    # an array backed fieldlist with NaN survives a pickle round trip, and both it and the
    # message its Field.message() writes keep the very same NaN mask
    assert case[0] is not None  # the unavailable variants are skipped by their mark
    name, position = case
    n = _points(name)
    v, special_idx = _values(n, np.float64, position)
    expected = np.isnan(v)
    # the same ecCodes limit as in the matrix: the array backed field writes into a
    # headers-only clone without a bitmap, and the complex packer records the two valid
    # 9999 points as missing. Their being stored is what
    # test_grib_missing_values_matrix_in_range_values xfails for this route.
    lost = _in_range_lost(name, position, special_idx)
    missing = _with_lost(expected, lost)

    fl = from_source("memory", _message(name)).to_fieldlist().to_fieldlist(array_namespace="numpy")
    assert np.count_nonzero(np.isnan(fl[0].to_numpy(flatten=True))) == 0
    f = fl[0].set(values=v)
    assert np.array_equal(np.isnan(f.to_numpy(flatten=True)), expected)

    m = f.message()
    # only the missing-value record is checked here: the array backed field encodes into a
    # headers-only clone of its handle, where ecCodes picks the packing details itself (see
    # .ecmwf-multi-agents/notes/followup-1276-matrix.md)
    _check_mask(name, "message", m, v, lost)

    # from_source("memory", ...) reads the mask back, with the same numberOfMissing
    values, bitmap_present, n_missing = _decode_with_earthkit(m)
    assert np.array_equal(np.isnan(values), missing)
    assert bitmap_present == int(expected.any())
    assert n_missing == int(missing.sum())

    fm = from_source("memory", m).to_fieldlist()[0]
    v_m = np.asarray(fm.to_numpy(flatten=True))
    assert np.array_equal(np.isnan(v_m), missing)
    assert int(fm.get("metadata.numberOfMissing")) == int(missing.sum())

    # pickling the array backed fieldlist keeps the NaN and the message written from the
    # unpickled field encodes them as missing values again
    fl2 = pickle.loads(pickle.dumps(f.to_fieldlist()))
    assert len(fl2) == 1
    v2 = np.asarray(fl2[0].to_numpy(flatten=True))
    assert np.array_equal(v2, v, equal_nan=True)
    assert np.array_equal(np.isnan(v2), expected)

    m2 = fl2[0].message()
    _check_mask(name, "unpickled message", m2, v, lost)
    values2, bitmap2, missing2 = _decode_with_earthkit(m2)
    assert np.array_equal(np.isnan(values2), missing)
    assert bitmap2 == int(expected.any())
    assert missing2 == int(missing.sum())


@pytest.mark.parametrize("name", _variant_params(["g1-simple", "g2-simple", "g2-complex"]))
def test_grib_missing_values_matrix_reread_field(name, tmp_path):
    # a field read back from a message which already has missing values keeps the mask, and
    # writing its message again (without setting any value) changes nothing
    assert name is not None
    v, special_idx = _values(_points(name), np.float64, "inside")
    expected = np.isnan(v)
    m = _field(name).set(values=v).message()

    path = tmp_path / "read-back.grib"
    path.write_bytes(m)
    for route, field in (
        ("memory", from_source("memory", m).to_fieldlist()[0]),
        ("file", from_source("file", str(path)).to_fieldlist()[0]),
    ):
        values = np.asarray(field.to_numpy(flatten=True))
        assert np.array_equal(np.isnan(values), expected), route
        _check_message(name, route, field.message(), v, special_idx)
        # the field's values are not modified by writing its message
        assert np.array_equal(np.isnan(np.asarray(field.to_numpy(flatten=True))), expected), route
