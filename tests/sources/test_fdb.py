#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import contextlib
import datetime
import os
import warnings

import pytest

from earthkit.data import config, from_source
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


# a request without the "domain" and "step" keys, so it is incomplete for the FDB schema
INCOMPLETE_REQUEST = {
    "class": "od",
    "expver": "0001",
    "stream": "oper",
    "date": "20200513",
    "time": 1200,
    "type": "an",
    "levtype": "sfc",
    "param": [167],
}


@contextlib.contextmanager
def _fdb_with_grib_file(test_file):
    """Fill a temporary FDB with the fields of an example file.

    The cache is isolated as well, because the cache key of a retrieved file does not
    depend on the FDB config: a file cached for another FDB would be reused otherwise.
    The environment variables are set too, because they take precedence over config.temporary()
    and would otherwise override it when set in the calling shell. config.temporary() is still
    needed, as it makes the cache pick up the new settings.
    """
    with temp_directory() as tmpdir, pytest.MonkeyPatch.context() as mp:
        cache_config = {"cache-policy": "user", "user-cache-directory": os.path.join(tmpdir, "cache")}
        mp.setenv("EARTHKIT_DATA_CACHE_POLICY", cache_config["cache-policy"])
        mp.setenv("EARTHKIT_DATA_USER_CACHE_DIRECTORY", cache_config["user-cache-directory"])
        with config.temporary(cache_config):
            fdb_config = make_fdb_config(os.path.join(tmpdir, "_fdb"))
            ds = from_source("file", earthkit_examples_file(test_file)).to_fieldlist()
            _create_fdb_with_grib_data(fdb_config, ds)
            yield fdb_config


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("stream", [True, False], ids=["stream", "no_stream"])
@pytest.mark.parametrize("lazy", [True, False], ids=["lazy", "not_lazy"])
@pytest.mark.parametrize(
    ("test_file", "num_expected"),
    # test-multistep.grib has 2t and msl at steps 0 and 6, the request selects the two 2t fields
    [("test.grib", (0, 1)), ("test-multistep.grib", (0, 2))],
    ids=["test.grib - 0,1", "test-multistep.grib - 0,2"],
)
def test_fdb_fuzzy_flag(stream, lazy, test_file, num_expected):
    with _fdb_with_grib_file(test_file) as fdb_config:
        fieldlist_kwargs = {"read_all": True} if stream else {}

        # only the non-lazy, non-stream path writes a file, which is empty when nothing matches;
        # the lazy path ignores stream and returns an empty fieldlist instead
        if not stream and not lazy and num_expected[0] == 0:
            with pytest.raises(EmptyFileError):
                from_source(
                    "fdb", request=INCOMPLETE_REQUEST, stream=stream, config=fdb_config, fuzzy=False, lazy=lazy
                ).to_fieldlist()
        else:
            fl = from_source(
                "fdb", request=INCOMPLETE_REQUEST, stream=stream, config=fdb_config, fuzzy=False, lazy=lazy
            ).to_fieldlist(**fieldlist_kwargs)
            assert len(fl) == num_expected[0], (
                "Expected empty fieldlist for incomplete request with fuzzy=False, got {}".format(len(fl))
            )

        fl = from_source(
            "fdb", request=INCOMPLETE_REQUEST, stream=stream, config=fdb_config, fuzzy=True, lazy=lazy
        ).to_fieldlist(**fieldlist_kwargs)

        assert len(fl) == num_expected[1], (
            f"Expected {num_expected[1]} field/s for incomplete request with fuzzy=True, got {len(fl)}"
        )
        assert fl.get("parameter.variable") == ["2t"] * num_expected[1]
        if test_file == "test-multistep.grib":
            assert sorted(fl.get("time.step"), key=lambda x: x.total_seconds()) == [
                datetime.timedelta(0),
                datetime.timedelta(hours=6),
            ]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("stream", [True, False], ids=["stream", "no_stream"])
@pytest.mark.parametrize("lazy", [True, False], ids=["lazy", "not_lazy"])
def test_fdb_fuzzy_no_match(stream, lazy):
    request = dict(INCOMPLETE_REQUEST, date="19000101")

    with _fdb_with_grib_file("test.grib") as fdb_config:
        kwargs = dict(request=request, stream=stream, config=fdb_config, fuzzy=True, lazy=lazy)

        if not stream and not lazy:
            # the retrieved file is empty
            with pytest.raises(EmptyFileError):
                from_source("fdb", **kwargs).to_fieldlist()
        else:
            fl = from_source("fdb", **kwargs).to_fieldlist(**({"read_all": True} if stream else {}))
            assert len(fl) == 0


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_lazy_incomplete_request_strict():
    # with fuzzy=False the lazy source needs all the FDB keys, also when the data is there
    with _fdb_with_grib_file("test-multistep.grib") as fdb_config:
        fl = from_source("fdb", request=INCOMPLETE_REQUEST, config=fdb_config, lazy=True, fuzzy=False).to_fieldlist()
        assert len(fl) == 0

        # the complete request still works
        request = dict(INCOMPLETE_REQUEST, domain="g", step=[0, 6])
        fl = from_source("fdb", request=request, config=fdb_config, lazy=True, fuzzy=False).to_fieldlist()
        assert len(fl) == 2
        assert fl.get("parameter.variable") == ["2t", "2t"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("use_env", [False, True], ids=["config", "env"])
def test_fdb_file_cache_depends_on_fdb(monkeypatch, use_env):
    # the same request sent to two FDBs must not share a cached file
    request = dict(INCOMPLETE_REQUEST, domain="g", step=0, param=[167, 151])

    with temp_directory() as tmpdir:
        cache_config = {"cache-policy": "user", "user-cache-directory": os.path.join(tmpdir, "cache")}
        monkeypatch.setenv("EARTHKIT_DATA_CACHE_POLICY", cache_config["cache-policy"])
        monkeypatch.setenv("EARTHKIT_DATA_USER_CACHE_DIRECTORY", cache_config["user-cache-directory"])
        with config.temporary(cache_config):
            ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

            # the first FDB holds 2t and msl, the second one only 2t
            configs = [make_fdb_config(os.path.join(tmpdir, name)) for name in ("_fdb1", "_fdb2")]
            _create_fdb_with_grib_data(configs[0], ds[:2])
            _create_fdb_with_grib_data(configs[1], ds[:1])

            def read(fdb_config):
                if use_env:
                    monkeypatch.setenv("FDB5_CONFIG", str(fdb_config))
                    return from_source("fdb", request, stream=False)
                return from_source("fdb", request, stream=False, config=fdb_config)

            assert read(configs[0]).to_fieldlist().get("parameter.variable") == ["2t", "msl"]
            assert read(configs[1]).to_fieldlist().get("parameter.variable") == ["2t"]
            # the same FDB and request hits the cache
            path = read(configs[0]).path
            mtime = os.stat(path).st_mtime_ns
            assert read(configs[0]).path == path
            assert os.stat(path).st_mtime_ns == mtime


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


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_stream_opens_one_handle_at_a_time(monkeypatch):
    from pyfdb.pyfdb_type import DataHandle

    count = {"open": 0, "max": 0, "opened": 0}
    original_open, original_close = DataHandle.open, DataHandle.close

    def open_(handle):
        was_open = handle.opened
        original_open(handle)
        if not was_open:
            count["open"] += 1
            count["opened"] += 1
            count["max"] = max(count["max"], count["open"])

    def close_(handle):
        was_open = handle.opened
        original_close(handle)
        count["open"] -= was_open

    monkeypatch.setattr(DataHandle, "open", open_)
    monkeypatch.setattr(DataHandle, "close", close_)

    with _fdb_with_grib_file("test-multistep.grib") as fdb_config:
        ds = from_source("fdb", request=INCOMPLETE_REQUEST, stream=True, config=fdb_config, fuzzy=True)
        steps = [f.get("time.step") for f in ds.to_fieldlist()]

    assert len(steps) == 2
    assert count["opened"] == 2
    assert count["max"] == 1
    assert count["open"] == 0


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
