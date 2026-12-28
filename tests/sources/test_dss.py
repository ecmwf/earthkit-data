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

    # The requests can be submitted in parallel, so in any order
    assert sorted(repr(r) for _, r in fake_client.submitted) == sorted(repr(r) for r in expected)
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


# ---------------------------------------------------------------------------------------
# Licences and site policies
# ---------------------------------------------------------------------------------------

# The 403 bodies are the ones the server sends
DATASET_LICENCE_403 = {
    "type": "permission denied",
    "title": "required licences not accepted",
    "status": 403,
    "detail": "Not all the required licences have been accepted; please visit "
    "https://datastores.example.invalid/datasets/s2s-forecasts?tab=download#manage-licences "
    "to accept the required licence(s).",
}
SITE_POLICY_403 = {
    "type": "permission denied",
    "title": "user didn't accept all required site policies",
    "status": 403,
    "detail": "Missing policies are: Terms of use of the ECMWF Data Store (rev. 12)",
}
MAINTENANCE_403 = {
    "type": "permission denied",
    "title": "permission denied",
    "status": 403,
    "detail": "Download temporarily closed due to planned system session.",
}

S2S_LICENCE_LINK = {
    "rel": "license",
    "href": "https://example.invalid/licences/s2s-licence.pdf",
    "title": "S2S licence",
    "rev": 5,
    "id": "s2s-licence",
}
CC_BY_LINK = {
    "rel": "license",
    "href": "https://example.invalid/cc-by.pdf",
    "title": "CC-BY licence",
    "rev": 1,
    "id": "cc-by",
}
SPDX_LINK = {"rel": "license", "href": "https://spdx.org/licenses/CC-BY-4.0", "title": "CC-BY"}

PORTAL_LICENCES = [
    {"id": "terms-of-use-cds", "revision": 13, "label": "Terms of use of the Copernicus Climate Data Store"},
    {
        "id": "terms-of-use-ecds",
        "revision": 12,
        "label": "Terms of use of the ECMWF Data Store",
        "attachment_url": "https://example.invalid/terms-of-use-ecds.pdf",
    },
    {"id": "ads-data-protection-privacy-statement", "revision": 1, "label": "Data protection and privacy statement"},
    {"id": "data-protection-privacy-statement", "revision": 24, "label": "Data protection and privacy statement"},
]


def http_error(body, status=403):
    import json

    import requests

    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(body).encode()
    response.headers["Content-Type"] = "application/json"
    response.url = "https://datastores.example.invalid/api/retrieve/v1/processes/x/execution"
    return requests.HTTPError(f"{status} Client Error\n{body.get('title')}\n{body.get('detail')}", response=response)


class FakeCollection:
    def __init__(self, links):
        self.json = {"id": "x", "links": links}


class FakeLicenceClient(FakeDSSClient):
    """A DSS client rejecting the requests until the required licences are accepted.

    ``required`` maps (id, revision) to the 403 body sent while it is not accepted.
    """

    def __init__(self, required, accepted=(), links=(), always=None):
        super().__init__()
        self.required = dict(required)
        self.accepted = set(accepted)
        self.links = list(links)
        self.always = always
        self.accept_calls = []
        self.lock = __import__("threading").Lock()

    def submit(self, dataset, request):
        if self.always is not None:
            raise http_error(self.always)
        with self.lock:
            for licence, body in self.required.items():
                if licence not in self.accepted:
                    raise http_error(body)
        return super().submit(dataset, request)

    def get_accepted_licences(self, scope=None):
        return [{"id": i, "revision": r} for i, r in self.accepted]

    def get_collection(self, dataset):
        return FakeCollection(self.links)

    def get_licences(self, scope=None):
        assert scope == "portal"
        return PORTAL_LICENCES

    def accept_licence(self, licence_id, revision):
        with self.lock:
            self.accept_calls.append((licence_id, revision))
            self.accepted.add((licence_id, revision))
        return {"id": licence_id, "revision": revision}


@pytest.fixture
def offline(tmp_rcfile, tmp_path):
    with config.temporary({"cache-policy": "user", "user-cache-directory": str(tmp_path / "cache")}):
        yield


@pytest.fixture
def answers(monkeypatch):
    """Make the session interactive and answer the questions from a list."""

    def install(*replies, interactive=True):
        asked = []
        monkeypatch.setattr(dss_module, "_interactive", lambda: interactive)

        def fake_input(question):
            asked.append(question)
            return replies[len(asked) - 1]

        monkeypatch.setattr("builtins.input", fake_input)
        return asked

    return install


def s2s_client(**kwargs):
    return FakeLicenceClient(
        required={("s2s-licence", 5): DATASET_LICENCE_403},
        accepted={("cc-by", 1)},
        links=[S2S_LICENCE_LINK, CC_BY_LINK, SPDX_LINK],
        **kwargs,
    )


def retrieve_with(fake_client, monkeypatch, **kwargs):
    monkeypatch.setattr(DSSRetriever, "client", lambda self: fake_client)
    return DSSRetriever("s2s-forecasts", request=dict(param="2t"), **kwargs)


@pytest.mark.parametrize(
    "body,expected",
    [
        (DATASET_LICENCE_403, "dataset"),
        (SITE_POLICY_403, "site"),
        (MAINTENANCE_403, None),
    ],
)
def test_dss_licence_error_kind(body, expected):
    assert dss_module._licence_error_kind(http_error(body)) == expected


def test_dss_licence_error_kind_needs_a_403():
    assert dss_module._licence_error_kind(http_error(DATASET_LICENCE_403, status=400)) is None
    assert dss_module._licence_error_kind(ValueError("required licences not accepted")) is None


def test_dss_dataset_licences_from_the_catalogue():
    c = s2s_client()
    # only the links naming a data store licence: the SPDX link has no id
    assert [(x.id, x.revision) for x in dss_module.dataset_licences(c, "s2s-forecasts")] == [
        ("s2s-licence", 5),
        ("cc-by", 1),
    ]
    assert [(x.id, x.revision) for x in dss_module._missing_dataset_licences(c, "s2s-forecasts")] == [
        ("s2s-licence", 5)
    ]


def test_dss_an_older_revision_is_not_enough():
    c = s2s_client()
    c.accepted.add(("s2s-licence", 4))
    assert [(x.id, x.revision) for x in dss_module._missing_dataset_licences(c, "s2s-forecasts")] == [
        ("s2s-licence", 5)
    ]


def test_dss_site_policies_from_the_error():
    found, unknown = dss_module._missing_site_policies(FakeLicenceClient({}), http_error(SITE_POLICY_403))
    assert [(x.id, x.revision) for x in found] == [("terms-of-use-ecds", 12)]
    assert found[0].url == "https://example.invalid/terms-of-use-ecds.pdf"
    assert unknown == []


def test_dss_several_site_policies_from_the_error():
    body = dict(
        SITE_POLICY_403,
        detail="Missing policies are: Data protection and privacy statement (rev. 24), "
        "Terms of use of the ECMWF Data Store (rev. 12), Some new policy (rev. 1)",
    )
    found, unknown = dss_module._missing_site_policies(FakeLicenceClient({}), http_error(body))
    # the revision tells apart the policies with the same label
    assert [(x.id, x.revision) for x in found] == [
        ("data-protection-privacy-statement", 24),
        ("terms-of-use-ecds", 12),
    ]
    assert unknown == ["Some new policy (rev. 1)"]


def test_dss_accept_licences_option(offline, monkeypatch, answers, caplog):
    asked = answers()
    c = s2s_client()
    with caplog.at_level("WARNING", logger="earthkit.data.sources.dss"):
        s = retrieve_with(c, monkeypatch, accept_licences=True)

    assert c.accept_calls == [("s2s-licence", 5)]
    assert len(c.submitted) == 1
    assert len(s.path) == 1
    assert asked == []
    assert "s2s-licence" in caplog.text


def test_dss_licences_accepted_when_the_user_says_yes(offline, monkeypatch, answers, capsys):
    asked = answers("y")
    c = s2s_client()
    retrieve_with(c, monkeypatch)

    assert len(asked) == 1
    assert c.accept_calls == [("s2s-licence", 5)]
    assert len(c.submitted) == 1
    out = capsys.readouterr().out
    # the user is shown what is being accepted and where to read it
    assert "S2S licence" in out and "https://example.invalid/licences/s2s-licence.pdf" in out


@pytest.mark.parametrize("reply", ["n", "", "no", "maybe"])
def test_dss_licences_not_accepted_when_the_user_does_not_say_yes(offline, monkeypatch, answers, reply):
    answers(reply)
    c = s2s_client()
    with pytest.raises(dss_module.LicenceNotAcceptedError) as ei:
        retrieve_with(c, monkeypatch)

    assert c.accept_calls == []
    assert c.submitted == []
    assert [(x.id, x.revision) for x in ei.value.licences] == [("s2s-licence", 5)]
    assert isinstance(ei.value, PermissionError)


def test_dss_licences_not_asked_without_a_terminal(offline, monkeypatch, answers):
    asked = answers(interactive=False)
    c = s2s_client()
    with pytest.raises(dss_module.LicenceNotAcceptedError) as ei:
        retrieve_with(c, monkeypatch)

    assert asked == []
    assert c.accept_calls == []
    message = str(ei.value)
    assert "s2s-licence" in message and "https://example.invalid/licences/s2s-licence.pdf" in message
    assert "accept_licences=True" in message
    assert "accept_licences('s2s-forecasts')" in message
    # the server message carries the link to the web page managing the licences
    assert "manage-licences" in message


def test_dss_licences_not_asked_with_prompt_false(offline, monkeypatch, answers):
    asked = answers("y")
    c = s2s_client()
    with pytest.raises(dss_module.LicenceNotAcceptedError):
        retrieve_with(c, monkeypatch, prompt=False)

    assert asked == []
    assert c.accept_calls == []


def test_dss_licences_asked_once_for_parallel_requests(offline, monkeypatch, answers):
    asked = answers("y")
    c = s2s_client()
    monkeypatch.setattr(DSSRetriever, "client", lambda self: c)
    with config.temporary("number-of-download-threads", 4):
        s = DSSRetriever("s2s-forecasts", request=dict(param=["2t", "msl", "tp", "sp"], split_on="param"))

    assert len(asked) == 1
    assert c.accept_calls == [("s2s-licence", 5)]
    assert len(c.submitted) == 4
    assert len(s.path) == 4


def test_dss_licences_declined_once_for_parallel_requests(offline, monkeypatch, answers):
    asked = answers("n", "n", "n", "n")
    c = s2s_client()
    monkeypatch.setattr(DSSRetriever, "client", lambda self: c)
    with config.temporary("number-of-download-threads", 4):
        with pytest.raises(dss_module.LicenceNotAcceptedError):
            DSSRetriever("s2s-forecasts", request=dict(param=["2t", "msl", "tp", "sp"], split_on="param"))

    assert len(asked) == 1
    assert c.accept_calls == []


def test_dss_site_policy_accepted(offline, monkeypatch, answers):
    answers()
    c = FakeLicenceClient(required={("terms-of-use-ecds", 12): SITE_POLICY_403})
    retrieve_with(c, monkeypatch, accept_licences=True)

    assert c.accept_calls == [("terms-of-use-ecds", 12)]
    assert len(c.submitted) == 1


def test_dss_site_policy_then_dataset_licence(offline, monkeypatch, answers):
    asked = answers("y", "y")
    c = s2s_client()
    # the site policy is checked first, then the licence of the dataset
    c.required = {("terms-of-use-ecds", 12): SITE_POLICY_403, ("s2s-licence", 5): DATASET_LICENCE_403}
    retrieve_with(c, monkeypatch)

    assert len(asked) == 2
    assert c.accept_calls == [("terms-of-use-ecds", 12), ("s2s-licence", 5)]
    assert len(c.submitted) == 1


def test_dss_unknown_site_policy(offline, monkeypatch, answers):
    answers()
    body = dict(SITE_POLICY_403, detail="Missing policies are: Some new policy (rev. 1)")
    c = FakeLicenceClient(required={("some-new-policy", 1): body})
    with pytest.raises(dss_module.LicenceNotAcceptedError) as ei:
        retrieve_with(c, monkeypatch, accept_licences=True)

    assert "Some new policy (rev. 1)" in str(ei.value)
    assert c.accept_calls == []


def test_dss_other_403_is_not_a_licence_error(offline, monkeypatch, answers):
    import requests

    asked = answers("y")
    c = s2s_client(always=MAINTENANCE_403)
    with pytest.raises(requests.HTTPError) as ei:
        retrieve_with(c, monkeypatch, accept_licences=True)

    assert not isinstance(ei.value, dss_module.LicenceNotAcceptedError)
    assert asked == []
    assert c.accept_calls == []


def test_dss_still_rejected_after_accepting(offline, monkeypatch, answers):
    answers()
    # the catalogue does not name the licence the server wants
    c = FakeLicenceClient(
        required={("hidden-licence", 1): DATASET_LICENCE_403}, accepted={("cc-by", 1)}, links=[CC_BY_LINK]
    )
    with pytest.raises(dss_module.LicenceNotAcceptedError) as ei:
        retrieve_with(c, monkeypatch, accept_licences=True)

    assert "still rejected" in str(ei.value)
    assert "manage-licences" in str(ei.value)
    assert c.accept_calls == []


@pytest.fixture
def helper_client(monkeypatch):
    c = s2s_client()
    monkeypatch.setattr(dss_module, "client", lambda use_prompt, url=None, key=None: c)
    return c


def test_dss_accept_licences_helper_without_asking(helper_client, answers):
    asked = answers()
    accepted = dss_module.accept_licences("s2s-forecasts", confirm=False)

    assert [(x.id, x.revision) for x in accepted] == [("s2s-licence", 5)]
    assert helper_client.accept_calls == [("s2s-licence", 5)]
    assert asked == []

    # nothing left to accept
    assert dss_module.accept_licences("s2s-forecasts", confirm=False) == []
    assert helper_client.accept_calls == [("s2s-licence", 5)]


def test_dss_accept_licences_helper_asks(helper_client, answers):
    asked = answers("y")
    dss_module.accept_licences("s2s-forecasts")
    assert len(asked) == 1
    assert helper_client.accept_calls == [("s2s-licence", 5)]


def test_dss_accept_licences_helper_declined(helper_client, answers):
    answers("n")
    with pytest.raises(dss_module.LicenceNotAcceptedError):
        dss_module.accept_licences("s2s-forecasts")
    assert helper_client.accept_calls == []


def test_dss_accept_licences_helper_without_a_terminal(helper_client, answers):
    asked = answers(interactive=False)
    with pytest.raises(dss_module.LicenceNotAcceptedError) as ei:
        dss_module.accept_licences("s2s-forecasts")

    assert asked == []
    assert "confirm=False" in str(ei.value)
    assert helper_client.accept_calls == []


def test_dss_from_source_passes_accept_licences(offline, monkeypatch, answers):
    answers()
    c = s2s_client()
    monkeypatch.setattr(DSSRetriever, "client", lambda self: c)
    from_source("dss", "s2s-forecasts", request=dict(param="2t"), accept_licences=True)
    assert c.accept_calls == [("s2s-licence", 5)]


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
