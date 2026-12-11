# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#


import glob
import logging
import os

from earthkit.data.core import Encodable
from earthkit.data.core.caching import CACHE
from earthkit.data.readers import reader
from earthkit.data.sources import Source
from earthkit.data.utils.parts import PathAndParts

from .utils import _mutate_source

LOG = logging.getLogger(__name__)


class FileSourcePathAndParts(PathAndParts):
    compress = False
    sequence = False


def _with_skip_unknown_warning(kwargs, skip):
    """Build the keyword arguments for a child source (:class:`File` or :class:`StreamSource`).

    Both take ``skip_unknown_warning`` as a named argument, so the key must not also be present
    in ``kwargs``. Sources can carry it there when they forward their own keyword arguments to
    the children they mutate into (e.g. the members of an archive). Both values are honoured:
    the flag is on when this source has it on or when it was set in ``kwargs``.
    """
    merged = dict(kwargs)
    merged["skip_unknown_warning"] = bool(skip) or bool(merged.get("skip_unknown_warning", False))
    return merged


# class FileSourceMeta(type(Source), type(os.PathLike)):
#     def patch(cls, obj, *args, **kwargs):
#         if "reader" in kwargs:
#             setattr(obj, "reader", kwargs.pop("reader"))

#         return super().patch(obj, *args, **kwargs)


# class FileSource(Source, os.PathLike, metaclass=FileSourceMeta):
class FileSource(Source, Encodable, os.PathLike):
    _reader_ = None
    content_type = None

    def __init__(
        self, path=None, filter=None, merger=None, parts=None, stream=False, skip_unknown_warning=None, **kwargs
    ):
        Source.__init__(self, **kwargs)
        self.filter = filter
        self.merger = merger
        # the default None means the option was not set: the unknown-type warning is logged.
        # Store a real bool, which every reader of the flag and every child source gets.
        self.skip_unknown_warning = bool(skip_unknown_warning)
        self._path_and_parts = FileSourcePathAndParts.from_paths(path, parts)
        self.stream = stream
        if self._kwargs.get("indexing", False):
            if self.stream:
                raise ValueError("Cannot stream when indexing is enabled!")
            if not self._path_and_parts.is_empty():
                raise ValueError("Cannot specify parts when indexing is enabled!")

    def mutate(self):
        if self.stream:
            return StreamFileSource(
                self._path_and_parts,
                filter=self.filter,
                merger=self.merger,
                stream=True,
                **_with_skip_unknown_warning(self._kwargs, self.skip_unknown_warning),
            )

        if isinstance(self.path, (list, tuple)):
            if len(self.path) == 1:
                self.path = self.path[0]
            else:
                from .multi import MultiSource

                kwargs = _with_skip_unknown_warning(self._kwargs, self.skip_unknown_warning)
                return _mutate_source(
                    MultiSource(
                        [
                            _mutate_source(File(p, parts=part, filter=self.filter, **kwargs))
                            for p, part in zip(self.path, self.parts)
                        ],
                        filter=self.filter,
                        merger=self.merger,
                    )
                )

        # Give a chance to directories and zip files
        # to return a multi-source
        source = self._reader.mutate_source()
        if source not in (None, self):
            source._parent = self
            return source

        return self

    def ignore(self):
        return self._reader.ignore()

    @classmethod
    def merge(cls, sources):
        from earthkit.data.mergers import merge_by_class

        assert all(isinstance(s, FileSource) for s in sources)
        return merge_by_class([s._reader for s in sources])

    @property
    def _reader(self):
        if self._reader_ is None:
            self._reader_ = reader(self, self.path, content_type=self.content_type, **self._kwargs)
        return self._reader_

    # def __iter__(self):
    #     return iter(self._reader)

    # def __len__(self):
    #     return len(self._reader)

    # def __getitem__(self, n):
    #     return self._reader[n]

    # def sel(self, *args, **kwargs):
    #     return self._reader.sel(*args, **kwargs)

    # def isel(self, *args, **kwargs):
    #     return self._reader.isel(*args, **kwargs)

    # def order_by(self, *args, **kwargs):
    #     return self._reader.order_by(*args, **kwargs)

    # def to_xarray(self, **kwargs):
    #     return self._reader.to_xarray(**kwargs)

    # def to_pandas(self, **kwargs):
    #     LOG.debug("Calling reader.to_pandas %s", self)
    #     return self._reader.to_pandas(**kwargs)

    # def to_numpy(self, **kwargs):
    #     return self._reader.to_numpy(**kwargs)

    # @property
    # def values(self):
    #     return self._reader.values

    def to_target(self, *args, **kwargs):
        self._reader.to_target(*args, **kwargs)

    # def scaled(self, *args, **kwargs):
    #     return self._reader.scaled(*args, **kwargs)

    # def _attributes(self, names):
    #     return self._reader._attributes(names)

    def to_data_object(self):
        return self._reader.to_data_object()

    def __repr__(self):
        path = getattr(self, "path", None)
        if isinstance(path, str):
            cache_dir = CACHE.directory()
            path = path.replace(cache_dir, "CACHE:")
        try:
            reader_class_name = str(self._reader.__class__.__name__)
        except AttributeError as e:
            reader_class_name = str(e)
        except:  # noqa: E722
            reader_class_name = "Unknown"
        return f"{self.__class__.__name__}({path},{reader_class_name})"

    def __fspath__(self):
        return self.path

    # def metadata(self, *args, **kwargs):
    #     return self._reader.metadata(*args, **kwargs)

    # def indices(self, *args, **kwargs):
    #     return self._reader.indices(*args, **kwargs)

    # def index(self, *args, **kwargs):
    #     return self._reader.index(*args, **kwargs)

    # def head(self, n=5, **kwargs):
    #     if n <= 0:
    #         raise ValueError("head: n must be > 0")
    #     return self.ls(n=n, **kwargs)

    # def tail(self, n=5, **kwargs):
    #     if n <= 0:
    #         raise ValueError("n must be > 0")
    #     return self.ls(n=-n, **kwargs)

    # def ls(self, *args, **kwargs):
    #     return self._reader.ls(*args, **kwargs)

    # def describe(self, *args, **kwargs):
    #     return self._reader.describe(*args, **kwargs)

    # def datetime(self, **kwargs):
    #     return self._reader.datetime(**kwargs)

    # def bounding_box(self):
    #     return self._reader.bounding_box()

    # def statistics(self, **kwargs):
    #     return self._reader.statistics(**kwargs)

    @property
    def path(self):
        return self._path_and_parts.path

    @path.setter
    def path(self, v):
        self._path_and_parts.update(v)

    @property
    def parts(self):
        return self._path_and_parts.parts

    # def batched(self, *args):
    #     return self._reader.batched(*args)

    # def group_by(self, *args):
    #     return self._reader.group_by(*args)

    def _default_encoder(self):
        return self._reader._default_encoder()

    def _encode_default(self, encoder, *args, **kwargs):
        return self._reader._encode_default(encoder, *args, **kwargs)

    def _encode(self, encoder, *args, **kwargs):
        return self._reader._encode(encoder, *args, **kwargs)


class IndexedFileSource(FileSource):
    def mutate(self):
        pass


class StreamFileSource(FileSource):
    def __init__(self, path_and_parts, **kwargs):
        super().__init__(None, **kwargs)
        self._path_and_parts = path_and_parts

    def mutate(self):
        assert self.stream
        if isinstance(self.path, (list, tuple)):
            if len(self.path) == 1:
                self.path = self.path[0]
            else:
                from .multi import MultiSource

                kwargs = _with_skip_unknown_warning(self._kwargs, self.skip_unknown_warning)
                return _mutate_source(
                    MultiSource(
                        [
                            _mutate_source(File(p, parts=part, filter=self.filter, stream=True, **kwargs))
                            for p, part in zip(self.path, self.parts)
                        ],
                        filter=self.filter,
                        merger=self.merger,
                    )
                )

        # here we must have a file or a directory
        if self._kwargs.get("indexing", False):
            raise ValueError("Cannot stream when indexing is enabled!")

        # Give a chance to directories and zip files
        # to return a multi-source
        source = self._reader.mutate_source()
        if source not in (None, self):
            if hasattr(source, "is_streamable_file") and source.is_streamable_file():
                # when we reach this stage the source must be a file that can be streamed
                from .stream import make_stream_source_from_other

                kwargs = _with_skip_unknown_warning(self._kwargs, self.skip_unknown_warning)
                return make_stream_source_from_other([SingleStreamFileSource(source.path, self.parts)], **kwargs)
            else:
                return source
        return self

    @property
    def _reader(self):
        if self._reader_ is None:
            self._reader_ = reader(
                self,
                self.path,
                content_type=self.content_type,
            )
        return self._reader_


class SingleStreamFileSource:
    def __init__(self, path, parts):
        self.path = path
        self.parts = parts

    def to_stream(self):
        if not self.parts:
            f = open(self.path, "rb")
            return f
        else:
            from earthkit.data.utils.stream import FilePartStreamReader, RequestIterStreamer

            stream = FilePartStreamReader(self.path, self.parts)
            return RequestIterStreamer(iter(stream))


class File(FileSource):
    def __init__(
        self,
        path,
        expand_user=True,
        expand_vars=False,
        unix_glob=True,
        recursive_glob=True,
        filter=None,
        stream=False,
        merger=None,
        parts=None,
        **kwargs,
    ):

        if not isinstance(path, (list, tuple)):
            if expand_user:
                path = os.path.expanduser(path)

            if expand_vars:
                path = os.path.expandvars(path)

            if unix_glob and set(path).intersection(set("[]?*")):
                matches = glob.glob(path, recursive=recursive_glob)
                if len(matches) == 1:
                    path = matches[0]
                if len(matches) > 1:
                    path = sorted(matches)

        super().__init__(path, filter, merger, stream=stream, parts=parts, **kwargs)
