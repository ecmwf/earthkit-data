# (C) Copyright 2023 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import datetime
import logging

LOG = logging.getLogger(__name__)


def _normalise_metadata(metadata):
    if "date" in metadata:
        if isinstance(metadata["date"], (datetime.datetime, datetime.date)):
            metadata["date"] = metadata["date"].strftime("%Y%m%d")
    return metadata


def handle_from_mars(values=None, metadata=None, check_nans=True, missing_value=9999):
    """Build a GRIB message from ``values`` and MARS metadata.

    ``check_nans`` and ``missing_value`` have the same meaning as in
    :meth:`GribCodesHandle.set_values`: with ``check_nans=True`` NaN are encoded as
    GRIB missing values with the ``missing_value`` marker, which must be a finite
    number or None (checked here before the values are looked at, so an all-finite
    array is judged like any other), ``+/-inf`` in the values raise a
    :exc:`ValueError` and NaN in a spectral message one too. With ``check_nans=False``
    the values are passed to ecCodes as they are and ``missing_value`` is neither
    used nor validated.
    """
    assert values is not None, "Values must not be None"
    assert "edition" not in metadata, "Metadata must not contain 'edition'"

    import numpy as np
    from pymetkit.encoder.mars2grib import Mars2Grib

    from earthkit.data.readers.grib.handle import GribCodesHandle, check_missing_value

    if check_nans:
        # the marker is validated up front, with the same rule and the same error as
        # GribCodesHandle.set_values: it would otherwise only be checked when the
        # values happened to hold a non-finite number, and a NaN or +/-inf marker
        # would be accepted for an all-finite array.
        check_missing_value(missing_value)

    values = np.asarray(values)
    values = values.flatten()

    metadata = _normalise_metadata(metadata)

    encoder = Mars2Grib()

    # Mars2Grib writes the values straight into the message with ecCodes, which
    # cannot store NaN or +/-inf: a non-finite value makes ecCodes fail outright
    # ("Minimum value out of range") or silently requantise it to a wrong valid
    # number, depending on where it sits in the array. So, whenever the values
    # are not all finite, the message is built from a finite stand-in (the same
    # array with the non-finite entries replaced by a finite one, which only
    # fixes the grid and packing ecCodes infers from the data) and the real
    # values are then written through the single NaN code path of
    # GribCodesHandle.set_values. This keeps the mars_metadata route in step
    # with the other GRIB encoder paths: with check_nans=True NaN become GRIB
    # missing values with a bitmap, missing_value and the valid-9999 rule are
    # honoured and +/-inf raises a clear ValueError; with check_nans=False the
    # values are passed to ecCodes as they are.
    if not np.isfinite(values).all():
        finite = np.isfinite(values)
        stand_in = values.copy()
        stand_in[~finite] = float(values[finite][0]) if finite.any() else 0.0
        handle = GribCodesHandle.from_message(encoder.encode(stand_in, metadata))
        # set_values never modifies its argument, so the caller's own array is
        # passed unchanged and only the stand-in message receives the values.
        handle.set_values(values, check_nans=check_nans, missing_value=missing_value)
        return handle

    message = encoder.encode(values, metadata)
    handle = GribCodesHandle.from_message(message)
    return handle
