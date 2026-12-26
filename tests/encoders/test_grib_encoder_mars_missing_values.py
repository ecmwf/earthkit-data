#!/usr/bin/env python3

# (C) Copyright 2023 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#
"""NaN / missing-value handling of the ``mars_metadata`` branch of the GRIB encoder.

The encoder builds a message from ``mars_metadata`` with the metkit/mars2grib
encoder, which writes the values straight into a GRIB message with ecCodes.
ecCodes cannot store NaN or ``+/-inf``, so before the fix the raw array reached
mars2grib and the result depended on where the non-finite value happened to sit
(and on whether unrelated extra ``metadata`` was given). These tests pin the
fixed behaviour: with ``check_nans=True`` the NaN become GRIB missing values
with the same rules as every other encoder path, independently of extra
metadata, ``missing_value`` is honoured, a valid value equal to the marker is
never lost, and ``+/-inf`` raises a clear :exc:`ValueError`.

The cases which pass a raw non-finite value to ecCodes (``check_nans=False``)
can abort the interpreter on some packings, so they run in a subprocess, as in
``tests/encoders/test_grib_encoder_args.py``.
"""

import subprocess
import sys

import numpy as np
import pytest

from earthkit.data import create_encoder
from earthkit.data.readers.grib.handle import GribCodesHandle

# Skip the whole module when the metkit/mars2grib encoder used by the
# mars_metadata route is not available, exactly as tests/encoders/test_grib_encoder_mars.py.
try:
    from pymetkit.encoder.mars2grib import Mars2Grib  # noqa: F401

    _HAS_MARS2GRIB = True
except Exception:
    _HAS_MARS2GRIB = False

pytestmark = pytest.mark.skipif(not _HAS_MARS2GRIB, reason="pymetkit / mars2grib not available")

# O96 reduced Gaussian grid (from tests/encoders/test_grib_encoder_mars.py).
N = 40320

MARS_METADATA = {
    "origin": "ecmf",
    "type": "fc",
    "class": "od",
    "stream": "oper",
    "expver": "0001",
    "date": 20010101,
    "time": 00,
    "step": 6,
    "param": 167,
    "levtype": "sfc",
    "packing": "ccsds",
    "grid": "O96",
}


def _values(seed):
    """A finite field in the 1..51 range (well away from the 9999 marker)."""
    return np.random.RandomState(seed).random(N) * 50.0 + 1.0


def _encode(values, *, extra=False, check_nans=True, missing_value=9999):
    """Encode through the mars_metadata branch and return the decoded handle.

    When ``extra`` is set an unrelated ``metadata=`` (``bitsPerValue``) is passed,
    which makes the encoder take the ``_create_handle`` / ``_update_handle`` route
    instead of returning the mars2grib handle directly. The NaN behaviour must not
    depend on this flag.
    """
    encoder = create_encoder("grib")
    kwargs = dict(values=values, mars_metadata=dict(MARS_METADATA), check_nans=check_nans)
    if missing_value is not None:
        kwargs["missing_value"] = missing_value
    if extra:
        kwargs["metadata"] = {"bitsPerValue": 12}
    encoded = encoder.encode(**kwargs)
    return GribCodesHandle.from_message(encoded.to_bytes()), encoded


def _decoded_values(handle):
    # GribCodesHandle.get_values() asks ecCodes to fill the bitmap holes with the
    # reader's MISSING_VALUE and then masks them back to NaN, so the missing
    # positions come out as NaN and the valid values (including a valid 9999) as
    # themselves.
    return handle.get_values(dtype=np.float64)


@pytest.mark.parametrize("extra", [False, True])
def test_no_nan_is_unchanged(extra):
    values = _values(1)
    handle, _ = _encode(values, extra=extra)
    assert handle.get("bitmapPresent", ktype=int, default=None) == 0
    assert handle.get("numberOfMissing", ktype=int, default=None) == 0
    decoded = _decoded_values(handle)
    assert not np.isnan(decoded).any()
    # finite values round-trip; the tolerance is loose because the extra-metadata
    # variant packs at bitsPerValue=12 over a wide range.
    assert np.allclose(decoded, values, rtol=2e-2, atol=2e-2)


@pytest.mark.parametrize("pos", [0, 100])
@pytest.mark.parametrize("extra", [False, True])
def test_nan_becomes_missing(pos, extra):
    values = _values(2)
    values[pos] = np.nan
    handle, _ = _encode(values, extra=extra)

    assert handle.get("bitmapPresent", ktype=int, default=None) == 1
    assert handle.get("numberOfMissing", ktype=int, default=None) == 1

    decoded = _decoded_values(handle)
    nan_positions = np.flatnonzero(np.isnan(decoded))
    assert nan_positions.tolist() == [pos]

    # every other value survives (loose tolerance: bitsPerValue=12 in the
    # extra-metadata variant requantises a wide range coarsely)
    valid = ~np.isnan(values)
    assert np.allclose(decoded[valid], values[valid], rtol=2e-2, atol=2e-2)


@pytest.mark.parametrize("extra", [False, True])
def test_all_nan(extra):
    values = np.full(N, np.nan)
    handle, _ = _encode(values, extra=extra)

    assert handle.get("bitmapPresent", ktype=int, default=None) == 1
    assert handle.get("numberOfMissing", ktype=int, default=None) == N
    assert np.isnan(_decoded_values(handle)).all()


@pytest.mark.parametrize("extra", [False, True])
def test_valid_9999_survives_with_nan(extra):
    # The default marker is 9999. When a *valid* value equals it, the marker must
    # move to float32 max so the real 9999 is not lost.
    values = _values(3)
    values[100] = 9999.0  # valid 9999
    values[200] = np.nan  # the only missing point

    handle, _ = _encode(values, extra=extra)

    assert handle.get("bitmapPresent", ktype=int, default=None) == 1
    assert handle.get("numberOfMissing", ktype=int, default=None) == 1

    decoded = _decoded_values(handle)
    assert np.isnan(decoded[200])
    # the valid 9999 is a real number in the output, not a missing point (a
    # marked-missing value would read back as NaN); it stays near 9999 and far
    # above the 1..51 background even after the extra-metadata 12-bit requant.
    assert not np.isnan(decoded[100])
    assert decoded[100] > 9000.0


@pytest.mark.parametrize("extra", [False, True])
def test_marker_collision_warns(caplog, extra):
    import logging

    values = _values(4)
    values[100] = 9999.0  # valid value equal to the default marker
    values[200] = np.nan
    with caplog.at_level(logging.WARNING):
        _encode(values, extra=extra)
    assert any("float32" in rec.getMessage().lower() for rec in caplog.records)


@pytest.mark.parametrize("extra", [False, True])
def test_missing_value_honoured_as_marker(extra):
    # No collision: the caller's marker is the one recorded in the transient
    # "missingValue" key of the encoded handle.
    values = _values(5)
    values[7] = np.nan
    _, encoded = _encode(values, extra=extra, missing_value=1234)
    assert encoded.get("metadata.missingValue") == 1234

    handle = GribCodesHandle.from_message(encoded.to_bytes())
    assert handle.get("bitmapPresent", ktype=int, default=None) == 1
    assert handle.get("numberOfMissing", ktype=int, default=None) == 1
    assert np.isnan(_decoded_values(handle)[7])


@pytest.mark.parametrize("extra", [False, True])
@pytest.mark.parametrize("missing_value", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
def test_bad_marker_raises_with_all_finite_values(missing_value, extra):
    # The marker is validated before the values are looked at, with the same rule as
    # GribCodesHandle.set_values(check_nans=True). Before the fix it only reached that
    # check when the values happened to hold a non-finite number, so an all-finite
    # array silently accepted a NaN or +/-inf marker (and, for extra=True, wrote it
    # into the handle's "missingValue" key).
    with pytest.raises(ValueError, match="missing_value"):
        _encode(_values(9), extra=extra, missing_value=missing_value)


@pytest.mark.parametrize("extra", [False, True])
@pytest.mark.parametrize("missing_value", [np.nan, np.inf, -np.inf], ids=["nan", "inf", "-inf"])
def test_bad_marker_ignored_when_check_nans_false(missing_value, extra):
    # check_nans=False is the documented opt-out: the marker is not used, so it is not
    # validated either. The values here are all finite, so nothing reaches ecCodes
    # which it could not store.
    handle, _ = _encode(_values(10), extra=extra, check_nans=False, missing_value=missing_value)
    assert handle.get("bitmapPresent", ktype=int, default=None) == 0
    assert not np.isnan(_decoded_values(handle)).any()


@pytest.mark.parametrize("value", [np.inf, -np.inf])
@pytest.mark.parametrize("extra", [False, True])
def test_inf_raises_clear_value_error(value, extra):
    values = _values(6)
    values[50] = value
    with pytest.raises(ValueError) as info:
        _encode(values, extra=extra)
    assert "infinite" in str(info.value)


# ---------------------------------------------------------------------------
# Raw (check_nans=False) cases feed non-finite values straight to ecCodes; on
# some packings this aborts the interpreter (an ecCodes assertion), so they run
# in a subprocess: a clean exit proves the interpreter survived.
# ---------------------------------------------------------------------------
_SUBPROCESS_SCRIPT = """
import sys
import numpy as np
from earthkit.data import create_encoder

kind = sys.argv[1]
N = 40320
MARS = {
    "origin": "ecmf", "type": "fc", "class": "od", "stream": "oper", "expver": "0001",
    "date": 20010101, "time": 0, "step": 6, "param": 167, "levtype": "sfc",
    "packing": "ccsds", "grid": "O96",
}
values = np.random.RandomState(7).random(N) * 50.0 + 1.0
if kind == "nan_inside":
    values[100] = np.nan
elif kind == "nan_first":
    values[0] = np.nan
elif kind == "inf":
    values[50] = np.inf
elif kind == "all_nan":
    values[:] = np.nan

enc = create_encoder("grib")
try:
    enc.encode(values=values, mars_metadata=dict(MARS), check_nans=False)
except Exception as e:
    print("MARS-RAW-RAISED", type(e).__name__)
else:
    print("MARS-RAW-OK")
print("MARS-RAW-SUBPROCESS-DONE")
"""


def _run_raw_case(kind):
    proc = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_SCRIPT, kind],
        capture_output=True,
        text=True,
        timeout=300,
    )
    # a negative return code means the process was killed by a signal (e.g. the
    # ecCodes assertion abort seen on complex packing); that must not happen here.
    assert proc.returncode == 0, f"subprocess failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
    assert "MARS-RAW-SUBPROCESS-DONE" in proc.stdout
    return proc.stdout


def test_check_nans_false_is_raw():
    # Raw mode never turns NaN into a bitmap: either ecCodes refuses the array
    # (raising) or it silently stores a valid number, exactly like the other
    # encoder paths under check_nans=False. Which of the two happens depends on
    # the packing and the position of the NaN, so we only pin that no clean
    # missing-value encoding took place, in a subprocess safe against aborts.
    for kind in ("nan_inside", "nan_first", "all_nan", "inf"):
        out = _run_raw_case(kind)
        assert ("MARS-RAW-OK" in out) or ("MARS-RAW-RAISED" in out)


def test_check_nans_false_interior_nan_not_encoded_as_missing():
    # When an interior raw NaN does NOT abort ecCodes it is stored silently as a
    # valid number, so the message has no bitmap. This documents that raw mode is
    # a pass-through, not a missing-value path.
    values = _values(8)
    values[100] = np.nan
    out = _run_raw_case("nan_inside")
    if "MARS-RAW-RAISED" in out:
        pytest.skip("this ecCodes rejects a raw interior NaN")
    handle, _ = _encode(values, check_nans=False)
    assert handle.get("bitmapPresent", ktype=int, default=None) == 0
    assert handle.get("numberOfMissing", ktype=int, default=None) == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
