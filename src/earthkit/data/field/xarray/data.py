# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
from typing import Any

from earthkit.utils.array import array_namespace as eku_array_namespace

from earthkit.data.field.handler.data import DataFieldComponentHandler
from earthkit.data.utils.array import compute_if_chunked

LOG = logging.getLogger(__name__)


class _StoredValues:
    r"""Holds the values a pickled :class:`XArrayData` carries in place of its selection.

    The data of a field is read off a selection by its ``values``, which is
    all :class:`XArrayData` asks of it: an array answering to that name takes
    the selection's place when the field comes back from a pickle, and the
    values are read without the Dataset or the file the field was made of.
    """

    def __init__(self, values):
        self.values = values


class XArrayData(DataFieldComponentHandler):
    def __init__(self, owner, selection: Any) -> None:
        self.owner = owner
        self.selection = selection

    def get_values(self, dtype=None, copy=True):
        """Get the values stored in the field as an array."""
        values = compute_if_chunked(self.selection).values
        if copy or dtype is not None:
            self.xp = eku_array_namespace(values)
            values = self.xp.asarray(values, dtype=dtype, copy=copy)
        return values

    def __getstate__(self):
        # the values, taken out of the selection once, stand for the selection
        # and its owner when the field is unpickled: the state holds no
        # Dataset, no file and no reference to either
        return {"values": self.get_values(copy=True)}

    def __setstate__(self, state):
        self.__init__(None, _StoredValues(state["values"]))
