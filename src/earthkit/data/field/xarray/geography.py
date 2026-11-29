# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import math
from typing import Any

from earthkit.data.field.component.geography import GeographyBase
from earthkit.data.field.handler.geography import GeographyFieldComponentHandler
from earthkit.data.utils.array import adjust_array


class XArrayGeography(GeographyBase):
    def __init__(self, owner, selection):
        self.owner = owner
        self.selection = selection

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

    def latitudes(self, dtype=None):
        lat, _ = self.owner.grid.latlons
        return lat.reshape(self.shape())

    def longitudes(self, dtype=None):
        _, lon = self.owner.grid.latlons
        return lon.reshape(self.shape())

    def distinct_latitudes(self, dtype=None):
        r"""Return the distinct latitudes."""
        pass

    def distinct_longitudes(self, dtype=None):
        r"""Return the distinct longitudes."""
        pass

    def x(self, dtype=None):
        r"""array-like: Return the x coordinates in the original CRS."""
        x, _ = self.owner.grid.xys
        return x.reshape(self.shape())

    def y(self, dtype=None):
        r"""array-like: Return the y coordinates in the original CRS."""
        _, y = self.owner.grid.xys
        return y.reshape(self.shape())

    def shape(self):
        return self._shape

    def projection(self):
        return self.owner.grid.projection

    def bounding_box(self):
        return self.owner.grid.bbox

    def unique_grid_id(self):
        r"""str: Return the unique id of the grid.

        The uid of the eckit grid of :meth:`grid` when there is one; the shape,
        as it used to be, when the grid has no eckit grid to identify it by.
        """
        grid = self.grid()
        if grid is not None:
            return grid.uid

        return f"{self.shape()}"

    def grid_spec(self):
        r"""Return the grid specification.

        The gridspec earthkit-geo detects for the variable, or None: None also
        when its spec does not number the field's values in the order of the
        data (see
        :attr:`earthkit.data.readers.xarray.grid_adapter.XarrayGrid.grid_spec`).
        """
        grid = getattr(self.owner, "grid", None)
        if grid is None:
            return None

        return grid.grid_spec

    def grid_type(self):
        r"""Return the grid specification."""
        return self.owner.grid.grid_type

    def area(self):
        r"""Return the area of the grid."""
        return self.bounding_box().as_tuple()

    def grid(self):
        r"""Return the eckit grid of the field.

        One eckit :class:`~eckit.geo.Grid` per xarray grid, built from
        :meth:`grid_spec` on first use and shared by all the fields of the
        variable. None when there is no spec to build a grid from, when the spec
        does not number the field's values or when eckit grid support is not
        available.
        """
        grid = getattr(self.owner, "grid", None)
        if grid is None:
            return None

        return grid.eckit_grid

    # @classmethod
    # def from_dict(*args, **kwargs):
    #     raise NotImplementedError("XArrayGeography cannot be created from a dictionary")

    def latlons(self, flatten=False, dtype=None):
        lat, lon = self.owner.grid.latlons
        lat = lat.reshape(self.shape())
        lon = lon.reshape(self.shape())
        lat = adjust_array(lat, flatten=flatten, dtype=dtype)
        lon = adjust_array(lon, flatten=flatten, dtype=dtype)

        return lat, lon

    def points(self, flatten=False, dtype=None):
        x, y = self.owner.grid.xys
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
        pass

    def __setstate__(self, state):
        pass


class XArrayGeographyHandler(GeographyFieldComponentHandler):
    def __init__(self, owner: Any, selection: Any) -> None:
        part = XArrayGeography(owner, selection)
        super().__init__(part)
