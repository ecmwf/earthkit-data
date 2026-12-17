#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import os
import subprocess
import sys
import types
import warnings

import numpy as np
import pytest

from earthkit.data import from_source
from earthkit.data.core.temporary import temp_directory
from earthkit.data.encoders.grib import GribEncoder
from earthkit.data.targets import to_target
from earthkit.data.targets.fdb import FDBTarget
from earthkit.data.utils.testing import NO_FDB, earthkit_examples_file, earthkit_test_data_file

APP_CONFIG = {"engine": "toc"}

APP_CONFIG_NAMES = ("app_config", "user_config", "userconfig")

DEPRECATED_APP_CONFIG_NAMES = ("user_config", "userconfig")

TEST_GRIB_REQUEST = {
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


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"encoder": "grib"},
        {"encoder": GribEncoder()},
    ],
)
@pytest.mark.parametrize("direct_call", [True, False])
def test_target_fdb_grib_core(kwargs, direct_call):
    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    vals_ref = ds.values[:, :4]

    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))

        if direct_call:
            to_target("fdb", config=config, data=ds, **kwargs)
        else:
            ds.to_target("fdb", config=config, **kwargs)

        # target = FDBTarget(config=config)
        # if per_field:
        #     target.write(ds[0])
        #     target.write(ds[1])
        # else:
        #     target.write(ds)

        # target.flush()

        ds1 = from_source("fdb", TEST_GRIB_REQUEST, config=config, stream=False).to_fieldlist()
        assert len(ds) == len(ds1)
        assert ds1.metadata("shortName") == ["2t", "msl"]
        assert np.allclose(ds1.values[:, :4], vals_ref)


@pytest.mark.skipif(NO_FDB, reason="No access to FDB")
@pytest.mark.parametrize("per_field", [True, False])
def test_target_fdb_grib_direct_api(per_field):
    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()
    vals_ref = ds.values[:, :4]

    with temp_directory() as tmpdir:
        config = make_fdb_config(os.path.join(tmpdir, "_fdb"))

        target = FDBTarget(config=config)
        if per_field:
            target.write(ds[0])
            target.write(ds[1])
        else:
            target.write(ds)

        target.flush()

        ds1 = from_source("fdb", TEST_GRIB_REQUEST, config=config, stream=False).to_fieldlist()
        assert len(ds) == len(ds1)
        assert ds1.metadata("shortName") == ["2t", "msl"]
        assert np.allclose(ds1.values[:, :4], vals_ref)


class FakeFDB:
    """Stand-in for ``pyfdb.FDB``, so that the tests below do not need an FDB installation."""

    def __init__(self):
        self.archived = []
        self.flushes = 0

    def archive(self, data):
        self.archived.append(data)

    def flush(self):
        self.flushes += 1


@pytest.fixture
def fake_fdb(monkeypatch):
    """Make :class:`FDBTarget` create a :class:`FakeFDB` instead of a ``pyfdb.FDB``.

    ``earthkit.data.sources.fdb``, where the target gets its ``open_fdb()`` from, is replaced in
    ``sys.modules``, because importing it requires ``pyfdb`` to be installed. The returned dict is
    filled with the keyword arguments ``open_fdb()`` received and with the fake FDB written to.
    """
    created = {}

    def open_fdb(fdb_kwargs):
        created["kwargs"] = dict(fdb_kwargs)
        fdb = FakeFDB()
        created["fdb"] = fdb
        return fdb

    module = types.ModuleType("earthkit.data.sources.fdb")
    module.open_fdb = open_fdb
    monkeypatch.setitem(sys.modules, "earthkit.data.sources.fdb", module)
    return created


def write_to_fdb(ds, direct_call, **kwargs):
    if direct_call:
        to_target("fdb", data=ds, **kwargs)
    else:
        ds.to_target("fdb", **kwargs)


def test_target_fdb_app_config():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        target = FDBTarget(config={"type": "local"}, app_config=APP_CONFIG)

    assert [w for w in caught if issubclass(w.category, DeprecationWarning)] == []
    assert target._fdb_kwargs == {"config": {"type": "local"}, "app_config": APP_CONFIG}


@pytest.mark.parametrize("name", DEPRECATED_APP_CONFIG_NAMES)
def test_target_fdb_app_config_deprecated_alias(name):
    with pytest.warns(DeprecationWarning, match=f"'{name}' is deprecated, use 'app_config' instead") as record:
        target = FDBTarget(**{name: APP_CONFIG})

    assert record[0].filename == __file__, "the warning must point at the code using the deprecated kwarg"
    assert target._fdb_kwargs == {"app_config": APP_CONFIG}


@pytest.mark.parametrize(
    "names",
    [
        ("app_config", "user_config"),
        ("app_config", "userconfig"),
        ("user_config", "userconfig"),
    ],
)
def test_target_fdb_app_config_only_one(names):
    kwargs = {name: {name: 1} for name in names}
    with pytest.raises(ValueError, match="Specify only one of 'app_config', 'user_config' or 'userconfig'"):
        FDBTarget(**kwargs)


def test_target_fdb_open_fdb_gets_app_config(fake_fdb):
    target = FDBTarget(config={"type": "local"}, app_config=APP_CONFIG)

    assert target.fdb is fake_fdb["fdb"]
    assert fake_fdb["kwargs"] == {"config": {"type": "local"}, "app_config": APP_CONFIG}


@pytest.mark.parametrize("name", DEPRECATED_APP_CONFIG_NAMES)
def test_target_fdb_open_fdb_gets_app_config_from_alias(name, fake_fdb):
    with pytest.warns(DeprecationWarning, match=f"'{name}' is deprecated"):
        target = FDBTarget(**{name: APP_CONFIG})

    assert target.fdb is fake_fdb["fdb"]
    assert fake_fdb["kwargs"] == {"app_config": APP_CONFIG}


@pytest.mark.parametrize("direct_call", [True, False])
@pytest.mark.parametrize("name", APP_CONFIG_NAMES)
def test_target_fdb_app_config_to_target(name, direct_call, fake_fdb):
    # any app config kwarg the target does not consume would reach the GRIB encoder and fail there
    ds = from_source("file", earthkit_examples_file("test.grib")).to_fieldlist()

    kwargs = {"config": {"type": "local"}, name: APP_CONFIG}
    if name in DEPRECATED_APP_CONFIG_NAMES:
        with pytest.warns(DeprecationWarning, match=f"'{name}' is deprecated"):
            write_to_fdb(ds, direct_call, **kwargs)
    else:
        write_to_fdb(ds, direct_call, **kwargs)

    assert fake_fdb["kwargs"] == {"config": {"type": "local"}, "app_config": APP_CONFIG}
    fdb = fake_fdb["fdb"]
    assert len(fdb.archived) == len(ds)
    assert all(data[:4] == b"GRIB" for data in fdb.archived)
    assert fdb.flushes == 1


def test_target_fdb_pyfdb_import_is_lazy():
    # neither importing the module nor creating the target may need pyfdb
    code = (
        "import sys\n"
        "import earthkit.data.targets.fdb as m\n"
        "assert not [k for k in sys.modules if k.startswith('pyfdb')], 'pyfdb got imported'\n"
        "m.FDBTarget(fdb=object(), app_config={'x': 1})\n"
        "assert not [k for k in sys.modules if k.startswith('pyfdb')], 'pyfdb got imported'\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
