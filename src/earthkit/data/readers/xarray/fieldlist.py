# (C) Copyright 2022 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import itertools
import json
import logging
from typing import Any, Dict, List, Optional, Union

import xarray as xr
import yaml

from earthkit.data.core.index import MultiIndex
from earthkit.data.indexing.indexed import IndexFieldListBase

# from .field import EmptyFieldList
from .coordinates import decode_hybrid_levels
from .flavour import CoordinateGuesser
from .grid_adapter import XarrayGrid
from .patch import patch_dataset
from .time import Time
from .variable import FilteredVariable, Variable

LOG = logging.getLogger(__name__)


def _mark_grid_dims(grid: Any, coordinates: List[Any]) -> None:
    """Mark the dimensions a grid is indexed by as the geography of the variable.

    A grid detected from a CF grid mapping rather than from the coordinates is
    indexed by the dimension the mapping numbers its points by, and that
    dimension is no latitude, longitude, x or y: the guesser classifies it as
    the unsupported coordinate it is. :class:`~.variable.Variable` splits the
    fields of a variable by its coordinates alone, so unless the point index is
    made a grid dimension before the variable is built, every point of the grid
    becomes a field of its own.

    Parameters
    ----------
    grid : Any
        The grid detected for the variable, providing the names of the
        dimensions it indexes its points by.
    coordinates : List[Any]
        The coordinates of the variable to mark the grid dimensions in. The
        coordinate of a dimension the grid holds is left with ``is_grid`` true.
    """
    dims = {str(d) for d in (grid.variable_dims or ())}
    if not dims:
        return

    for c in coordinates:
        if c.is_dim and not c.is_grid and not c.is_point and dims & set(map(str, c.variable.dims)):
            c.is_grid = True


class XArrayFieldList(IndexFieldListBase):
    """A class to represent a list of fields from an xarray Dataset."""

    def __init__(self, ds: xr.Dataset, variables: List[Variable]) -> None:
        """Initialize the XarrayFieldList.

        Parameters
        ----------
        ds : xr.Dataset
            The xarray Dataset.
        variables : List[Variable]
            The list of variables.
        """
        self.ds: xr.Dataset = ds
        self.variables: List[Variable] = variables.copy()
        self.total_length: int = sum(v.length for v in variables)

        # LOG.debug(f"Created XArrayFieldList with {self.total_length} fields from {len(variables)} variables")

    @staticmethod
    def from_fields(fields):
        r"""Create a :class:`SimpleFieldList`.

        Parameters
        ----------
        fields: iterable
            Iterable of :obj:`Field` objects.

        Returns
        -------
        :class:`SimpleFieldList`

        """
        raise NotImplementedError("XarrayFieldList.from_fields is not implemented")

    # @staticmethod
    # def from_numpy(array, metadata):
    #     raise NotImplementedError("SimpleFieldList.from_numpy is not implemented")

    # @staticmethod
    # def from_array(array, metadata):
    #     raise NotImplementedError("SimpleFieldList.from_array is not implemented")

    def __repr__(self) -> str:
        """Return a string representation of the XarrayFieldList."""
        return f"XarrayFieldList({self.total_length})"

    def __len__(self) -> int:
        """Return the length of the XarrayFieldList."""
        return self.total_length

    def _getitem(self, n):
        if isinstance(n, int):
            # LOG.debug(f"Getting item {n} from XArrayFieldList")
            return self._getitem_core(n)

    def _getitem_core(self, i: int) -> Any:
        """Get an item from the XarrayFieldList by index.

        Parameters
        ----------
        i : int
            The index of the item to get.

        Returns
        -------
        Any
            The item at the specified index.

        Raises
        ------
        IndexError
            If the index is out of range.
        """
        k: int = i

        if i < 0:
            i = self.total_length + i

        for v in self.variables:
            if i < v.length:
                # LOG.debug(f"Selecting field {i} from variable {v.name}")
                return v[i]
            i -= v.length

        raise IndexError(k)

    @classmethod
    def from_xarray(
        cls,
        ds: xr.Dataset,
        *,
        flavour: Optional[Union[str, Dict[str, Any]]] = None,
        patch: Optional[Dict[str, Any]] = None,
    ):
        """Create an XarrayFieldList from an xarray Dataset.

        Parameters
        ----------
        ds : xr.Dataset
            The xarray Dataset to create the field list from.
        flavour : Optional[Union[str, Dict[str, Any]]], optional
            The flavour to use for guessing coordinates.
        patch : Optional[Dict[str, Any]], optional
            The patch to apply to the dataset.

        Returns
        -------
        XarrayFieldList
            The created XarrayFieldList.
        """
        if patch is None:
            patch = {}

        if "levelist" not in patch:
            patch["levelist"] = None

        assert patch
        ds = patch_dataset(ds, patch)

        variables: List[Variable] = []

        if isinstance(flavour, str):
            with open(flavour) as f:
                if flavour.endswith(".yaml") or flavour.endswith(".yml"):
                    flavour = yaml.safe_load(f)
                else:
                    flavour = json.load(f)

        if isinstance(flavour, Dict):
            flavour_coords: List[str] = [coords["name"] for coords in flavour["rules"].values()]
            ds_dims: List[str] = [dim for dim in ds._dims]
            for dim in ds_dims:
                if dim in flavour_coords and dim not in ds._coord_names:
                    ds = ds.assign_coords({dim: ds[dim]})
                else:
                    pass

        guess = CoordinateGuesser.from_flavour(ds, flavour)

        skip: set = set()

        def _skip_attr(v: Any, attr_name: str) -> None:
            attr_val: str = getattr(v, attr_name, "")
            if isinstance(attr_val, str):
                v = attr_val.split()
                if v:
                    skip.update(v)

        for name in itertools.chain(ds.coords, ds.data_vars):
            variable = ds[name]
            _skip_attr(variable, "coordinates")
            _skip_attr(variable, "bounds")
            _skip_attr(variable, "climatology")
            _skip_attr(variable, "grid_mapping")

        LOG.debug("Xarray data_vars: %s", ds.data_vars)

        hybrid_levels: Dict[str, Any] = {}

        # Select only geographical variables
        for name in ds.data_vars:
            if name in skip:
                continue

            variable = ds[name]
            coordinates: List[Any] = []

            for coord in variable.coords:
                c = guess.guess(ds[coord], coord)
                assert c, f"Could not guess coordinate for {coord}"
                if coord not in variable.dims:
                    LOG.debug("%s: coord=%s (not a dimension): dims=%s", variable, coord, variable.dims)
                    c.is_dim = False
                coordinates.append(c)

            grid_coords: int = sum(1 for c in coordinates if c.is_grid)
            # assert grid_coords <= 2, [c for c in coordinates if c.is_grid]

            # The points of a CF reduced Gaussian or HEALPix grid are numbered by
            # the variable's grid mapping rather than described by lat/lon
            # coordinates, and a variable which carries both is located by the
            # mapping: it says more about the grid the data sits on than
            # coordinates of its own do. Only when the mapping describes no grid
            # do the coordinates decide, exactly as in
            # :func:`earthkit.geo.grids.xarray.variables`, and a variable with
            # fewer than two grid coordinates is then skipped.
            geo_grid = guess.reduced_gaussian_grid(variable)
            if geo_grid is None:
                geo_grid = guess.healpix_grid(variable)

            if geo_grid is None:
                if grid_coords < 2:
                    LOG.debug("Skipping %s (not 2D): %s", variable, [(c, c.is_grid, c.is_dim) for c in coordinates])
                    continue

                geo_grid = guess.grid(coordinates, variable)
            else:
                # the point index is the variable's geography: it has to count as
                # one before the variable splits its fields (see _mark_grid_dims)
                _mark_grid_dims(geo_grid, coordinates)

            grid: XarrayGrid = XarrayGrid(geo_grid)

            # TODO: refactor
            def _check_values_geo() -> None:
                """Handle the case where lat, lon is a coordinate but not a dimension and their
                dimension is not recognised as a grid coordinate.

                E.g.:

                Dimensions:  (level: 2, values: 9)
                Coordinates:
                   * level    (level) int64 16B 700 500
                     lat      (values) int64 72B 50 50 50 40 40 40 30 30 30
                     lon      (values) int64 72B 0 10 20 0 10 20 0 10 20
                     values   (values) int64 72B 0 1 2 3 4 5 6 7 8
                 Dimensions without coordinates: values
                 Data variables:
                     a        (level, values) int64 144B 11 12 13 21 22 23 ... 24 25 26 34 35 36

                """
                from .coordinates import UnsupportedCoordinate

                g = [c for c in coordinates if c.is_grid]

                for c in coordinates:
                    if c.is_dim and isinstance(c, UnsupportedCoordinate):
                        for cx in g:
                            if c.name in cx.variable.sizes:
                                c.is_grid = True
                                break

            _check_values_geo()

            # decode the CF hybrid levels once per dataset and coordinate
            decode_hybrid_levels(ds, coordinates, hybrid_levels)

            v = Variable(
                ds=ds,
                variable=variable,
                coordinates=coordinates,
                grid=grid,
                time=Time.from_coordinates(coordinates),
                metadata={},
            )

            variables.append(v)

        return cls(ds, variables)

    def sel(self, *args, **kwargs: Any) -> IndexFieldListBase:
        """Select fields from the XarrayFieldList based on criteria.

        Parameters
        ----------
        kwargs : dict
            The selection criteria.

        Returns
        -------
        FieldList
            The new FieldList with selected fields.
        """
        """
        The algorithm is as follows:
        1 - Use the kwargs to select the variables that match the selection (`param` or `variable`)
        2 - For each variable, use the remaining kwargs to select the coordinates (`level`, `number`, ...)
        3 - Some mars like keys, like `date`, `time`, `step` are not found in the coordinates,
            but added to the metadata of the selected fields. A example is `step` that is added to the
            metadata of the field. Step 2 may return a variable that contain all the fields that
            verify at the same `valid_datetime`, with different base `date` and `time` and a different `step`.
            So we get an extra chance to filter the fields by the metadata.
        """

        # TODO: change this!!! Was set to make all tests pass.
        if len(self) < 10000:
            return super().sel(*args, **kwargs)

        from earthkit.data.core.select import normalise_selection

        kwargs, _ = normalise_selection(*args, **kwargs)
        if not kwargs:
            return self

        if hasattr(self, "normalise_key_values"):
            kwargs = self.normalise_key_values(**kwargs)

        variables: List[Variable] = []
        count: int = 0

        for v in self.variables:
            # First, select matching variables

            # This will consume 'param' or 'variable' from kwargs
            # and return the rest
            match, rest = v.match(**kwargs)

            if match:
                count += 1
                missing: Dict[str, Any] = {}

                # Select from the variable's coordinates (time, level, number, ....)
                # This may return a new variable with a isel() slice of the selection
                # or None if the selection is not possible. In this case, missing is updated
                # with the values of kwargs (rest) that are not relevant for this variable
                v = v.sel(missing, **rest)
                if missing:
                    if v is not None:
                        # The remaining kwargs are passed used to create a FilteredVariable
                        # that will select 2D slices based on their metadata
                        v = FilteredVariable(v, **missing)
                    else:
                        LOG.warning(f"Variable {v} has missing coordinates: {missing}")

                if v is not None:
                    variables.append(v)

        if count == 0:
            LOG.warning("No variable found for %s", kwargs)
            LOG.warning("Variables: %s", sorted([v.name for v in self.variables]))

        if not variables:
            from earthkit.data.indexing.empty import EmptyFieldList

            return EmptyFieldList()

        # return self.__class__(self.ds, variables)
        return XArrayFieldList(self.ds, variables)

    def to_xarray(self, **kwargs) -> xr.Dataset:
        return self.ds

    # @classmethod
    # def new_mask_index(cls, *args, **kwargs):
    #     return XArrayMaskedFieldList(*args, **kwargs)
    #     # fl = args[0]
    #     # indices = list(args[1])
    #     # return cls.from_fields([fl[i] for i in indices])

    @classmethod
    def merge(cls, sources):
        if all(isinstance(_, XArrayFieldList) for _ in sources):
            return XArrayMultiFieldList(sources)
        else:
            if all(isinstance(_, IndexFieldListBase) for _ in sources):
                from earthkit.data.indexing.indexed import MultiFieldList

                # assert all(isinstance(_, NetCDFFieldList) for _ in sources)
                return MultiFieldList(sources)
        raise ValueError("Cannot merge different FieldList types")

    # @classmethod
    # def to_xarray_multi_from_paths(cls, paths, **kwargs):
    #     import xarray as xr

    #     options = dict()
    #     options.update(kwargs.get("xarray_open_mfdataset_kwargs", {}))
    #     if not options:
    #         options = dict(**kwargs)

    #     return xr.open_mfdataset(
    #         paths,
    #         **options,
    #     )

    def _default_encoder(self, **kwargs):
        return "netcdf"


# class XArrayMaskFieldList(XArrayFieldList, MaskIndex):
#     def __init__(self, *args, **kwargs):
#         MaskIndex.__init__(self, *args, **kwargs)
#         FieldList._init_from_mask(self, self)


# class XArrayMaskFieldList(XArrayFieldList, MaskIndex):
#     def __init__(self, *args, **kwargs):
#         MaskIndex.__init__(self, *args, **kwargs)


class XArrayMultiFieldList(IndexFieldListBase, MultiIndex):
    def __init__(self, *args, **kwargs):
        MultiIndex.__init__(self, *args, **kwargs)

    # def __len__(self):
    #     return MultiIndex.__len__(self)

    def to_xarray(self, **kwargs):
        import xarray as xr

        return xr.merge([x.ds for x in self._indexes], **kwargs)

    def _default_encoder(self, **kwargs):
        return "netcdf"


# @classmethod
# def new_mask_index(cls, *args, **kwargs):
#     assert len(args) == 2
#     fl = args[0]
#     indices = list(args[1])
#     return cls.from_fields([fl[i] for i in indices])
