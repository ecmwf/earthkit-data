# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Shared logic of the sources retrieving data from the ECMWF data stores.

The cds, ads and ewds sources (using cdsapi) and the dss source (using
ecmwf-datastores-client) build, split and cache their requests in the same way.
Only the client and the call downloading one request differ. This module imports
neither client package, so each source needs only its own one installed.
"""

import logging

from earthkit.data.decorators import normalise
from earthkit.data.utils.request import FileRequestRetriever, RequestBuilder

from .file import FileSource

LOG = logging.getLogger(__name__)


EXTENSIONS = {
    "grib": ".grib",
    "netcdf": ".nc",
}


def _request_format(request):
    # New style CDS/ADS/EWDS/DSS requests use "data_format" instead of "format".
    # When both are present "format" takes precedence.
    return request.get("format") or request.get("data_format")


class CDSBaseRetriever(FileSource):
    """Base class of the data store sources.

    Subclasses provide :meth:`client` and, when their client does not follow the
    cdsapi interface, :meth:`_download`.
    """

    def __init__(self, dataset, *args, request=None, prompt=True, skip_unknown_warning=None, **kwargs):
        super().__init__()

        self.prompt = prompt
        assert isinstance(dataset, str)

        self.dataset = dataset

        request_builder = RequestBuilder(self, *args, request=request, normaliser=self._normalise_request, **kwargs)
        self.request = request_builder.requests

        # ``skip_unknown_warning`` hides the "Unknown file type, no reader available"
        # log warning. It is a named option so it never ends up in the server request.
        # When the user left it out (None) it is set automatically: a request that
        # names its format can come back as a zip that also holds files no reader
        # handles, e.g. provenance.png next to the NetCDF data. They are skipped
        # either way, so don't warn about them. Only the unknown readers look at
        # this flag, the other readers get no extra arguments. An explicit True or
        # False from the user overrides the automatic choice.
        if skip_unknown_warning is None:
            self.skip_unknown_warning = all(_request_format(r) for r in self.request)
        else:
            self.skip_unknown_warning = bool(skip_unknown_warning)

        # Download each request in parallel when the config allows it
        retriever = FileRequestRetriever(self, retriever=self._retrieve_one)
        self.path = retriever.retrieve(self.request, self.dataset)

    def _retrieve_one(self, request, dataset):
        def retrieve(target, args):
            self._download(args[0], args[1], target)

        request_format = _request_format(request)

        return self._cache_file(
            retrieve,
            self._cache_args(dataset, request),
            extension=EXTENSIONS.get(request_format, ".cache"),
        )

    def _cache_args(self, dataset, request):
        """The arguments identifying the cached file of one request."""
        return (dataset, request)

    def _download(self, dataset, request, target):
        """Retrieve one request into ``target`` using a cdsapi-like client."""
        result = self.client().retrieve(dataset, request)
        self.source_filename = result.location.split("/")[-1]
        result.download(target=target)

    @staticmethod
    @normalise("area", "bounding-box(list)")
    def _normalise_request(**kwargs):
        return kwargs

    # TODO: review if we need this property
    @property
    def requests(self):
        return self.request

    def client(self):
        raise NotImplementedError
