#!/usr/bin/env python3

# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Offline regression tests for the ``skip_unknown_warning`` option.

The option is public for the ``file``, ``url``, ``sample``, ``stream`` and ``ecfs`` sources. It
silences the warning about data no reader can open, "Unknown file type" for a file and "Unknown
stream data type" for a stream, wherever that warning comes from: a plain file, the member of a
zip or tar archive (which is skipped either way), a source read with ``stream=True`` or the
``stream`` source itself. Passing it must never raise a ``TypeError``: the key used to reach the
child sources of an archive twice, once by name and once in the keyword arguments forwarded to
them. It must also not be left over in the keyword arguments a reader gets, which would warn that
the argument "has no effect".

Since 1.4 the option is also taken by every other source that retrieves a file: ``cds``, ``ads``,
``ewds``, ``wekeo``, ``wekeo-cds``, ``cmems``, ``ecmwf-open-data``, ``mars``, ``polytope``, ``s3``,
``zenodo``, ``file-pattern``, ``url-pattern``, ``memory`` and ``fdb``. For these the option is never
part of a request sent to a server or of the keyword arguments given to a client library, and the
sources that hand the data to another source pass the option on to it. For ``cds``, ``ads``,
``ewds`` and ``dss`` (new in 1.5) the default ``None`` means "automatic": the warning is hidden when every
request names a format, and ``True``/``False`` override that. For all the others ``None`` means "not set"
and the warning is logged.

All of this is offline: the ``url`` tests use ``file://`` urls, the ``sample`` tests point the
sample data root at a temporary directory, the ``ecfs`` tests replace the "ecp" command and the
stream tests replace the url stream transport. The remote sources replace their client, service or
API, which answers with an archive from the test data instead of downloading, and the ``fdb`` tests
replace the ``pyfdb`` module itself, which answers with bytes held in memory, giving back the state
of the production modules when the test ends. A stream test always
needs a stream with a ``peek()`` method, which is what the readers look at to recognise the data: a
plain ``io.BytesIO`` has none, so the GRIB stream reader becomes the default and nothing is logged.
"""

import contextlib
import importlib
import inspect
import io
import logging
import os
import shutil
import sys
import types

import pytest

from earthkit.data import config, from_source
from earthkit.data.core.temporary import temp_directory
from earthkit.data.data.unknown import UnknownData
from earthkit.data.sources.helpers import (
    _from_ads,
    _from_cds,
    _from_cmems,
    _from_dss,
    _from_ecfs,
    _from_ecmwf_open_data,
    _from_ewds,
    _from_fdb,
    _from_file,
    _from_file_pattern,
    _from_mars,
    _from_memory,
    _from_polytope,
    _from_s3,
    _from_sample,
    _from_stream,
    _from_url,
    _from_url_pattern,
    _from_wekeo,
    _from_wekeo_cds,
    _from_zenodo,
)
from earthkit.data.sources.memory import MemorySource
from earthkit.data.sources.multi_url import MultiUrl
from earthkit.data.utils.testing import (
    earthkit_examples_file,
    earthkit_test_data_file,
    file_url,
    make_tgz,
    make_zip,
)

UNKNOWN = "Unknown file type"
UNKNOWN_STREAM = "Unknown stream data type"
UNKNOWN_MEMORY = "Unknown memory data type"

OPTION = "skip_unknown_warning"

GRIB = "a.grib"
UNKNOWN_FILE = "unknown.bin"

# file:// urls are not working on Windows yet, see tests/sources/test_url.py
needs_file_url = pytest.mark.skipif(sys.platform == "win32", reason="file:// not working on Windows yet")

# The sources taking the option. "url" and "sample" need file:// urls.
SOURCES = [
    "file",
    pytest.param("url", marks=needs_file_url),
    pytest.param("sample", marks=needs_file_url),
]

# Archive to build in the data directory, and the number of "Unknown file type" warnings
# reading it produces when the option is off. Each of them holds UNKNOWN_FILE, which no
# reader can open; "binary_unknown.tar" is the archive in tests/data, with two such members.
ARCHIVES = [
    ("one_unknown.zip", 1),
    ("mixed.zip", 1),
    ("nested.zip", 1),
    ("mixed.tar.gz", 1),
    ("binary_unknown.tar", 2),
]


def unknown_stream():
    """A stream of bytes no reader can open, with the ``peek()`` method the readers use."""
    return io.BufferedReader(io.BytesIO(b"\x00\x01\x02\x03not a format earthkit-data knows" * 8))


class FakeUrlStream:
    """Stands in for :class:`earthkit.data.sources.url.SingleUrlStream`, which would download."""

    def __init__(self, url):
        self.url = url

    def to_stream(self):
        return unknown_stream()


@pytest.fixture
def data_dir(tmp_path):
    """A directory with an unknown file, a GRIB file and the archives around them."""
    root = str(tmp_path)
    unknown = os.path.join(root, UNKNOWN_FILE)
    grib = os.path.join(root, GRIB)
    shutil.copy(earthkit_test_data_file("binary_1"), unknown)
    shutil.copy(earthkit_examples_file("test.grib"), grib)

    make_zip(root, "one_unknown.zip", [unknown])
    make_zip(root, "mixed.zip", [grib, unknown])
    make_zip(root, "nested.zip", [os.path.join(root, "mixed.zip")])
    make_tgz(root, "mixed.tar.gz", [grib, unknown])
    shutil.copy(earthkit_test_data_file("binary_unknown.tar"), os.path.join(root, "binary_unknown.tar"))

    return root


@pytest.fixture
def sample_root(data_dir, monkeypatch):
    """Make the sample source read from the test data instead of the remote repository."""
    monkeypatch.setattr("earthkit.data.sources.sample.REMOTE_SAMPLE_DATA_URL", file_url(data_dir) + "/")


@pytest.fixture
def offline_cache():
    """Keep every test out of the user cache."""
    with temp_directory() as tmpdir:
        with config.temporary({"cache-policy": "off", "temporary-cache-directory-root": tmpdir}):
            yield


@pytest.fixture
def fake_url_stream(monkeypatch):
    """Replace the transport of the streamed url, which would download the data."""
    monkeypatch.setattr("earthkit.data.sources.url.SingleUrlStream", FakeUrlStream)


@pytest.fixture
def fake_ecfs(data_dir, monkeypatch):
    """Replace :meth:`ECFSRetriever._fetch`, which runs the "ecp" command line tool."""

    def fetch(self, target, url):
        # the url carries the "ec:" scheme, the file of that name is in the data directory
        shutil.copy(os.path.join(data_dir, url.split(":")[-1]), target)

    monkeypatch.setattr("earthkit.data.sources.ecfs.ECFSRetriever._fetch", fetch)


def source_arg(source, root, name):
    """The path, url or stream argument of ``from_source`` for ``source``."""
    if source == "url":
        return file_url(os.path.join(root, name))
    if source == "sample":
        # the sample source appends its argument to the sample data root
        return name
    if source == "ecfs":
        return f"ec:{name}"
    if source == "stream":
        # a stream is read once, so every call needs a new one
        return unknown_stream()
    return os.path.join(root, name)


def n_unknown_logs(caplog, text=UNKNOWN):
    return len([r for r in caplog.records if text in r.getMessage()])


def user_warnings(recwarn):
    return [str(w.message) for w in recwarn if issubclass(w.category, UserWarning)]


def option_kwargs(skip, option="skip_unknown_warning"):
    return {} if skip is None else {option: skip}


def check_silences(caplog, open_data, text=UNKNOWN, n=1, option="skip_unknown_warning"):
    """Check that ``open_data`` logs ``n`` ``text`` messages by default and none with the option on.

    Showing the default first is what makes the second half mean anything: without it a test
    passes whenever nothing is logged at all, for instance because no reader looked at the data.
    """
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        open_data(**option_kwargs(None, option))
    assert n_unknown_logs(caplog, text) == n, f"{text} should be logged {n} times without the option"

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        open_data(**option_kwargs(True, option))
    assert n_unknown_logs(caplog, text) == 0, f"{text} should be silenced by {option}=True"


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("archive,n_unknown", ARCHIVES)
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_archive(source, archive, n_unknown, skip, data_dir, sample_root, offline_cache, caplog):
    # Passing the option used to raise
    # "TypeError: File() got multiple values for keyword argument 'skip_unknown_warning'"
    # for the url and sample sources, whatever its value.
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(source, source_arg(source, data_dir, archive), **option_kwargs(skip))

    assert n_unknown_logs(caplog) == (0 if skip else n_unknown)
    assert ds is not None


@pytest.mark.parametrize("source", SOURCES)
def test_explicit_none_is_not_given(source, data_dir, sample_root, offline_cache, caplog, recwarn):
    # None is the default of the from_source helpers, which do not forward the option to the
    # source when it is None: it behaves exactly like the option being missing, so the warning
    # is logged and no argument is left over for the readers.
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(source, source_arg(source, data_dir, "mixed.zip"), skip_unknown_warning=None)

    assert n_unknown_logs(caplog) == 1
    assert user_warnings(recwarn) == []
    assert len(ds.to_fieldlist()) == 2


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_unknown_file(source, skip, data_dir, sample_root, offline_cache, caplog):
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(source, source_arg(source, data_dir, UNKNOWN_FILE), **option_kwargs(skip))

    assert n_unknown_logs(caplog) == (0 if skip else 1)
    assert ds._TYPE_NAME == "Unknown"


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("name", [GRIB, "mixed.zip"])
def test_known_format_gets_no_leftover_arguments(source, name, data_dir, sample_root, offline_cache, caplog, recwarn):
    # The option is consumed by the source: a reader that does handle the file must not see
    # it, or it warns that the argument has no effect.
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(source, source_arg(source, data_dir, name), skip_unknown_warning=True)

    assert user_warnings(recwarn) == []
    assert n_unknown_logs(caplog) == 0
    assert len(ds.to_fieldlist()) == 2


HELPER_FOR_SOURCE = {
    "file": _from_file,
    "url": _from_url,
    "sample": _from_sample,
    "stream": _from_stream,
    "ecfs": _from_ecfs,
}


@pytest.mark.parametrize("source", sorted(HELPER_FOR_SOURCE))
def test_the_option_is_listed_for_the_source(source):
    assert "skip_unknown_warning" in inspect.signature(HELPER_FOR_SOURCE[source]).parameters


def test_the_option_is_listed_in_the_type_stub():
    # The stub file mirrors the helper signatures, but it is never imported: check its text.
    stub = type_stub()

    for source in sorted(HELPER_FOR_SOURCE):
        overload = stub.split(f'Literal["{source}"]')[1].split("-> Data")[0]
        assert "skip_unknown_warning" in overload, source


def type_stub():
    """The text of the type stub that mirrors the :func:`from_source` helper signatures."""
    import earthkit.data.sources as sources

    with open(os.path.join(os.path.dirname(sources.__file__), "__init__.pyi")) as f:
        return f.read()


class EagerMultiUrl(MultiUrl):
    """The eager branch of :class:`MultiUrl`; :class:`Url` always takes the lazy one."""

    def __init__(self, *args, **kwargs):
        kwargs["lazily"] = False
        super().__init__(*args, **kwargs)


@needs_file_url
@pytest.mark.parametrize("lazily", [True, False], ids=["lazy", "eager"])
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_split_urls(lazily, skip, data_dir, offline_cache, caplog, monkeypatch):
    if not lazily:
        monkeypatch.setattr("earthkit.data.sources.multi_url.MultiUrl", EagerMultiUrl)

    urls = [source_arg("url", data_dir, "mixed.zip"), source_arg("url", data_dir, "one_unknown.zip")]
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source("url", urls, split=True, **option_kwargs(skip))
        n_fields = len(ds.to_fieldlist())

    # one unknown member per url
    assert n_unknown_logs(caplog) == (0 if skip else 2)
    assert n_fields == 2


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_list_of_files(skip, data_dir, offline_cache, caplog):
    paths = [os.path.join(data_dir, "mixed.zip"), os.path.join(data_dir, UNKNOWN_FILE)]
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source("file", paths, **option_kwargs(skip))
        n_fields = len(ds.to_fieldlist())

    assert n_unknown_logs(caplog) == (0 if skip else 2)
    assert n_fields == 2


def test_skip_unknown_warning_is_passed_once(data_dir):
    from earthkit.data.sources.file import File, _with_skip_unknown_warning

    # This is what DirectoryReader.mutate_source() and FileSource.mutate() hand to File(),
    # so the key can only ever be set once.
    assert _with_skip_unknown_warning({}, True) == {"skip_unknown_warning": True}
    assert _with_skip_unknown_warning({}, False) == {"skip_unknown_warning": False}

    # a True value wins over a False one, wherever it comes from
    assert _with_skip_unknown_warning({"skip_unknown_warning": False}, True)["skip_unknown_warning"] is True
    assert _with_skip_unknown_warning({"skip_unknown_warning": True}, False)["skip_unknown_warning"] is True

    # the other arguments are kept
    assert _with_skip_unknown_warning({"filter": "*.grib", "skip_unknown_warning": False}, True) == {
        "filter": "*.grib",
        "skip_unknown_warning": True,
    }

    f = File(os.path.join(data_dir, GRIB), **_with_skip_unknown_warning({"skip_unknown_warning": False}, True))
    assert f.skip_unknown_warning is True
    assert "skip_unknown_warning" not in f._kwargs


def test_stream_source_takes_the_option(offline_cache):
    from earthkit.data.sources.stream import StreamSource

    # like FileSource, StreamSource takes the option by name: the unknown stream reader reads
    # it off the source, and no other reader is given it in the keyword arguments
    src = StreamSource(unknown_stream(), skip_unknown_warning=True)
    assert src.skip_unknown_warning is True
    assert "skip_unknown_warning" not in src._kwargs


def test_stream_from_file(data_dir, offline_cache, caplog):
    # An unknown file read with stream=True stays on the file reader path, so this is the
    # "Unknown file type" warning. The flag used to be dropped when the file source mutated
    # into its streaming version.
    path = os.path.join(data_dir, UNKNOWN_FILE)
    check_silences(caplog, lambda **kw: from_source("file", path, stream=True, **kw))


def test_stream_from_a_list_of_files(data_dir, offline_cache, caplog):
    # the same for the list of files a streaming file source splits into children
    paths = [os.path.join(data_dir, UNKNOWN_FILE), os.path.join(data_dir, UNKNOWN_FILE)]
    check_silences(caplog, lambda **kw: from_source("file", paths, stream=True, **kw), n=2)


def test_stream_from_url(fake_url_stream, offline_cache, caplog):
    # stream=True makes the url source hand out a stream of the data it downloads, which the
    # fake transport replaces here; the warning is the "Unknown stream data type" one
    check_silences(
        caplog,
        lambda **kw: from_source("url", "https://example.invalid/unknown.bin", stream=True, **kw),
        text=UNKNOWN_STREAM,
    )


def test_stream_from_a_list_of_urls(fake_url_stream, offline_cache, caplog):
    check_silences(
        caplog,
        lambda **kw: from_source(
            "url", ["https://example.invalid/a.bin", "https://example.invalid/b.bin"], stream=True, **kw
        ),
        text=UNKNOWN_STREAM,
        n=2,
    )


def test_stream_source(offline_cache, caplog):
    check_silences(caplog, lambda **kw: from_source("stream", unknown_stream(), **kw), text=UNKNOWN_STREAM)


def test_stream_source_of_a_list(offline_cache, caplog):
    # the stream source turns a list of streams into a multi-source, which hands the flag to
    # the stream sources it creates for the individual streams
    check_silences(
        caplog,
        lambda **kw: from_source("stream", [unknown_stream(), unknown_stream()], **kw),
        text=UNKNOWN_STREAM,
        n=2,
    )


def test_ecfs(fake_ecfs, offline_cache, caplog):
    check_silences(caplog, lambda **kw: from_source("ecfs", f"ec:{UNKNOWN_FILE}", **kw))


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_stream_of_a_known_format_gets_no_leftover_arguments(skip, data_dir, offline_cache, recwarn):
    # a stream some reader can handle must not be given the option either: the reader would warn
    # that the argument has no effect
    with open(os.path.join(data_dir, GRIB), "rb") as f:
        ds = from_source("stream", f, **option_kwargs(skip))
        names = [field.metadata("shortName") for field in ds.to_fieldlist()]

    assert names == ["2t", "msl"]
    assert user_warnings(recwarn) == []


# ---------------------------------------------------------------------------------------------
# The sources that took the option in 1.4: their helpers, the type stub and the requests they send
# ---------------------------------------------------------------------------------------------

# The helpers of the sources that came with the option later: the option is the only one
# from_source takes for them.
NEW_HELPER_FOR_SOURCE = {
    "ads": _from_ads,
    "cds": _from_cds,
    "cmems": _from_cmems,
    "dss": _from_dss,
    "ecmwf-open-data": _from_ecmwf_open_data,
    "ewds": _from_ewds,
    "fdb": _from_fdb,
    "file-pattern": _from_file_pattern,
    "mars": _from_mars,
    "memory": _from_memory,
    "polytope": _from_polytope,
    "s3": _from_s3,
    "url-pattern": _from_url_pattern,
    "wekeo": _from_wekeo,
    "wekeo-cds": _from_wekeo_cds,
    "zenodo": _from_zenodo,
}


@pytest.mark.parametrize("source", sorted(NEW_HELPER_FOR_SOURCE))
def test_the_option_is_listed_for_the_new_sources(source):
    option = inspect.signature(NEW_HELPER_FOR_SOURCE[source]).parameters[OPTION]
    # keyword-only, so that it cannot be taken for a positional request or a pattern value
    assert option.kind is inspect.Parameter.KEYWORD_ONLY, source
    # None means "not given", which keeps the option out of the source arguments
    assert option.default is None, source


@pytest.mark.parametrize("source", sorted(NEW_HELPER_FOR_SOURCE))
def test_the_option_is_listed_in_the_type_stub_for_the_new_sources(source):
    from earthkit.data.sources import POSSIBLE_SOURCES

    # the helper of the mapping is the one from_source dispatches to
    assert POSSIBLE_SOURCES[source] is NEW_HELPER_FOR_SOURCE[source]

    # The stub file mirrors the helper signatures, but it is never imported: check its text.
    overload = type_stub().split(f'Literal["{source}"]')[1].split("-> Data")[0]
    assert OPTION in overload, source


class FakeService:
    """Stands in for the client of a source that would talk to a remote service.

    No credentials and no network: a retrieval records the request that would have been sent and
    copies a local archive into the target instead of downloading it. The same object plays every
    interface these sources use, which keeps the fakes small.
    """

    # what the cds source reads off the result it gets back
    location = "https://example.invalid/api/v2/resources/abcdef01-0000-1111-2222-0123456789ab"
    # what the dss source reads off the job it submits
    request_id = "abcdef01-0000-1111-2222-0123456789ab"

    def __init__(self, archive):
        self.archive = archive
        self.requests = []

    def write(self, target):
        if target is not None:
            shutil.copy(self.archive, target)

    def retrieve(self, dataset, request, target=None):
        # cds, ads and ewds: retrieve(dataset, request) gives back a result to download;
        # wekeo and wekeo-cds: retrieve(dataset, request, target) writes the file itself
        self.requests.append(request)
        self.write(target)
        return self

    def download(self, target=None):
        # the cdsapi and ecmwf-datastores-client result interface
        self.write(target)

    def submit(self, dataset, request):
        # dss: submit(dataset, request) gives back a job whose results are downloaded
        self.requests.append(request)
        return self

    def get_results(self):
        # the ecmwf-datastores-client job interface
        return self

    def execute(self, request, target, log=None):
        # the mars service interface
        self.requests.append(request)
        self.write(target)


# For each source talking to a remote service: the module and name of its retriever class, the
# attribute holding the client, the third party module the source needs (None when it is always
# importable), and the dataset argument from_source takes for it (None when there is none).
REMOTE = {
    "cds": ("earthkit.data.sources.cds", "CDSRetriever", "client", "cdsapi", "reanalysis-era5-single-levels"),
    "ads": ("earthkit.data.sources.ads", "ADSRetriever", "client", "cdsapi", "cams-global-reanalysis-eac4"),
    "ewds": ("earthkit.data.sources.ewds", "EWDSRetriever", "client", "cdsapi", "cems-fire-seasonal"),
    "dss": ("earthkit.data.sources.dss", "DSSRetriever", "client", "ecmwf.datastores", "reanalysis-era5-single-levels"),
    "wekeo": ("earthkit.data.sources.wekeo", "WekeoRetriever", "client", "hda", "EO:EEA:DAT:CLMS_HRVPP_VPP"),
    "wekeo-cds": (
        "earthkit.data.sources.wekeo_cds",
        "WekeoCDSRetriever",
        "client",
        "hda",
        "EO:DEM:DAT:CDS-STORE:EAC4",
    ),
    "mars": ("earthkit.data.sources.mars", "MARSRetriever", "service", None, None),
}

# A minimal request for each of them. The fake client never looks at the contents.
REQUEST = {
    "cds": dict(variable="2t", product_type="reanalysis", date="2012-12-12"),
    "ads": dict(variable="2t", area=[50, -50, 20, 50], date="2012-12-12"),
    "ewds": dict(variable="fire_weather_index", year="1991"),
    "dss": dict(variable="2t", product_type="reanalysis", date="2012-12-12"),
    "wekeo": dict(productType="TPROD", tileId="32TQR"),
    "wekeo-cds": dict(variable="2t", date="2012-12-12"),
    "mars": dict(param="2t", levtype="sfc", grid=[10, 10], date="2023-05-10"),
}

CDS_FAMILY = ["cds", "ads", "ewds", "dss"]

# The archive the fake clients answer with: a GRIB file and a file no reader can open, like the
# CMIP6 zips that made the automatic rule of the cds sources necessary.
MIXED_ZIP = "mixed.zip"


@pytest.fixture
def fake_remote(monkeypatch, data_dir):
    """Replace the client of one of the ``REMOTE`` sources with :class:`FakeService`.

    The returned callable takes the source name and gives back the recorder, whose ``requests``
    list holds what would have been sent to the server.
    """

    def install(source):
        module, name, attribute, requires, _ = REMOTE[source]
        if requires:
            pytest.importorskip(requires)
        cls = getattr(importlib.import_module(module), name)
        client = FakeService(os.path.join(data_dir, MIXED_ZIP))
        if attribute == "client":
            # self.client() for the cds family, self.client(self.prompt) for wekeo
            monkeypatch.setattr(cls, attribute, lambda self, *args: client)
        else:
            monkeypatch.setattr(cls, attribute, lambda self: client)
        return client

    return install


def retrieve(source, request, **kwargs):
    """``from_source`` for a remote source, with or without its dataset argument."""
    dataset = REMOTE[source][4]
    if dataset is None:
        return from_source(source, request=request, **kwargs)
    return from_source(source, dataset, request=request, **kwargs)


def request_with_format(source, kind):
    """The request of ``source``, naming its format with ``kind`` ("format", "data_format" or none)."""
    request = dict(REQUEST[source])
    if kind != "no-format":
        request[kind] = "netcdf"
    return request


def request_keys(obj):
    """Every key of a request or of a dictionary of client options, including the nested ones."""
    keys = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys |= request_keys(v)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            keys |= request_keys(x)
    return keys


@pytest.mark.parametrize("source", sorted(REMOTE))
@pytest.mark.parametrize("skip", [True, False], ids=["on", "off"])
def test_the_option_is_never_sent_to_the_server(source, skip, fake_remote, offline_cache):
    client = fake_remote(source)
    retrieve(source, REQUEST[source], **option_kwargs(skip))

    assert client.requests, source
    for request in client.requests:
        keys = request_keys(request)
        assert OPTION not in keys, keys


# The three remote sources whose retrieval is not a cds request: wekeo and wekeo-cds go through
# the HDA client, mars through the api service. They store the flag as a bool on the retriever,
# which the file sources reading the download then hand to the readers.
API_FAMILY = ["wekeo", "wekeo-cds", "mars"]


@pytest.mark.parametrize("source", API_FAMILY)
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_the_api_family_warns_as_it_should(source, skip, fake_remote, offline_cache, caplog):
    fake_remote(source)
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = retrieve(source, REQUEST[source], **option_kwargs(skip))
        n_fields = len(ds.to_fieldlist())

    # the fake answers with the mixed archive, whose one member no reader can open is
    # reported unless the option says not to; unsetting it logs the warning as well
    assert n_unknown_logs(caplog) == (0 if skip else 1), [r.getMessage() for r in caplog.records]
    # the data the archive does hold is still read
    assert n_fields == 2


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_ecmwf_open_data_warns_as_it_should(skip, fake_eod_client, offline_cache, caplog):
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source("ecmwf-open-data", request=dict(param="2t", step=12), **option_kwargs(skip))
        n_fields = len(ds.to_fieldlist())

    # the fake client answers with the mixed archive, and the source stores the flag as a bool
    # on the retriever, which the file sources reading the download hand to the readers
    assert n_unknown_logs(caplog) == (0 if skip else 1), [r.getMessage() for r in caplog.records]
    assert n_fields == 2


@pytest.mark.parametrize("source", CDS_FAMILY)
@pytest.mark.parametrize(
    "kind,skip,warns",
    [
        # None is the automatic choice: every request naming a format hides the warning, because
        # the unreadable members of such a zip are skipped either way.
        ("format", None, False),
        ("data_format", None, False),
        ("no-format", None, True),
        # True or False from the user override that
        ("format", True, False),
        ("no-format", True, False),
        ("format", False, True),
        ("no-format", False, True),
    ],
    ids=[
        "auto-format",
        "auto-data-format",
        "auto-no-format",
        "on-format",
        "on-no-format",
        "off-format",
        "off-no-format",
    ],
)
def test_cds_family_warns_as_it_should(source, kind, skip, warns, fake_remote, offline_cache, caplog):
    fake_remote(source)
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = retrieve(source, request_with_format(source, kind), **option_kwargs(skip))
        n_fields = len(ds.to_fieldlist())

    assert n_unknown_logs(caplog) == (1 if warns else 0), [r.getMessage() for r in caplog.records]
    # the data the archive does hold is still read
    assert n_fields == 2


@pytest.mark.parametrize("source", CDS_FAMILY)
@pytest.mark.parametrize("skip", [True, False], ids=["on", "off"])
def test_cds_family_option_is_not_left_over_for_the_readers(source, skip, fake_remote, offline_cache, recwarn):
    # Only the unknown readers look at the flag: the GRIB reader of the archive must not be given
    # it, or it warns that the argument has no effect.
    fake_remote(source)
    ds = retrieve(source, request_with_format(source, "format"), **option_kwargs(skip))
    assert len(ds.to_fieldlist()) == 2
    assert user_warnings(recwarn) == []


# ---------------------------------------------------------------------------------------------
# The sources forwarding the option to the source they read their data from
# ---------------------------------------------------------------------------------------------


class FakeEodClient:
    """Stands in for ``ecmwf.opendata.Client``, answering with a local archive.

    It is used in place of the class itself, so calling it records the client options and gives
    back the same recorder.
    """

    def __init__(self, archive):
        self.archive = archive
        self.client_kwargs = []
        self.requests = []
        # what the source reads back from the client to build the cache key
        self.model = "ifs"
        self.resol = "0p25"
        self.source = types.SimpleNamespace(url="https://example.invalid")
        self.beta = False
        self.infer_stream_keyword = True
        self.preserve_request_order = True

    def __call__(self, **kwargs):
        self.client_kwargs.append(dict(kwargs))
        return self

    def retrieve(self, request, target):
        self.requests.append(dict(request))
        shutil.copy(self.archive, target)


@pytest.fixture
def fake_eod_client(monkeypatch, data_dir):
    """Replace the ``ecmwf.opendata`` client of the ecmwf-open-data source."""
    pytest.importorskip("ecmwf.opendata")
    import ecmwf.opendata

    client = FakeEodClient(os.path.join(data_dir, MIXED_ZIP))
    monkeypatch.setattr(ecmwf.opendata, "Client", client)
    return client


@pytest.mark.parametrize("skip", [True, False], ids=["on", "off"])
def test_ecmwf_open_data_option_reaches_neither_the_request_nor_the_client(skip, fake_eod_client, offline_cache):
    from_source("ecmwf-open-data", request=dict(param="2t", step=0), **option_kwargs(skip))

    assert fake_eod_client.requests
    for kwargs in fake_eod_client.client_kwargs:
        assert OPTION not in request_keys(kwargs), kwargs
    for request in fake_eod_client.requests:
        assert OPTION not in request_keys(request), request


@pytest.fixture
def fake_polytope(monkeypatch, data_dir):
    """Replace the polytope client and the download of the pointers it returns.

    The recorder of the retrievals, with the client options and the request of each of them, is
    what the fixture gives back.
    """
    pytest.importorskip("polytope")
    import polytope.api

    archive = os.path.join(data_dir, MIXED_ZIP)
    retrievals = []

    class Client:
        def __init__(self, **kwargs):
            self.client_kwargs = dict(kwargs)

        def retrieve(self, dataset, request, pointer=True, asynchronous=False):
            retrievals.append(dict(client_kwargs=self.client_kwargs, dataset=dataset, request=dict(request)))
            return [{"location": "https://polytope.example.invalid/data"}]

    def download(url, target):
        shutil.copy(archive, target)
        return {}

    monkeypatch.setattr(polytope.api, "Client", Client)
    monkeypatch.setattr("earthkit.data.sources.polytope.download_to_target", download)
    return retrievals


@pytest.fixture
def captured_sources(monkeypatch):
    """Record the sources some module creates instead of the real ones.

    Each name patched in the module is replaced with a function appending the name it was called
    under and the keyword arguments it got, and giving back an :class:`EmptySource`: it stands in
    for the source that would otherwise download or read the data. The returned callable takes the
    module and the names, and gives back the records.
    """
    from earthkit.data.sources.empty import EmptySource

    records = []

    def capture(name):
        def create(*args, **kwargs):
            records.append((name, kwargs))
            return EmptySource()

        return create

    def install(module, *names):
        for name in names:
            monkeypatch.setattr(f"{module}.{name}", capture(name))
        return records

    return install


@pytest.mark.parametrize("stream", [True, False], ids=["stream", "download"])
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_polytope_option_reaches_neither_the_client_nor_the_request(
    stream, skip, fake_polytope, fake_url_stream, offline_cache
):
    # the stream path turns the pointers into a Url, which the fake transport of the url source
    # keeps offline
    from_source(
        "polytope",
        "ecmwf-mars",
        request=dict(param="129.128", date="20200915"),
        stream=stream,
        **option_kwargs(skip),
    )

    # the option is given, and neither the client nor the request of the pointers ever sees it.
    # The source it is given to is checked by test_polytope_forwards_the_option below, which
    # records the arguments of the Url or File the retriever creates.
    assert fake_polytope
    for retrieval in fake_polytope:
        for key in ("client_kwargs", "request"):
            keys = request_keys(retrieval[key])
            assert OPTION not in keys, (key, retrieval)


@pytest.mark.parametrize("stream", [True, False], ids=["stream", "download"])
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_polytope_forwards_the_option(stream, skip, fake_polytope, captured_sources, offline_cache):
    records = captured_sources("earthkit.data.sources.polytope", "Url", "File")
    from_source(
        "polytope",
        "ecmwf-mars",
        request=dict(param="129.128", date="20200915"),
        stream=stream,
        **option_kwargs(skip),
    )

    assert len(records) == 1, records
    created, kwargs = records[0]
    # the stream path hands the option to a Url, the download path to the File of the cache entry
    assert created == ("Url" if stream else "File")
    assert kwargs[OPTION] is skip

    # while the client and the request of the pointers are left alone
    assert fake_polytope
    for retrieval in fake_polytope:
        for key in ("client_kwargs", "request"):
            assert OPTION not in request_keys(retrieval[key]), (key, retrieval)


@pytest.mark.parametrize("stream", [True, False], ids=["stream", "download"])
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_s3_forwards_the_option(stream, skip, captured_sources, offline_cache):
    records = captured_sources("earthkit.data.sources.s3", "Url", "MultiUrl")
    request = dict(bucket="earthkit-test-data-public", objects=["unknown.bin"])
    from_source("s3", request, stream=stream, anon=True, **option_kwargs(skip))

    assert len(records) == 1, records
    created, kwargs = records[0]
    # the stream path hands the option to a Url, the download path to a MultiUrl
    assert created == ("Url" if stream else "MultiUrl")
    assert kwargs[OPTION] is skip


class FakeZenodoApi:
    """Stands in for the :mod:`requests` module, pretending to be the Zenodo API."""

    import requests

    ConnectionError = requests.ConnectionError
    Timeout = requests.Timeout
    HTTPError = requests.HTTPError

    def __init__(self):
        self.urls = []

    def get(self, url, **kwargs):
        assert url.startswith("https://zenodo.org/api/records/"), f"unexpected request to {url}"
        self.urls.append(url)
        return types.SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"files": [{"key": "unknown.bin", "links": {"self": "https://zenodo.example/1"}}]},
        )


@pytest.fixture
def fake_zenodo_api(monkeypatch):
    """Replace the Zenodo API the source asks for the file list of a record."""
    from earthkit.data.sources import zenodo as zenodo_module

    api = FakeZenodoApi()
    monkeypatch.setattr(zenodo_module, "requests", api)
    return api


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_zenodo_forwards_the_option(skip, fake_zenodo_api, captured_sources, offline_cache):
    records = captured_sources("earthkit.data.sources.zenodo", "MultiUrl")
    from_source("zenodo", 123, **option_kwargs(skip))

    assert len(records) == 1, records
    created, kwargs = records[0]
    assert created == "MultiUrl"
    if skip is None:
        # not given at all: the helper keeps the option out of the arguments of the MultiUrl,
        # which then leaves it to the Url children, where it is not set either
        assert OPTION not in kwargs, kwargs
    else:
        assert kwargs[OPTION] is skip, kwargs

    # the option is not part of what the API is asked for
    assert fake_zenodo_api.urls == ["https://zenodo.org/api/records/123"]


@pytest.fixture
def recorded_files(monkeypatch):
    """Record the option value of every :class:`File` a pattern source creates.

    The files themselves are the real ones, so the warning counts of the tests using this fixture
    show that the value recorded here is the one the readers see.
    """
    from earthkit.data.sources.file import File

    not_given = object()
    seen = []

    class RecordingFile(File):
        def __init__(self, *args, **kwargs):
            seen.append(kwargs.get(OPTION, not_given))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("earthkit.data.sources.file_pattern.File", RecordingFile)
    return seen


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_file_pattern_plain_branch(skip, data_dir, offline_cache, caplog, recorded_files):
    pattern = os.path.join(data_dir, "{name}")
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(
            "file-pattern",
            pattern,
            {"name": [MIXED_ZIP, "one_unknown.zip"]},
            **option_kwargs(skip),
        )
        n_fields = len(ds.to_fieldlist())

    # one unknown member per archive, and the option is not taken for a pattern value
    assert n_unknown_logs(caplog) == (0 if skip else 2)
    assert n_fields == 2
    assert recorded_files == [skip, skip]


# The hive pattern of tests/data/pattern/1, as in tests/patterns/test_hive.py
HIVE_PATTERN = "{variable}_{base_date:date(%Y-%m-%dT-H-%M)}_{step}.grib"


@pytest.mark.parametrize("selection", ["hive", "extra"], ids=["hive-keys", "extra-keys"])
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_file_pattern_hive_branches(selection, skip, offline_cache, recorded_files):
    # the two branches of HiveFilePattern.to_fieldlist(): the one selecting with the keys of the
    # pattern only, and the one with an extra key, which reads each file and selects in it
    root = earthkit_test_data_file("pattern", "1")
    ds = from_source(
        "file-pattern",
        os.path.join(root, HIVE_PATTERN),
        hive_partitioning=True,
        **option_kwargs(skip),
    )

    if selection == "hive":
        fl = ds.to_fieldlist(variable="t", step=12)
    else:
        fl = ds.to_fieldlist(variable="t", step=12, **{"vertical.level_type": "pressure"})

    assert len(fl) == 6
    assert recorded_files == [skip]


@needs_file_url
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_url_pattern(skip, data_dir, offline_cache, caplog):
    # The option is a named argument of the source, so the pattern substitution never sees it as
    # an unused value, and MultiUrl hands it to the url sources it creates.
    pattern = file_url(data_dir) + "/{name}"
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(
            "url-pattern",
            pattern,
            {"name": [MIXED_ZIP, "one_unknown.zip"]},
            **option_kwargs(skip),
        )
        n_fields = len(ds.to_fieldlist())

    assert n_unknown_logs(caplog) == (0 if skip else 2)
    assert n_fields == 2


def unknown_bytes():
    """Bytes no reader can open, for the memory source."""
    return b"\x00\x01\x02\x03not a format earthkit-data knows" * 8


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_memory_source(skip, caplog):
    # The unknown memory reader reads the flag off the source, like the unknown file reader does.
    # Only the source and its reader are touched here: the test below goes through from_source()
    # and checks the data object it returns.
    src = MemorySource(unknown_bytes(), **option_kwargs(skip))
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        reader = src._reader

    assert n_unknown_logs(caplog, UNKNOWN_MEMORY) == (0 if skip else 1)
    assert reader.ignore() is True


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_memory_option_is_not_left_over_for_the_readers(skip, caplog, recwarn):
    # Data no reader can open are read by the unknown memory reader, which gives back an UnknownData
    # object, exactly like an unknown file does. The option is consumed by the source and never
    # reaches a reader as an extra argument, which would warn that it has no effect.
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source("memory", unknown_bytes(), **option_kwargs(skip))

    assert isinstance(ds, UnknownData)
    assert ds.available_types == []
    assert n_unknown_logs(caplog, UNKNOWN_MEMORY) == (0 if skip else 1)
    assert user_warnings(recwarn) == []


# ---------------------------------------------------------------------------------------------
# The fdb source, which hands the data to pyfdb instead of a service
# ---------------------------------------------------------------------------------------------

# The module of the fdb source, which the tests below load under a fake pyfdb.
FDB_MODULE = "earthkit.data.sources.fdb"

# What a module attribute that is not there at all looks like, see fake_pyfdb_module() below.
_NOT_GIVEN = object()

# A request for the fake pyfdb, which never looks at what it is asked for.
FDB_REQUEST = {
    "class": "od",
    "expver": "0001",
    "stream": "oper",
    "date": "20210101",
    "time": 1200,
    "domain": "g",
    "type": "an",
    "levtype": "sfc",
    "step": 0,
    "param": [167, 151],
}

# The options of the fake pyfdb.FDB(). Giving a configuration is what stops the source from looking
# at the FDB_HOME environment variable, which an offline machine does not have.
FDB_CONFIG = {"type": "local"}

# The keyword arguments of from_source() for each of the three paths through the source.
FDB_PATHS = {
    "stream": {},
    "download": {"stream": False},
    "lazy": {"lazy": True},
}


class FakeListElement:
    """One element of the answer of ``pyfdb.FDB.list()``, in the form pyfdb >= 5 gives it back."""

    def __init__(self, data):
        self.data = data

    def combined_key(self):
        return dict(self.data)


class FakeFdb:
    """Stands in for ``pyfdb.FDB()``, answering from bytes held in memory.

    Everything it is asked for is recorded on the module that created it, so that the tests can
    look at the request that would have been sent to the database.
    """

    def __init__(self, owner, **kwargs):
        self.owner = owner
        self.owner.fdb_kwargs.append(dict(kwargs))

    def retrieve(self, request):
        self.owner.requests.append(dict(request))
        # a peekable stream, which is what the stream readers look at, and a context manager,
        # which is how the download path copies it into the cache file
        return io.BufferedReader(io.BytesIO(self.owner.payload))

    def list(self, request, *args, **kwargs):
        # the metadata lookup of lazy=True; the arguments differ between the pyfdb versions
        self.owner.requests.append(dict(request))
        return [FakeListElement(dict(request, param=167))]


class FakePyfdb(types.ModuleType):
    """A ``pyfdb`` module that never touches a database: :class:`FakeFdb` answers from memory."""

    def __init__(self, payload=b""):
        super().__init__("pyfdb")
        self.payload = payload
        self.requests = []
        self.fdb_kwargs = []
        # its presence makes the source use the metadata api of pyfdb >= 5
        self.ListElement = FakeListElement

    def FDB(self, **kwargs):
        return FakeFdb(self, **kwargs)


@contextlib.contextmanager
def fake_pyfdb_module(payload):
    """Use a fake ``pyfdb`` in the fdb source for the duration of the block, then clean up.

    :mod:`earthkit.data.sources.fdb` imports pyfdb when it is imported and refuses to load without
    it, so the fake goes in ``sys.modules`` for the import. The module keeps it as its own
    ``pyfdb``, and that must not outlive the block: a later test talking to a real FDB would get its
    data from the fake. So a source module loaded here is taken out of the modules again, with the
    attribute its package holds for it; one that was already loaded gets back the ``pyfdb`` it had.
    """
    saved_pyfdb = sys.modules.get("pyfdb")
    saved_module = sys.modules.get(FDB_MODULE)
    saved_attribute = getattr(saved_module, "pyfdb", _NOT_GIVEN)

    fake = FakePyfdb(payload)
    sys.modules["pyfdb"] = fake
    try:
        module = importlib.import_module(FDB_MODULE)
        if module is saved_module:
            # the module was imported before this block: only its pyfdb attribute is replaced, and
            # the one it had is given back below (monkeypatch would record the fake as the original)
            module.pyfdb = fake
        yield fake
    finally:
        if saved_pyfdb is None:
            sys.modules.pop("pyfdb", None)
        else:
            sys.modules["pyfdb"] = saved_pyfdb

        if saved_module is None:
            loaded = sys.modules.pop(FDB_MODULE, None)
            package = sys.modules.get("earthkit.data.sources")
            if package is not None and getattr(package, "fdb", None) is loaded:
                del package.fdb
        elif saved_attribute is _NOT_GIVEN:
            # the module had no pyfdb of its own, so the one set here goes away again
            if hasattr(saved_module, "pyfdb"):
                del saved_module.pyfdb
        else:
            saved_module.pyfdb = saved_attribute


@pytest.fixture
def fake_pyfdb():
    """The fake pyfdb of :func:`fake_pyfdb_module`, answering a retrieval with GRIB data.

    A test that wants data no reader can open sets its ``payload`` to
    :func:`unknown_bytes` before calling ``from_source()``.
    """
    with open(earthkit_examples_file("test.grib"), "rb") as f, fake_pyfdb_module(f.read()) as fake:
        yield fake


def from_fdb(**kwargs):
    """``from_source("fdb", ...)`` with the request and the configuration of the fake pyfdb."""
    return from_source("fdb", request=dict(FDB_REQUEST), config=FDB_CONFIG, **kwargs)


@pytest.mark.parametrize("path", sorted(FDB_PATHS))
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_fdb_option_is_never_sent_to_pyfdb(path, skip, fake_pyfdb, offline_cache):
    # the source used to take every option it was not given by name as a request key, so the
    # option ended up in the request handed to pyfdb
    ds = from_fdb(**FDB_PATHS[path], **option_kwargs(skip))

    if path == "lazy":
        # lazy access asks pyfdb for the metadata only when the fields are looked at
        assert len(ds.to_fieldlist()) == 1

    assert fake_pyfdb.requests, path
    for request in fake_pyfdb.requests:
        assert OPTION not in request_keys(request), request
    for options in fake_pyfdb.fdb_kwargs:
        assert OPTION not in request_keys(options), options


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_fdb_stores_the_flag_and_leaves_the_request_alone(skip, fake_pyfdb):
    from earthkit.data.sources.fdb import FDBSource

    # the flag is stored as a real bool, None meaning "not set", and it never enters the request
    src = FDBSource(request=dict(FDB_REQUEST), config=FDB_CONFIG, skip_unknown_warning=skip)
    assert src.skip_unknown_warning is bool(skip)
    assert OPTION not in src.request


@pytest.mark.parametrize("stream", [True, False], ids=["stream", "download"])
@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_fdb_forwards_the_option(stream, skip, fake_pyfdb, captured_sources, offline_cache):
    records = captured_sources(FDB_MODULE, "StreamSource", "FDBFileSource")
    from_fdb(stream=stream, **option_kwargs(skip))

    assert len(records) == 1, records
    created, kwargs = records[0]
    # the stream path hands the data to a stream source, the download path to a file source
    assert created == ("StreamSource" if stream else "FDBFileSource")
    # the source always gives its child a real bool, whatever the option was set to
    assert kwargs[OPTION] is bool(skip)


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_fdb_stream_warns_as_it_should(skip, fake_pyfdb, offline_cache, caplog):
    # the stream path reads the bytes pyfdb gives back as a stream, so the warning of the reader
    # that cannot handle them is the "Unknown stream data type" one
    fake_pyfdb.payload = unknown_bytes()

    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        from_fdb(**option_kwargs(skip))

    assert n_unknown_logs(caplog, UNKNOWN_STREAM) == (0 if skip else 1), [r.getMessage() for r in caplog.records]


@pytest.mark.parametrize("skip", [True, False, None], ids=["on", "off", "unset"])
def test_fdb_download_warns_as_it_should(skip, fake_pyfdb, offline_cache, caplog):
    # the download path copies the same bytes into a cache file, which a file source then reads:
    # the warning is the "Unknown file type" one
    fake_pyfdb.payload = unknown_bytes()

    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        from_fdb(stream=False, **option_kwargs(skip))

    assert n_unknown_logs(caplog, UNKNOWN) == (0 if skip else 1), [r.getMessage() for r in caplog.records]


def test_the_fake_pyfdb_does_not_outlive_the_block():
    # The fake is bound to the source module by the import itself, so undoing a monkeypatch of the
    # attribute is not enough: a test that really talks to an FDB would then answer from the fake.
    # Everything the block changed is given back when it ends.
    pyfdb_was = sys.modules.get("pyfdb")
    module_was = sys.modules.get(FDB_MODULE)
    attribute_was = getattr(module_was, "pyfdb", _NOT_GIVEN)

    with fake_pyfdb_module(unknown_bytes()) as fake:
        module = sys.modules[FDB_MODULE]
        assert module.pyfdb is fake, "the source must use the fake while the block lasts"
        assert sys.modules["pyfdb"] is fake

    assert sys.modules.get("pyfdb") is pyfdb_was
    if module_was is None:
        # the source module was loaded here, so it is gone again, with the attribute of its package
        assert sys.modules.get(FDB_MODULE) is None
        assert getattr(sys.modules["earthkit.data.sources"], "fdb", None) is None
    else:
        assert sys.modules[FDB_MODULE] is module_was
        assert getattr(module_was, "pyfdb", _NOT_GIVEN) is attribute_was


def test_the_fake_pyfdb_restores_an_already_loaded_module(fake_pyfdb):
    # The other branch of fake_pyfdb_module(): the source module was imported before the block, so
    # the block only replaces its pyfdb and must give that one back, which is here the fake of the
    # fixture. A real FDB test running after this one would find the real pyfdb instead.
    module = sys.modules[FDB_MODULE]
    with open(earthkit_examples_file("test.grib"), "rb") as f, fake_pyfdb_module(f.read()) as other:
        assert sys.modules[FDB_MODULE] is module
        assert module.pyfdb is other
        assert other is not fake_pyfdb

    assert module.pyfdb is fake_pyfdb, "the fake of the fixture is back after the block"


def test_no_fake_pyfdb_is_left_by_the_tests_above():
    # Nothing the fdb tests installed may outlive them, so this looks at the state the whole
    # session has reached: no fake module in the modules, and no fake bound to the source module.
    fakes = [m for m in list(sys.modules.values()) if isinstance(m, FakePyfdb)]
    assert fakes == [], fakes

    pyfdb = sys.modules.get("pyfdb")
    assert not isinstance(pyfdb, FakePyfdb), pyfdb

    module = sys.modules.get(FDB_MODULE)
    if module is not None:
        # either the module is not there at all, or it has the pyfdb it was imported with
        assert not isinstance(module.pyfdb, FakePyfdb), module.pyfdb


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
