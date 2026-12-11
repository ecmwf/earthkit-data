#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Offline tests for the data object the ``memory`` source gives back.

A buffer no memory reader can open is unknown data: ``from_source()`` returns an
:class:`~earthkit.data.data.unknown.UnknownData` object that can be converted to nothing, like the
unknown file source does. It must not raise, whatever the buffer holds: bytes of an unknown format,
no bytes at all, too few of them for the magic bytes to be read, or text. A buffer a reader does
know, GRIB here, is still read by it.
"""

import pytest

from earthkit.data import from_source
from earthkit.data.data.unknown import UnknownData
from earthkit.data.utils.testing import earthkit_test_data_file

# Each of them stays with the unknown memory reader, which logs a warning about it.
UNREADABLE = [
    pytest.param(b"\x00\x01\x02\x03not a format earthkit-data knows" * 8, id="unknown"),
    pytest.param(b"", id="empty"),
    pytest.param(b"\x01", id="one_byte"),
    pytest.param(b"My text", id="text"),
]


@pytest.mark.parametrize("buf", UNREADABLE)
def test_memory_unreadable(buf):
    ds = from_source("memory", buf)
    assert isinstance(ds, UnknownData)
    assert ds.available_types == []


def test_memory_grib():
    with open(earthkit_test_data_file("test_single.grib"), "rb") as f:
        ds = from_source("memory", f.read())

    assert len(ds.to_fieldlist()) == 1
