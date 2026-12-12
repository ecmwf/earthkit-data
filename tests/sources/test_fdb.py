#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import datetime
import os
import warnings

import pytest

from earthkit.data import from_source
from earthkit.data.core.temporary import temp_directory
from earthkit.data.utils.exceptions import EmptyFileError
from earthkit.data.utils.testing import NO_FDB, NO_PROD_FDB, earthkit_examples_file, earthkit_test_data_file


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.skipif(NO_PROD_FDB, reason="No access to operational FDB")
def test_fdb_grib_stream():
    d = datetime.datetime.now() - datetime.timedelta(days=2)
    request = {
        "class": "od",
        "expver": "0001",
        "stream": "oper",
        "date": d.strftime("%Y%m%d"),
        "time": [0, 12],
        "domain": "g",
        "type": "an",
        "levtype": "sfc",
        "step": 0,
        "param": [151, 167],
    }

    ds = from_source("fdb", request).to_fieldlist()
    cnt = sum([1 for f in ds])
    assert cnt == 4


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.skipif(NO_PROD_FDB, reason="No access to operational FDB")
def test_fdb_grib_file():
    d = datetime.datetime.now() - datetime.timedelta(days=2)
    request = {
        "class": "od",
        "expver": "0001",
        "stream": "oper",
        "date": d.strftime("%Y%m%d"),
        "time": [0, 12],
        "domain": "g",
        "type": "an",
        "levtype": "sfc",
        "step": 0,
        "param": [151, 167],
    }

    ds = from_source("fdb", request, stream=False).to_fieldlist()
    assert len(ds) == 4


def make_fdb_config(path):
    fdb_schema = earthkit_test_data_file("fdb_schema.txt")
    fdb_dir = path
    os.makedirs(fdb_dir, exist_ok=True)
    config = {
        "type": "local",
        "engine": "toc",
        "schema": fdb_schema,
        "spaces": [{"handler": "Default", "roots": [{"path": fdb_dir}]}],
    }
    return config


def _create_fdb_with_grib_data(config, ds):
    import pyfdb

    fdb = pyfdb.FDB(config=config)
    for f in ds:
        fdb.archive(f.message())
    fdb.flush()


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("use_kwargs", [True, False])
def test_fdb_grib_write(monkeypatch, use_kwargs):
    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))

        ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

        import pyfdb

        fdb = pyfdb.FDB(config=config)
        for f in ds:
            fdb.archive(f.message())
        fdb.flush()

        request = {
            "class": "od",
            "expver": "0001",
            "stream": "oper",
            "date": "20200513",
            "time": 1200,
            "domain": "g",
            "type": "an",
            "levtype": "sfc",
            "step": 0,
            "param": [167, 151],
        }

        if use_kwargs:
            ds1 = from_source("fdb", request=request, config=config, stream=False).to_fieldlist()
        else:
            monkeypatch.setenv("FDB5_CONFIG", str(config))
            ds1 = from_source("fdb", request, stream=False).to_fieldlist()

        assert len(ds1) == 2
        assert ds1.get("parameter.variable") == ["2t", "msl"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_user_config_core():
    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))
        ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
        _create_fdb_with_grib_data(config, ds)

        request = {
            "class": "od",
            "expver": "0001",
            "stream": "oper",
            "date": "20200513",
            "time": 1200,
            "domain": "g",
            "type": "an",
            "levtype": "sfc",
            "step": 0,
            "param": [167],
        }

        user_config = {"engine": "toc"}

        fl = from_source("fdb", request=request, stream=False, config=config, user_config=user_config).to_fieldlist()
        assert len(fl) == 1
        assert fl.get("parameter.variable") == ["2t"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("stream", [True, False], ids=["stream", "no_stream"])
@pytest.mark.parametrize("lazy", [True, False], ids=["lazy", "not_lazy"])
@pytest.mark.parametrize(
    ("test_file", "num_expected"),
    [("test.grib", (0, 1)), ("test6.grib", (0, 6))],
    ids=["test.grib - 0,1", "test6.grib - 0,6"],
)
def test_fdb_fuzzy_flag(stream, lazy, test_file, num_expected):
    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))
        ds = from_source("file", earthkit_examples_file(test_file)).to_fieldlist()
        _create_fdb_with_grib_data(config, ds)

        incomplete_request = {
            "class": "od",
            "expver": "0001",
            "stream": "oper",
            "date": "20200513",
            "time": 1200,
            "type": "an",
            "levtype": "sfc",
            "param": [167],
        }
        fieldlist_kwargs = {"read_all": True} if stream else {}

        # only the non-lazy, non-stream path writes a file, which is empty when nothing matches;
        # the lazy path ignores stream and returns an empty fieldlist instead
        if not stream and not lazy and num_expected[0] == 0:
            with pytest.raises(EmptyFileError):
                from_source(
                    "fdb", request=incomplete_request, stream=stream, config=config, fuzzy=False, lazy=lazy
                ).to_fieldlist()
        else:
            fl = from_source(
                "fdb", request=incomplete_request, stream=stream, config=config, fuzzy=False, lazy=lazy
            ).to_fieldlist(**fieldlist_kwargs)
            assert len(fl) == num_expected[0], (
                "Expected empty fieldlist for incomplete request with fuzzy=False, got {}".format(len(fl))
            )

        fl = from_source(
            "fdb", request=incomplete_request, stream=stream, config=config, fuzzy=True, lazy=lazy
        ).to_fieldlist(**fieldlist_kwargs)

        assert len(fl) == num_expected[1], (
            f"Expected {num_expected[1]} field/s for incomplete request with fuzzy=True, got {len(fl)}"
        )
        assert fl.get("parameter.variable") == ["2t"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_userconfig_deprecated_alias():
    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))
        ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
        _create_fdb_with_grib_data(config, ds)

        request = {
            "class": "od",
            "expver": "0001",
            "stream": "oper",
            "date": "20200513",
            "time": 1200,
            "domain": "g",
            "type": "an",
            "levtype": "sfc",
            "step": 0,
            "param": [167],
        }

        user_config = {"engine": "toc"}

        with pytest.warns(DeprecationWarning, match="userconfig"):
            from_source("fdb", request=request, stream=False, config=config, userconfig=user_config).to_fieldlist()


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_user_config_no_warning():
    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))
        ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
        _create_fdb_with_grib_data(config, ds)

        request = {
            "class": "od",
            "expver": "0001",
            "stream": "oper",
            "date": "20200513",
            "time": 1200,
            "domain": "g",
            "type": "an",
            "levtype": "sfc",
            "step": 0,
            "param": [167],
        }

        user_config = {"engine": "toc"}

        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            from_source("fdb", request=request, config=config, user_config=user_config, stream=False)


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_userconfig_and_user_config_error():
    request = {
        "class": "od",
        "expver": "0001",
        "stream": "oper",
        "date": "20200513",
        "time": 1200,
        "domain": "g",
        "type": "an",
        "levtype": "sfc",
        "step": 0,
        "param": [167],
    }

    with pytest.raises(ValueError, match="Specify only one"):
        from_source(
            "fdb",
            request=request,
            config={"a": 1},
            userconfig={"old": 1},
            user_config={"new": 1},
            stream=False,
        )


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
