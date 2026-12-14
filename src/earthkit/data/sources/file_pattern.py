# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

from typing import Any as TypingAny
from typing import Dict, Optional, Tuple, Union

from earthkit.data import concat
from earthkit.data.core.fieldlist import FieldList
from earthkit.data.indexing.empty import EmptyFieldList
from earthkit.data.sources import Source
from earthkit.data.sources.file import File
from earthkit.data.sources.multi import MultiSource
from earthkit.data.sources.utils import _mutate_source
from earthkit.data.utils.patterns import HivePattern, Pattern


class HiveFilePattern(Source):
    def __init__(self, pattern: str, params: Dict[str, TypingAny], skip_unknown_warning: TypingAny = None) -> None:
        # Handed to every File created in to_fieldlist(). It hides the "Unknown file type,
        # no reader available" log warning; it is never one of the pattern values.
        self.skip_unknown_warning = skip_unknown_warning
        self.scanner = HivePattern(pattern, params)

    def to_fieldlist(
        self,
        *args: Tuple[Dict[str, TypingAny]],
        _hive_diag: Optional[TypingAny] = None,
        **kwargs: TypingAny,
    ) -> FieldList:
        from earthkit.data.core.index import normalise_selection

        kwargs, _ = normalise_selection(*args, **kwargs)

        rest = {k: v for k, v in kwargs.items() if k not in self.scanner.params}
        for k in rest:
            del kwargs[k]

        if rest:
            out = EmptyFieldList()
            for f in self.scanner.scan(**kwargs):
                ds = _mutate_source(File(f, skip_unknown_warning=self.skip_unknown_warning)).to_fieldlist()
                out = concat(out, ds.sel(**rest))
                if _hive_diag:
                    _hive_diag.file(1)
                    _hive_diag.sel(1)

            return out
        else:
            sources = [File(f, skip_unknown_warning=self.skip_unknown_warning) for f in self.scanner.scan(**kwargs)]

            if _hive_diag:
                _hive_diag.file(len(sources))

            src = MultiSource(sources)

            prev = None
            while src is not prev:
                prev = src
                src = src.mutate()

            return src.to_fieldlist()

    def to_data_object(self):
        from earthkit.data.data.hive import HiveFilePatternData

        return HiveFilePatternData(self)


class FilePattern(MultiSource):
    def __init__(
        self,
        pattern: str,
        *args: Tuple[Dict[str, TypingAny]],
        filter: Optional[TypingAny] = None,
        merger: Optional[TypingAny] = None,
        hive_partitioning: bool = False,
        skip_unknown_warning: TypingAny = None,
        **kwargs: TypingAny,
    ) -> None:
        self.hive_partitioning = hive_partitioning
        # Named parameter, so that it is never one of the pattern values. It hides the
        # "Unknown file type, no reader available" log warning in the files scanned below.
        self.skip_unknown_warning = skip_unknown_warning

        if not self.hive_partitioning:
            files = Pattern(pattern).substitute(*args, **kwargs)
            if not isinstance(files, list):
                files = [files]

            sources = [File(file, skip_unknown_warning=skip_unknown_warning) for file in sorted(files)]
            super().__init__(sources, filter=filter, merger=merger)

        else:
            self.pattern = pattern
            params = {}
            for a in args:
                params.update(a)
            params.update(kwargs)
            self.params = params

    def mutate(self) -> Union["HiveFilePattern", "FilePattern"]:
        if self.hive_partitioning:
            return HiveFilePattern(self.pattern, self.params, skip_unknown_warning=self.skip_unknown_warning)
        else:
            return super().mutate()
