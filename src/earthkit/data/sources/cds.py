# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#


import logging

try:
    import cdsapi
except ImportError:
    raise ImportError("CDS access requires 'cdsapi' to be installed")

import yaml

from earthkit.data.decorators import normalise
from earthkit.data.utils.request import FileRequestRetriever, RequestBuilder

from .file import FileSource
from .prompt import APIKeyPrompt

LOG = logging.getLogger(__name__)


class CDSAPIKeyPrompt(APIKeyPrompt):
    register_or_sign_in_url = "https://cds.climate.copernicus.eu/"
    retrieve_api_key_url = "https://cds.climate.copernicus.eu/how-to-api"

    prompts = [
        dict(
            name="url",
            default="https://cds.climate.copernicus.eu/api",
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

    rcfile = "~/.cdsapirc"
    rcfile_env = "CDSAPI_RC"
    config_env = ("CDSAPI_URL", "CDSAPI_KEY")

    def save(self, input, file):
        yaml.dump(input, file, default_flow_style=False)

    def load(self, file):
        return yaml.safe_load(file.read())


def client(use_prompt):
    if use_prompt:
        prompt = CDSAPIKeyPrompt()
        prompt.check()

        try:
            return cdsapi.Client()
        except Exception as e:
            if ".cdsapirc" in str(e) or not prompt.has_config_env():
                LOG.warning(e)
                LOG.exception(f"Could not load cds api client. {e}")
                prompt.ask_user_and_save()
                return cdsapi.Client()

            raise
    else:
        return cdsapi.Client()


EXTENSIONS = {
    "grib": ".grib",
    "netcdf": ".nc",
}


def _request_format(request):
    # New style CDS/ADS/EWDS requests use "data_format" instead of "format".
    # When both are present "format" takes precedence.
    return request.get("format") or request.get("data_format")


class CDSRetriever(FileSource):
    sphinxdoc = """
    CDSRetriever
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
            cds_result = self.client().retrieve(args[0], args[1])
            self.source_filename = cds_result.location.split("/")[-1]
            cds_result.download(target=target)

        request_format = _request_format(request)

        return_object = self._cache_file(
            retrieve,
            (dataset, request),
            extension=EXTENSIONS.get(request_format, ".cache"),
        )
        return return_object

    @staticmethod
    @normalise("area", "bounding-box(list)")
    def _normalise_request(**kwargs):
        return kwargs

    # TODO: review if we need this property
    @property
    def requests(self):
        return self.request

    def client(self):
        return client(self.prompt)
