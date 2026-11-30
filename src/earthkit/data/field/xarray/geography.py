# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import copy
import math
from typing import Any

from earthkit.data.field.component.geography import GeographyBase
from earthkit.data.field.handler.core import RestoresComponentState
from earthkit.data.field.handler.geography import GeographyFieldComponentHandler
from earthkit.data.utils.array import adjust_array


class _Refused:
    r"""What a geography which cannot answer keeps in place of the answer.

    A grid refuses some of the geography asked of it (a projection its grid
    mapping does not describe, an x/y of a grid held only as latitudes and
    longitudes): a pickled geography takes note of the refusal here, and the
    unpickled one refuses again with the very exception (see
    :class:`_SavedGeography`), as its grid did.

    Parameters
    ----------
    error : Exception
        The exception the grid raised.
    """

    def __init__(self, error: Exception) -> None:
        self.error = error

    def __deepcopy__(self, memo):
        return self


class _SavedGeography:
    r"""The geography values an :class:`XArrayGeography` kept for pickling.

    Holds the points, the x/y, the distinct 1D latitude/longitude axes, the
    projection, the bounding box, the type and the spec of the grid of the
    variable a geography was made of, and the id that grid is identified by,
    under the names the view of the grid holds them under (see
    :class:`earthkit.data.readers.xarray.grid_adapter.XarrayGrid`), so that a
    geography restored from a pickle answers as it did while it still had its
    variable, without a Dataset, a file or an earthkit-geo grid behind it.
    What the grid refused while the geography was made of it is kept as a
    :class:`_Refused` and refused again. There is no eckit grid to answer
    with: :attr:`eckit_grid` is None and the id of the grid that was there is
    kept under :attr:`uid`.

    Parameters
    ----------
    state : dict
        The state an :class:`XArrayGeography` pickled itself into (see
        :meth:`XArrayGeography.__getstate__`), holding the values under those
        names. A state pickled before :attr:`distinct_latlons` existed holds
        no key for them, and they restore as None.
    """

    def __init__(self, state: dict) -> None:
        self._latlons = state["latlons"]
        self._xys = state["xys"]
        self._distinct_latlons = state.get("distinct_latlons")
        self._projection = state["projection"]
        self._bbox = state["bbox"]
        self._grid_type = state["grid_type"]
        self._grid_spec = state["grid_spec"]
        self.uid = state["uid"]
        self.eckit_grid = None

    @staticmethod
    def _or_raise(value):
        if isinstance(value, _Refused):
            raise value.error
        return value

    @property
    def latlons(self):
        return self._or_raise(self._latlons)

    @property
    def xys(self):
        return self._or_raise(self._xys)

    @property
    def distinct_latlons(self):
        return self._or_raise(self._distinct_latlons)

    @property
    def projection(self):
        return self._or_raise(self._projection)

    @property
    def bbox(self):
        return self._or_raise(self._bbox)

    @property
    def grid_type(self):
        return self._or_raise(self._grid_type)

    @property
    def grid_spec(self):
        # as the view of the live grid does (see its grid_spec): a copy, so
        # that the caller cannot modify the spec the geography holds
        spec = self._or_raise(self._grid_spec)
        return None if spec is None else copy.deepcopy(spec)


class XArrayGeography(GeographyBase):
    def __init__(self, owner, selection):
        self.owner = owner
        self.selection = selection

        # the values the geography took over from its grid for pickling, which
        # it answers from once it has come back from a pickle without that
        # grid, and None while the geography still has its variable (see
        # __getstate__ and __setstate__)
        self._saved = None

        # By now, the only dimensions should be the grid's: latitude and
        # longitude, or the one dimension of the points of a grid indexed by a
        # CF reduced Gaussian or HEALPix point index. Whatever else the
        # selection still holds is a dimension of size 1 the fields were not
        # split by, and the points of a 1D grid are the values of the field:
        # their count, not a shape of two dimensions. The grid names the
        # dimensions it is indexed by, in the order it holds its points in
        # (see earthkit.geo.grids.xarray.XarrayGrid.variable_dims), and the
        # shape of the geography is the size of those named dimensions: the
        # singleton dimensions of the selection are not among them wherever
        # they sit. The geography can also be built without an owner to hold
        # the grid, or over a selection which does not name its dimensions, and
        # then the last two dimensions of the selection are all there is to go
        # by.
        grid = getattr(self.owner, "grid", None)
        grid_dims = getattr(grid, "variable_dims", None)
        sizes = getattr(self.selection, "sizes", None)
        if grid_dims and sizes is not None and all(dim in sizes for dim in grid_dims):
            self._shape = tuple(sizes[dim] for dim in grid_dims)
        else:
            self._shape = tuple(self.selection.shape[-2:])

        if math.prod(self._shape) != math.prod(self.selection.shape):
            name = self.owner.name if self.owner and hasattr(self.owner, "name") else None
            raise ValueError(
                (
                    f"Invalid shape for selection for variable={name}. Expected only two dimensions, "
                    f"got sizes {self.selection.shape}"
                )
            )

    def _source(self):
        r"""Return the grid the geography answers from.

        The view of the earthkit-geo grid of the variable, while the geography
        belongs to one; the values the geography saved from it when it was
        pickled without it (see :meth:`__getstate__`), once it has come back
        from that pickle; None when it has neither, as when it was built
        without an owner to hold the grid.
        """
        if self._saved is not None:
            return self._saved

        return getattr(self.owner, "grid", None)

    def latitudes(self, dtype=None):
        lat, _ = self._source().latlons
        return lat.reshape(self.shape())

    def longitudes(self, dtype=None):
        _, lon = self._source().latlons
        return lon.reshape(self.shape())

    def _distinct_latlons(self):
        r"""Return the 1D latitude/longitude axes the grid is the mesh of.

        What the earthkit-geo grid answers for its
        :attr:`~earthkit.data.readers.xarray.grid_adapter.XarrayGrid.distinct_latlons`:
        the two 1D coordinate arrays whose mesh is the grid's points, as a
        meshed grid built from 1D latitude/longitude axes has (and only it
        does), or None when the grid's points come from anything else. None
        also when the geography has no grid to ask, when the earthkit-geo
        behind it is too old to have the attribute, or when it was pickled
        from such a grid or from one holding no axes.
        """
        grid = self._source()
        if grid is None:
            return None

        return getattr(grid, "distinct_latlons", None)

    def distinct_latitudes(self, dtype=None):
        r"""Return the distinct latitudes.

        The 1D latitude axis of a grid built from 1D latitude/longitude
        coordinates (see :meth:`_distinct_latlons`); None for every other
        grid.
        """
        latlons = self._distinct_latlons()
        if latlons is None:
            return None

        lat, _ = latlons
        if lat is None:
            return None

        return adjust_array(lat, dtype=dtype)

    def distinct_longitudes(self, dtype=None):
        r"""Return the distinct longitudes.

        The 1D longitude axis of a grid built from 1D latitude/longitude
        coordinates (see :meth:`_distinct_latlons`); None for every other
        grid.
        """
        latlons = self._distinct_latlons()
        if latlons is None:
            return None

        _, lon = latlons
        if lon is None:
            return None

        return adjust_array(lon, dtype=dtype)

    def x(self, dtype=None):
        r"""array-like: Return the x coordinates in the original CRS."""
        x, _ = self._source().xys
        return x.reshape(self.shape())

    def y(self, dtype=None):
        r"""array-like: Return the y coordinates in the original CRS."""
        _, y = self._source().xys
        return y.reshape(self.shape())

    def shape(self):
        return self._shape

    def projection(self):
        return self._source().projection

    def bounding_box(self):
        return self._source().bbox

    def unique_grid_id(self):
        r"""str: Return the unique id of the grid.

        The uid of the eckit grid of :meth:`grid` when there is one; the id
        saved with the geography when it was pickled without the grid to have
        one; the shape, as it used to be, when the grid has no eckit grid to
        identify it by.
        """
        if self._saved is not None:
            return self._saved.uid

        grid = self.grid()
        if grid is not None:
            return grid.uid

        return f"{self.shape()}"

    def grid_spec(self):
        r"""Return the grid specification.

        The gridspec earthkit-geo detects for the variable, or None: None also
        when its spec does not number the field's values in the order of the
        data (see
        :attr:`earthkit.data.readers.xarray.grid_adapter.XarrayGrid.grid_spec`),
        and the spec saved with the geography when it has come back from a
        pickle without its variable.
        """
        grid = self._source()
        if grid is None:
            return None

        return grid.grid_spec

    def grid_type(self):
        r"""Return the grid specification."""
        return self._source().grid_type

    def area(self):
        r"""Return the area of the grid."""
        return self.bounding_box().as_tuple()

    def grid(self):
        r"""Return the eckit grid of the field.

        One eckit :class:`~eckit.geo.Grid` per xarray grid, built from
        :meth:`grid_spec` on first use and shared by all the fields of the
        variable. None when there is no spec to build a grid from, when the spec
        does not number the field's values, when eckit grid support is not
        available, or when the geography has been pickled without the grid it
        was built on.
        """
        grid = self._source()
        if grid is None:
            return None

        return grid.eckit_grid

    # @classmethod
    # def from_dict(*args, **kwargs):
    #     raise NotImplementedError("XArrayGeography cannot be created from a dictionary")

    def latlons(self, flatten=False, dtype=None):
        lat, lon = self._source().latlons
        lat = lat.reshape(self.shape())
        lon = lon.reshape(self.shape())
        lat = adjust_array(lat, flatten=flatten, dtype=dtype)
        lon = adjust_array(lon, flatten=flatten, dtype=dtype)

        return lat, lon

    def points(self, flatten=False, dtype=None):
        x, y = self._source().xys
        if x is not None and y is not None:
            x = x.reshape(self.shape())
            y = y.reshape(self.shape())
            x = adjust_array(x, flatten=flatten, dtype=dtype)
            y = adjust_array(y, flatten=flatten, dtype=dtype)
            return x, y
        else:
            raise ValueError("XArrayGeography: points not available")

    # def to_dict(self):
    #     return dict()

    def __getstate__(self):
        r"""Return the state for pickling: the geography's own values.

        The points, the x/y, the distinct 1D latitude/longitude axes, the
        projection, the bounding box, the type and the spec of the grid and
        the id the grid is identified by are read off the variable here, once,
        and the restored geography answers from them (see :meth:`_source`): a
        field comes back from a pickle self-contained, needing neither the
        Dataset nor the file it was made of, and nothing is computed again when
        it is loaded. What the grid refuses to answer is kept as a
        :class:`_Refused`, and the restored geography refuses it again, as the
        grid did.
        """
        grid = self._source()

        def _read(name):
            try:
                return getattr(grid, name)
            except Exception as e:
                return _Refused(e)

        return {
            "shape": self._shape,
            "latlons": _read("latlons"),
            "xys": _read("xys"),
            "distinct_latlons": _read("distinct_latlons"),
            "projection": _read("projection"),
            "bbox": _read("bbox"),
            "grid_type": _read("grid_type"),
            "grid_spec": _read("grid_spec"),
            "uid": self.unique_grid_id(),
        }

    def __setstate__(self, state):
        self.owner = None
        self.selection = None
        self._shape = tuple(state["shape"])
        self._saved = _SavedGeography(state)


class XArrayGeographyHandler(RestoresComponentState, GeographyFieldComponentHandler):
    def __init__(self, owner: Any, selection: Any) -> None:
        part = XArrayGeography(owner, selection)
        super().__init__(part)
