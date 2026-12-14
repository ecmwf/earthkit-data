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

import pytest

from earthkit.data import cache, config, from_source
from earthkit.data.core.caching import cache_file
from earthkit.data.core.temporary import temp_directory
from earthkit.data.sources.helpers import _from_dummy_source
from earthkit.data.utils.testing import earthkit_examples_file, earthkit_remote_examples_file


def check_cache_files(dir_path, managed=True):
    def touch(target, args):
        assert args["foo"] in (1, 2)
        with open(target, "w"):
            pass

    path1 = cache_file(
        "test_cache",
        touch,
        {"foo": 1},
        extension=".test",
    )

    path2 = cache_file(
        "test_cache",
        touch,
        {"foo": 2},
        extension=".test",
    )

    assert os.path.exists(path1)
    assert os.path.exists(path2)
    assert os.path.dirname(path1) == dir_path
    assert os.path.dirname(path1) == dir_path
    assert path1 != path2

    if managed:
        cnt = 0
        for f in cache.entries():
            if f["owner"] == "test_cache":
                cnt += 1

        assert cnt == 2


@pytest.mark.cache
def test_cache_1():
    with config.temporary():
        config.set("maximum-cache-disk-usage", "99%")
        cache.purge(matcher=lambda e: ["owner"] == "test_cache")
        check_cache_files(config.get("user-cache-directory"))


# 1GB ram disk on MacOS (blocks of 512 bytes)
# diskutil erasevolume HFS+ "RAMDisk" `hdiutil attach -nomount ram://2097152`
@pytest.mark.skipif(not os.path.exists("/Volumes/RAMDisk"), reason="No RAM disk")
def test_cache_4():
    with config.temporary():
        config.set("cache-directory", "/Volumes/RAMDisk/earthkit_data")
        config.set("maximum-cache-disk-usage", "90%")
        for n in range(10):
            _from_dummy_source("zeros", size=100 * 1024 * 1024, n=n)


def test_cache_policy():
    with temp_directory() as user_dir:
        # cache = user dir
        with config.temporary():
            config.set({"cache-policy": "user", "user-cache-directory": user_dir})
            assert config.get("cache-policy") == "user"
            assert config.get("user-cache-directory") == user_dir
            assert cache.policy.managed() is True
            cache_dir = cache.policy.directory()
            assert cache_dir == user_dir
            assert os.path.exists(cache_dir)
            check_cache_files(cache_dir)

            # cache = temporary with auto generated path
            with config.temporary({"cache-policy": "temporary", "temporary-cache-directory-root": None}):
                assert config.get("cache-policy") == "temporary"
                assert config.get("temporary-cache-directory-root") is None
                assert cache.policy.managed() is True
                cache_dir = cache.policy.directory()
                assert os.path.exists(cache_dir)
                check_cache_files(cache_dir)

            # cache = user dir (again)
            assert config.get("cache-policy") == "user"
            assert config.get("user-cache-directory") == user_dir
            assert cache.policy.managed() is True
            cache_dir = cache.policy.directory()
            assert cache_dir == user_dir
            assert os.path.exists(cache_dir)
            check_cache_files(cache_dir)

            # cache = temporary with user defined root path
            with temp_directory() as root_dir:
                with config.temporary({
                    "cache-policy": "temporary",
                    "temporary-cache-directory-root": root_dir,
                }):
                    assert config.get("cache-policy") == "temporary"
                    assert config.get("temporary-cache-directory-root") == root_dir
                    assert cache.policy.managed() is True
                    cache_dir = cache.policy.directory()
                    assert os.path.exists(cache_dir)
                    os.path.dirname(cache_dir) == root_dir
                    check_cache_files(cache_dir)

            # cache = off
            with config.temporary("cache-policy", "off"):
                assert config.get("cache-policy") == "off"
                assert config.get("user-cache-directory") == user_dir
                assert cache.policy.managed() is False

                cache_dir = cache.policy.directory()
                assert os.path.exists(cache_dir)
                check_cache_files(cache_dir, managed=False)

            # cache = user dir (again)
            assert config.get("cache-policy") == "user"
            assert config.get("user-cache-directory") == user_dir
            assert cache.policy.managed() is True
            cache_dir = cache.policy.directory()
            assert cache_dir == user_dir
            assert os.path.exists(cache_dir)
            check_cache_files(cache_dir)


def test_url_source_no_cache():
    with config.temporary("cache-policy", "off"):
        ds = from_source(
            "url",
            earthkit_remote_examples_file("test.grib"),
        ).to_fieldlist()
        assert len(ds) == 2


@pytest.mark.long_test
@pytest.mark.download
def test_cache_hash_model_source():
    with config.temporary("cache-policy", "user"):
        request1 = {"resol": "0p25", "step": [96], "type": "fc", "param": "2t", "model": "ifs"}
        request2 = {"resol": "0p25", "step": [96], "type": "fc", "param": "2t", "model": "aifs-single"}
        request3 = {"source": "azure", "resol": "0p25", "step": [96], "type": "fc", "param": "2t", "model": "ifs"}
        ds_1 = from_source("ecmwf-open-data", **request1)
        ds_2 = from_source("ecmwf-open-data", **request2)
        ds_3 = from_source("ecmwf-open-data", **request3)
    assert ds_1.path != ds_2.path
    assert ds_1.path != ds_3.path


def test_grib_no_cache():
    with config.temporary("cache-policy", "off"):
        ds = from_source("file", earthkit_examples_file("tuv_pl.grib")).to_fieldlist()
        assert len(ds) == 18

        f = ds[3]
        assert f.metadata("param") == "t"


@pytest.mark.parametrize("index_cache", [True, False])
def test_grib_offset_index_cache(index_cache):
    s = {"cache-policy": "temporary", "use-message-position-index-cache": index_cache}
    with config.temporary(s):
        ds = from_source("file", earthkit_examples_file("tuv_pl.grib")).to_fieldlist()
        assert len(ds) == 18

        f = ds[3]
        assert f.metadata("param") == "t", f"index-cache={index_cache}"


# See github #155. This test can hang so we must set a timeout.
@pytest.mark.no_cache_init
@pytest.mark.timeout(20)
def test_cache_with_log_debug(caplog):
    import logging

    # the cache must not be initialised at this point
    assert cache._policy is None
    assert cache._manager is None

    caplog.set_level(logging.DEBUG)
    LOG = logging.getLogger(__name__)

    class A:
        def __repr__(self):
            d = cache.directory()
            return d

    a = A()
    LOG.debug(f"dir {a}")
    # NOTE: if we use "%s" formatting e.g. "LOG.debug("dir %s", a)"
    # the problem still occurs!


@pytest.mark.cache
def test_cache_zip_file_overwritten_1():
    with temp_directory() as tmp_dir:
        import shutil
        import zipfile

        # copy input data to work dir
        grb1_path = os.path.join(tmp_dir, "test.grib")
        shutil.copyfile(earthkit_examples_file("test.grib"), grb1_path)

        grb2_path = os.path.join(tmp_dir, "test6.grib")
        shutil.copyfile(earthkit_examples_file("test6.grib"), grb2_path)

        # first pass
        zip_path = os.path.join(tmp_dir, "test.zip")
        with zipfile.ZipFile(zip_path, "w") as zip_object:
            zip_object.write(grb1_path)

        ds = from_source("file", zip_path).to_fieldlist()
        assert len(ds) == 2
        ds_path = ds.path

        # second pass - same zip file, the grib should be read
        #  from the cache
        ds1 = from_source("file", zip_path).to_fieldlist()
        assert len(ds1) == 2
        assert ds1.path == ds_path

        # third pass - same zipfile path with different contents
        with zipfile.ZipFile(zip_path, "w") as zip_object:
            zip_object.write(grb2_path)

        ds2 = from_source("file", zip_path).to_fieldlist()
        assert len(ds2) == 6
        assert ds2.path != ds_path


@pytest.mark.cache
def test_cache_zip_file_changed_modtime():
    with temp_directory() as tmp_dir:
        import shutil
        import zipfile

        # copy input data to work dir
        grb1_path = os.path.join(tmp_dir, "test.grib")
        shutil.copyfile(earthkit_examples_file("test.grib"), grb1_path)

        # first pass
        zip_path = os.path.join(tmp_dir, "test.zip")
        with zipfile.ZipFile(zip_path, "w") as zip_object:
            zip_object.write(grb1_path)

        ds = from_source("file", zip_path).to_fieldlist()
        assert len(ds) == 2
        ds_path = ds.path

        # second pass - changed modtime
        st = os.stat(zip_path)
        m_time = (st.st_atime_ns + 10, st.st_mtime_ns + 10)
        os.utime(zip_path, ns=m_time)
        ds2 = from_source("file", zip_path).to_fieldlist()
        assert len(ds2) == 2
        assert ds2.path != ds_path


@pytest.mark.parametrize("policy", ["user", "temporary"])
def test_cache_management(policy):
    with temp_directory() as tmp_dir_path:
        with config.temporary():
            if policy == "user":
                config.set({"cache-policy": "user", "user-cache-directory": tmp_dir_path})
                assert cache.directory() == tmp_dir_path
            elif policy == "temporary":
                config.set({
                    "cache-policy": "temporary",
                    "temporary-cache-directory-root": tmp_dir_path,
                })
                assert os.path.dirname(cache.directory()) == tmp_dir_path
            else:
                assert False

            data_size = 10 * 1024

            # create 3 files existing only in the cache
            r = []
            for n in range(3):
                r.append(_from_dummy_source("zeros", size=data_size, n=n))

            for ds in r:
                assert os.path.exists(ds._source.path)
                assert os.path.dirname(ds._source.path) == cache.directory()

            # check cache contents
            num, size = cache.summary_dump_database()
            assert num == 3
            assert size == 3 * data_size
            assert len(cache.entries()) == 3

            for i, x in enumerate(cache.entries()):
                assert x["size"] == data_size
                assert x["owner"] == "dummy-source"
                assert x["args"] == {"size": data_size, "n": i}
                latest_path = x["path"]

            # limit cache size so that only one file should remain
            config.set({"maximum-cache-size": "12K", "maximum-cache-disk-usage": None})

            num, size = cache.summary_dump_database()
            assert num == 1
            assert size == data_size
            assert len(cache.entries()) == 1
            for x in cache.entries():
                assert x["size"] == data_size
                assert x["owner"] == "dummy-source"
                assert x["args"] == {"size": data_size, "n": 2}
                x["path"] == latest_path
                break

            # purge the cache
            r = None
            cache.purge()
            num, size = cache.summary_dump_database()
            assert num == 0
            assert size == 0
            assert len(cache.entries()) == 0


def test_cache_housekeeping_ignores_vanished_files(monkeypatch):
    # Regression test: a file which disappears between os.listdir() and os.stat()
    # during cache housekeeping (e.g. the ".tmp"/".lock" files of a concurrent
    # cache operation) must not be registered as an orphan. Such an entry would
    # keep an unknown size (NULL) forever, since neither the size update nor
    # _decache can pick it up, and it corrupts cache.summary_dump_database().
    import earthkit.data.core.caching as caching

    def touch(target, args):
        with open(target, "w"):
            pass

    ghost = "vanished-ghost-file"
    real_listdir = os.listdir
    real_stat = os.stat

    def listdir_with_ghost(top):
        return list(real_listdir(top)) + [ghost]

    def stat_fail_on_ghost(path, *args, **kwargs):
        if str(path).endswith(ghost):
            raise FileNotFoundError(path)
        return real_stat(path, *args, **kwargs)

    with temp_directory() as tmp_dir_path:
        with config.temporary():
            config.set({"cache-policy": "user", "user-cache-directory": tmp_dir_path})

            path = cache_file("test_cache", touch, {"foo": 1}, extension=".test")
            assert os.path.exists(path)

            monkeypatch.setattr(caching.os, "listdir", listdir_with_ghost)
            monkeypatch.setattr(caching.os, "stat", stat_fail_on_ghost)

            # both calls are executed on the cache manager thread, in queue order
            cache._housekeeping()
            num, size = cache.summary_dump_database()

            assert num == 1
            assert size == 0


def test_cache_disk_usage_eviction_only_when_reachable(monkeypatch):
    # Regression test for the 'maximum-cache-disk-usage' guard: when the disk
    # usage cannot be brought below the limit by the cache alone (the shortfall
    # is bigger than the entire cache, e.g. because the excess usage is caused
    # by data outside the cache) nothing may be evicted, otherwise every new
    # cache file would delete older cache files the current process may still
    # be using. When the limit is reachable, eviction must still be triggered.
    # The filesystem usage is faked so the test does not depend on the real
    # disk state.
    import earthkit.data.core.caching as caching

    class FakeDiskUsage:
        def __init__(self, percent, total):
            self.percent = percent
            self.total = total

    def create_file(target, args):
        with open(target, "wb") as f:
            f.write(b"0" * args["nbytes"])

    def check_size_and_wait():
        # the cache manager thread runs a single FIFO queue, so the synchronous
        # cache.size() call below returns only after the enqueued check has run
        cache.check_size()
        cache.size()

    monkeypatch.setattr(caching, "disk_usage", lambda path: FakeDiskUsage(percent=95, total=100))

    with temp_directory() as tmp_dir_path:
        with config.temporary():
            config.set({
                "cache-policy": "user",
                "user-cache-directory": tmp_dir_path,
                "maximum-cache-disk-usage": "90%",
                "maximum-cache-size": None,
            })

            # disk usage 95%, limit 90%, fake disk of 100 bytes -> the cache
            # must free 5 bytes to make the disk usage reach the limit
            delta = 5

            manager = cache._manager
            decache_calls = []
            real_decache = manager._decache

            def spy_decache(bytes, purge=False):
                decache_calls.append(bytes)
                return real_decache(bytes, purge=purge)

            monkeypatch.setattr(manager, "_decache", spy_decache)

            # --- cache smaller than the shortfall: no eviction, the file
            # returned to the caller must survive any number of checks
            decache_calls.clear()
            p4 = cache_file("test_cache", create_file, {"nbytes": 4}, extension=".test")
            check_size_and_wait()
            assert decache_calls == []
            assert os.path.exists(p4)
            assert len(cache.entries()) == 1

            # --- cache equal to the shortfall: reachable, eviction runs
            decache_calls.clear()
            p1 = cache_file("test_cache", create_file, {"nbytes": 1}, extension=".test")
            check_size_and_wait()
            assert os.path.exists(p1)
            assert any(b == delta for b in decache_calls)
            assert all(b == delta for b in decache_calls)

            # --- cache larger than the shortfall: reachable, eviction runs
            decache_calls.clear()
            p6 = cache_file("test_cache", create_file, {"nbytes": 6}, extension=".test")
            check_size_and_wait()
            assert os.path.exists(p6)
            assert any(b == delta for b in decache_calls)
            assert all(b == delta for b in decache_calls)


@pytest.mark.cache
def test_cache_force():
    import time

    def _force_true(args, path, owner_data):
        time.sleep(0.001)
        return True

    def _force_false(args, path, owner_data):
        time.sleep(0.001)
        return False

    data_size = 10 * 1024
    ds = _from_dummy_source("zeros", size=data_size, n=0)
    st = os.stat(ds._source.path)
    m_time_ref = st.st_mtime_ns

    ds1 = _from_dummy_source("zeros", size=data_size, n=0)
    assert ds1._source.path == ds._source.path
    st = os.stat(ds1._source.path)
    m_time = st.st_mtime_ns
    assert m_time == m_time_ref

    ds2 = _from_dummy_source("zeros", force=_force_false, size=data_size, n=0)
    assert ds2._source.path == ds._source.path
    st = os.stat(ds2._source.path)
    m_time = st.st_mtime_ns
    assert m_time == m_time_ref

    ds3 = _from_dummy_source("zeros", force=_force_true, size=data_size, n=0)
    assert ds3._source.path == ds._source.path
    st = os.stat(ds3._source.path)
    m_time = st.st_mtime_ns
    assert m_time != m_time_ref
    m_time_ref = m_time

    ds4 = _from_dummy_source("zeros", size=data_size, n=0)
    assert ds4._source.path == ds._source.path
    st = os.stat(ds4._source.path)
    m_time = st.st_mtime_ns
    assert m_time == m_time_ref


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
