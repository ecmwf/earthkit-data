# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import os
import threading
from abc import ABCMeta, abstractmethod

from earthkit.utils.decorators import thread_safe_cached_property

from earthkit.data.core.order import Patch
from earthkit.data.utils import ensure_dict, ensure_iterable

from .level import override_lnsp_vertical

LOG = logging.getLogger(__name__)


GEO_KEYS = ["geography.unique_grid_id"]
MANDATORY_KEYS = GEO_KEYS
IGNORE_ATTRS = ["geography.unique_grid_id"]


class LnspSurfacePatch(Patch):
    """Remapping that makes an lnsp field a surface field (no level) for the xarray engine.

    The override of the vertical metadata of lnsp is the innermost one: it is applied to the field
    getter before the user remapping and patches, so they can use it (e.g. in a remapping that
    combines the level and the level type).

    Parameters
    ----------
    remapping: :class:`Remapping` or :class:`Patch`
        The remapping built from the user remapping and patches.
    """

    def __init__(self, remapping):
        super().__init__(remapping, None, None)

    def __call__(self, func):
        return self.proc(override_lnsp_vertical(func))

    def __bool__(self):
        # sel() and order_by() only apply a remapping when it is truthy, which for a Patch would
        # depend on the content of the inner remapping, which can be empty
        return True

    @property
    def _remapping(self):
        # the user patches (a Patch) wrap the user remapping (a Remapping), which has the key definitions
        remapping = self.proc
        while isinstance(remapping, Patch):
            remapping = remapping.proc
        return remapping

    @property
    def lists(self):
        return self._remapping.lists

    def components(self, name):
        return self._remapping.components(name)

    def as_dict(self):
        return self.proc.as_dict()


class RemappingBuilder:
    def __init__(self, remappings, patch=None):
        self.remappings = dict(**ensure_dict(remappings))
        self.patch = dict(**ensure_dict(patch))

    def build(self):
        from earthkit.data.core.order import build_remapping

        return LnspSurfacePatch(build_remapping(self.remappings, patch=self.patch))

    def add(self, remapping, patch=None):
        self.remappings.update(remapping)
        if patch is not None:
            self.patch.update(patch)


class AuxCoords(dict):
    """Auxiliary coordinates mapping each coordinate label to a (key, dims) pair."""

    def __init__(self, aux_coords):
        super().__init__()
        for coord_label, key_dims in ensure_dict(aux_coords).items():
            try:
                key, dims = key_dims
                dims = ensure_iterable(dims)
            except Exception:
                raise ValueError(
                    f"Auxiliary coordinate {coord_label} has invalid specification: got {key_dims} "
                    f"while a tuple (<key>, <dim(s)>) is expected"
                )
            self[coord_label] = (key, dims)


# the kinds of surface pressure variable that can be used for the "ps" term of the hybrid vertical coordinate
SURFACE_PRESSURE_KINDS = ("lnsp", "sp")


def normalise_surface_pressure(value):
    """Validate the ``surface_pressure`` option and convert it into an ordered list.

    Parameters
    ----------
    value: dict or object with a False truth value
        A dict with the optional keys "lnsp" and "sp". Each value is a non-empty dict
        (a conjunction of ``metadata key -> value`` conditions) or a non-empty list of
        such dicts (alternatives). Any other value ``v`` with ``bool(v)`` False (e.g.
        ``False``, ``{}`` or ``[]``) means that the surface pressure is not searched for.
        ``value`` is not modified.

    Returns
    -------
    list of tuple
        One ``(kind, conditions)`` tuple for each key in ``value``, in the order of the keys,
        where ``conditions`` is the list of the condition dicts in the order given by the user.
        The list is empty when the search is disabled. The result does not share any mutable
        object with ``value``.

    Raises
    ------
    ValueError
        When ``value`` is not valid.
    """
    import copy

    if not value:
        return []

    if not isinstance(value, dict):
        raise ValueError(
            "Invalid surface_pressure: expected a dict with the optional keys 'lnsp' and 'sp', or a value "
            f"such as False, {{}} or [] to disable it, got {value!r}"
        )

    result = []
    for kind, conditions in value.items():
        if kind not in SURFACE_PRESSURE_KINDS:
            raise ValueError(
                f"Invalid surface_pressure: unknown key {kind!r}, the only keys allowed are "
                f"{', '.join(repr(x) for x in SURFACE_PRESSURE_KINDS)}"
            )

        if isinstance(conditions, dict):
            conditions = [conditions]
        elif not isinstance(conditions, list):
            raise ValueError(
                f"Invalid surface_pressure[{kind!r}]: expected a dict or a list of dicts, got {conditions!r}"
            )

        if not conditions:
            raise ValueError(f"Invalid surface_pressure[{kind!r}]: the list of conditions must not be empty")

        items = []
        for condition in conditions:
            if not isinstance(condition, dict):
                raise ValueError(
                    f"Invalid surface_pressure[{kind!r}]: every condition must be a dict mapping "
                    f"metadata keys to values, got {condition!r}"
                )
            if not condition:
                raise ValueError(f"Invalid surface_pressure[{kind!r}]: a condition must not be an empty dict")
            for key in condition:
                if not isinstance(key, str):
                    raise ValueError(
                        f"Invalid surface_pressure[{kind!r}]: the keys of a condition must be str "
                        f"(metadata keys), got {key!r}"
                    )
            items.append(copy.deepcopy(condition))

        result.append((kind, items))

    return result


class ProfileConf:
    def __init__(self):
        self._conf = {}
        self._lock = threading.Lock()

    def get(self, name):
        if name not in self._conf:
            self._load(name)
        return self._conf[name]

    def _load(self, name):
        with self._lock:
            if name not in self._conf and name != "defaults":
                here = os.path.dirname(__file__)
                path = os.path.join(here, "profiles", f"{name}.yaml")
                if os.path.exists(path):
                    import yaml

                    try:
                        with open(path, "r") as f:
                            self._conf[name] = yaml.safe_load(f)
                    except Exception as e:
                        LOG.exception(f"Failed read profile conf {name} from {path}. {e}")
                        raise
                else:
                    raise ValueError(f"Profile {name} not found! path={path}")

    @thread_safe_cached_property
    def defaults(self):
        here = os.path.dirname(__file__)
        path = os.path.join(here, "profiles", "defaults.yaml")
        if os.path.exists(path):
            import yaml

            try:
                with open(path, "r") as f:
                    return yaml.safe_load(f)
            except Exception as e:
                LOG.exception(f"Failed read profile defaults file {path}. {e}")
                raise
        else:
            raise ValueError(f"Profile defaults not found! path={path}")


PROFILE_CONF = ProfileConf()


class ProfileVariable(metaclass=ABCMeta):
    key = None

    @property
    @abstractmethod
    def is_mono(self):
        pass

    @abstractmethod
    def update(self, ds):
        """
        Parameters
        ----------
        ds: fieldlist
            FieldList object with cached metadata
        """
        pass

    @abstractmethod
    def check(self, profile):
        """
        Check the variable against the profile.
        This is called after the variable has been updated.
        """
        pass


class KeyVariable(ProfileVariable):
    def __init__(self, key, drop, rename_map):
        self.key = key
        self.drop = drop
        self.rename_map = rename_map
        self.variables = []

    @property
    def is_mono(self):
        return False

    def rename(self, v):
        """
        Rename the variable using the rename map.
        If the variable is not in the rename map, return the original name.
        """
        return self.rename_map.get(v, v)

    def update(self, ds):
        """
        Parameters
        ----------
        ds: fieldlist
            FieldList object with cached metadata
        """
        self.variables = ds.index(self.key)

        if self.drop:
            self.variables = [v for v in self.variables if v not in self.drop]

        if not self.variables:
            raise ValueError(f"No metadata values found for variable key {self.key}")

    def check(self, profile):
        assert self.key not in profile.dim_keys
        assert self.key is not None
        assert self.variables
        assert self.key not in profile.dim_keys


class MonoVariable(ProfileVariable):
    def __init__(self, name=None):
        self.name = name or "data"

    @property
    def is_mono(self):
        return True

    def rename(self, v):
        """
        Rename the variable using the rename map.
        If the variable is not in the rename map, return the original name.
        """
        return v

    def update(self, ds):
        """
        Parameters
        ----------
        ds: fieldlist
            FieldList object with cached metadata
        """
        # MonoVariable does not have a key, so no update needed
        pass

    def check(self, profile):
        pass


class Profile:
    USER_ONLY_OPTIONS = ["remapping", "patch", "fill_metadata", "aux_coords"]
    # Options with a dict default for which a user value replaces the default as a whole (it is
    # neither merged with it nor required to be a dict). Their values are validated in __init__.
    REPLACE_OPTIONS = ["surface_pressure"]
    DEFAULT_PROFILE_NAME = "earthkit"

    def __init__(
        self,
        name=None,
        **kwargs,
    ):
        from .attrs import Attrs
        from .dim import DimHandler

        self._kwargs = dict(**kwargs)
        self.name = name
        self.index_keys = []

        patch = dict()

        # default
        fill_md = kwargs.pop("fill_metadata", None)
        if fill_md:
            if not isinstance(fill_md, dict):
                raise ValueError("fill_metadata must be a dict!")
            for k, v in fill_md.items():
                if isinstance(v, (str, int, float, bool)):
                    patch[k] = lambda x: x if x is not None else v
                elif isinstance(v, dict) or callable(v):
                    patch[k] = v

        self.remapping = RemappingBuilder(kwargs.pop("remapping", None), patch)
        self.aux_coords = AuxCoords(kwargs.pop("aux_coords", None))

        # surface pressure for the "ps" term of the hybrid vertical coordinate: an ordered list of
        # (kind, [condition dicts]) tuples, empty when the search is disabled
        self.surface_pressure = normalise_surface_pressure(kwargs.pop("surface_pressure"))

        # variables
        mono_variable = kwargs.pop("mono_variable")
        variable_key = kwargs.pop("variable_key")
        drop_variables = kwargs.pop("drop_variables")
        rename_variables_map = kwargs.pop("rename_variables")
        if mono_variable:
            mono_variable_name = None
            if isinstance(mono_variable, str):
                mono_variable_name = mono_variable
            self.variable = MonoVariable(name=mono_variable_name)
        else:
            if variable_key:
                self.variable = KeyVariable(variable_key, drop_variables, rename_variables_map)
                self.add_keys([self.variable.key])
            else:
                raise ValueError("variable_key must be a non-empty str!")

        # dims
        self.dims = DimHandler(
            self,
            kwargs.pop("extra_dims"),
            kwargs.pop("drop_dims"),
            kwargs.pop("ensure_dims"),
            kwargs.pop("fixed_dims"),
            kwargs.pop("split_dims"),
            kwargs.pop("rename_dims"),
            kwargs.pop("dim_roles"),
            kwargs.pop("dim_name_from_role_name"),
            kwargs.pop("dims_as_attrs"),
            kwargs.pop("time_dims"),
            kwargs.pop("level_dim_mode"),
            kwargs.pop("squeeze"),
        )

        # coordinates
        self.add_valid_time_coord = kwargs.pop("add_valid_time_coord")
        self.add_geo_coords = kwargs.pop("add_geo_coords")

        # attributes
        self.attrs = Attrs(
            self,
            kwargs.pop("attrs_mode"),
            kwargs.pop("attrs"),
            kwargs.pop("variable_attrs"),
            kwargs.pop("global_attrs"),
            kwargs.pop("coord_attrs"),
            kwargs.pop("rename_attrs"),
        )

        self.add_earthkit_attrs = kwargs.pop("add_earthkit_attrs")

        # generic
        self.decode_times = kwargs.pop("decode_times")
        self.decode_timedelta = kwargs.pop("decode_timedelta")
        self.lazy_load = kwargs.pop("lazy_load")
        self.release_source = kwargs.pop("release_source")
        self.direct_backend = kwargs.pop("direct_backend")
        self.strict = kwargs.pop("strict")
        self.errors = kwargs.pop("errors")
        self.allow_holes = kwargs.pop("allow_holes")

        # values
        self.flatten_values = kwargs.pop("flatten_values")
        self.dtype = kwargs.pop("dtype")
        self.array_namespace = kwargs.pop("array_namespace")

        if "array_module" in kwargs:
            raise ValueError(
                "'array_module' is deprecated. Use 'array_namespace' instead. "
                "If you are using 'array_module', please update your code to use 'array_namespace'."
            )

        if "array_backend" in kwargs:
            raise ValueError(
                "'array_backend' is deprecated. Use 'array_namespace' instead. "
                "If you are using 'array_backend', please update your code to use 'array_namespace'."
            )

        # if self.array_backend == "numpy":
        #     import numpy as np

        #     self.array_module = np

        if kwargs:
            raise ValueError(f"Unsupported options: {kwargs}")

        self.add_keys(ensure_iterable(MANDATORY_KEYS))

        self.prepend_keys(self.dims.split_dims)

        # print("INIT variable key", self.variable_key)
        # print("INIT index_keys", self.index_keys)
        # print("INIT dim_keys", self.dim_keys)

    @staticmethod
    def make(name_or_def, *args, force=False, **kwargs):
        # print("name_or_def", name_or_def)

        if isinstance(name_or_def, Profile):
            if force:
                return name_or_def.copy()
            else:
                return name_or_def

        if name_or_def is None:
            name_or_def = {}

        if isinstance(name_or_def, str):
            conf = PROFILE_CONF.get(name_or_def)
            name = name_or_def
        elif isinstance(name_or_def, dict):
            conf = name_or_def
            name = ""
        else:
            raise ValueError(f"Unsupported type for name_or_def: {type(name_or_def)}")

        return Profile.from_conf(name, conf, *args, **kwargs)

    @classmethod
    def from_conf(cls, name, conf, *args, **kwargs):
        import copy

        kwargs = copy.deepcopy(kwargs)
        opt = copy.deepcopy(PROFILE_CONF.defaults)
        conf = copy.deepcopy(conf)

        def _deprec_array_module(data):
            """Deprecated: use 'array_namespace' instead."""
            if "array_module" in data:
                import warnings

                warnings.warn("'array_module' is deprecated. Use 'array_namespace' instead", DeprecationWarning)
                array_module = kwargs.pop("array_module")
                if data.get("array_namespace", None) is None:
                    data["array_namespace"] = array_module

        def _deprec_array_backend(data):
            """Deprecated: use 'array_namespace' instead."""
            if "array_backend" in data:
                import warnings

                warnings.warn("'array_backend' is deprecated. Use 'array_namespace' instead", DeprecationWarning)
                array_backend = kwargs.pop("array_backend")
                if data.get("array_namespace", None) is None:
                    data["array_namespace"] = array_backend

        _deprec_array_module(kwargs)
        _deprec_array_backend(kwargs)

        for d in [conf, kwargs]:
            for k, v in d.items():
                if k in PROFILE_CONF.defaults and v is not None:
                    if k in cls.REPLACE_OPTIONS:
                        opt[k] = v
                    elif isinstance(PROFILE_CONF.defaults[k], dict):
                        if not isinstance(v, dict):
                            raise ValueError(f"Expected dict for key {k} in profile {name}")
                        if "__overwrite__" in v:
                            v.pop("__overwrite__")
                            opt[k] = v
                        else:
                            opt[k].update(v)
                    elif isinstance(PROFILE_CONF.defaults[k], list):
                        opt[k] = ensure_iterable(v)
                    else:
                        opt[k] = v
                elif k not in PROFILE_CONF.defaults:
                    if k in cls.USER_ONLY_OPTIONS:
                        opt[k] = v
                    else:
                        raise ValueError(f"Unknown key {k} in profile {name}")

        def _check_type(k, v, t):
            if isinstance(PROFILE_CONF.defaults[k], t):
                if not isinstance(v, t):
                    raise ValueError(f"Expected {t.__name__} for key {k} in profile {name}")
                return True

        for k, v in opt.items():
            if k in PROFILE_CONF.defaults and k not in cls.REPLACE_OPTIONS:
                any(_check_type(k, v, t) for t in [dict, list, bool])

        if opt["decode_timedelta"] is None:
            opt["decode_timedelta"] = opt["decode_times"]

        return cls(*args, name=name, **opt)

    @classmethod
    def to_docs(cls, name):
        """Used to generate documentation."""
        import copy

        if name is None:
            conf = {}
        else:
            conf = PROFILE_CONF.get(name)

        opt = copy.deepcopy(PROFILE_CONF.defaults)
        conf = copy.deepcopy(conf)

        for k, v in conf.items():
            if k in PROFILE_CONF.defaults and v is not None:
                if k in cls.REPLACE_OPTIONS:
                    opt[k] = v
                elif isinstance(PROFILE_CONF.defaults[k], dict):
                    if not isinstance(v, dict):
                        raise ValueError(f"Expected dict for key {k} in profile {name}")
                    if "__overwrite__" in v:
                        v.pop("__overwrite__")
                        opt[k] = v
                    else:
                        opt[k].update(v)
                elif isinstance(PROFILE_CONF.defaults[k], list):
                    opt[k] = ensure_iterable(v)
                else:
                    opt[k] = v
            elif k not in PROFILE_CONF.defaults:
                if k in cls.USER_ONLY_OPTIONS:
                    opt[k] = v
                else:
                    raise ValueError(f"Unknown key {k} in profile {name}")

        return opt

    def copy(self):
        return Profile(name=self.name, **self._kwargs)

    @property
    def dim_keys(self):
        return self.dims.active_dim_keys

    def add_keys(self, keys):
        self.index_keys += [key for key in keys if key not in self.index_keys]

    def prepend_keys(self, keys):
        if keys:
            self.index_keys = keys + [k for k in self.index_keys if k not in keys]

    # def update_variables(self, ds):
    #     if not self.mono:
    #         self.variables = ds.index(self.variable_key)

    #         if self.drop_variables:
    #             self.variables = [v for v in self.variables if v not in self.drop_variables]

    #         if not self.variables:
    #             raise ValueError(f"No metadata values found for variable key {self.variable_key}")

    def update(self, ds):
        """
        Parameters
        ----------
        ds: fieldlist
            FieldList object with cached metadata
        attributes: dict
            Index keys which has a single (valid) value
        """
        self.variable.update(ds)
        self.dims.update(ds)
        self.variable.check(self)

        # if not self.mono:
        #     self.variables = ds.index(self.variable_key)

        #     if self.drop_variables:
        #         self.variables = [v for v in self.variables if v not in self.drop_variables]

        #     if not self.variables:
        #         raise ValueError(f"No metadata values found for variable key {self.variable_key}")

        #     # variable_keys = VARIABLE_KEYS + [self.variable_key]
        #     # self.dims.remove(variable_keys, others=True)
        #     self.dims.update(ds)
        #     assert self.variable_key not in self.dim_keys

        #     assert self.variable_key is not None
        #     assert self.variables
        #     assert self.variable_key not in self.dim_keys
        # else:
        #     self.dims.update(ds)

        # print("UPDATE variable_key", self.variable_key)
        # print("UPDATE variables", self.variables)
        # print(" -> dim_keys", self.dim_keys)

    @property
    def sort_keys(self):
        if self.variable.key:
            keys = self.dims.split_dims + [self.variable.key]
        else:
            keys = self.dims.split_dims
        keys += [k for k in self.dim_keys if k not in keys]
        return keys

    def rename_dims_map(self):
        return self.dims.rename_dims_map

    # def rename_variable(self, v):
    #     return self.variable.rename_map.get(v, v)

    def rename_dataset_dims(self, dataset):
        return self.dims.rename_dataset_dims(dataset)
