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
import re
import sys
import threading
from dataclasses import dataclass

try:
    from ecmwf.datastores import Client
except ImportError:
    raise ImportError("DSS access requires 'ecmwf-datastores-client' to be installed")

import requests

from earthkit.data.core.ipython import ipython_active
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


# ---------------------------------------------------------------------------------------
# Licences and site policies
# ---------------------------------------------------------------------------------------
#
# The server rejects a request with a 403 when the user has not accepted
#
# - a licence of the dataset: the error title is "required licences not accepted", and
#   the error names no licence. The licences of a dataset are the "license" links of its
#   catalogue entry that carry an "id" and a "rev".
# - a site policy, e.g. the terms of use of the data store: the error says the user
#   "didn't accept all required site policies" and lists them as "<label> (rev. <n>)".
#   The label is matched to the id in the list of the "portal" licences.
#
# Accepting is a legal agreement, so it is only done with the user's consent: an
# explicit accept_licences=True, or a "yes" to the question asked in an interactive
# session.

DATASET_LICENCE_ERROR_TITLE = "required licences not accepted"
SITE_POLICY_ERROR_TEXT = "site polic"
_SITE_POLICY_RE = re.compile(r"([^,:\n]+?)\s*\(rev\.\s*(\d+)\)")

# Requests downloaded in parallel can hit the same 403: ask and accept one at a time
_LICENCE_LOCK = threading.Lock()


class LicenceNotAcceptedError(PermissionError):
    """A retrieval needs licences or site policies the user has not accepted.

    The ``licences`` attribute holds the :class:`Licence` objects concerned, when known.
    """

    def __init__(self, message, licences=()):
        super().__init__(message)
        self.licences = list(licences)


@dataclass(frozen=True)
class Licence:
    """A licence or site policy of the data stores."""

    id: str
    revision: int
    label: str
    url: str | None = None

    def __str__(self):
        s = f"{self.label} ({self.id}, revision {self.revision})"
        if self.url:
            s += f": {self.url}"
        return s


def _error_json(exc):
    try:
        j = exc.response.json()
    except Exception:
        return {}
    return j if isinstance(j, dict) else {}


def _licence_error_kind(exc):
    """Tell whether ``exc`` is a 403 for licences ("dataset") or site policies ("site").

    Other 403s, e.g. when downloads are closed for maintenance, give None.
    """
    response = getattr(exc, "response", None)
    if not isinstance(exc, requests.HTTPError) or response is None or response.status_code != 403:
        return None

    j = _error_json(exc)
    if str(j.get("title", "")).strip().lower() == DATASET_LICENCE_ERROR_TITLE:
        return "dataset"

    text = "\n".join([str(j.get("title", "")), str(j.get("detail", "")), str(exc)])
    if SITE_POLICY_ERROR_TEXT in text.lower():
        return "site"
    return None


def _server_message(exc):
    j = _error_json(exc)
    return str(j.get("detail") or j.get("title") or exc)


def _accepted(client):
    return {(str(x["id"]), int(x["revision"])) for x in client.get_accepted_licences(scope="all")}


def dataset_licences(client, dataset):
    """The licences of ``dataset``, from the "license" links of its catalogue entry."""
    links = client.get_collection(dataset).json.get("links", [])
    return [
        Licence(id=str(x["id"]), revision=int(x["rev"]), label=x.get("title") or str(x["id"]), url=x.get("href"))
        for x in links
        if x.get("rel") == "license" and x.get("id") is not None and x.get("rev") is not None
    ]


def _missing_dataset_licences(client, dataset):
    accepted = _accepted(client)
    return [x for x in dataset_licences(client, dataset) if (x.id, x.revision) not in accepted]


def _missing_site_policies(client, exc):
    """The site policies named by the 403 ``exc``.

    Returns the policies found in the list of the portal licences and the
    "<label> (rev. <n>)" names that could not be found there.
    """
    j = _error_json(exc)
    text = str(j.get("detail", "")) if j else str(exc)
    if "(rev." not in text:
        text = str(exc)

    portal = {}
    for x in client.get_licences(scope="portal"):
        key = (str(x.get("label", "")).strip().casefold(), int(x["revision"]))
        portal[key] = Licence(
            id=str(x["id"]), revision=int(x["revision"]), label=x.get("label") or x["id"], url=x.get("attachment_url")
        )

    found, unknown = [], []
    for label, rev in _SITE_POLICY_RE.findall(text):
        label = label.strip()
        if label.lower().startswith("missing policies are"):
            continue
        licence = portal.get((label.casefold(), int(rev)))
        if licence is None:
            unknown.append(f"{label} (rev. {rev})")
        elif licence not in found:
            found.append(licence)
    return found, unknown


def _interactive():
    stdin = sys.stdin
    return bool(ipython_active) or (stdin is not None and stdin.isatty())


def _ask(licences, what):
    print(f"\n{what}:")
    for x in licences:
        print(f"  - {x}")
    print("Please read them before accepting.")
    answer = input("Do you accept them? [y/N]: ")
    return answer.strip().lower() in ("y", "yes")


def _accept(client, licences, *, accept, ask, what, how):
    """Accept ``licences`` when the user consents.

    The consent is ``accept=True``, or a "yes" to the question asked when ``ask``
    is True and the session is interactive. Otherwise a LicenceNotAcceptedError is
    raised, ``how`` telling how to accept them.
    """
    listing = "\n".join(f"  - {x}" for x in licences)

    if not accept:
        if not (ask and _interactive()):
            raise LicenceNotAcceptedError(f"{what}:\n{listing}\n{how}", licences)
        if not _ask(licences, what):
            raise LicenceNotAcceptedError(f"{what}, and you did not accept them:\n{listing}", licences)

    for x in licences:
        client.accept_licence(x.id, revision=x.revision)
        LOG.warning("Accepted %s", x)


def accept_licences(dataset, *, confirm=True, url=None, key=None):
    """Accept the licences of a DSS dataset that have not been accepted yet.

    Parameters
    ----------
    dataset : str
        The dataset (collection) name.
    confirm : bool
        When True (default), the licences are listed and the user is asked to
        accept them; a LicenceNotAcceptedError is raised when the user does not
        accept them or the session is not interactive. When False, the licences
        are accepted without asking.
    url, key : str or None
        The API url and key, as in the dss source.

    Returns
    -------
    list of Licence
        The licences accepted. Empty when all of them had already been accepted.
    """
    c = client(_interactive(), url=url, key=key)
    with _LICENCE_LOCK:
        missing = _missing_dataset_licences(c, dataset)
        if not missing:
            LOG.info("All the licences of dataset '%s' have already been accepted", dataset)
            return []
        _accept(
            c,
            missing,
            accept=not confirm,
            ask=confirm,
            what=f"The dataset '{dataset}' requires licences you have not accepted",
            how=(
                "Read them, then accept them with "
                f"earthkit.data.sources.dss.accept_licences({dataset!r}, confirm=False)."
            ),
        )
        return missing


class DSSRetriever(FileSource):
    """Retrieve data from the ECMWF Data Stores Service (DSS).

    The retrieval uses ecmwf-datastores-client, so the same source can access
    any data store (e.g. CDS, ADS, EWDS) served by the API ``url`` configured.

    Signature::

        DSSRetriever(dataset, *, request, prompt=True, url=None, key=None, accept_licences=False,
                     skip_unknown_warning=None)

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
        issued and a ``FileNotFoundError`` is raised instead. Also controls the
        question asked when the server rejects a request because licences or site
        policies have not been accepted: when True and the session is
        interactive, they are listed and the user is asked to accept them.
    url : str or None
        The API url. When None (default) it is taken from the
        ``ECMWF_DATASTORES_URL`` environment variable or the RC file.
    key : str or None
        The API key. When None (default) it is taken from the
        ``ECMWF_DATASTORES_KEY`` environment variable or the RC file.
    accept_licences : bool
        When True, the licences of the dataset and the site policies the server
        says have not been accepted are accepted without asking, then the
        request is sent again. Default is False. Only use it after reading them.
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

        from_source("dss", dataset, *, request, prompt=True, url=None, key=None, accept_licences=False,
                    skip_unknown_warning=None)
    """

    def __init__(
        self,
        dataset,
        *,
        request,
        prompt=True,
        url=None,
        key=None,
        accept_licences=False,
        skip_unknown_warning=None,
    ):
        super().__init__()

        if not isinstance(dataset, str):
            raise TypeError(f"dataset must be a str, got {type(dataset).__name__}")

        self.dataset = dataset
        self.prompt = prompt
        self._url = url
        self._key = key
        self.accept_licences = bool(accept_licences)
        # the licences the user said no to: not asked again for the other requests
        self._declined = set()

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
        remote = self._submit(self.client(), dataset, request)
        LOG.info("DSS request %s submitted for dataset '%s'", remote.request_id, dataset)
        results = remote.get_results()
        self.source_filename = results.location.split("/")[-1]
        results.download(target)

    def _submit(self, client, dataset, request):
        """Submit the request, accepting the licences it needs when the user consents."""
        handled = set()
        while True:
            try:
                return client.submit(dataset, request)
            except requests.HTTPError as e:
                kind = _licence_error_kind(e)
                if kind is None:
                    raise
                if kind in handled:
                    # accepting what could be found did not help
                    raise LicenceNotAcceptedError(
                        f"The request for dataset '{dataset}' is still rejected: {_server_message(e)}"
                    ) from e
                handled.add(kind)
                self._handle_licence_error(client, dataset, kind, e)

    def _handle_licence_error(self, client, dataset, kind, exc):
        how = f"Read them, then accept them by passing accept_licences=True to from_source('dss', {dataset!r}, ...)"

        with _LICENCE_LOCK:
            if kind == "dataset":
                missing = _missing_dataset_licences(client, dataset)
                what = f"The dataset '{dataset}' requires licences you have not accepted"
                how += f", by calling earthkit.data.sources.dss.accept_licences({dataset!r})"
                if not missing:
                    # another request may have accepted them meanwhile: try again
                    return
            else:
                missing, unknown = _missing_site_policies(client, exc)
                what = "The data store requires site policies you have not accepted"
                if unknown:
                    raise LicenceNotAcceptedError(
                        f"{what}, which could not be identified: {', '.join(unknown)}. "
                        f"Accept them on the data store web portal. Server message: {_server_message(exc)}",
                        missing,
                    ) from exc
                if not missing:
                    return

            how += f", or on the data store web portal. Server message: {_server_message(exc)}"

            declined = [x for x in missing if x in self._declined]
            if declined:
                raise LicenceNotAcceptedError(
                    f"{what}, and you did not accept them:\n" + "\n".join(f"  - {x}" for x in declined),
                    declined,
                ) from exc

            try:
                _accept(client, missing, accept=self.accept_licences, ask=self.prompt, what=what, how=how)
            except LicenceNotAcceptedError as e:
                self._declined.update(missing)
                raise e from exc

    def client(self):
        return client(self.prompt, url=self._url, key=self._key)
