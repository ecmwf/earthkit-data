# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import math

import numpy as np

from earthkit.data.field.xarray.geography import XArrayGeography

LOG = logging.getLogger(__name__)


def _has_distinct_latlons(field):
    r"""Check whether the field's geography knows 1D distinct lat/lon axes.

    Only a meshed grid built from 1D latitude/longitude axes has them (see
    :attr:`earthkit.data.field.xarray.geography.XArrayGeography.distinct_latitudes`
    and the earthkit-geo meshed grid behind it). Answered defensively: a
    geography which has no axes, cannot answer, or does not know the question
    at all (an earthkit-geo too old for it) has none, and the field keeps the
    layout it had before they existed.
    """
    try:
        lat = field.geography.distinct_latitudes()
        lon = field.geography.distinct_longitudes()
    except Exception:
        return False

    return lat is not None and lon is not None


def _has_latlons(field):
    r"""Check whether the field's geography can answer its latitudes and longitudes.

    False when it raises (e.g. an xarray grid held as x/y only) or answers None.
    """
    try:
        return field.geography.latitudes() is not None and field.geography.longitudes() is not None
    except Exception:
        return False


# TODO: refactor this when earthkit.geo grid support is implemented
class Grid:
    def __init__(self, field):
        self.field = field

    @staticmethod
    def make(field):
        # NOTE: underscore grid types are coming from UserMetadata
        grid_type = field.geography.grid_type()

        # An xarray field which has no 1D lat/lon axes of its own (2D lat/lon
        # coordinates, a rotated grid, a list of points) can be given the
        # eckit grid type of its gridspec, e.g. "regular_ll" for a rotated or
        # an unrotated 2D-coordinate grid, or None when no eckit grid
        # describes it. Before earthkit-geo did so, such fields said
        # "unstructured" and were laid out by the base Grid on their own
        # shape; the guards below keep that layout. They apply to xarray
        # geographies only: a GRIB "regular_ll", a UserMetadata "_regular_ll"
        # or a GeoTIFF with no grid type (a NonGrid) are routed as they were.
        xarray_no_axes = isinstance(field.geography, XArrayGeography) and not _has_distinct_latlons(field)

        if xarray_no_axes and grid_type in ["regular_ll", "regular_gg"]:
            # RegularLLGrid/RectifiedLLGrid take the axes out of the points
            # (e.g. lat[::nx]), which is only right for a mesh of 1D axes
            return Grid(field)

        if grid_type in ["regular_ll", "_regular_ll", "regular-ll", "_distinct_ll"]:
            return RegularLLGrid(field)
        elif grid_type in ["regular_gg", "regular-gg", "mercator", "_rectified_ll"]:
            return RectifiedLLGrid(field)
        elif grid_type in ["sh"]:
            return SpectralGrid(field)
        elif grid_type is None or grid_type == "none":
            # only the Python None: a grid which reports no type but still
            # knows its 1D lat/lon axes (an earthkit-geo meshed grid whose
            # points no regular gridspec describes, e.g. a Gaussian latitude
            # axis held as 1D coordinates) is laid out on them; the string
            # "none", and a None without those axes, is a NonGrid as it was
            if grid_type is None:
                if _has_distinct_latlons(field):
                    return MeshedLLGrid(field)
                # an xarray grid with no type and no axes but with points (2D
                # lat/lon coordinates no eckit grid describes) was
                # "unstructured" before: base Grid. One without points (plain
                # x/y) stays a NonGrid.
                if xarray_no_axes and _has_latlons(field):
                    return Grid(field)
            return NonGrid(field)
        elif grid_type == "_unstructured":
            return Grid(field)
        else:
            return Grid(field)

    def distinct_latlons(self, field_shape):
        return None, None

    def latlons(self, field_shape=None):
        # ll = self.field.geography.latlons(flatten=True)
        # lat = np.atleast_1d(ll["lat"])
        # lon = np.atleast_1d(ll["lon"])

        lat = self.field.geography.latitudes().flatten()
        lon = self.field.geography.longitudes().flatten()

        lat = np.atleast_1d(lat)
        lon = np.atleast_1d(lon)

        if field_shape is not None:
            lat = lat.reshape(field_shape)
            lon = lon.reshape(field_shape)
        return lat, lon

    def is_spectral(self):
        return False


class RegularLLGrid(Grid):
    def distinct_latlons(self, field_shape):
        assert len(field_shape) == 2
        assert field_shape == self.field.shape
        lat, lon = self.latlons()
        _, nx = field_shape
        lat = lat[::nx]
        lon = lon[:nx]
        return lat, lon


class MeshedLLGrid(Grid):
    r"""Grid of a field whose points are the mesh of the geography's 1D axes.

    The grid type of such a field is None: its latitude/longitude axes are
    1D coordinates, but the mesh they hold fits no eckit gridspec (e.g. a
    Gaussian latitude axis), and earthkit-geo names only the grids it can
    specify (see :attr:`earthkit.geo.grids.xarray.MeshedGrid.grid_type`). The
    axes themselves are still the field's distinct latitudes and longitudes
    (see
    :attr:`earthkit.data.field.xarray.geography.XArrayGeography.distinct_latitudes`),
    and are handed over exactly as the geography knows them: they are not
    recomputed out of the points, and
    :meth:`earthkit.data.xr_engine.grid.TensorGrid.build` checks their lengths
    against the field shape before using them. The lat/lon points are the
    base Grid's, so a flattened field still carries them on its "values"
    dimension.
    """

    def distinct_latlons(self, field_shape):
        lat = self.field.geography.distinct_latitudes()
        lon = self.field.geography.distinct_longitudes()
        if lat is None or lon is None:
            return None, None

        return np.atleast_1d(lat), np.atleast_1d(lon)


class RectifiedLLGrid(Grid):
    def _compute_distinct_ll(self):
        # fragile logic assuming canonical scanning mode
        lat, lon = self.field.geography.latlons()
        lat = lat[:, 0]
        lon = lon[0, :]
        return lat, lon

    def distinct_latlons(self, field_shape):
        lat = np.atleast_1d(self.field.geography.distinct_latitudes())
        if len(lat) == field_shape[0]:
            lon = np.atleast_1d(self.field.geography.distinct_longitudes())
            if len(lon) == field_shape[1]:
                return lat, lon

        # fallback to computing distinct lat/lon from lat/lon arrays
        # temporary workaround
        try:
            return self._compute_distinct_ll()
        except Exception:
            pass

        return None, None


class SpectralGrid(Grid):
    def latlons(self, field_shape=None):
        return None, None

    def is_spectral(self):
        return True


class NonGrid(Grid):
    def latlons(self, field_shape=None):
        return None, None

    def is_spectral(self):
        return False


class TensorGrid:
    def __init__(self, field, flatten_values=False):
        self.dims, self.coords, self.coords_dim = self.build(field, flatten_values)

        self.grid_spec = field.geography.grid_spec()
        self.grid_spec_str = self._to_str(self.grid_spec)

    @staticmethod
    def build(field, flatten_values):
        field_shape = field.shape

        if flatten_values:
            field_shape = (math.prod(field_shape),)

        assert isinstance(field_shape, tuple), (
            field_shape,
            field,
        )

        coords = {}
        dims = {}
        coords_dim = {}

        grid = Grid.make(field)
        if grid.is_spectral():
            if len(field_shape) == 1:
                dims["values"] = field_shape[0]
        else:
            if len(field_shape) == 1:
                dims["values"] = field_shape[0]
                try:
                    lat, lon = grid.latlons()
                    if lat is not None and lon is not None:
                        coords["latitude"] = lat
                        coords["longitude"] = lon
                        coords_dim = {k: ("values",) for k in coords}
                except Exception:
                    pass
            elif len(field_shape) == 2:
                try:
                    lat, lon = grid.distinct_latlons(field_shape)
                    if (
                        lat is not None
                        and lon is not None
                        and len(lat) == field_shape[0]
                        and len(lon) == field_shape[1]
                    ):
                        coords["latitude"] = lat
                        coords["longitude"] = lon
                        coords_dim["latitude"] = ("latitude",)
                        coords_dim["longitude"] = ("longitude",)
                        dims["latitude"] = lat.size
                        dims["longitude"] = lon.size
                        assert coords["latitude"].size == field_shape[0]
                        assert coords["longitude"].size == field_shape[1]
                        assert dims["latitude"] == field_shape[0]
                        assert dims["longitude"] == field_shape[1]
                except Exception as e:
                    print(e)
                    pass

                if not coords or not dims:
                    lat, lon = grid.latlons(field_shape)
                    if lat is not None and lon is not None:
                        coords["latitude"] = lat
                        coords["longitude"] = lon
                        coords_dim = {k: ("y", "x") for k in coords}
                        dims["y"] = field_shape[0]
                        dims["x"] = field_shape[1]
                        assert coords["latitude"].shape == field_shape
                        assert coords["longitude"].shape == field_shape
            else:
                raise ValueError(f"Unsupported field shape {field_shape}")

        # if hasattr(field, "unload"):
        #     field.unload()

        for k, v in coords.items():
            assert k in coords_dim, f"{k=}, {coords_dim=}"
            assert all(x in dims for x in coords_dim[k]), f"{k=}, {coords_dim=} {dims=}"
            assert v.size == math.prod([dims[x] for x in coords_dim[k]])

        return dims, coords, coords_dim

    @staticmethod
    def _to_str(d):
        if isinstance(d, (str)):
            return d
        elif isinstance(d, (dict, list, tuple)):
            try:
                if d is not None:
                    import json

                    return json.dumps(d)

            except Exception:
                return None

        return None
