# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#


from typing import Any

from earthkit.data.field.component.level_type import LevelTypes
from earthkit.data.field.component.vertical import create_vertical
from earthkit.data.field.handler.core import RestoresComponentState
from earthkit.data.field.handler.vertical import VerticalFieldComponentHandler


class XarrayLevelType:
    def __init__(self, keys, spec_type):
        self.keys = keys if isinstance(keys, (list, tuple)) else [keys]
        self.spec_type = spec_type


_TYPES = [
    XarrayLevelType("pl", LevelTypes.PRESSURE),
    XarrayLevelType("ml", LevelTypes.HYBRID),
    XarrayLevelType("sfc", LevelTypes.SURFACE),
]

_XR_TYPES = dict()
for t in _TYPES:
    for k in t.keys if isinstance(t.keys, (list, tuple)) else [t.keys]:
        _XR_TYPES[k] = t


def get_raw_level(coord, selection):
    name = coord.name

    v = selection[name].values
    if len(v.shape) == 0:
        return v.item()
    else:
        return v[0]


def get_level(coord, selection):
    if coord is None:
        return None

    return coord.normalise(get_raw_level(coord, selection))


def get_level_type(coord):
    if coord is not None:
        t = _XR_TYPES.get(coord.levtype, None)
        if t is not None:
            return t.spec_type

    return LevelTypes.UNKNOWN


def from_xarray(owner, selection):
    from earthkit.data.readers.xarray.coordinates import LevelCoordinate

    coord = None
    hybrid_coord = None
    for c in owner.coordinates:
        if isinstance(c, LevelCoordinate):
            coord = c
            if c.hybrid is not None:
                hybrid_coord = c

    # the level coordinate with the decoded hybrid coordinate (its own formula_terms or the auxiliary
    # eta) takes precedence over any other level coordinate (e.g. an auxiliary model_level_number),
    # whatever the order of the coordinates
    if hybrid_coord is not None:
        coord = hybrid_coord

    level = get_level(coord, selection)
    level_type = get_level_type(coord)
    d = dict(level=level, level_type=level_type)

    if hybrid_coord is not None:
        # the model level number of the field, when it is known, and the A/B of the whole model
        number = hybrid_coord.hybrid.level_number(get_raw_level(hybrid_coord, selection))
        if number is not None:
            d["level"] = number
            if hybrid_coord.hybrid.coefficients is not None:
                d["coefficients"] = hybrid_coord.hybrid.coefficients

    return d


class XArrayVertical(RestoresComponentState, VerticalFieldComponentHandler):
    def __init__(self, owner: Any, selection: Any) -> None:
        self.owner = owner
        self.selection = selection

        component = create_vertical(from_xarray(owner, selection))
        super().__init__(component)
