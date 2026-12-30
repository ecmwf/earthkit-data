# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import datetime
import itertools
import logging
from abc import ABCMeta, abstractmethod

import numpy
import xarray
import xarray.core.indexing as indexing

from earthkit.data.utils import ensure_dict, ensure_iterable

from .dim import LevelAndTypeDim, LevelDim, LevelPerTypeDim, LevelTypeDim
from .level import is_lnsp
from .parametric import add_hybrid_coordinates, collect_level_dims
from .profile import Profile

LOG = logging.getLogger(__name__)

# the dimension classes describing the vertical coordinate
VERTICAL_DIMS = (LevelDim, LevelTypeDim, LevelPerTypeDim, LevelAndTypeDim)

# These backend_kwargs are also direct xarray.open_dataset kwargs
BACKEND_AND_XR_OPEN_DS_KWARGS = ["decode_times", "decode_timedelta", "drop_variables"]

# These kwargs cannot be passed to xarray.open_dataset (not even inside backend_kwargs)
NON_XR_OPEN_DS_KWARGS = ["split_dims", "direct_backend"]


class VariableBuilder:
    def __init__(
        self,
        name,
        var_dims,
        data_maker,
        tensor,
        remapping,
        dims_as_attrs_map=None,
        fixed_local_attrs=None,
    ):
        """
        Create a builder for a single variable in the dataset.

        Parameters
        ----------
        name: str
            The name of the variable.
        var_dims: list
            The dimensions of the variable.
        data_maker: callable
            A function that generates the data object stored in the xarray variable.
        tensor: Tensor
            The tensor object that contains the data.
        remapping: Remapping
            The remapping object that contains the remapping information.
        dims_as_attrs_map: dict, optional
            A dictionary dim->coord whose keys are size-1 dimensions to be turned into the variable attributes.
        fixed_local_attrs: dict, optional
            A dictionary of fixed local attributes that are added to the variable. These attributes
            are not taken into account by the attribute policies.
        """
        self.name = name
        self.var_dims = var_dims
        self.data_maker = data_maker
        self._attrs = {}
        self.dims_as_attrs_map = dims_as_attrs_map or {}
        self.fixed_local_attrs = ensure_dict(fixed_local_attrs)
        self.tensor = tensor
        self.remapping = remapping

    def build(self, add_earthkit_attrs=True):
        from .accessor import EarthkitAttrsBuilder

        if add_earthkit_attrs:
            attrs = EarthkitAttrsBuilder().build(self.tensor.source[0])
            if attrs:
                self._attrs.update(attrs)

        self._attrs.update(self.fixed_local_attrs)
        data = self.data_maker(self.tensor, self.var_dims, self.name)
        return xarray.Variable(self.var_dims, data, attrs=self._attrs)

    def collect_attrs(self, attrs, strict=True, extra_attrs=None):
        """Load the attributes for the variable.

        Parameters
        ----------
        attrs: list
            A list of attributes to be collected.
        strict: bool, optional
            If True, perform a strict check on the attributes.
        collect: list, optional
            A list of attributes that are collected but not added to the variable attributes.
        """
        res = {}
        keys_strict = []
        fixed_attrs = {}

        first_field = None

        def _get_first_field():
            nonlocal first_field
            if not first_field:
                first_field = self.tensor.source[0]
            return first_field

        for a in attrs:
            if a.name not in res and a.name not in self.fixed_local_attrs:
                if a.fixed():
                    fixed_attrs[a.name] = a.value()
                elif callable(a):
                    res.update(a(_get_first_field()))
                else:
                    if strict:
                        keys_strict.append(a.name)
                    else:
                        res.update(a.get(_get_first_field()))

        res = {k: v for k, v in res.items() if v is not None}

        # TODO: do we need a strict mode here? The extra cost has to be justified
        if keys_strict:
            assert strict
            v = self.tensor.source.unique_values(keys_strict)
            res.update(v)

        self._attrs = res
        self._attrs.update(fixed_attrs)
        self._attrs.update(self.dims_as_attrs_map)

        # extra attributes to be collected but not added to the variable
        collected_attrs = {}
        if extra_attrs:
            res = {}
            fixed_attrs = {}
            for a in extra_attrs:
                if a.fixed():
                    fixed_attrs[a.name] = a.value()
                elif callable(a):
                    res.update(a(_get_first_field()))
                else:
                    res.update(a.get(_get_first_field()))

            res = {k: v for k, v in res.items() if v is not None}
            collected_attrs = res
            collected_attrs.update(fixed_attrs)

        return {k: v for k, v in self._attrs.items() if k not in self.dims_as_attrs_map}, collected_attrs

    def adjust_attrs(self, drop_keys=None, rename=None):
        drop_keys = ensure_iterable(drop_keys)
        drop_keys = [k for k in drop_keys if k not in self.dims_as_attrs_map]
        r = {}
        for k, v in self._attrs.items():
            if k not in drop_keys:
                if isinstance(v, list) and len(v) == 1:
                    r[k] = v[0]
                else:
                    r[k] = v
                if isinstance(r[k], datetime.datetime):
                    r[k] = r[k].strftime("%Y-%m-%dT%H:%M:%S")
        self._attrs = r
        # self._attrs = {k: v[0] for k, v in self._attrs.items() if k not in drop_keys and len(v) == 1}
        if callable(rename):
            self._attrs = rename(self._attrs)

    @property
    def attrs(self):
        return self._attrs


class TensorBackendArray(xarray.backends.common.BackendArray):
    def __init__(self, tensor, dims, shape, array_namespace, dtype, var_name):
        super().__init__()
        self.tensor = tensor
        self.dims = dims
        self.shape = shape
        self._var_name = var_name
        self.dtype = dtype
        self.array_namespace = array_namespace

        from dask.utils import SerializableLock

        self.lock = SerializableLock()

    @property
    def nbytes(self):
        from math import prod

        return prod(self.shape) * self.dtype.itemsize

    def __getitem__(self, key: xarray.core.indexing.ExplicitIndexer):
        # indexing_support = indexing.IndexingSupport.BASIC
        # raw_key, numpy_indices = indexing.decompose_indexer(
        #     key, self.shape, indexing_support
        # )
        # result = self._raw_indexing_method(raw_key.tuple)
        # if numpy_indices.tuple:
        #     # index the loaded np.ndarray
        #     result = indexing.NdArrayLikeIndexingAdapter(result)[numpy_indices]
        # return result
        return indexing.explicit_indexing_adapter(
            key,
            self.shape,
            indexing.IndexingSupport.OUTER,
            self._raw_indexing_method,
        )
        # bug in xarray here? tries to create a NumpyIndexingAdapter instead of NdArrayLikeIndexingAdapter
        # patched in local copy for now, but could construct this ourself

    def _raw_indexing_method(self, key: tuple):
        with self.lock:
            # LOG.debug(f"TensorBackendArray._raw_indexing_method var={self._var_name}")
            # LOG.debug(f"   dims={self.dims} key={key} shape={self.shape}")
            # LOG.debug(f"   tensor.user_coords={self.tensor.user_coords}")
            r = self.tensor[key]
            # LOG.debug(f"   cubelet user_shape={r.user_shape}")

            # LOG.debug(f"   {r.user_shape=}")
            field_index = r.field_indexes(key)
            if self.tensor.is_full_field(field_index):
                field_index = None

            # LOG.debug(f"   {field_index=}")
            try:
                result = r.to_array(index=field_index, array_namespace=self.array_namespace, dtype=self.dtype)
            except Exception as e:
                LOG.exception("Error in to_array:", e)
                raise

            # LOG.debug(f"   {result.shape=}"

            # ensure axes are squeezed when needed
            singles = [i for i in list(range(len(r.user_shape))) if isinstance(key[i], int)]
            if singles:
                result = result.squeeze(axis=tuple(singles))

            return result


class BackendDataBuilder(metaclass=ABCMeta):
    def __init__(self, ds, profile, dims, grid=None, fixed_local_attrs=None):
        self.ds = ds
        self.profile = profile
        self.dims = dims

        self.flatten_values = profile.flatten_values

        if self.profile.allow_holes:
            self.raw_global_tensor_coords = {}
        else:
            self.raw_global_tensor_coords = None

        # Array backend/namespace
        array_namespace = profile.array_namespace
        if array_namespace is None:
            array_namespace = "numpy"

        from earthkit.utils.array import array_namespace as eku_array_namespace
        from earthkit.utils.array.convert import convert_dtype

        self.array_namespace = eku_array_namespace(array_namespace)

        assert self.array_namespace is not None, f"Unsupported array_namespace : {array_namespace}"

        dtype = profile.dtype
        if dtype is None:
            dtype = convert_dtype("float64", array_namespace)
        else:
            dtype = convert_dtype(dtype, array_namespace)
        self.dtype = dtype

        # Note: these coords inside the tensor are called user_coords and
        # the corresponding dims are called user_dims
        self.tensor_coords = {}

        # coords describing the field dimensions
        self.field_coords = {}

        self.fixed_local_attrs = ensure_dict(fixed_local_attrs)

        self.grid = self._ensure_grid(grid)
        if self.profile.add_geo_coords:
            self.field_coords = self._make_field_coords()

    def coords(self):
        r = {k: v.to_xr_var(self.profile) for k, v in self.tensor_coords.items()}
        r.update(self.field_coords)
        return r

    def _ensure_grid(self, grid):
        if grid is None:
            from .grid import TensorGrid

            grid = TensorGrid(self.ds[0], self.flatten_values)
        return grid

    def _make_field_coords(self):
        r = {}
        for k, v in self.grid.coords.items():
            dims = {x: self.grid.dims[x] for x in self.grid.coords_dim[k]}
            r[k] = xarray.Variable(dims, v, self.profile.attrs.coord_attrs.get(k, {}))
        return r

    def collect_aux_coords(self):
        from .coord import Coord

        strict = self.profile.strict
        allow_holes = self.profile.allow_holes
        remapping = self.profile.remapping.build()
        for coord_label, (metadata_key, dims) in self.profile.aux_coords.items():
            dims_set = set(dims)
            dim_objs = []
            for d in self.dims:
                if d.name in dims_set:
                    dims_set.remove(d.name)
                    dim_objs.append(d)
            if dims_set:
                if strict:
                    raise ValueError(
                        f"Auxiliary coordinate '{coord_label}' references unknown dimension(s): {tuple(dims_set)}. "
                        f"These dimensions are not defined in the dataset. "
                        f"Update the coordinate's declared dimensions or use strict=False "
                        f"to ignore invalid auxiliary coordinates."
                    )
                else:
                    # ignore this invalid auxiliary coordinate
                    continue

            coords = {d.key: self.tensor_coords[d.key].vals for d in dim_objs if d.key in self.tensor_coords}

            dim_keys = tuple(coords)
            dim_names = tuple(d.name for d in dim_objs if d.key in self.tensor_coords)
            _default = [None] * len(dim_names)
            _astype = [None] * len(dim_names)

            vals = {}
            for f in self.ds:
                # TODO: perf: pull this internal loop outside the loop over self.profile.aux_coords
                f_coords = f._get_fast(dim_keys, default=_default, astype=_astype, output=tuple, remapping=remapping)
                try:
                    val = vals[f_coords]
                    val_missing = False
                except KeyError:
                    val = None
                    val_missing = True
                if val_missing or strict:
                    new_val = f._get_fast(metadata_key, remapping=remapping)
                    if not val_missing:
                        assert new_val == val, (
                            f"Conflicting values for the auxiliary coordinate {coord_label}{dim_names} "
                            f"at {f_coords}: {val} != {new_val}. "
                            f"Try other dimensions than {dim_names} or use strict=False"
                        )
                    vals[f_coords] = new_val

            vals_flatten = []
            for f_coords in itertools.product(*coords.values()):
                try:
                    val = vals[f_coords]
                except KeyError:
                    if allow_holes:
                        val = numpy.nan
                    else:
                        raise
                vals_flatten.append(val)
            vals_reshaped = numpy.array(vals_flatten).reshape(tuple(len(c) for c in coords.values()))
            self.tensor_coords[coord_label] = Coord.make(coord_label, vals_reshaped, list(coords))

    def build(self):
        if self.profile.allow_holes:
            # lnsp is a surface variable: its fields cannot define the vertical dimensions
            vertical_ds = self.fields_for_vertical_dims(self.ds)

            global_tensor_dims, self.raw_global_tensor_coords, _ = self.prepare_tensor(
                self.ds, self.dims, "<ALL VARIABLES>", vertical_ds=vertical_ds
            )

            for d in global_tensor_dims:
                if isinstance(d, LevelPerTypeDim):
                    raise NotImplementedError("level_dim_mode='level_per_type' not yet supported when allow_holes=True")
                # Create coord for each dimension
                # TODO: This does not work yet: Dimensions like "level_per_type" are templates and will be
                #  added as multiple concrete dimensions to the dataset
                k, c = d.as_coord(
                    self.raw_global_tensor_coords[d.key],
                    vertical_ds if isinstance(d, VERTICAL_DIMS) else self.ds,
                )
                self.tensor_coords[k] = c

        # we assume each variable forms a full cube
        var_builders = self.pre_build_variables()

        # From now on, self.tensor_coords is a mapping:
        # dimension_name->a Coord object + possibly the same for "valid_time"

        # Inject valid_time as an auxiliary coordinate when requested and when valid_time is not a dimension
        if (
            self.profile.add_valid_time_coord
            and "valid_time" not in [d.name for d in self.dims]
            and "time.valid_datetime" not in self.tensor_coords
        ):
            time_dim_names = self.profile.dims.active_time_dim_names
            if time_dim_names:
                self.profile.aux_coords.setdefault("valid_time", ("time.valid_datetime", time_dim_names))

        self.collect_aux_coords()

        # build variable and global attributes
        xr_attrs = self.profile.attrs.builder.build(self.ds, var_builders, rename=True)

        xr_coords = self.coords()

        # read the hybrid level coefficients and the metadata used to find the surface pressure now, building
        # the variables may release the source fields
        hybrid_level_dims = collect_level_dims(
            var_builders, self.tensor_coords, self.profile.variable.rename, self.profile.surface_pressure
        )

        # build variables
        xr_vars = {
            self.profile.variable.rename(k): v.build(add_earthkit_attrs=self.profile.add_earthkit_attrs)
            for k, v in var_builders.items()
        }

        # build dataset
        dataset = xarray.Dataset(xr_vars, coords=xr_coords, attrs=xr_attrs)

        dataset = self.profile.rename_dataset_dims(dataset)

        # CF hybrid sigma-pressure coordinate, added with the final names
        dataset = add_hybrid_coordinates(dataset, hybrid_level_dims, self.profile)

        if "source" not in dataset.encoding:
            dataset.encoding["source"] = None

        return dataset

    @abstractmethod
    def build_values(self, *args, **kwargs):
        pass

    def pre_build_variables(self):
        """Generate a builder for each variable."""
        builders = {}

        if self.profile.variable.is_mono:
            name = self.profile.variable.name
            builders[name] = self.pre_build_variable(self.ds, self.dims, name)
        else:
            groups = self.ds.group(self.profile.variable.key, self.profile.variable.variables)

            # we assume each variable forms a full cube
            for name in groups:
                ds_var = groups[name]
                builders[name] = self.pre_build_variable(ds_var, self.dims, name)

        return builders

    def pre_build_variable(self, ds_var, dims, name):
        tensor_dims, tensor_coords, dims_as_attrs_map = self.prepare_tensor(ds_var, dims, name)

        tensor_dim_keys = [d.key for d in tensor_dims]

        if self.profile.allow_holes:
            tensor_coords = {k: v for k, v in self.raw_global_tensor_coords.items() if k in tensor_dim_keys}

        # LOG.debug(f"{tensor_dims=} {tensor_coords=} {dims_as_attrs_map=}")
        # LOG.debug(f"{tensor_dim_keys=}")

        tensor = ds_var.to_tensor(
            *tensor_dim_keys,
            sort=False,
            progress_bar=False,
            user_dims_and_coords=tensor_coords,
            field_dims_and_coords=(self.grid.dims, self.grid.coords),
            flatten_values=self.flatten_values,
            allow_holes=self.profile.allow_holes,
        )

        var_dims = []
        for d in tensor_dims:
            # Create coord for each dimension
            # Dimensions like "level_per_type" are templates and will be
            # added as multiple concrete dimensions to the dataset
            k, c = d.as_coord(tensor.user_coords[d.key], tensor.source)
            if k not in self.tensor_coords:
                assert not self.profile.allow_holes, (
                    f"allow_holes=True: the dimension {k} not found among dimensions "
                    f"of the global tensor: {list(self.tensor_coords)}"
                )
                self.tensor_coords[k] = c
            var_dims.append(k)
        var_dims.extend(tensor.field_dims)

        data_maker = self.build_values
        remapping = self.profile.remapping.build()

        var_builder = VariableBuilder(
            name,
            var_dims,
            data_maker,
            tensor,
            remapping,
            dims_as_attrs_map=dims_as_attrs_map,
            fixed_local_attrs=self.fixed_local_attrs,
        )

        return var_builder

    @staticmethod
    def fields_for_vertical_dims(ds):
        """Return the fields of ``ds`` that can define the values of the vertical dimensions.

        lnsp is a surface variable, so its fields are left out. When there are no lnsp fields
        ``ds`` itself is returned.
        """
        idx = [i for i, f in enumerate(ds) if not is_lnsp(f.get)]
        if len(idx) == len(ds):
            return ds

        from .fieldlist import XArrayInputFieldList

        return XArrayInputFieldList(ds[idx], remapping=ds.remapping)

    def prepare_tensor(self, ds, dims, name, vertical_ds=None):
        """Select the dimensions and the coordinates of the tensor of a variable.

        When ``name`` is "<ALL VARIABLES>", ``ds`` contains the fields of all the variables, and
        the fields in ``vertical_ds`` (default: ``ds``) are used for the values of the vertical
        dimensions. Otherwise, a variable only made of lnsp fields does not have vertical dimensions.
        """
        tensor_dims = []
        tensor_coords = {}
        tensor_extra_attrs = {}

        # LOG.debug(f"{name=} {dims=}")

        # lnsp is a surface variable: whatever the settings are, it has no level, level type, level per type
        # or level and type dimension
        if name != "<ALL VARIABLES>" and all(is_lnsp(f.get) for f in ds):
            dims = [d for d in dims if not isinstance(d, VERTICAL_DIMS)]

        vals = ds.unique_values([d.key for d in dims])

        if vertical_ds is not None and vertical_ds is not ds:
            vertical_keys = [d.key for d in dims if isinstance(d, VERTICAL_DIMS)]
            if len(vertical_ds) > 0:
                vals.update(vertical_ds.unique_values(vertical_keys))
            else:
                vals.update({k: () for k in vertical_keys})

        # LOG.debug(f"unique_values={vals}")
        # LOG.debug(f"ensure_dims={self.profile.dims.ensure_dims}")
        # LOG.debug(f"dims_as_attrs={self.profile.dims.dims_as_attrs}")

        for d in dims:
            num = len(vals[d.key])
            # LOG.debug(f"  {d.key=} {vals[d.key]}")
            if num == 0:
                continue
                # if d.name not in self.profile.dims.ensure_dims:
                #     raise ValueError(f"Dimension {d} has no valid values for variable={name}")
            else:
                if num > 1 and d.enforce_unique and name != "<ALL VARIABLES>":
                    raise ValueError(
                        f"Dimension '{d.name}' of variable '{name}' cannot have multiple values={vals[d.key]}"
                    )
                if num == 1 and d.name in self.profile.dims.dims_as_attrs:
                    attr_val = vals[d.key][0]
                    k = d.dim_key(ds)
                    # mimics the behaviour of DimHandler.rename_dataset_dims
                    attr_key = d.get_simple_name() if k == d.key else k

                    tensor_extra_attrs[attr_key] = attr_val
                if (
                    d.name in self.profile.dims.ensure_dims
                    or d.get_simple_name() in self.profile.dims.ensure_dims
                    or num > 1
                    or (not self.profile.dims.squeeze and d.name not in self.profile.dims.dims_as_attrs)
                ):
                    tensor_dims.append(d)
                    tensor_coords[d.key] = vals[d.key]

                    if not self.profile.allow_holes:
                        # check if the dims/coords are consistent with the tensors of
                        # the previous variables
                        self.check_tensor_coords(name, d.key, tensor_coords)

        # TODO:  check if fieldlist forms a full hypercube with respect to the the dims/coordinates
        return tensor_dims, tensor_coords, tensor_extra_attrs

    def check_tensor_coords(self, var_name, coord_name, tensor_coords):
        from .check import check_coords

        check_coords(var_name, coord_name, tensor_coords, self.tensor_coords)


class TensorBackendDataBuilder(BackendDataBuilder):
    """Build a dataset using memory backend.

    Each variable contain a TensorBackendArray object that loads the data on demand from
    the GRIB using the associated TensorFieldList. This solution can work bot for GRIB data
    stored in memory or on disk.
    """

    def build_values(self, tensor, var_dims, name):
        """Generate the data object stored in the xarray variable."""
        # There is no need for the extra structures in the wrapped source in the
        # tensor any longer. It is replaced by the original unwrapped fieldlist.
        tensor.source = tensor.source.unwrap()

        backend_array = TensorBackendArray(
            tensor,
            var_dims,
            tensor.full_shape,
            self.array_namespace,
            self.dtype,
            name,
        )

        data = indexing.LazilyIndexedArray(backend_array)
        return data


class MemoryBackendDataBuilder(BackendDataBuilder):
    """Build a dataset using memory backend.

    Each variable contain data values in memory copied from the input fields. As soon as a
    field's values are copied, the field is immediately released and its memory is freed if the
    field supports this operation. Fields released in this way are not available for further access.
    """

    def build_values(self, tensor, var_dims, name):
        """Generate the data object stored in the xarray variable."""
        # At this point all the fields must be a ReleasableField.
        # We mark the fields so that their data will be released on the next
        # values access.
        if self.profile.release_source:
            for f in tensor.source:
                f.keep = False

        return tensor.to_array(dtype=self.dtype, array_namespace=self.array_namespace)


class DatasetBuilder:
    def __init__(
        self,
        ds,
        profile,
        backend_kwargs=None,
    ):
        self.ds = ds
        backend_kwargs = ensure_dict(backend_kwargs)
        assert "profile" not in backend_kwargs

        if isinstance(profile, Profile):
            self.profile = profile
        else:
            self.profile = Profile.make(profile, **backend_kwargs)

        backend_kwargs = ensure_dict(backend_kwargs)
        self.profile_kwargs = dict(**backend_kwargs)

        # LOG.debug(f"{self.profile.name=}")
        # LOG.debug(f"{backend_kwargs=}")
        if self.profile.lazy_load:
            self.builder = TensorBackendDataBuilder
        else:
            self.builder = MemoryBackendDataBuilder

        self.split_dims = self.profile.dims.split_dims
        self.direct_backend = self.profile.direct_backend

        self.grids = {}

    def parse(self, ds, profile=None, full=False):
        assert not hasattr(ds, "_ek_builder")
        from .fieldlist import XArrayInputFieldList

        if profile is None:
            profile = self.profile.copy()

        remapping = profile.remapping.build()

        # LOG.debug(f"{remapping=}")
        # LOG.debug(f"{profile.remapping=}")
        LOG.debug(f"{profile.index_keys=}")

        # create a new fieldlist for optimised access to unique values
        ds_xr = XArrayInputFieldList(
            ds,
            keys=profile.index_keys,
            remapping=remapping,
        )
        # LOG.debug(f"{ds.db=}")

        # check grid consistency across fields
        ds_xr.geography.unique_grid_id()

        # LOG.debug(f"before update: {profile.dim_keys=}")
        profile.update(ds_xr)
        # LOG.debug(f"after update: {profile.dim_keys=}")

        # LOG.debug(f"{profile.sort_keys=}")
        # the data is only sorted once
        if not self.profile.allow_holes:
            ds_xr = ds_xr.order_by(profile.sort_keys)
        else:
            # mimic the behaviour of XArrayInputFieldList.order_by without applying the actual sorting
            while isinstance(ds_xr.ds, XArrayInputFieldList):
                ds_xr = ds_xr.ds
            ds_xr = XArrayInputFieldList(ds_xr.ds, db=ds_xr.db, remapping=remapping)

        if not profile.lazy_load and profile.release_source:
            ds_xr.make_releasable()

        return ds_xr, profile

    def grid(self, ds):
        grids = ds.index("geography.unique_grid_id")

        if not grids:
            grid = "_custom_" + str(id(ds))
        else:
            # if len(grids) != 1:
            #     raise ValueError(f"Expected one grid, got {len(grids)}")
            grid = grids[0]

        key = (grid, self.profile.flatten_values)

        if key not in self.grids:
            from .grid import TensorGrid

            self.grids[key] = TensorGrid(ds[0], self.profile.flatten_values)
        return self.grids[key]


class SingleDatasetBuilder(DatasetBuilder):
    def __init__(self, *args, from_xr=False, **kwargs):
        super().__init__(*args, **kwargs)

        if self.split_dims:
            raise ValueError("SingleDatasetBuilder does not support splitting")

        if from_xr and self.direct_backend:
            raise ValueError("SingleDatasetBuilder does not support direct_backend=True when invoked from xarray")

    def build(self):
        ds_sorted, _ = self.parse(self.ds, self.profile)
        dims = self.profile.dims.to_list()
        LOG.debug(f"{dims=}")
        builder = self.builder(
            ds_sorted,
            self.profile,
            dims,
            grid=self.grid(ds_sorted),
        )
        r = builder.build()
        return r


class SplitDatasetBuilder(DatasetBuilder):
    def __init__(self, *args, backend_kwargs=None, other_kwargs=None):
        """
        split_dims: str, or iterable of str, None
            Dimension or list of dimensions to use for splitting the data into multiple hypercubes.
            Default is None.
        """
        super().__init__(*args, backend_kwargs=backend_kwargs)

        if not self.direct_backend:
            self.xr_open_dataset_kwargs = ensure_dict(other_kwargs)
            backend_kwargs = {}
            backend_kwargs["profile"] = self.profile
            self.xr_open_dataset_kwargs["backend_kwargs"] = backend_kwargs

        if not self.split_dims:
            raise ValueError("SplitDatasetBuilder requires split_dims")

    def prepare(self, keys):
        from .fieldlist import XArrayInputFieldList

        remapping = self.profile.remapping.build()

        # LOG.debug(f"split_dims={self.split_dims}")
        ds_xr = XArrayInputFieldList(self.ds, keys=self.profile.index_keys, remapping=remapping)

        vals = ds_xr.unique_values(keys)
        LOG.debug(f"{keys=}, {vals=}")

        return ds_xr, vals

    def split(self):
        ds_xr, dims = self.prepare(self.split_dims)

        for x in itertools.product(*dims.values()):
            y = dict(zip(dims.keys(), x))
            ds_sel = ds_xr.sel(y)
            if len(ds_sel) == 0:
                continue
            ds_sort, profile = self.parse(ds_sel, None)
            if len(ds_sort) == 0:
                raise ValueError(f"No field found for selection={y}")
            yield ds_sort, profile, y

    def build(self):
        datasets = []
        split_coords_list = []
        for ds, profile, split_coords in self.split():
            dims = profile.dims.to_list()
            split_coords_list.append(dict(split_coords))
            LOG.debug(f"splitting {dims=} type of s_ds={type(ds)} {split_coords=}")
            split_coords.pop(profile.variable.key, None)
            builder = self.builder(ds, profile, dims, grid=self.grid(ds), fixed_local_attrs=split_coords)

            ds._ek_builder = builder
            if self.direct_backend:
                datasets.append(builder.build())
            else:
                ds._ek_builder = builder
                datasets.append(xarray.open_dataset(ds, **self.xr_open_dataset_kwargs))
                ds._ek_builder = None

        return datasets, split_coords_list


def from_earthkit(ds, backend_kwargs=None, other_kwargs=None):
    """Create an xarray dataset from an earthkit fieldlist.

    Parameters
    ----------
    ds: FieldList
        The input fieldlist.
    backend_kwargs: dict, optional
        Backend kwargs that can be passed to
        :py:meth:`xarray.open_dataset` as "backend_kwargs".
    other_kwargs: dict, optional
        Additional kwargs passed to :py:meth:`xarray.open_dataset`. Cannot contain
        any of the keys in ``backend_kwargs``.
    """
    backend_kwargs = ensure_dict(backend_kwargs)
    other_kwargs = ensure_dict(other_kwargs)

    # certain kwargs are both backend_kwargs and other_kwargs. We need all of
    # these for the profile
    profile_kwargs = dict(**backend_kwargs)
    for k in BACKEND_AND_XR_OPEN_DS_KWARGS:
        if k in other_kwargs:
            profile_kwargs[k] = other_kwargs[k]

    # to create the profile we need all the possible backend_kwargs (bar profile)
    profile = profile_kwargs.pop("profile", Profile.DEFAULT_PROFILE_NAME)
    profile = Profile.make(profile, **profile_kwargs)

    # the backend builder is directly called bypassing xarray.open_dataset
    if profile.direct_backend:
        if not profile.dims.split_dims:
            return SingleDatasetBuilder(ds, profile).build()
        else:
            return SplitDatasetBuilder(ds, profile).build()
    # xarray.open_dataset is called
    else:
        # LOG.debug(f"from_earthkit {backend_kwargs=} {profile_kwargs=}")
        assert other_kwargs["engine"] == "earthkit"
        if not profile.dims.split_dims:
            backend_kwargs["profile"] = profile
            # certain kwargs are not allowed in xarray.open_dataset
            for k in NON_XR_OPEN_DS_KWARGS:
                backend_kwargs.pop(k, None)
            return xarray.open_dataset(ds, backend_kwargs=backend_kwargs, **other_kwargs)
        else:
            return SplitDatasetBuilder(ds, profile, other_kwargs=other_kwargs).build()
