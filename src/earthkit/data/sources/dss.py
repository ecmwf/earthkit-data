# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import os

try:
    from ecmwf.datastores import Client
except ImportError:
    raise ImportError("DSS access requires 'ecmwf-datastores-client' to be installed")

from earthkit.data.utils.request import FileRequestRetriever, RequestBuilder

from .file import FileSource
from .prompt import APIKeyPrompt

LOG = logging.getLogger(__name__)

# The web portal of the ECMWF Data Stores Service, only used in the messages of
# the credentials prompt.
# TODO: confirm the URL once the common data stores portal is live
DSS_PORTAL_URL = "https://datastores.ecmwf.int/"

# The file extensions of the cached downloads, by output format
EXTENSIONS = {
    "grib": ".grib",
    "netcdf": ".nc",
}

# The environment variables and RC file read by ecmwf-datastores-client
RC_FILE_ENV = "ECMWF_DATASTORES_RC_FILE"
DEFAULT_RC_FILE = "~/.ecmwfdatastoresrc"
URL_ENV = "ECMWF_DATASTORES_URL"
KEY_ENV = "ECMWF_DATASTORES_KEY"


class DSSAPIKeyPrompt(APIKeyPrompt):
    register_or_sign_in_url = DSS_PORTAL_URL
    retrieve_api_key_url = DSS_PORTAL_URL

    # No default API url: it has to be the url of the data store to access,
    # which the user has to give
    prompts = [
        dict(
            name="url",
            example="https://datastores.ecmwf.int/api",
            title="API url",
            validate=r"http.?://.*",
        ),
        dict(
            name="key",
            example="abcdef01-0000-1111-2222-0123456789ab",
            title="API key",
            hidden=True,
            validate=r"[\-0-9a-f]+",
        ),
    ]

    config_env = (URL_ENV, KEY_ENV)
    rc_message_base = (
        """You have to store the credentials in {rcfile}; if you follow the
           instructions below it will be automatically done for you. The location
           of this file can be changed with the """
        + RC_FILE_ENV
        + """ environment variable.
    """
    )

    @property
    def rcfile(self):
        # The same file ecmwf-datastores-client reads: the one pointed to by the
        # environment variable when set, otherwise the default one. Unlike the
        # other sources the default file is not used when the variable is set,
        # because the client would not read it.
        return os.getenv(RC_FILE_ENV) or DEFAULT_RC_FILE

    def save(self, input, file):
        # The "key: value" format of the RC file parsed by ecmwf-datastores-client
        for k, v in input.items():
            file.write(f"{k}: {v}\n")

    def load(self, file):
        # Parsed the same way as by ecmwf-datastores-client
        config = {}
        for line in file.readlines():
            if ":" in line:
                k, v = line.strip().split(":", 1)
                config[k] = v.strip()
        return config


def _request_format(request):
    # The output format is named by "data_format"; "format" is also accepted
    # and takes precedence when both are present.
    return request.get("format") or request.get("data_format")


def client(use_prompt, url=None, key=None):
    """Create the ecmwf-datastores-client ``Client``.

    The ``url`` and ``key`` that are not given are taken by the client from the
    environment variables or the RC file. When none of these is configured
    the user is asked for the credentials if ``use_prompt`` is True, otherwise a
    ``FileNotFoundError`` is raised.
    """
    if url is None or key is None:
        prompt = DSSAPIKeyPrompt()
        if not prompt.has_api_config():
            if not use_prompt:
                raise FileNotFoundError(
                    f"Cannot find the DSS credentials file '{prompt.rcfile}' and the "
                    f"{URL_ENV} and {KEY_ENV} environment variables are not set. "
                    "Create the file with your API url and key, set the environment "
                    "variables, pass url= and key= to the source, or call the source "
                    "with prompt=True to be guided through the process."
                )
            rc = prompt.ask_user_and_save()
            url = url if url is not None else rc["url"]
            key = key if key is not None else rc["key"]

    return Client(url=url, key=key)


class DSSRetriever(FileSource):
    """Retrieve data from the ECMWF Data Stores Service (DSS).

    The retrieval uses ecmwf-datastores-client, so the same source can access
    any data store (e.g. CDS, ADS, EWDS) served by the API ``url`` configured.

    Signature::

        DSSRetriever(dataset, *, request, prompt=True, url=None, key=None, skip_unknown_warning=None)

    Parameters
    ----------
    dataset : str
        The dataset (collection) name.
    request : dict or list/tuple of dict
        A single request dictionary or a list/tuple of request dictionaries.
        Required, keyword-only. May contain the ``split_on`` key. The request
        is sent to the server as given, apart from ``split_on``.
    prompt : bool
        When True (default) and no credentials are configured, the user is asked
        for them and they are saved to ``~/.ecmwfdatastoresrc`` (or to the file
        pointed to by ``ECMWF_DATASTORES_RC_FILE``). When False no prompt is
        issued and a ``FileNotFoundError`` is raised instead.
    url : str or None
        The API url. When None (default) it is taken from the
        ``ECMWF_DATASTORES_URL`` environment variable or the RC file.
    key : str or None
        The API key. When None (default) it is taken from the
        ``ECMWF_DATASTORES_KEY`` environment variable or the RC file.
    skip_unknown_warning : bool or None
        When True, hide the "Unknown file type, no reader available" log
        warning for files the download contains but no reader handles. When
        None (default) the warning is hidden automatically if all the requests
        name a format; True/False overrides that choice. The option is never
        part of the server request.
    """

    sphinxdoc = """
    DSSRetriever

    Signature::

        from_source("dss", dataset, *, request, prompt=True, url=None, key=None, skip_unknown_warning=None)
    """

    def __init__(self, dataset, *, request, prompt=True, url=None, key=None, skip_unknown_warning=None):
        super().__init__()

        if not isinstance(dataset, str):
            raise TypeError(f"dataset must be a str, got {type(dataset).__name__}")

        self.dataset = dataset
        self.prompt = prompt
        self._url = url
        self._key = key

        # Expands split_on and turns the request into a list of requests. No
        # normaliser: the requests reach the server as the user wrote them.
        self.request = RequestBuilder(self, request=request).requests

        # ``skip_unknown_warning`` hides the "Unknown file type, no reader available"
        # log warning. When left out (None) it is set automatically: a request that
        # names its format can come back as a zip that also holds files no reader
        # handles, e.g. provenance.json next to the data. They are skipped either
        # way, so don't warn about them. True or False overrides that choice.
        if skip_unknown_warning is None:
            self.skip_unknown_warning = all(_request_format(r) for r in self.request)
        else:
            self.skip_unknown_warning = bool(skip_unknown_warning)

        # Download each request in parallel when the config allows it
        retriever = FileRequestRetriever(self, retriever=self._retrieve_one)
        self.path = retriever.retrieve(self.request, self.dataset)

    @property
    def requests(self):
        return self.request

    def _retrieve_one(self, request, dataset):
        def retrieve(target, args):
            self._download(args[0], args[1], target)

        # An explicit url can point to another data store serving the same
        # dataset name, so it is part of the cache key
        cache_args = (dataset, request) if self._url is None else (dataset, request, self._url)

        return self._cache_file(
            retrieve,
            cache_args,
            extension=EXTENSIONS.get(_request_format(request), ".cache"),
        )

    def _download(self, dataset, request, target):
        remote = self.client().submit(dataset, request)
        LOG.info("DSS request %s submitted for dataset '%s'", remote.request_id, dataset)
        results = remote.get_results()
        self.source_filename = results.location.split("/")[-1]
        results.download(target)

    def client(self):
        return client(self.prompt, url=self._url, key=self._key)
