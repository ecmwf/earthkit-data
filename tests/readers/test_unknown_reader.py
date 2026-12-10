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
import os

import earthkit.data
from earthkit.data.readers.unknown import UnknownReader
from earthkit.data.utils.testing import earthkit_remote_test_data_file, earthkit_test_data_file


class FakeSource:
    """A source with just the attributes the unknown reader looks at. Not a ``SimpleNamespace``:
    the reader holds its source with a weak reference, which that type does not support.
    """

    source_filename = "unknown_file.unknown_ext"


def n_unknown_logs(caplog):
    return len([r for r in caplog.records if "Unknown file type" in r.getMessage()])


def test_unknown_reader_from_file():
    d = earthkit.data.from_source(
        "file",
        os.path.join(os.path.dirname(__file__), "unknown_file.unknown_ext"),
    )

    assert d._TYPE_NAME == "Unknown"
    assert isinstance(d._reader, earthkit.data.readers.unknown.UnknownReader)


def test_unknown_reader_skip_unknown_warning(caplog):
    # The reader takes the option itself. Default, off: it logs the "Unknown file type" warning.
    # With skip_unknown_warning=True it builds the same reader and says nothing.
    path = os.path.join(os.path.dirname(__file__), "unknown_file.unknown_ext")

    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        UnknownReader(FakeSource(), path)
    assert n_unknown_logs(caplog) == 1

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        UnknownReader(FakeSource(), path, skip_unknown_warning=True)
    assert n_unknown_logs(caplog) == 0


def test_unknown_reader_from_tar_1():
    d = earthkit.data.from_source(
        "file",
        earthkit_test_data_file("binary_unknown.tar"),
    )

    assert d.available_types == ["fieldlist"]
    assert len(d.to_fieldlist()) == 0


def test_unknown_reader_from_tar_2():
    d = earthkit.data.from_source(
        "file",
        earthkit_test_data_file("binary_unknown.tar"),
        merger=False,
    )

    assert d.available_types == []
    assert len(d.path) == 2


def test_unknown_reader_from_url_file():
    d = earthkit.data.from_source(
        "url",
        earthkit_remote_test_data_file("binary_1"),
    )

    assert d._TYPE_NAME == "Unknown"
    assert isinstance(d._reader, earthkit.data.readers.unknown.UnknownReader)


def test_unknown_reader_from_url_tar_1():
    d = earthkit.data.from_source(
        "url",
        earthkit_remote_test_data_file("binary_unknown.tar"),
    )

    assert d.available_types == ["fieldlist"]
    assert len(d.to_fieldlist()) == 0


def test_unknown_reader_from_url_tar_2():
    d = earthkit.data.from_source(
        "url",
        earthkit_remote_test_data_file("binary_unknown.tar"),
        merger=False,
    )

    assert d.available_types == []
    assert len(d.path) == 2
