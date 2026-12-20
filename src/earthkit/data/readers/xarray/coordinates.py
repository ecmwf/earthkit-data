# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""Coordinate wrapper classes used by the xarray readers.

The geography coordinates (latitude, longitude, x, y, point, scalar,
unsupported), together with the :class:`~.coordinates.Coordinate` base they
all derive from and the ``is_scalar`` / ``extract_single_value`` helpers, come
from :mod:`earthkit.geo.grids.xarray` and are re-exported here. This module
only adds the non-geography coordinates earthkit-data uses to build field
metadata (time, date, step, level and ensemble).
"""

from __future__ import annotations

import datetime
import logging
import warnings
from typing import TYPE_CHECKING, Any, Dict, Optional, Tuple

import numpy as np
from earthkit.geo.grids.xarray import (
    Coordinate,
    LatitudeCoordinate,
    LongitudeCoordinate,
    PointCoordinate,
    ScalarCoordinate,
    UnsupportedCoordinate,
    XCoordinate,
    YCoordinate,
    extract_single_value,
    is_scalar,
)

if TYPE_CHECKING:
    import xarray as xr

LOG = logging.getLogger(__name__)

__all__ = [
    "Coordinate",
    "DateCoordinate",
    "EnsembleCoordinate",
    "LatitudeCoordinate",
    "LevelCoordinate",
    "LongitudeCoordinate",
    "PointCoordinate",
    "ScalarCoordinate",
    "StepCoordinate",
    "TimeCoordinate",
    "UnsupportedCoordinate",
    "XCoordinate",
    "YCoordinate",
    "extract_single_value",
    "is_scalar",
]


class TimeCoordinate(Coordinate):
    """Coordinate class for time."""

    is_time = True
    mars_names = ("valid_datetime",)

    def index(self, time: datetime.datetime) -> Optional[int]:
        """Return the index of the time in the coordinate.

        Parameters
        ----------
        time : datetime.datetime
            The time to search for.

        Returns
        -------
        Optional[int]
            The index of the time in the coordinate, or None if not found.
        """
        return super().index(np.datetime64(time))


class DateCoordinate(Coordinate):
    """Coordinate class for date."""

    is_date = True
    mars_names = ("date",)

    def index(self, date: datetime.datetime) -> Optional[int]:
        """Return the index of the date in the coordinate.

        Parameters
        ----------
        date : datetime.datetime
            The date to search for.

        Returns
        -------
        Optional[int]
            The index of the date in the coordinate, or None if not found.
        """
        return super().index(np.datetime64(date))


class StepCoordinate(Coordinate):
    """Coordinate class for step."""

    is_step = True
    mars_names = ("step",)


_HYBRID_STANDARD_NAME = "atmosphere_hybrid_sigma_pressure_coordinate"

# Highest pressure (Pa) that the top half level of a model can have: a real model top is at a pressure below
# 10 hPa (0 Pa for IFS/ERA5, 50 Pa for the CMIP model CanESM5, about 225 Pa for CESM2). When the level numbers are not
# in the data, a top at a higher pressure means that the data may hold only the lowest levels of a model.
_MODEL_TOP_MAX_PRESSURE = 1000.0


class HybridLevels:
    """Decoded CF ``atmosphere_hybrid_sigma_pressure_coordinate`` of a dataset.

    The parametric coordinate is either the model level dimension coordinate itself (CMIP style) or
    an auxiliary coordinate (``eta``) of the model level dimension. It is decoded once per dataset
    and shared by all the fields (and all the reduced copies of the level dimension coordinate)
    that use it. For a field only the level lookup (:meth:`level_number`) is needed.

    Parameters
    ----------
    name : str
        Name of the parametric coordinate.
    values : list
        The values of the level dimension coordinate in the order of the dataset.
    level_numbers : list of int or None
        The model level number of each coordinate value, or None when they are not known.
    coefficients : tuple or None
        The ``(A, B)`` half level coefficients of the whole model, or None when they cannot be
        rebuilt. The same arrays are shared by all the fields.
    """

    def __init__(
        self,
        name: str,
        values: list,
        level_numbers: Optional[list],
        coefficients: Optional[Tuple[Any, Any]],
    ) -> None:
        self.name = name
        self.level_numbers = level_numbers
        self.coefficients = coefficients
        self._index: Dict[Any, int] = {}
        for i, v in enumerate(values):
            self._index.setdefault(v, i)

    def __repr__(self) -> str:
        return "%s[name=%s,level_numbers=%s,coefficients=%s]" % (
            self.__class__.__name__,
            self.name,
            self.level_numbers is not None,
            self.coefficients is not None,
        )

    def level_number(self, value: Any) -> Optional[int]:
        """Return the model level number of a coordinate value.

        Parameters
        ----------
        value : Any
            A value of the level coordinate (exact match).

        Returns
        -------
        int or None
            The model level number, or None when it is not known.
        """
        if self.level_numbers is None:
            return None
        i = self._index.get(value)
        if i is None:
            return None
        return self.level_numbers[i]

    @classmethod
    def from_dataset(cls, ds: xr.Dataset, name: str, dim_coord: str) -> Optional["HybridLevels"]:
        """Decode the parametric coordinate ``name`` of ``ds``.

        Parameters
        ----------
        ds : xr.Dataset
            The dataset.
        name : str
            Name of the parametric coordinate: the dimension coordinate of the model levels itself
            (CMIP style) or an auxiliary coordinate (``eta``) of it.
        dim_coord : str
            Name of the dimension coordinate of the model levels that ``name`` is defined on. It
            is ``name`` when the parametric coordinate is the dimension coordinate.

        Returns
        -------
        HybridLevels or None
            None when the coordinate cannot be decoded. A decoding error is logged as a warning, it
            never fails the read.

        Warns
        -----
        UserWarning
            If the model level numbers are not in the data and were numbered 1..n as if the levels were the
            whole model (provisional numbering), but the top half level is at a pressure above
            ``_MODEL_TOP_MAX_PRESSURE``: the data may hold only the lowest levels of a model.
        """
        top = None
        try:
            from earthkit.data.field.cf import decode_parametric_vertical

            model = decode_parametric_vertical(ds, name)

            level_numbers = model.level_numbers()
            if level_numbers is not None:
                level_numbers = [int(x) for x in level_numbers]
            top = model.provisional_top()

            coefficients = None
            try:
                A, B = model.half_level_coefficients()
                # The arrays are shared by all the fields. Copy them once (they may be views
                # of arrays owned by the model) and make them read-only, so that changing the
                # coefficients of one field cannot silently change those of all the others.
                A = np.array(A, dtype=np.float64)
                B = np.array(B, dtype=np.float64)
                A.setflags(write=False)
                B.setflags(write=False)
                coefficients = (A, B)
            except ValueError as e:
                LOG.debug("Hybrid coordinate %s: no half level coefficients: %s", name, e)

            hybrid = cls(name, np.atleast_1d(ds[dim_coord].values).tolist(), level_numbers, coefficients)
        except Exception as e:
            LOG.warning("Cannot decode the hybrid level coordinate %s: %s", name, e)
            return None

        # This is outside the try block on purpose: a warning that the caller turns into an error must not
        # be taken for a decoding error and swallowed by the except above.
        if top is not None and top[0] > _MODEL_TOP_MAX_PRESSURE:
            n = len(level_numbers)
            warnings.warn(
                f"The model level numbers of {name!r} are not in the data: its {n} levels were numbered 1..{n} "
                f"as if they were the whole model, but its top half level is at {top[0]:.0f} Pa, too low in the "
                "atmosphere for a model top. The data may hold only the lowest levels of a model, so these level "
                "numbers may be wrong. Add a variable with standard_name='model_level_number' on the same "
                "dimension to give the real numbers.",
                UserWarning,
                stacklevel=2,
            )

        return hybrid


def _silence_hint(c: LevelCoordinate) -> str:
    """Return how to avoid the warning about a level coordinate that is not of the type 'ml'.

    Only what actually changes the type of ``c`` is suggested. The ``levtype`` attribute is read for
    the coordinates named ``level`` or ``levelist`` whose type is not given by their other metadata,
    and a flavour gives all its level coordinates the level type of the flavour. A standard name
    ``model_level_number`` gives the type 'ml' whatever the other metadata, except for a flavour.
    """
    mln = "standard_name='model_level_number' if its values are the model level numbers"

    if c.levtype_source == "attribute":
        return f"Set the earthkit attribute levtype='ml' on {c.name!r} to silence this warning, or {mln}."

    if c.levtype_source == "flavour":
        return "Set the 'levtype' of the flavour to 'ml' to silence this warning."

    return f"Correct the metadata that gives {c.name!r} the type {c.levtype!r} to silence this warning, or set {mln}."


def decode_hybrid_levels(ds: xr.Dataset, coordinates: list, cache: Dict[Any, Optional[HybridLevels]]) -> None:
    """Attach the decoded hybrid levels to the model level dimension coordinates.

    Two layouts of the ``atmosphere_hybrid_sigma_pressure_coordinate`` standard name and
    ``formula_terms`` are decoded:

    - the dimension coordinate of the model levels carries them itself (CMIP style). The dimension
      coordinate is decoded.
    - the model levels are an integer dimension coordinate (``model_level_number``) and an
      auxiliary coordinate (``eta``) on the same dimension carries them. The auxiliary coordinate is
      decoded and the result is attached to the dimension coordinate.

    The dimension coordinates are decoded first, so the result does not depend on the order of
    the coordinates: a dimension coordinate that has its own formula is never decoded again from
    an auxiliary coordinate.

    Parameters
    ----------
    ds : xr.Dataset
        The dataset.
    coordinates : list
        The coordinates of a variable.
    cache : dict
        The decoded coordinates (or None for those that could not be decoded) by name of the
        decoded coordinate and the dimension coordinate. It makes sure that a coordinate is decoded
        once per dataset.
    """

    def _has_formula(var: Any) -> bool:
        from earthkit.data.field.cf.parametric_vertical import get_cf_attribute

        return (
            var.ndim <= 1
            and get_cf_attribute(var, "standard_name") == _HYBRID_STANDARD_NAME
            and get_cf_attribute(var, "formula_terms") is not None
        )

    def _attach(name: str, c: LevelCoordinate) -> None:
        key = (name, c.name)
        if key not in cache:
            cache[key] = HybridLevels.from_dataset(ds, name, c.name)

        if cache[key] is not None:
            c.set_hybrid(cache[key])

    level_dim_coords = []
    level_aux_coords = []
    for c in coordinates:
        if not isinstance(c, LevelCoordinate):
            continue
        if c.is_dim or c.scalar:
            level_dim_coords.append(c)
        else:
            level_aux_coords.append(c)

    # the dimension coordinate is the hybrid coordinate
    for c in level_dim_coords:
        if c.levtype == "ml" and _has_formula(c.variable):
            _attach(c.name, c)

    # the hybrid coordinate is an auxiliary coordinate of the dimension coordinate
    for aux in level_aux_coords:
        if not _has_formula(aux.variable):
            continue

        # attach the hybrid coordinate to a corresponding dimension or scalar coordinate variable
        for c in level_dim_coords:
            if c.hybrid is None and c.variable.dims == aux.variable.dims:
                _attach(aux.name, c)
                if c.levtype != "ml":
                    warnings.warn(
                        f"The vertical coordinate {c.name!r} has the type {c.levtype!r}, but the auxiliary "
                        f"coordinate {aux.name!r} is a hybrid sigma pressure coordinate, so {c.name!r} is treated "
                        f"as model levels ('ml'). {_silence_hint(c)}",
                        UserWarning,
                        stacklevel=2,
                    )
                    c.levtype = "ml"
                    c.kwargs["levtype"] = "ml"


class LevelCoordinate(Coordinate):
    """Coordinate class for level.

    Parameters
    ----------
    variable : Any
        The variable representing the coordinate.
    levtype : str
        The type of level.
    hybrid : HybridLevels, optional
        The decoded CF hybrid sigma pressure coordinate. Only available for model levels
        with ``formula_terms``, on the level coordinate itself or on an auxiliary ``eta``
        coordinate.
    levtype_source : str, optional
        Where the guesser took ``levtype`` from, used to word the warning about a level
        coordinate that has to be changed to the type 'ml': "metadata" (the name and the CF
        attributes of the coordinate), "attribute" (the earthkit ``levtype`` attribute of the
        coordinate) or "flavour" (the ``levtype`` of the flavour).
    """

    mars_names = ("level", "levelist")

    def __init__(
        self,
        variable: Any,
        levtype: str,
        hybrid: Optional[HybridLevels] = None,
        levtype_source: str = "metadata",
    ) -> None:
        """Initialize the level coordinate.

        Parameters
        ----------
        variable : Any
            The variable representing the coordinate.
        levtype : str
            The type of level.
        hybrid : HybridLevels, optional
            The decoded CF hybrid sigma pressure coordinate.
        levtype_source : str, optional
            Where ``levtype`` comes from: "metadata", "attribute" or "flavour".
        """
        # ``levtype`` is kept in ``kwargs`` by the base class, so that
        # ``reduced()`` passes it back to the constructor
        super().__init__(variable, levtype=levtype)
        self.levtype = levtype
        self.levtype_source = levtype_source
        self.hybrid = None
        self.kwargs = {"levtype": levtype, "levtype_source": levtype_source}
        if hybrid is not None:
            self.set_hybrid(hybrid)

    def set_hybrid(self, hybrid: HybridLevels) -> None:
        """Set the decoded hybrid levels. They are kept by the coordinates created by ``reduced``."""
        self.hybrid = hybrid
        self.kwargs["hybrid"] = hybrid

    def normalise(self, value: Any) -> Any:
        """Normalize the value for the level coordinate.

        Parameters
        ----------
        value : Any
            The value to normalise.

        Returns
        -------
        Any
            The normalised value.
        """
        # Some netcdf have pressure levels in float
        try:
            if (v := int(value)) == value:
                return v
        except Exception as e:
            raise ValueError(f"Cannot normalise value {value} for level coordinate {self.name}. {e}") from e

        return value


class EnsembleCoordinate(Coordinate):
    """Coordinate class for ensemble."""

    is_member = True
    mars_names = ("number",)

    def normalise(self, value: Any) -> Any:
        """Normalize the value for the ensemble coordinate.

        Parameters
        ----------
        value : Any
            The value to normalise.

        Returns
        -------
        Any
            The normalised value.
        """
        if int(value) == value:
            return int(value)
        return value
