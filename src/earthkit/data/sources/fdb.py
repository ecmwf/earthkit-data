# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import inspect
import io
import json
import logging
import os
import shutil
import warnings
from collections.abc import Generator

try:
    import pyfdb
except ImportError:
    raise ImportError("FDB access requires 'pyfdb' to be installed")

from earthkit.data.sources import Source
from earthkit.data.sources.file import FileSource
from earthkit.data.sources.stream import StreamSource
from earthkit.data.utils.request import RequestBuilder, RequestMapper

LOG = logging.getLogger(__name__)


class _FDBDataHandleResolver:
    def get_data_handles(self, fdb: "pyfdb.FDB", request, *, fuzzy=False) -> "Generator[pyfdb.DataHandle]":
        """Yield the data handles FDB holds for the request.

        With ``fuzzy=True`` the request may be incomplete: one handle is yielded for every
        match of ``fdb.list``. Otherwise a single handle is retrieved for the request.
        The handles are not opened.
        """
        if fuzzy:
            for element in fdb.list(request):
                if element.data_handle is not None:
                    yield element.data_handle
        else:
            yield fdb.retrieve(request)


class _ChainedHandles(io.RawIOBase):
    """Read the data handles one after the other, opening each when needed and closing it at its end."""

    def __init__(self, handles):
        super().__init__()
        self._handles = iter(handles)
        self._current = None
        self._error = None

    def readable(self):
        return True

    def _close_current(self):
        handle, self._current = self._current, None
        if handle is not None:
            handle.close()

    def readinto(self, buffer):
        if self._error is not None:  # a peek error swallowed by the reader must not skip a handle
            raise self._error
        try:
            while True:
                if self._current is None:
                    self._current = next(self._handles, None)
                    if self._current is None:
                        return 0
                    if callable(getattr(self._current, "open", None)):
                        self._current.open()
                if n := self._current.readinto(buffer):
                    return n
                self._close_current()
        except BaseException as e:
            self._error = e
            self._close_current()
            raise

    def close(self):
        self._close_current()
        super().close()


class FDBSource(Source, _FDBDataHandleResolver):
    # pyfdb renamed the "userconfig" option of FDB() to "user_config". True when the
    # installed pyfdb uses the new name. Lazily determined by _use_user_config_option().
    _has_user_config_option = None

    def __init__(
        self,
        *args,
        request=None,
        stream=True,
        config=None,
        userconfig=None,
        user_config=None,
        lazy=False,
        fuzzy=False,
        skip_unknown_warning: bool | None = None,
        **kwargs,
    ):
        super().__init__()

        for k in ["group_by", "batch_size"]:
            if k in kwargs:
                raise ValueError(f"Invalid argument '{k}' for FDBSource. Deprecated since 0.8.0.")

        if userconfig is not None and user_config is not None:
            raise ValueError("Specify only one of 'userconfig' or 'user_config', not both.")

        if userconfig is not None:
            warnings.warn(
                "'userconfig' is deprecated, use 'user_config' instead",
                DeprecationWarning,
                stacklevel=2,  # Point the warning at the user's call site
            )
            user_config = userconfig

        self.lazy = lazy
        self.fuzzy = fuzzy
        self._fdb_kwargs = {}
        if config is not None:
            self._fdb_kwargs["config"] = config
        if user_config is not None:
            self._fdb_kwargs["user_config" if self._use_user_config_option() else "userconfig"] = user_config

        self._stream_kwargs = dict()
        for k in ["read_all"]:
            if k in kwargs:
                raise ValueError(f"Invalid argument '{k}' for FDBSource. Removed since 1.0.0.")

        self.stream = stream

        # ``skip_unknown_warning`` hides the warning of the readers that cannot handle the data:
        # "Unknown stream data type" when it is streamed, "Unknown file type" when it is retrieved
        # into a file. FDB holds GRIB data, so the warning is rarely seen. It is a named option, so
        # that it never ends up in the request handed to pyfdb, and the default None means the
        # option was not set and the warning is logged. The child sources built in mutate() get it.
        self.skip_unknown_warning = bool(skip_unknown_warning)

        request_builder = RequestBuilder(self, *args, request=request, **kwargs)
        self.request = request_builder.requests

        if len(self.request) == 0:
            raise ValueError("FDBSource: no requests to process")

        if len(self.request) > 1:
            raise ValueError("FDBSource: multiple requests are not supported")

        self.request = self.request[0]

        if not (config or user_config):
            self._check_env()

    @classmethod
    def _use_user_config_option(cls):
        """Tell whether pyfdb.FDB() takes the user config as "user_config" or as "userconfig".

        Returns
        -------
        bool
            True if pyfdb.FDB() accepts "user_config" (pyfdb >= 5), False if it only
            accepts the legacy "userconfig" option.
        """
        if cls._has_user_config_option is None:
            try:
                params = inspect.signature(pyfdb.FDB.__init__).parameters
                cls._has_user_config_option = "user_config" in params
            except (TypeError, ValueError):
                # the signature is not introspectable, assume the legacy option
                cls._has_user_config_option = False

        return cls._has_user_config_option

    def _check_env(self):
        fdb_home = os.environ.get("FDB_HOME", None)
        fdb_conf = os.environ.get("FDB5_CONFIG", None)
        if fdb_home is None and fdb_conf is None:
            raise ValueError(
                """Neither FDB_HOME nor FDB5_CONFIG environment variable
                was set! Please define either one to access FDB.
                See: https://fields-database.readthedocs.io for details about FDB."""
            )

    def mutate(self):
        if not self.lazy:
            fdb = pyfdb.FDB(**self._fdb_kwargs)
            if self.stream:
                # one stream over all the handles: they are listed, opened and closed one at a
                # time, when their bytes are needed
                stream = io.BufferedReader(_ChainedHandles(self.get_data_handles(fdb, self.request, fuzzy=self.fuzzy)))
                return StreamSource(stream, skip_unknown_warning=self.skip_unknown_warning, **self._stream_kwargs)
            else:
                return FDBFileSource(
                    fdb,
                    self.request,
                    fuzzy=self.fuzzy,
                    skip_unknown_warning=self.skip_unknown_warning,
                    fdb_kwargs=self._fdb_kwargs,
                )
        else:
            mapper = FDBRequestMapper(self.request, fuzzy=self.fuzzy, fdb_kwargs=self._fdb_kwargs)
            retriever = FDBRetriever(self._fdb_kwargs)
            from earthkit.data.field.grib.virtual import VirtualGribFieldList

            return VirtualGribFieldList(mapper, retriever)


class FDBFileSource(FileSource, _FDBDataHandleResolver):
    def __init__(self, fdb: "pyfdb.FDB", request, fuzzy=False, skip_unknown_warning=None, fdb_kwargs=None):
        # the option is taken by name, so that the reader of the retrieved file finds it on this
        # source instead of getting it as an argument it does not know
        super().__init__(skip_unknown_warning=skip_unknown_warning)
        self.fdb = fdb
        self.fdb_kwargs = fdb_kwargs or {}
        self.path = self._retrieve(request, fuzzy=fuzzy)

    def _retrieve(self, request, fuzzy=False):
        def retrieve(target, request):
            with open(target, "wb") as o:
                for handle in self.get_data_handles(self.fdb, request, fuzzy=fuzzy):
                    with handle:
                        shutil.copyfileobj(handle, o)

        # the FDB is part of the key: the same request sent to another FDB must not share the file
        env = {k: os.environ.get(k) for k in ("FDB_HOME", "FDB5_CONFIG", "FDB5_CONFIG_FILE")}
        fdb = json.loads(json.dumps({"kwargs": self.fdb_kwargs, "env": env}, default=str))
        return self._cache_file(retrieve, request, hash_extra={"fuzzy": fuzzy, "fdb": fdb})


class FDBRetriever:
    def __init__(self, fdb_kwargs):
        self.fdb_kwargs = fdb_kwargs

    def get(self, request):
        from . import from_source

        return from_source("fdb", request, stream=True, **self.fdb_kwargs).to_fieldlist(read_all=True)


class FDBRequestMapper(RequestMapper):
    _CONVERT_MAP = {
        "date": int,
        "time": int,
        "step": int,
        "levelist": int,
        "level": int,
    }

    def __init__(self, request, fuzzy=False, fdb_kwargs=None, **kwargs):
        super().__init__(request, **kwargs)
        self.fdb_kwargs = fdb_kwargs or {}
        self.fuzzy = fuzzy
        self.metadata_alias = {
            "stepRange": "step",
            "typeOfLevel": "leveltype",
            "level": "levelist",
            "dataDate": "date",
            "dataTime": "time",
        }

    def _check_if_complete_request(self, data):
        if self.fuzzy:
            return True
        # If not fuzzy, check if all requested keys are present in the data
        return set(self.request) == set(data)

    def _build(self):
        r = []
        # check for pyfdb >=5
        has_new_api = hasattr(pyfdb, "ListElement")
        fdb = pyfdb.FDB(**self.fdb_kwargs)
        if has_new_api:
            for el in fdb.list(self.request, level=3):
                data = el.combined_key()
                if not self._check_if_complete_request(data):
                    continue
                r.append(self._convert(data))
        else:
            for el in fdb.list(self.request, True, True):
                data = el["keys"]
                if not self._check_if_complete_request(data):
                    continue
                r.append(self._convert(data))

        return r

    @staticmethod
    def _convert(data):
        for k in data:
            c = FDBRequestMapper._CONVERT_MAP.get(k, None)
            if c:
                data[k] = c(data[k])

        return data
