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
from unittest.mock import MagicMock

import pytest

pytest.importorskip("ecmwf.datastores")

from earthkit.data import config, from_source  # noqa: E402
from earthkit.data.sources import dss as dss_module  # noqa: E402
from earthkit.data.sources.dss import DSSAPIKeyPrompt, DSSRetriever, client  # noqa: E402

NO_DSS = not (
    os.path.exists(os.path.expanduser(os.getenv("ECMWF_DATASTORES_RC_FILE") or "~/.ecmwfdatastoresrc"))
    or (os.getenv("ECMWF_DATASTORES_URL") and os.getenv("ECMWF_DATASTORES_KEY"))
)

RC_CONTENT = {
    "url": "https://datastores.example.invalid/api",
    "key": "abcdef01-0000-1111-2222-0123456789ab",
}


@pytest.fixture
def tmp_rcfile(monkeypatch, tmp_path):
    """Point the DSS RC file at a (non-existing) temporary file and unset the
    environment variables of ecmwf-datastores-client.

    Ensures the offline tests never read or write the real ~/.ecmwfdatastoresrc.
    """
    rcfile = tmp_path / ".ecmwfdatastoresrc"
    monkeypatch.setenv("ECMWF_DATASTORES_RC_FILE", str(rcfile))
    monkeypatch.delenv("ECMWF_DATASTORES_URL", raising=False)
    monkeypatch.delenv("ECMWF_DATASTORES_KEY", raising=False)
    return rcfile


def write_rc(path, content=RC_CONTENT):
    with open(path, "w") as f:
        DSSAPIKeyPrompt().save(content, f)


@pytest.fixture
def fake_client_cls(monkeypatch):
    fake = MagicMock(name="ecmwf.datastores.Client")
    monkeypatch.setattr(dss_module, "Client", fake)
    return fake


def test_dss_positional_request_rejected(tmp_rcfile):
    with pytest.raises(TypeError):
        DSSRetriever("reanalysis-era5-single-levels", {"variable": "2t"})
    with pytest.raises(TypeError):
        from_source("dss", "reanalysis-era5-single-levels", {"variable": "2t"})


def test_dss_request_as_kwargs_rejected(tmp_rcfile):
    with pytest.raises(TypeError):
        DSSRetriever("reanalysis-era5-single-levels", variable="2t")
    with pytest.raises(TypeError):
        from_source("dss", "reanalysis-era5-single-levels", variable="2t")


def test_dss_missing_request_rejected(tmp_rcfile):
    with pytest.raises(TypeError):
        DSSRetriever("reanalysis-era5-single-levels")
    with pytest.raises(TypeError):
        from_source("dss", "reanalysis-era5-single-levels")


def test_dss_rcfile_follows_env(monkeypatch):
    monkeypatch.delenv("ECMWF_DATASTORES_RC_FILE", raising=False)
    assert DSSAPIKeyPrompt().rcfile == "~/.ecmwfdatastoresrc"
    monkeypatch.setenv("ECMWF_DATASTORES_RC_FILE", "/some/where/rc")
    assert DSSAPIKeyPrompt().rcfile == "/some/where/rc"


def test_dss_rcfile_format_is_read_by_the_client(tmp_rcfile):
    # The file written by the prompt must be the one ecmwf-datastores-client parses
    from ecmwf.datastores import config as dss_config

    write_rc(tmp_rcfile)
    assert dss_config.read_config(str(tmp_rcfile)) == RC_CONTENT
    with open(tmp_rcfile) as f:
        assert DSSAPIKeyPrompt().load(f) == RC_CONTENT


def test_dss_client_prompt_false_without_config(tmp_rcfile, monkeypatch, fake_client_cls):
    # prompt=False must never ask the user and raise an error naming the rc file
    assert not tmp_rcfile.exists()
    ask = MagicMock(name="ask_user_and_save")
    monkeypatch.setattr(DSSAPIKeyPrompt, "ask_user_and_save", ask)

    with pytest.raises(FileNotFoundError) as ei:
        client(False)

    assert str(tmp_rcfile) in str(ei.value)
    assert "ECMWF_DATASTORES_URL" in str(ei.value)
    ask.assert_not_called()
    fake_client_cls.assert_not_called()


def test_dss_client_prompt_true_without_config_asks(tmp_rcfile, monkeypatch, fake_client_cls):
    ask = MagicMock(name="ask_user_and_save", return_value=dict(RC_CONTENT))
    monkeypatch.setattr(DSSAPIKeyPrompt, "ask_user_and_save", ask)

    c = client(True)

    ask.assert_called_once_with()
    # the answers are passed on, so the client does not depend on where they were saved
    fake_client_cls.assert_called_once_with(url=RC_CONTENT["url"], key=RC_CONTENT["key"])
    assert c is fake_client_cls.return_value


def test_dss_client_prompt_saves_rcfile(tmp_rcfile, monkeypatch, fake_client_cls):
    # the answers are saved to the file the client reads
    monkeypatch.setattr(DSSAPIKeyPrompt, "ask_user", lambda self: dict(RC_CONTENT))

    client(True)

    with open(tmp_rcfile) as f:
        assert DSSAPIKeyPrompt().load(f) == RC_CONTENT


@pytest.mark.parametrize("use_prompt", [True, False])
def test_dss_client_with_rcfile(tmp_rcfile, monkeypatch, fake_client_cls, use_prompt):
    write_rc(tmp_rcfile)
    ask = MagicMock(name="ask_user_and_save")
    monkeypatch.setattr(DSSAPIKeyPrompt, "ask_user_and_save", ask)

    c = client(use_prompt)

    # the client reads the configuration itself
    fake_client_cls.assert_called_once_with(url=None, key=None)
    ask.assert_not_called()
    assert c is fake_client_cls.return_value


@pytest.mark.parametrize("use_prompt", [True, False])
def test_dss_client_with_env(tmp_rcfile, monkeypatch, fake_client_cls, use_prompt):
    monkeypatch.setenv("ECMWF_DATASTORES_URL", RC_CONTENT["url"])
    monkeypatch.setenv("ECMWF_DATASTORES_KEY", RC_CONTENT["key"])
    ask = MagicMock(name="ask_user_and_save")
    monkeypatch.setattr(DSSAPIKeyPrompt, "ask_user_and_save", ask)

    client(use_prompt)

    fake_client_cls.assert_called_once_with(url=None, key=None)
    ask.assert_not_called()


@pytest.mark.parametrize("use_prompt", [True, False])
def test_dss_client_with_explicit_credentials(tmp_rcfile, monkeypatch, fake_client_cls, use_prompt):
    ask = MagicMock(name="ask_user_and_save")
    monkeypatch.setattr(DSSAPIKeyPrompt, "ask_user_and_save", ask)

    client(use_prompt, url="https://other.invalid/api", key="0123")

    fake_client_cls.assert_called_once_with(url="https://other.invalid/api", key="0123")
    ask.assert_not_called()


def test_dss_retriever_client_forwards_options(monkeypatch):
    seen = []
    monkeypatch.setattr(dss_module, "client", lambda use_prompt, url, key: seen.append((use_prompt, url, key)))

    # constructed with __new__ to avoid triggering a retrieval; the test only
    # checks that client() forwards the options to the module level client()
    for prompt, url, key in ((True, None, None), (False, "https://other.invalid/api", "0123")):
        s = DSSRetriever.__new__(DSSRetriever)
        s.prompt = prompt
        s._url = url
        s._key = key
        s.client()

    assert seen == [(True, None, None), (False, "https://other.invalid/api", "0123")]


class FakeResults:
    location = "https://datastores.example.invalid/api/retrieve/v1/jobs/abc/results/data.grib"

    def download(self, target=None):
        with open(target, "wb") as f:
            f.write(b"fake dss payload")
        return target


class FakeRemote:
    request_id = "abcdef01-0000-1111-2222-0123456789ab"

    def get_results(self):
        return FakeResults()


class FakeDSSClient:
    def __init__(self):
        self.submitted = []

    def submit(self, dataset, request):
        self.submitted.append((dataset, dict(request)))
        return FakeRemote()


@pytest.mark.parametrize(
    "request_arg,expected",
    [
        (dict(variable="2t", year="1991"), [dict(variable="2t", year="1991")]),
        (
            [dict(variable="2t", year="1991"), dict(variable="msl", year="1991")],
            [dict(variable="2t", year="1991"), dict(variable="msl", year="1991")],
        ),
        (
            (dict(variable="2t", year="1991"), dict(variable="msl", year="1991")),
            [dict(variable="2t", year="1991"), dict(variable="msl", year="1991")],
        ),
        (
            dict(variable="2t", time=["00:00", "12:00"], split_on="time"),
            [
                # RequestBuilder wraps each split value in a tuple (itertools.product)
                dict(variable="2t", time=("00:00",)),
                dict(variable="2t", time=("12:00",)),
            ],
        ),
    ],
    ids=["dict", "list", "tuple", "split_on"],
)
def test_dss_request_shapes(tmp_rcfile, monkeypatch, tmp_path, request_arg, expected):
    # Offline test: the client is mocked so no credentials or network access
    # are needed. The cache is isolated in a temporary directory.
    fake_client = FakeDSSClient()
    monkeypatch.setattr(DSSRetriever, "client", lambda self: fake_client)

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        s = DSSRetriever("reanalysis-era5-single-levels", request=request_arg)

    assert [r for _, r in fake_client.submitted] == expected
    assert all(dataset == "reanalysis-era5-single-levels" for dataset, _ in fake_client.submitted)
    paths = s.path if isinstance(s.path, (list, tuple)) else [s.path]
    assert len(paths) == len(expected)
    for p in paths:
        with open(p, "rb") as f:
            assert f.read() == b"fake dss payload"


@pytest.mark.parametrize(
    "area",
    ["50/-50/20/50", (50, -50, 20, 50), [50.0, -50.0, 20.0, 50.0], {"north": 50, "west": -50}],
    ids=["str", "tuple", "list", "dict"],
)
def test_dss_area_is_not_normalised(tmp_rcfile, monkeypatch, tmp_path, area):
    # The request reaches the server as the user wrote it: no bounding box normalisation
    fake_client = FakeDSSClient()
    monkeypatch.setattr(DSSRetriever, "client", lambda self: fake_client)

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        DSSRetriever("reanalysis-era5-single-levels", request=dict(variable="2t", area=area))

    assert fake_client.submitted == [("reanalysis-era5-single-levels", dict(variable="2t", area=area))]


def test_dss_dataset_must_be_str(tmp_rcfile):
    with pytest.raises(TypeError):
        DSSRetriever(["reanalysis-era5-single-levels"], request=dict(variable="2t"))


def test_dss_cache(tmp_rcfile, monkeypatch, tmp_path):
    fake_client = FakeDSSClient()
    monkeypatch.setattr(DSSRetriever, "client", lambda self: fake_client)
    request = dict(variable="2t", year="1991", data_format="grib")

    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        s1 = DSSRetriever("reanalysis-era5-single-levels", request=request)
        s2 = DSSRetriever("reanalysis-era5-single-levels", request=request)
        # an explicit url may point to another data store, so it is part of the cache key
        s3 = DSSRetriever("reanalysis-era5-single-levels", request=request, url="https://other.invalid/api")

    assert len(fake_client.submitted) == 2
    assert s1.path == s2.path
    assert s1.path != s3.path
    assert all(p.endswith(".grib") for p in s1.path)


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_DSS, reason="No access to DSS")
@pytest.mark.parametrize("prompt", [True, False])
def test_dss_grib(prompt):
    s = from_source(
        "dss",
        "reanalysis-era5-single-levels",
        request=dict(
            variable=["2m_temperature", "mean_sea_level_pressure"],
            product_type="reanalysis",
            area=[50, -50, 20, 50],
            date="2012-12-12",
            time="12:00",
            data_format="grib",
        ),
        prompt=prompt,
    ).to_fieldlist()
    assert len(s) == 2


@pytest.mark.long_test
@pytest.mark.download
@pytest.mark.skipif(NO_DSS, reason="No access to DSS")
def test_dss_split_on():
    s = from_source(
        "dss",
        "reanalysis-era5-single-levels",
        request=dict(
            variable=["2m_temperature", "mean_sea_level_pressure"],
            product_type="reanalysis",
            area=[50, -50, 20, 50],
            date="2012-12-12",
            time="12:00",
            data_format="grib",
            split_on="variable",
        ),
    ).to_fieldlist()
    assert len(s) == 2


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
