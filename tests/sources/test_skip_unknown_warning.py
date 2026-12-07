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

The older ``skip_warning`` option is deprecated in its favour: a call to :func:`from_source` that
passes it warns once, points at the caller and means the same as ``skip_unknown_warning``, so it
too never reaches a reader.

All of this is offline: the ``url`` tests use ``file://`` urls, the ``sample`` tests point the
sample data root at a temporary directory, the ``ecfs`` tests replace the "ecp" command and the
stream tests replace the url stream transport. A stream test always needs a stream with a
``peek()`` method, which is what the readers look at to recognise the data: a plain
``io.BytesIO`` has none, so the GRIB stream reader becomes the default and nothing is logged.
"""

import inspect
import io
import logging
import os
import shutil
import sys
import warnings

import pytest

from earthkit.data import config, from_source
from earthkit.data.core.temporary import temp_directory
from earthkit.data.sources.helpers import (
    _from_ecfs,
    _from_file,
    _from_sample,
    _from_stream,
    _from_url,
)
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

DEPRECATION = "'skip_warning' is deprecated, use 'skip_unknown_warning' instead"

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

# The sources listing the deprecated skip_warning, with the warning each of them logs for data
# no reader can open.
DEPRECATED_CASES = [
    ("file", UNKNOWN),
    pytest.param("url", UNKNOWN, marks=needs_file_url),
    pytest.param("sample", UNKNOWN, marks=needs_file_url),
    ("stream", UNKNOWN_STREAM),
    ("ecfs", UNKNOWN),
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


def deprecations(recwarn):
    return [w for w in recwarn if issubclass(w.category, DeprecationWarning) and DEPRECATION in str(w.message)]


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


@pytest.mark.parametrize("source", sorted(HELPER_FOR_SOURCE))
def test_the_deprecated_option_is_still_listed_for_the_source(source):
    # skip_warning is deprecated, not removed: it is still an option from_source takes
    assert "skip_warning" in inspect.signature(HELPER_FOR_SOURCE[source]).parameters


def test_the_option_is_listed_in_the_type_stub():
    # The stub file mirrors the helper signatures, but it is never imported: check its text.
    import earthkit.data.sources as sources

    stub = os.path.join(os.path.dirname(sources.__file__), "__init__.pyi")
    with open(stub) as f:
        text = f.read()

    for source in sorted(HELPER_FOR_SOURCE):
        overload = text.split(f'Literal["{source}"]')[1].split("-> Data")[0]
        assert "skip_unknown_warning" in overload, source
        assert "skip_warning" in overload, source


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
    assert "skip_warning" not in src._kwargs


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


@pytest.mark.parametrize("source,warning", DEPRECATED_CASES)
@pytest.mark.parametrize("value", [True, False], ids=["true", "false"])
def test_skip_warning_is_deprecated(
    source,
    warning,
    value,
    data_dir,
    sample_root,
    offline_cache,
    fake_url_stream,
    fake_ecfs,
    caplog,
    recwarn,
):
    # once per from_source() call, whatever the source or the value, and it means exactly what
    # skip_unknown_warning means
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        from_source(source, source_arg(source, data_dir, UNKNOWN_FILE), skip_warning=value)

    warns = deprecations(recwarn)
    assert len(warns) == 1, [str(w.message) for w in warns]
    assert str(warns[0].message) == DEPRECATION
    # pointing at this call, not at the internals that raise it
    assert os.path.basename(warns[0].filename) == os.path.basename(__file__)
    assert n_unknown_logs(caplog, warning) == (0 if value else 1)


@pytest.mark.parametrize("old,new,n", [(True, False, 0), (False, True, 0), (True, True, 0), (False, False, 1)])
def test_both_options(old, new, n, data_dir, offline_cache, caplog, recwarn):
    # the flag is on when either option is on, and the deprecated one warns all the same
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        from_source("file", source_arg("file", data_dir, UNKNOWN_FILE), skip_warning=old, skip_unknown_warning=new)

    assert n_unknown_logs(caplog) == n
    assert len(deprecations(recwarn)) == 1


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("name", [GRIB, "mixed.zip"])
def test_deprecated_option_gets_no_leftover_arguments(
    source, name, data_dir, sample_root, offline_cache, caplog, recwarn
):
    # skip_warning used to stay in the keyword arguments handed to every reader, including those
    # of the members of an archive, which warn that the argument has no effect
    with caplog.at_level(logging.WARNING, logger="earthkit.data"):
        ds = from_source(source, source_arg(source, data_dir, name), skip_warning=True)

    assert user_warnings(recwarn) == []
    # once, not once per member of the archive
    assert len(deprecations(recwarn)) == 1
    assert n_unknown_logs(caplog) == 0
    assert len(ds.to_fieldlist()) == 2


def test_map_skip_warning():
    from earthkit.data.sources.helpers import _map_skip_warning

    # not given at all: no warning, and None keeps the option out of the source arguments
    assert _map_skip_warning(None, None) is None
    assert _map_skip_warning(None, True) is True
    assert _map_skip_warning(None, False) is False

    with warnings.catch_warnings(record=True) as recwarn:
        warnings.simplefilter("always")
        # a True value of either option turns the flag on; the deprecated one still warns
        assert _map_skip_warning(True, None) is True
        assert _map_skip_warning(True, False) is True
        assert _map_skip_warning(True, True) is True
        assert _map_skip_warning(False, True) is True
        assert _map_skip_warning(False, False) is False

    assert [str(w.message) for w in recwarn] == [DEPRECATION] * 5
    assert [w.category for w in recwarn] == [DeprecationWarning] * 5


if __name__ == "__main__":
    from earthkit.data.utils.testing import main

    main(__file__)
