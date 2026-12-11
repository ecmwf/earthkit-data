# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import itertools
import logging

from earthkit.utils.decorators import thread_safe_cached_property

from earthkit.data.featurelist.stream import StreamFeatureList
from earthkit.data.indexing.stream import StreamFieldList

# from earthkit.data.core.fieldlist import FieldList
from earthkit.data.readers import stream_reader
from earthkit.data.sources import Source
from earthkit.data.sources.memory import MemoryBaseSource

LOG = logging.getLogger(__name__)


def parse_stream_kwargs(**kwargs):
    # read_all = kwargs.pop("read_all", False)
    # stream_kwargs = dict(read_all=read_all)
    stream_kwargs = dict()
    return (stream_kwargs, kwargs)


class StreamMemorySource(MemoryBaseSource):
    def __init__(self, stream, **kwargs):
        super().__init__(**kwargs)
        if not isinstance(stream, Stream):
            raise ValueError(f"Invalid stream={stream}")
        self._stream = stream

    @thread_safe_cached_property
    def _reader(self):
        reader = stream_reader(self, self._stream.stream, True, **self._kwargs)
        if reader is None:
            raise TypeError(f"could not create reader for stream={self._stream}")
        return reader

    def mutate(self):
        source = self._reader.mutate_source()
        if source not in (None, self):
            # source._parent = self
            return source
        return self


class StreamSource(Source):
    def __init__(self, stream, skip_unknown_warning=None, **kwargs):
        super().__init__()
        self._stream = self._wrap_stream(stream)
        # self.memory = read_all

        if "read_all" in kwargs:
            raise ValueError("Invalid argument 'read_all' for StreamSource. Removed in 1.0.0.")

        # The unknown stream readers read this flag to decide whether to warn about a stream
        # they cannot read. It is not a reader argument, so it must not stay in self._kwargs.
        # The default None means the option was not set: the warning is logged.
        # Store a real bool, which every reader of the flag and every child source gets.
        self.skip_unknown_warning = bool(skip_unknown_warning)

        self._kwargs = kwargs

    def __iter__(self):
        return iter(self._reader)

    def mutate(self):
        if isinstance(self._stream, (list, tuple)):
            return MultiStreamSource(self._stream, skip_unknown_warning=self.skip_unknown_warning)
        elif hasattr(self._reader, "to_fieldlist"):
            return StreamFieldList(self._reader, **self._kwargs)
        elif hasattr(self._reader, "to_featurelist"):
            cls = getattr(self._reader, "stream_featurelist_class", StreamFeatureList)
            return cls(self._reader, **self._kwargs)
        # if self.memory:
        #     return StreamMemorySource(self._stream, **self._kwargs)
        # elif hasattr(self._reader, "to_fieldlist"):
        #     return StreamFieldList(self._reader, **self._kwargs)
        return self

    @thread_safe_cached_property
    def _reader(self):
        reader = stream_reader(self, self._stream.stream, False, **self._kwargs)
        if reader is None:
            raise TypeError(f"could not create reader for stream={self._stream.stream}")
        return reader

    def batched(self, n):
        """Iterate through the stream in batches of ``n``.

        Parameters
        ----------
        n: int
            Batch size.

        Returns
        -------
        object
            Returns an iterator yielding batches of ``n`` elements. Each batch is a new object
            containing a view to the data in the original object, so no data is copied. The last
            batch may contain fewer than ``n`` elements.

        """
        return self._reader.batched(n)

    def group_by(self, *keys, **kwargs):
        """Iterate through the stream in groups defined by metadata keys.

        Parameters
        ----------
        *keys: tuple
            Positional arguments specifying the metadata keys to group by.
            Keys can be a single or multiple str, or a list or tuple of str.

        Returns
        -------
        object
            Returns an iterator yielding batches of elements grouped by the metadata ``keys``. Each
            batch is a new object containing a view to the data in the original object, so no data
            is copied. It generates a new group every time the value of the ``keys`` change.

        """
        return self._reader.group_by(*keys)

    def _wrap_stream(self, stream):
        if isinstance(stream, (list, tuple)):
            r = []
            for s in stream:
                if not isinstance(s, Stream):
                    r.append(Stream(s))
                else:
                    r.append(s)
            return r
        elif not isinstance(stream, Stream):
            return Stream(stream)

        return stream

    def to_data_object(self):
        return self._reader.to_data_object()


class MultiStreamSource(Source):
    def __init__(self, sources, skip_unknown_warning=None, **kwargs):
        super().__init__(**kwargs)
        # self.memory = read_all
        # only the StreamSource objects this source creates itself get the flag: the ones it
        # receives already carry it
        # The default None means the option was not set: the warning is logged.
        # Store a real bool, which every reader of the flag and every child source gets.
        self.skip_unknown_warning = bool(skip_unknown_warning)
        sources = self._from_sources(sources)
        self.sources = [s.mutate() for s in sources if not s.ignore()]

    def mutate(self):
        # if self.memory:
        #     from .multi import MultiSource

        #     return MultiSource([s.mutate() for s in self.sources])
        # else:
        if not any(isinstance(s, (StreamFieldList, StreamFeatureList)) for s in self.sources):
            first = self.sources[0]
            if hasattr(first._reader, "to_fieldlist"):
                return StreamFieldList(self, **self._kwargs)
            elif hasattr(first._reader, "to_featurelist"):
                cls = getattr(first._reader, "stream_featurelist_class", StreamFeatureList)
                return cls(self, **self._kwargs)
        if all(isinstance(s, StreamFieldList) for s in self.sources):
            return StreamFieldList(self, **self._kwargs)
        if all(isinstance(s, StreamFeatureList) for s in self.sources):
            return type(self.sources[0])(self, **self._kwargs)

        return self

    def __iter__(self):
        return itertools.chain(*self.sources)

    def batched(self, n):
        from earthkit.data.utils.batch import batched

        return batched(self, n)

    def group_by(self, *args):
        from earthkit.data.utils.batch import group_by

        return group_by(self, *args)

    def _from_sources(self, sources):
        r = []
        for s in sources:
            if isinstance(s, (StreamSource, StreamFieldList, StreamFeatureList, StreamMemorySource)):
                r.append(s)
            elif isinstance(s, Stream):
                r.append(StreamSource(s, skip_unknown_warning=self.skip_unknown_warning))
            elif isinstance(s, MultiStreamSource):
                r.extend(s.sources)
            else:
                raise TypeError(f"Invalid source={s}")
        return r

    def to_xarray(self, **kwargs):
        from earthkit.data.core.fieldlist import FieldList

        fields = [f for f in self]
        return FieldList.from_fields(fields).to_xarray(**kwargs)

    @classmethod
    def merge(cls, sources):
        s = []
        for source in sources:
            if isinstance(source, StreamSource):
                s.append(source)
            elif isinstance(source, MultiStreamSource):
                s.extend(source.sources)
            else:
                s.append(source)

        return MultiStreamSource(s)

    def to_data_object(self):
        from earthkit.data.data.stream import StreamFieldListData

        return StreamFieldListData(self)


# class StreamFieldList(FieldList, Source):
#     def __init__(self, source, **kwargs):
#         FieldList.__init__(self, **kwargs)
#         self._source = source

#     def mutate(self):
#         return self

#     def __iter__(self):
#         return iter(self._source)

#     def batched(self, n):
#         return self._source.batched(n)

#     def group_by(self, *keys, **kwargs):
#         return self._source.group_by(*keys)

#     def __getstate__(self):
#         raise NotImplementedError("StreamFieldList cannot be pickled")

#     def to_xarray(self, **kwargs):
#         from earthkit.data.core.fieldlist import FieldList

#         fields = [f for f in self]
#         return FieldList.from_fields(fields).to_xarray(**kwargs)

#     @classmethod
#     def merge(cls, sources):
#         assert all(isinstance(s, StreamFieldList) for s in sources), sources
#         assert len(sources) > 1
#         return MultiStreamSource.merge(sources)

#     def _default_encoder(self):
#         return None


class Stream:
    def __init__(self, stream=None, maker=None, **kwargs):
        self._stream = stream
        self.maker = maker
        self.kwargs = kwargs
        if self._stream is None and self.maker is None:
            raise ValueError("Either stream or maker must be provided")

    @property
    def stream(self):
        if self._stream is None:
            self._stream = self.maker()
        return self._stream

    def ignore(self):
        return False

    def mutate(self):
        return self


def make_stream_source_from_other(source, **kwargs):
    stream_kwargs, kwargs = parse_stream_kwargs(**kwargs)

    if not isinstance(source, (list, tuple)):
        source = [source]

    for i, s in enumerate(source):
        stream = Stream(maker=s.to_stream)
        source[i] = StreamSource(stream, **stream_kwargs, **kwargs)

    if len(source) == 1:
        return source[0]
    else:
        return MultiStreamSource(source, **stream_kwargs)
