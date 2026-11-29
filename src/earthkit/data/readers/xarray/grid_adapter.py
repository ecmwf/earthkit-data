# (C) Copyright 2026 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

"""earthkit-data view of the grids computed by earthkit-geo.

:mod:`earthkit.geo.grids.xarray` builds the geography of an ``xarray``
variable (see its :class:`~earthkit.geo.grids.xarray.XarrayGrid`): the flat
``latlons`` and ``xys`` point arrays, the eckit-geo grid type
:attr:`~earthkit.geo.grids.xarray.XarrayGrid.grid_type` it detects and, for a
grid it reads off a CF grid mapping rather than off the coordinates, its
``grid_spec``, ``variable_dims`` and ``point_order``. All of that is exactly
what the earthkit-data xarray fields need, so it is used as it is: the view
here asks the earthkit-geo grid for everything it is not asked to answer
itself (see :meth:`XarrayGrid.__getattr__`), which is why a grid derived from
a variable's coordinates and one detected from its grid mapping (a reduced
Gaussian or HEALPix grid whose points are numbered by a point index) are
presented the same way, holding the same points in the same order.

Three details of the interface are earthkit-data's own and are pinned here:

- :attr:`bbox` returns a
  :class:`BoundingBox <earthkit.data.utils.bbox.BoundingBox>` built from only
  the grid's valid points, instead of the ``(north, south, east, west)`` tuple
  of all its points earthkit-geo returns (points off the disk of a
  geostationary grid have infinite coordinates, which bound nothing),
- :attr:`projection` returns a
  :class:`Projection <earthkit.data.utils.projections.Projection>` built from
  the CF grid mapping of the variable,
- :attr:`grid_spec` keeps the earthkit-geo spec only when it numbers the
  variable's values in the order of the data — which is not so for a grid that
  reports a ``repeated_lon_dim`` or a ``point_order``, since earthkit-data
  neither drops nor reorders values — and hands out a copy of it, while
  :attr:`eckit_grid` is the eckit-geo grid built from that spec once per
  variable, so that all its fields share it.
"""

import copy
import logging
from typing import Any, Dict, Optional

import numpy as np
from earthkit.geo.grids.xarray import ProjectionGrid
from earthkit.geo.grids.xarray import XarrayGrid as GeoXarrayGrid
from earthkit.utils.decorators import thread_safe_cached_property

from earthkit.data.utils.bbox import BoundingBox
from earthkit.data.utils.grid import ECKIT_GRID_SUPPORT

LOG = logging.getLogger(__name__)

# the names the view answers itself: anything else is asked of the earthkit-geo
# grid, and :meth:`XarrayGrid.__getattr__` must not be called for them
_OWNED = ("geo_grid", "bbox", "projection", "grid_spec", "eckit_grid")


class XarrayGrid:
    """Grid class for the xarray readers, presenting an earthkit-geo grid with the earthkit-data interface.

    Parameters
    ----------
    geo_grid : XarrayGrid
        The earthkit-geo grid to present: the one it derives for a variable
        from its coordinates, or the one it detects for it from its CF grid
        mapping (see :meth:`~earthkit.geo.grids.xarray.CoordinateGuesser.grid`,
        :meth:`~earthkit.geo.grids.xarray.CoordinateGuesser.reduced_gaussian_grid`
        and :meth:`~earthkit.geo.grids.xarray.CoordinateGuesser.healpix_grid`).
    """

    def __init__(self, geo_grid: GeoXarrayGrid) -> None:
        """Initialize the XarrayGrid.

        Parameters
        ----------
        geo_grid : XarrayGrid
            The earthkit-geo grid this is the view of.
        """
        self.geo_grid = geo_grid

    def __getattr__(self, name: str) -> Any:
        """Answer anything but the names in :data:`_OWNED` with the earthkit-geo grid's own.

        :attr:`latlons`, :attr:`xys`, :attr:`grid_type`,
        :attr:`variable_dims`, :attr:`point_order` and
        :attr:`repeated_lon_dim`, that is: the geography earthkit-geo computed
        for the variable, as it computed it, in the order it holds it and from
        the grid object it caches it in (its :attr:`grid_spec` is the one
        exception, answered by the view itself, see below). The names the view
        owns are never looked up here (see :meth:`__init__`).

        Parameters
        ----------
        name : str
            The attribute of the earthkit-geo grid to read.

        Returns
        -------
        Any
            What the earthkit-geo grid answers for ``name``.
        """
        if name in _OWNED:
            # ``geo_grid`` missing means the constructor has not run: asking the
            # grid held under that name would ask this method again
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")

        return getattr(self.geo_grid, name)

    @thread_safe_cached_property
    def bbox(self) -> BoundingBox:
        """BoundingBox: The bounding box of the grid, from its valid lat/lon points.

        A point of the grid bounds the box only when both its coordinates are
        valid: the latitude finite and within ``[-90, 90]``, the longitude
        finite. Off the disk of a geostationary grid earthkit-geo reports
        infinite coordinates, and the unmasked fill value of a file's
        coordinates is a valid float of 9.97e36 degrees, so the grid may hold
        no point that bounds anything; the box of such a grid is the invalid
        one, all its values NaN (see :meth:`BoundingBox.make_invalid`). For a
        grid whose points are all valid this is the box of the extrema of all
        of them, as earthkit-geo's ``bbox`` is.
        """
        lat, lon = self.geo_grid.latlons
        lat = np.asarray(lat, dtype=np.float64).reshape(-1)
        lon = np.asarray(lon, dtype=np.float64).reshape(-1)

        valid = np.isfinite(lat) & np.isfinite(lon) & (np.abs(lat) <= 90.0)
        if not valid.any():
            return BoundingBox.make_invalid()

        # earthkit-geo returns (north, south, east, west)
        return BoundingBox(
            north=float(np.amax(lat[valid])),
            south=float(np.amin(lat[valid])),
            east=float(np.amax(lon[valid])),
            west=float(np.amin(lon[valid])),
        )

    @property
    def projection(self) -> Optional[Any]:
        """Projection or None: The projection of the grid, from its x/y grid grid mapping."""
        xy_grid = self.geo_grid.xy_grid
        if isinstance(xy_grid, ProjectionGrid):
            from earthkit.data.utils.projections import Projection

            return Projection.from_cf_grid_mapping(**xy_grid.projection)

        return None

    @property
    def grid_spec(self) -> Optional[Dict[str, Any]]:
        """Dict or None: The earthkit-geo gridspec, kept only when it numbers the field's values.

        earthkit-geo computes a specification for the grid it detects for a
        variable, off its coordinates or off its CF grid mapping (see
        :attr:`earthkit.geo.grids.xarray.XarrayGrid.grid_spec`). It answers this
        property as it is, copied so that a caller cannot modify the
        specification earthkit-geo caches, except when the eckit grid built from
        it would not hold the variable's values in the order of the data: the
        reader neither drops nor reorders values, so a grid that reports a
        ``repeated_lon_dim`` (the longitude of a wrapped regular lat/lon grid
        whose last column repeats its first, which the eckit grid counts once)
        or a ``point_order`` (the permutation an eckit reduced Gaussian sub-area
        crossing the Greenwich meridian stands in to the file's index) has no
        specification here, and :obj:`None` is the answer.

        Reading this is what makes earthkit-geo compute the specification, which
        for some grids means materialising their latitudes and longitudes: it is
        asked only on demand, never while the fields are made.
        """
        geo_grid = self.geo_grid
        if getattr(geo_grid, "repeated_lon_dim", None) or getattr(geo_grid, "point_order", None) is not None:
            return None

        spec = geo_grid.grid_spec
        return None if spec is None else copy.deepcopy(spec)

    @thread_safe_cached_property
    def eckit_grid(self) -> Optional[Any]:
        """eckit.geo.Grid or None: The eckit grid of :attr:`grid_spec`, built once for the grid.

        All the fields of a variable share this view of their earthkit-geo grid,
        so they share the eckit grid built here too. It is made on first use, as
        reading :attr:`grid_spec` can be costly. The answer is :obj:`None`, and
        no grid is ever built, when the grid has no usable :attr:`grid_spec`,
        when eckit grid support is not available (see
        :attr:`earthkit.data.utils.grid.ECKIT_GRID_SUPPORT.has_grid`) or when no
        eckit grid can be made from the specification.
        """
        spec = self.grid_spec
        if spec is None:
            return None

        if not ECKIT_GRID_SUPPORT.has_grid:
            return None

        try:
            from eckit.geo import Grid

            return Grid(spec)
        except Exception as e:
            LOG.debug("cannot build an eckit grid from the gridspec %s: %s", spec, e)
            return None
