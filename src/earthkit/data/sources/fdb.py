# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import inspect
import logging
import os
import shutil
import warnings

try:
    import pyfdb
except ImportError:
    raise ImportError("FDB access requires 'pyfdb' to be installed")

from earthkit.data.sources import Source
from earthkit.data.sources.file import FileSource
from earthkit.data.sources.stream import StreamSource
from earthkit.data.utils.request import RequestBuilder, RequestMapper

LOG = logging.getLogger(__name__)

# The names pyfdb.FDB() has given its application (formerly "user") configuration option,
# newest first: "userconfig" before pyfdb 5, then "user_config", then "app_config", with
# the older names kept by pyfdb as deprecated aliases for a while.
_PYFDB_APP_CONFIG_NAMES = ("app_config", "user_config", "userconfig")


def _pyfdb_app_config_name():
    """Return the newest name under which the installed pyfdb.FDB() takes the application config.

    It is determined on every call (it is cheap compared to creating an FDB), so that it always
    follows the ``pyfdb`` module this module uses.
    """
    try:
        params = inspect.signature(pyfdb.FDB).parameters
    except (TypeError, ValueError):
        params = {}

    for name in _PYFDB_APP_CONFIG_NAMES:
        if name in params:
            return name

    # the signature is not introspectable: "user_config" is accepted by every pyfdb >= 5
    return "user_config"


def open_fdb(fdb_kwargs):
    """Create a ``pyfdb.FDB`` from options named the earthkit-data way.

    Parameters
    ----------
    fdb_kwargs: dict
        The options of ``pyfdb.FDB()``, with the application configuration under ``app_config``.
        It is passed to pyfdb under the name the installed version expects.
    """
    kwargs = dict(fdb_kwargs)
    if "app_config" in kwargs:
        kwargs[_pyfdb_app_config_name()] = kwargs.pop("app_config")
    return pyfdb.FDB(**kwargs)


def _resolve_app_config(app_config=None, user_config=None, userconfig=None):
    """Return the application configuration given under ``app_config`` or one of its deprecated aliases."""
    given = {
        k: v
        for k, v in (("app_config", app_config), ("user_config", user_config), ("userconfig", userconfig))
        if v is not None
    }

    if len(given) > 1:
        raise ValueError(
            f"Specify only one of 'app_config', 'user_config' or 'userconfig', got {', '.join(map(repr, given))}."
        )

    for name in ("user_config", "userconfig"):
        if name in given:
            warnings.warn(
                f"'{name}' is deprecated, use 'app_config' instead",
                DeprecationWarning,
                stacklevel=3,  # Point the warning at the caller of FDBSource()
            )

    return next(iter(given.values()), None)


class FDBSource(Source):
    def __init__(
        self,
        *args,
        request=None,
        stream=True,
        config=None,
        app_config=None,
        user_config=None,
        userconfig=None,
        lazy=False,
        skip_unknown_warning: bool | None = None,
        **kwargs,
    ):
        super().__init__()

        for k in ["group_by", "batch_size"]:
            if k in kwargs:
                raise ValueError(f"Invalid argument '{k}' for FDBSource. Deprecated since 0.8.0.")

        app_config = _resolve_app_config(app_config, user_config, userconfig)

        self.lazy = lazy
        # The options of pyfdb.FDB(), named the earthkit-data way: open_fdb() renames them for the
        # installed pyfdb. They also go back into from_source("fdb") for lazy retrieval.
        self._fdb_kwargs = {}
        if config is not None:
            self._fdb_kwargs["config"] = config
        if app_config is not None:
            self._fdb_kwargs["app_config"] = app_config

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

        if not (config or app_config):
            self._check_env()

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
            fdb = open_fdb(self._fdb_kwargs)
            if self.stream:
                stream = fdb.retrieve(self.request)
                if hasattr(stream, "open") and callable(stream.open):
                    stream.open()
                return StreamSource(stream, skip_unknown_warning=self.skip_unknown_warning, **self._stream_kwargs)
            else:
                return FDBFileSource(fdb, self.request, skip_unknown_warning=self.skip_unknown_warning)
        else:
            mapper = FDBRequestMapper(self.request, fdb_kwargs=self._fdb_kwargs)
            retriever = FDBRetriever(self._fdb_kwargs)
            from earthkit.data.field.grib.virtual import VirtualGribFieldList

            return VirtualGribFieldList(mapper, retriever)


class FDBFileSource(FileSource):
    def __init__(self, fdb, request, skip_unknown_warning=None):
        # the option is taken by name, so that the reader of the retrieved file finds it on this
        # source instead of getting it as an argument it does not know
        super().__init__(skip_unknown_warning=skip_unknown_warning)
        self.fdb = fdb
        self.path = self._retrieve(request)

    def _retrieve(self, request):
        def retrieve(target, request):
            with open(target, "wb") as o, self.fdb.retrieve(request) as i:
                shutil.copyfileobj(i, o)

        return self._cache_file(
            retrieve,
            request,
        )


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

    def __init__(self, request, fdb_kwargs=None, **kwargs):
        super().__init__(request, **kwargs)
        self.fdb_kwargs = fdb_kwargs or {}
        self.metadata_alias = {
            "stepRange": "step",
            "typeOfLevel": "leveltype",
            "level": "levelist",
            "dataDate": "date",
            "dataTime": "time",
        }

    def _build(self):
        r = []
        # check for pyfdb >=5
        has_new_api = hasattr(pyfdb, "ListElement")
        fdb = open_fdb(self.fdb_kwargs)
        if has_new_api:
            for el in fdb.list(self.request, level=3):
                data = el.combined_key()
                r.append(self._convert(data))
        else:
            for el in fdb.list(self.request, True, True):
                data = el["keys"]
                r.append(self._convert(data))

        return r

    @staticmethod
    def _convert(data):
        for k in data:
            c = FDBRequestMapper._CONVERT_MAP.get(k, None)
            if c:
                data[k] = c(data[k])

        return data
