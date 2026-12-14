#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.

import pytest

from earthkit.data import from_source
from earthkit.data.sources.helpers import _from_dummy_source
from earthkit.data.utils.testing import earthkit_examples_file, earthkit_test_data_file


def test_grib_len():
    f = from_source("file", earthkit_test_data_file("test_single.grib")).to_fieldlist()
    assert len(f) == 1

    f = from_source("file", earthkit_examples_file("tuv_pl.grib")).to_fieldlist()
    assert len(f) == 18


def test_grib_create_from_list_of_paths():
    f = from_source(
        "file", [earthkit_examples_file("tuv_pl.grib"), earthkit_test_data_file("ml_data.grib")]
    ).to_fieldlist()

    assert len(f) == 54
    assert f[0].metadata("level") == 1000
    assert f[18].metadata("level") == 1
    assert f[40].metadata("level") == 85


def test_dummy_grib():
    s = _from_dummy_source(
        kind="grib",
        paramId=[129, 130],
        date=[19900101, 19900102],
        level=[1000, 500],
    ).to_fieldlist()
    assert len(s) == 8


def test_invalid_kwargs():
    # A keyword argument no reader takes is kept in the source keyword arguments and the reader
    # warns that it has no effect. "not_a_reader_option" is such an argument, unlike the options
    # the file source takes by name, such as "skip_unknown_warning", which never reach a reader.
    with pytest.warns(UserWarning):
        from_source("file", earthkit_examples_file("tuv_pl.grib"), not_a_reader_option=True)


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
