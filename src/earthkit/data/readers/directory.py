# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import fnmatch
import logging
import os
import shutil

from earthkit.data.sources.utils import _mutate_source

from . import Reader

LOG = logging.getLogger(__name__)


class GlobFilter:
    def __init__(self, pattern, top):
        self.pattern = pattern
        self.skip = len(top) + 1

    def __call__(self, path):
        match = fnmatch.fnmatch(path[self.skip :], self.pattern)
        LOG.debug("GlobFilter %s %s %s", path[self.skip :], self.pattern, match)
        return match


def make_file_filter(filter, top):
    if filter is None:
        return lambda _: True

    if callable(filter):
        return filter

    if isinstance(filter, str):
        return GlobFilter(filter, top)

    raise TypeError(f"Invalid filter {filter}")


class DirectoryReader(Reader):
    def __init__(self, source, path, **kwargs):
        super().__init__(source, path)
        self._content = []
        self._source_kwargs = kwargs

        filter = make_file_filter(self.filter, self.path)

        for root, _, files in os.walk(self.path):
            for file in files:
                full = os.path.join(root, file)
                LOG.debug("%s", full)
                if filter(full):
                    self._content.append(full)

    @property
    def skip_unknown_warning(self):
        return getattr(self.source, "skip_unknown_warning", False)

    def mutate(self):
        return self

    def mutate_source(self):
        if (
            os.path.exists(os.path.join(self.path, ".zarray"))
            or os.path.exists(os.path.join(self.path, ".zgroup"))
            or os.path.exists(os.path.join(self.path, ".zmetadata"))
            or os.path.exists(os.path.join(self.path, ".zattrs"))
        ):
            if self.stream:
                raise ValueError("Cannot stream zarr directories")
            from earthkit.data.sources.zarr import ZarrSource

            return _mutate_source(ZarrSource(self.path))

        from earthkit.data.sources.file import File, _with_skip_unknown_warning

        # the source may also carry the flag in the keyword arguments it forwards to us
        kwargs = _with_skip_unknown_warning(self._source_kwargs, self.skip_unknown_warning)

        if len(self._content) == 1:
            return _mutate_source(
                File(
                    self._content[0],
                    filter=self.filter,
                    merger=self.merger,
                    stream=self.stream,
                    parts=self.parts,
                    **kwargs,
                )
            )

        from earthkit.data.sources.multi import MultiSource

        return _mutate_source(
            MultiSource(
                [
                    _mutate_source(
                        File(
                            path,
                            filter=self.filter,
                            merger=self.merger,
                            stream=self.stream,
                            parts=self.parts,
                            **kwargs,
                        )
                    )
                    for path in sorted(self._content)
                ],
                filter=self.filter,
                merger=self.merger,
            )
        )

    def save(self, path, **kwargs):
        shutil.copytree(self.path, path)

    def write(self, f, **kwargs):
        raise NotImplementedError()

    def _encode_default(self, encoder, **kwargs):
        return None


def reader(source, path, *, magic=None, deeper_check=False, content_type=None, **kwargs):
    if (
        magic is None
        and os.path.isdir(path)
        and not (
            os.path.exists(os.path.join(path, ".zarray"))
            or os.path.exists(os.path.join(path, ".zgroup"))
            or os.path.exists(os.path.join(path, ".zmetadata"))
            or os.path.exists(os.path.join(path, ".zattrs"))
        )
    ):
        return DirectoryReader(source, path, **kwargs)


READER = reader
