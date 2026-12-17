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
import sys
import types
import warnings

import pytest

from earthkit.data import from_source
from earthkit.data.core.temporary import temp_directory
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


def make_fdb_with_grib_data(tmpdir):
    """Create a local FDB under ``tmpdir``, archive the example GRIB data into it.

    Returns the FDB config.
    """
    config = make_fdb_config(os.path.join(tmpdir, "_fdb"))
    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    _create_fdb_with_grib_data(config, ds)
    return config


def make_request():
    """GRIB request matching the data archived by ``make_fdb_with_grib_data()``: a single 2t field."""
    return {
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


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("use_kwargs", [True, False])
def test_fdb_grib_write(monkeypatch, use_kwargs):
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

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
def test_fdb_app_config_core():
    """The application config given as ``app_config`` reaches pyfdb and the data is retrieved."""
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

        fl = from_source(
            "fdb", request=make_request(), stream=False, config=config, app_config={"engine": "toc"}
        ).to_fieldlist()
        assert len(fl) == 1
        assert fl.get("parameter.variable") == ["2t"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_app_config_lazy():
    """``app_config`` with lazy=True: materialising the fields runs the request mapper and the retriever."""
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

        fl = from_source(
            "fdb", request=make_request(), lazy=True, config=config, app_config={"engine": "toc"}
        ).to_fieldlist()
        assert len(fl) == 1
        assert fl.get("parameter.variable") == ["2t"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_app_config_no_warning():
    """``app_config`` is the current name: retrieving the data with it warns about nothing."""
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            fl = from_source(
                "fdb", request=make_request(), stream=False, config=config, app_config={"engine": "toc"}
            ).to_fieldlist()
        assert len(fl) == 1


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_app_config_lazy_no_warning():
    """The lazy path, including the retrieval of the fields, warns about nothing with ``app_config``."""
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            fl = from_source(
                "fdb", request=make_request(), lazy=True, config=config, app_config={"engine": "toc"}
            ).to_fieldlist()
            assert len(fl) == 1
            assert fl[0].values is not None


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_user_config_deprecated_alias():
    """``user_config`` is deprecated for ``app_config``, but it still warns and the data is retrieved."""
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

        with pytest.warns(DeprecationWarning, match="'user_config' is deprecated"):
            fl = from_source(
                "fdb", request=make_request(), stream=False, config=config, user_config={"engine": "toc"}
            ).to_fieldlist()
        assert len(fl) == 1
        assert fl.get("parameter.variable") == ["2t"]


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
def test_fdb_userconfig_deprecated_alias():
    """``userconfig`` is deprecated for ``app_config``, but it still warns and the data is retrieved."""
    with temp_directory() as tmpdir:
        config = make_fdb_with_grib_data(tmpdir)

        with pytest.warns(DeprecationWarning, match="'userconfig' is deprecated"):
            fl = from_source(
                "fdb", request=make_request(), stream=False, config=config, userconfig={"engine": "toc"}
            ).to_fieldlist()
        assert len(fl) == 1
        assert fl.get("parameter.variable") == ["2t"]


# --------------------------------------------------------------------------------------
# Tests for the application config option names that do not need a working pyfdb or FDB.
# earthkit.data.sources.fdb imports pyfdb at import time, so when the real pyfdb is not
# usable load_fdb_source_module() injects a stub while importing it. Every test below
# replaces the module's pyfdb attribute with its own stand-in, so the stub is never used,
# while the tests needing a working pyfdb above are skipped with NO_FDB.
# --------------------------------------------------------------------------------------


def load_fdb_source_module():
    """Return the ``earthkit.data.sources.fdb`` module, importable even without a working pyfdb."""
    try:
        import earthkit.data.sources.fdb as module

        return module
    except Exception:
        # pyfdb is missing, or its libraries are broken: import the source module with a stub
        pass

    stub = types.ModuleType("pyfdb")

    class _StubFDB:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("the pyfdb stub must not be used")

    stub.FDB = _StubFDB

    saved = sys.modules.get("pyfdb")
    sys.modules["pyfdb"] = stub
    try:
        import earthkit.data.sources.fdb as module
    finally:
        if saved is None:
            del sys.modules["pyfdb"]
        else:
            sys.modules["pyfdb"] = saved

    return module


class _FdbUserconfig:
    """Stand-in for the pyfdb 4 ``FDB``, which takes the application config as ``userconfig``."""

    calls = []

    def __init__(self, config=None, userconfig=None):
        _FdbUserconfig.calls.append({"config": config, "userconfig": userconfig})


class _FdbUserConfig:
    """Stand-in for the pyfdb 5 ``FDB``, which takes the application config as ``user_config``."""

    calls = []

    def __init__(self, config=None, user_config=None):
        _FdbUserConfig.calls.append({"config": config, "user_config": user_config})


class _FdbAppConfig:
    """Stand-in for the current pyfdb ``FDB``, which takes the application config as ``app_config``."""

    calls = []

    def __init__(self, config=None, app_config=None):
        _FdbAppConfig.calls.append({"config": config, "app_config": app_config})


class _FdbAllNames:
    """Stand-in for a pyfdb ``FDB`` that still accepts the deprecated aliases next to ``app_config``."""

    calls = []

    def __init__(self, config=None, app_config=None, user_config=None, userconfig=None):
        _FdbAllNames.calls.append({
            "config": config,
            "app_config": app_config,
            "user_config": user_config,
            "userconfig": userconfig,
        })


class _FdbUnreadableSignature:
    """Stand-in for a pyfdb ``FDB`` whose signature cannot be read, like the one of a C extension."""

    def __init__(self):
        self.calls = []

    @property
    def __signature__(self):
        raise TypeError("no signature found")

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self


def patch_pyfdb(monkeypatch, fdb):
    """Make ``earthkit.data.sources.fdb`` see ``fdb`` in place of ``pyfdb.FDB``."""
    module = load_fdb_source_module()
    monkeypatch.setattr(module, "pyfdb", types.SimpleNamespace(FDB=fdb), raising=False)
    return module


@pytest.mark.parametrize(
    "fdb_cls,expected_name",
    [
        pytest.param(_FdbUserconfig, "userconfig", id="pyfdb-4-signature"),
        pytest.param(_FdbUserConfig, "user_config", id="pyfdb-5-signature"),
        pytest.param(_FdbAppConfig, "app_config", id="current-signature"),
        pytest.param(_FdbAllNames, "app_config", id="current-signature-with-deprecated-aliases"),
    ],
)
def test_open_fdb_passes_app_config_under_the_newest_name(monkeypatch, fdb_cls, expected_name):
    """open_fdb() hands the application config to pyfdb under the newest name its signature accepts."""
    module = patch_pyfdb(monkeypatch, fdb_cls)
    fdb_cls.calls.clear()

    fdb = module.open_fdb({"config": {"type": "local"}, "app_config": "the-application-config"})

    assert isinstance(fdb, fdb_cls)
    assert len(fdb_cls.calls) == 1
    given = {k: v for k, v in fdb_cls.calls[0].items() if v is not None}
    assert given == {"config": {"type": "local"}, expected_name: "the-application-config"}


def test_open_fdb_without_app_config(monkeypatch):
    """open_fdb() leaves the options alone when no application config is given."""
    module = patch_pyfdb(monkeypatch, _FdbAppConfig)
    _FdbAppConfig.calls.clear()

    module.open_fdb({"config": {"type": "local"}})

    assert _FdbAppConfig.calls == [{"config": {"type": "local"}, "app_config": None}]


def test_open_fdb_unreadable_signature_falls_back_to_user_config(monkeypatch):
    """With an unreadable pyfdb signature open_fdb() uses "user_config", accepted by every pyfdb >= 5."""
    standin = _FdbUnreadableSignature()
    module = patch_pyfdb(monkeypatch, standin)

    fdb = module.open_fdb({"config": {"type": "local"}, "app_config": "the-application-config"})

    assert fdb is standin
    assert standin.calls == [{"config": {"type": "local"}, "user_config": "the-application-config"}]


@pytest.mark.parametrize("alias", ["user_config", "userconfig"])
def test_fdb_source_deprecated_alias_becomes_app_config(alias):
    """The deprecated aliases reach the pyfdb options renamed to ``app_config``, once warned."""
    module = load_fdb_source_module()

    with pytest.warns(DeprecationWarning, match=rf"'{alias}' is deprecated"):
        src = module.FDBSource(make_request(), config={"type": "local"}, **{alias: {"engine": "toc"}})

    # renamed, so that the lazy retrieval through the FDBRetriever does not warn again
    assert src._fdb_kwargs == {"config": {"type": "local"}, "app_config": {"engine": "toc"}}


def test_fdb_source_app_config_no_deprecation():
    """Building the source with ``app_config`` warns about nothing."""
    module = load_fdb_source_module()

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        module.FDBSource(make_request(), config={"type": "local"}, app_config={"engine": "toc"})


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param({"app_config": {"a": 1}, "user_config": {"b": 1}}, id="app-plus-user"),
        pytest.param({"app_config": {"a": 1}, "userconfig": {"b": 1}}, id="app-plus-legacy"),
        pytest.param({"user_config": {"b": 1}, "userconfig": {"c": 1}}, id="user-plus-legacy"),
        pytest.param({"app_config": {"a": 1}, "user_config": {"b": 1}, "userconfig": {"c": 1}}, id="all-three"),
    ],
)
def test_fdb_app_config_multiple_names_error(kwargs):
    """Giving the application config under two or more names is an error."""
    # make from_source() find the source module even when the real pyfdb is not usable
    load_fdb_source_module()

    with pytest.raises(ValueError, match="Specify only one"):
        from_source("fdb", request=make_request(), config={"type": "local"}, stream=False, **kwargs)


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
