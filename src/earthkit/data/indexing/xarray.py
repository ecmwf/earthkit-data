# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import copy
import logging

from earthkit.data.utils import ensure_dict
from earthkit.data.utils.kwargs import Kwargs

LOG = logging.getLogger(__name__)


class XarrayMixIn:
    @staticmethod
    def _kwargs_for_xarray():
        import inspect

        import xarray as xr

        r = inspect.signature(xr.open_dataset)
        v = []
        for p in r.parameters.values():
            if p.kind == p.KEYWORD_ONLY and p.name != "engine":
                v.append(p.name)
        return v

    def _xarray_open_dataset_kwargs(self):
        return dict(
            cache=True,  # Set to false to prevent loading the whole dataset
            chunks=None,  # Set to 'auto' for lazy loading
        )

    def to_xarray(self, engine="earthkit", xarray_open_dataset_kwargs=None, **kwargs):
        """
        Convert the FieldList into an Xarray Dataset.

        Parameters
        ----------
        engine: str, optional
            The Xarray engine to use for generating the dataset. Default value is ``"earthkit"``.
            If set to ``cfgrib``, the :xref:`cfgrib` engine is used, which can only work with GRIB
            data. No other values are supported.
        split_dims: str, or iterable of str, None
            Dimension or list of dimensions to use for splitting the data into multiple hypercubes.
            Default is None. Only used when ``engine="earthkit"``. Please note that ``split_dims``
            is not a valid option when the Xarray is directly generated via
            :py:meth:`xarray.open_dataset`.
        xarray_open_dataset_kwargs: dict, optional
            Keyword arguments passed to :py:func:`xarray.open_dataset`. Either this or ``**kwargs`` can
            be used, but not both.
        **kwargs: dict, optional
            Any keyword arguments that can be passed to :py:func:`xarray.open_dataset`. Engine specific
            keywords are automatically grouped and passed as ``backend_kwargs``.  Either ``**kwargs``
            or ``xarray_open_dataset_kwargs`` can be used, but not both.

            When ``engine="earthkit"`` the following engine specific kwargs are supported:

            * profile: str, dict or None
                Provide custom default values for most of the kwargs. The default profile is "earthkit".
                An explicit dict can be used. None is equivalent to an empty dict. When a kwarg is specified it
                will update the corresponding profile value if it is a dict otherwise it will overwrite it. See:
                :ref:`xr_profile` for more information.
            * variable_key: str, None
                The metadata key which will be used to name the Xarray Dataset variables.
                Default is "parameter.variable" (which in the case of GRIB data is the same as
                "metadata.shortName" and "metadata.param").
                The same key cannot be used to define any dimension.
                Only enabled when ``mono_variable`` is False or None.
            * drop_variables: str, or iterable of str, None
                A variable or list of variables to drop from the dataset. Default is None. Only used when
                ``variable_key`` is enabled.
            * rename_variables: dict, None
                Mapping to rename variables. Default is None. Only used when ``variable_key`` is enabled.
            * mono_variable: bool, str, None
                If True or str, the dataset will contain a single variable called "data" (or the value
                of the ``mono_variable`` kwarg when it is a str). If False, the dataset will contain
                one variable for each distinct value of ``variable_key`` metadata key. The default value
                (None) expands to False unless the ``profile`` overwrites it.
            * extra_dims: str, or list of str, dict or tuple, or None
                Define additional dimensions on top of the predefined dimensions. Only enabled when no
                ``fixed_dims`` is specified. Default is None. It can be a single metadata key or a list. If a list,
                each item is either a metadata key, or a dict/tuple defining mapping between the dimension
                name and the metadata key. The whole option can be a dict. E.g.

                .. code-block:: python

                    # use GRIB key "expver" as a dimension
                    extra_dims = "metadata.expver"
                    # use keys "metadata.expver" and "metadata.steam" as a dimension
                    extra_dims = ["metadata.expver", "metadata.stream"]
                    # define dimensions "expver", "mars_stream" and "mars_type" from
                    # GRIB keys "expver", "stream" and "type"
                    extra_dims = [
                        "metadata.expver",
                        {"mars_stream": "metadata.stream"},
                        ("mars_type", "metadata.type"),
                    ]
                    extra_dims = [
                        {
                            "expver": "metadata.expver",
                            "mars_stream": "metadata.stream",
                            "mars_type": "metadata.type",
                        }
                    ]

            * drop_dims: str, or iterable of str, None
                Single or multiple dimensions to be ignored. Default is None.
                Default is None.
            * ensure_dims: str, or iterable of str, None
                Every item may be one of the following:

                - **Dimension name**:
                  A dimension that must always be preserved in the output, even when
                  ``squeeze=True`` and its size is 1, or when it appears in ``dims_as_attrs``.
                - **Metadata key**:
                  A key whose value defines an additional, non-squeezable dimension.
                  When a metadata key is listed here, it does *not* need to be repeated
                  in ``extra_dims``.

                Default is None.
            * fixed_dims: str, or iterable of str, None
                Define all the dimensions to be generated. When used no other dimensions will be created.
                Might be incompatible with other settings. Default is None. It can be a single item or a list.
                Each item is either a metadata key, or a dict/tuple defining mapping between the dimension
                name and the metadata key. The whole option can be a dict. E.g.:

                .. code-block:: python

                    # use key "time.step" as a dimension
                    fixed_dims = "time.step"
                    # use keys "time.step" and "vertical.level" as a dimension
                    extra_dims = ["time.step", "vertical.level"]
                    # define dimensions "step", level" and "level_type" from
                    # metadata keys "metadata.step", "metadata.levelist" and "metadata.levtype"
                    extra_dims = [
                        "metadata.step",
                        {"level": "metadata.levelist"},
                        ("level_type", "metadata.levtype"),
                    ]
                    extra_dims = [
                        {"step": "metadata.step", "level": "metadata.levelist", "level_type": "metadata.levtype"}
                    ]

            * dim_roles: dict, None
                Specify the "roles" used to form the predefined dimensions. The predefined dimensions are
                automatically generated when no ``fixed_dims`` specified and comprise the following
                (in a fixed order):

                - ensemble forecast member dimension
                - temporal dimensions (controlled by ``time_dims``)
                - vertical dimensions (controlled by ``level_dim_mode``)

                ``dim_roles`` is a mapping between the "roles" and the metadata keys representing the roles.
                The possible roles are as follows:

                - "member": metadata key interpreted as ensemble forecast members
                - "forecast_reference_time": metadata key interpreted as forecast reference time. Can be a single
                  metadata key, or a list/tuple of two metadata keys representing the date and time parts of the
                  forecast reference time. Alternatively, it can be a dict with "date" and "time" keys specifying
                  the corresponding metadata keys. Used when ``"forecast_reference_time"`` is in ``time_dims``.
                - "step": metadata key interpreted as forecast step
                - "valid_time": metadata key interpreted as valid time. Used when ``"valid_time"`` is in ``time_dims``
                  or ``add_valid_time_coord`` is True.
                - "date": metadata key interpreted as base date. Used when ``"date"`` is in ``time_dims``.
                - "time": metadata key interpreted as base time. Used when ``"time"`` is in ``time_dims``.
                - "level": metadata key interpreted as level
                - "level_type": metadata key interpreted as level type

                The default values are as follows:

                .. code-block:: python

                    {
                        "member": "ensemble.member",
                        "forecast_reference_time": "time.forecast_reference_time",
                        "step": "time.step",
                        "valid_time": "time.valid_datetime",
                        "date": "time.base_date",
                        "time": "time.base_time",
                        "level": "vertical.level",
                        "level_type": "vertical.level_type",
                    }

                ``dims_roles`` behaves differently to the other kwargs in the sense that
                it does not override but update the default values. So e.g. to change only "member" in
                the default it is enough to specify: "dim_roles={"member": "metadata.perturbationNumber"}.
            * dim_name_from_role_name: bool, None
                If True, the dimension names are formed from the role names. Otherwise, the
                dimension names are formed from the metadata keys specified in ``dim_roles``.
                Its default value (None) expands to True unless the ``profile`` overwrites it.
                Only used when no ``fixed_dims`` are specified. **New in version 0.15.0**.
            * rename_dims: dict, None
                Mapping to rename dimensions. Default is None.
            * dims_as_attrs: str, or iterable of str, None
                A dimension name or a list of dimension names that should be converted
                into variable attributes when they have only a single value for the
                corresponding variable.
                Note that such size-1 dimensions are still preserved if they are
                explicitly listed in ``ensure_dims``.
                The default is ``None``.
            * time_dims: str, list of str, or None
                Explicitly specify the time dimension(s) to construct, together with their order.
                Each element is a role name from ``dim_roles``. The default is
                ``["forecast_reference_time", "step"]``.
                Common configurations:

                - ``["forecast_reference_time", "step"]``: two dimensions for forecast reference
                  time and step (default)
                - ``["valid_time"]``: a single valid-time dimension
                - ``["date", "time", "step"]``: three separate raw dimensions
            * level_dim_mode: str, None
                Controls how predefined vertical dimensions are constructed.
                The default is ``"level"``.
                Valid values are:

                - ``"level"``:
                  Creates two separate dimensions, ``"level"`` and ``"level_type"``,
                  as defined by the corresponding roles in ``dim_roles``.
                - ``"level_per_type"``:
                  Uses a template dimension ``"<level_per_type>"`` that is expanded
                  into one or more vertical dimensions.
                  The dimension name is taken from the metadata key with the role
                  ``"level_type"`` (e.g. ``"pressure"``), and the coordinate
                  values come from the metadata key with the role ``"level"``
                  (e.g. ``[500, 700, 850, 1000]``).
                - ``"level_and_type"``:
                  Produces a single combined dimension, ``"level_and_type"``,
                  in which the level value and the level type are merged.
            * surface_pressure: dict, bool, None
                Define how the variable providing the surface pressure is found for the ``ps`` term of the
                formula of the CF hybrid sigma-pressure vertical coordinate. It is a dict with the optional
                keys ``"lnsp"`` (logarithm of the surface pressure) and ``"sp"`` (surface pressure). Each value
                is a dict or a list of dicts. A dict is a set of ``metadata key: value`` conditions that must
                all be met by the first field of a variable (AND). The items of a list are alternatives (OR),
                tried in the order they are listed. The keys are also tried in the order they are specified
                in the dict. The first matching variable is used.
                The default value (None) expands to the following unless the ``profile`` overwrites it:

                .. code-block:: python

                    {
                        "lnsp": [{"metadata.paramId": 152}, {"parameter.variable": "lnsp"}],
                        "sp": [
                            {"parameter.standard_name": "surface_air_pressure"},
                            {"metadata.paramId": 134},
                            {"parameter.variable": "sp"},
                        ],
                    }

                A value specified for ``surface_pressure`` replaces the default as a whole, it is not merged
                with it. E.g. ``{"sp": {"parameter.variable": "psurf"}}`` only looks for sp variables
                called "psurf". Any value that is False when converted to bool (``False``, ``{}`` or ``[]``)
                disables the search for the surface pressure.
            * squeeze: bool, None
                Remove dimensions which have only one valid value. Not applies to dimensions in
                ``ensure_dims``. Its default value (None) expands
                to True unless the ``profile`` overwrites it.
            * add_valid_time_coord: bool, None
                If True, add the `valid_time` coordinate containing np.datetime64 values to the
                dataset. Only takes effect when ``"valid_time"`` is not in ``time_dims``. Its default
                value (None) expands to False unless the ``profile`` overwrites it.
            * decode_times: bool, None
                If True, decode date and datetime coordinates into ``datetime64`` values.
                If False, leave the coordinates in their native type
                (e.g. ``int`` if the coordinates come from the GRIB key like "date" or "validityDate").
                The default value (None) expands to True unless the ``profile`` overwrites it.
            * decode_timedelta: bool, None
                If True, decode time-like or duration-like coordinates into ``timedelta64`` values.
                If False, leave the coordinates in their native type (e.g. ``int`` if the coordinates come
                from the GRIB key like "time", "validityTime", "step"); additionally, the duration-like
                coordinates (e.g. derived from the GRIB key like "step", "endStep", etc.)
                will have the attribute "units" appropriately set (to "minutes", "hours", etc.).
                If None (default), assume the same value of ``decode_times`` unless the ``profile``
                overwrites it.
            * aux_coords: dict, None
                Mapping from an auxiliary coordinate label to a tuple:
                ``(metadata_key: str, dataset_dimension(s): str or iterable of str)``. The default value is None.
            * add_geo_coords: bool, None
                Add geographic coordinates to the dataset when field values are represented by
                a single "values" dimension. Its default value (None) expands
                to True unless the ``profile`` overwrites it.
            * flatten_values: bool, None
                If True, flatten the values per field resulting in a single dimension called
                "values" representing a field. If False, the field shape is used to form
                the field dimensions. When the fields are defined on an unstructured grid (e.g.
                reduced Gaussian) or are spectral (e.g. spherical harmonics) this option is
                ignored and the field values are always represented by a single "values"
                dimension.  Its default value (None) expands
                to False unless the ``profile`` overwrites it.
            * attrs_mode: str, None
                Define how attributes are generated. Default is "fixed". The possible values are:

                - "fixed": Use the attributes defined in ``variable_attrs`` as variables
                  attributes and ``global_attrs`` as global attributes.
                - "unique": Use all the attributes defined in ``attrs``, ``variable_attrs``
                  and ``global_attrs``.  When an attribute from ``attrs`` has unique value for a dataset
                  it will be a global attribute, otherwise it will be a variable attribute.
                  However, this logic is only applied if a unique variable attribute can be
                  a global attribute according to the CF conventions Appendix A. (e.g. "units" cannot
                  be a global attribute). Additionally, keys in ``variable_attrs`` are always used as
                  variable attributes, while keys in ``global_attrs`` are always used as global attributes.
            * attrs: str, number, callable, dict or list of these, None
                Attribute or list of attributes. Only used when ``attrs_mode`` is ``unique``.
                Its default value (None) expands to [] unless the ``profile`` overwrites it.
                The following attributes are supported:

                - str: Name of the attribute used as a metadata key to generate the value of
                  the attribute. Can also be specified by prefixing with "key=" (e.g. "key=vertical.level").
                  When prefixed with "namespace=" it specifies a metadata namespace
                  (e.g. "namespace=parameter"), which will be added as a dict to the attribute.
                - callable: A callable that takes a Field object and returns a dict of attributes, e.g.:

                  .. code-block:: python

                    def rounded_wavelength(field):
                        wl = field.get("metadata.wavelength")
                        if wl is not None:
                            return {"wavelength": round(wl)}
                        else:
                            return {}

                - dict: A dictionary of attributes with the keys as the attribute names.
                  If the value is a callable it takes the attribute name and a Field object and
                  returns the value of the attribute, e.g.:

                  .. code-block:: python

                    def ensure_rounded(key, field):
                        val = field.get(key)
                        try:
                            return round(val)
                        except Exception:
                            return val

                  A str value prefixed with "key=" or "namespace=" is interpreted as explained above.
                  Any other values are used as the pre-defined value for the attribute.
            * variable_attrs: str, number, callable, dict or list of these, None
                Variable attribute or attributes. For the allowed values see ``attrs``. Its
                default value (None) expands to [] unless the ``profile`` overwrites it.
            * global_attrs: str, number, dict or list of these, None
                Global attribute or attributes. For the allowed values see ``attrs``. Its
                default value (None) expands to [] unless the ``profile`` overwrites it.
            * coord_attrs: dict, None
                To be documented. Default is None.
            * add_earthkit_attrs: bool, None
                If True, add earthkit specific attributes to the dataset. Its default value
                (None) expands to True unless the ``profile`` overwrites it.
            * rename_attrs: dict, None
                A dictionary of attribute to rename. Default is None.
            * fill_metadata: dict, None
                Define fill values to metadata keys. Default is None.
            * remapping: dict, None
                Define new metadata keys for indexing. Any key provided in ``remapping`` may be referenced
                when specifying options such as ``variable_key``, ``extra_dims``, ``ensure_dims``, ``aux_coords``
                and others. Default is None.
            * lazy_load: bool, None
                If True, the resulting Dataset will load data lazily from the
                underlying data source. If False, a Dataset holding all the data in memory
                and decoupled from the backend source will be created.
                Using ``lazy_load=False`` with ``release_source=True`` can provide optimised
                memory usage in certain cases. The default value of ``lazy_load`` (None)
                expands to True unless the ``profile`` overwrites it.
            * release_source: bool, None
                Only used when ``lazy_load=False``. If True, memory held in the input fields are
                released as soon as their values are copied into the resulting Dataset. This is
                done per field to avoid memory spikes. The release operation is currently
                only supported for GRIB fields stored entirely in memory, e.g. when read from a
                :ref:`stream <streams>`. When a field does not support the release operation, this
                option is ignored. Having run :obj:`to_xarray` the input data becomes unusable,
                so use this option carefully. The default value of ``release_source`` (None) expands
                to False unless the ``profile`` overwrites it.
            * allow_holes: bool, None
                If False, GRIB fields must form a full hypercube (without holes).
                If True, a dataset will be created from any GRIB fields and
                its coordinates will be a union of coordinates of the fields (outer join).
                Values corresponding to missing GRIB fields will be filled with NaN.
                The default value of ``allow_holes`` (None) expands to False unless the ``profile`` overwrites it.
            * strict: bool, None
                If True, perform stricter checks on hypercube consistency. Its default value (None) expands
                to False unless the ``profile`` overwrites it.
            * dtype: str, numpy.dtype or None
                Typecode or data-type of the array data.
            * array_backend: str, array namespace, None
                The array namespace to use for array operations. The default value (None) is
                expanded to "numpy". **Deprecated since version 0.19.0**. Please use
                ``array_namespace`` instead. In versions before 0.19.0 an :obj:`ArrayBackend` was also
                accepted here, which is no longer the case.
            * array_namespace: str, array namespace, None
                The array namespace to use for array operations. The default value (None) is
                expanded to "numpy". **New in version 0.19.0**.
            * direct_backend: bool, None
                If True, the backend is used directly bypassing :py:meth:`xarray.open_dataset`
                and ignoring all non-backend related kwargs. If False, the data is read via
                :py:meth:`xarray.open_dataset`. Its default value (None) expands
                to False unless the ``profile`` overwrites it.

            When ``engine="cfgrib"`` the following engine specific kwargs are supported:

            * ignore_keys: list, None
                It specifies the metadata keys that should be ignored when reading
                the GRIB messages in the backend. Please note that is not supported by :xref:`cfgrib`, but
                implemented in earthkit-data.
            * For the rest of the supported keyword arguments, please refer to the
              :xref:`cfgrib` documentation.


        Returns
        -------
        Xarray Dataset or tuple
            When ``split_dims`` is unset a Dataset is returned. When ``engine="earthkit"``
            and ``split_dims`` is set a tuple is returned. The first element of the tuple is the list
            of Datasets and the second element is the list of corresponding dictionaries with
            the spitting keys/values (one dictionary per Dataset).

        Notes
        -----
        The default values of ``xarray_open_dataset_kwargs`` or ``**kwargs`` passed
        to :py:func:`xarray.open_dataset` are as follows:

        - when ``engine="earthkit"``::

           {"cache": True, "chunks": None, "engine": "earthkit"}

        - when ``engine="cfgrib"``::

            {
                "backend_kwargs": {"errors": "raise", "ignore_keys": [], "squeeze": False},
                "cache": True,
                "chunks": None,
                "engine": "cfgrib"
            }

        Please note that settings ``errors="raise"`` and ``engine`` are always enforced
        and cannot be changed.


        Examples
        --------
        >>> import earthkit.data
        >>> fs = earthkit.data.from_source("sample", "pl.grib")
        >>> ds = fs.to_xarray(time_dims=["forecast_reference_time", "step"])
        >>> # also possible to use the xarray_open_dataset_kwargs
        >>> ds = fs.to_xarray(
        ...     xarray_open_dataset_kwargs={
        ...         "backend_kwargs": {"time_dims": ["forecast_reference_time", "step"]}
        ...     }
        ... )

        """
        engines = {"earthkit": self._to_xarray_earthkit, "cfgrib": self._to_xarray_cfgrib}
        if engine not in engines:
            raise ValueError(f"Unsupported engine: {engine}. Please use one of {list(engines.keys())}")

        user_xarray_open_dataset_kwargs = ensure_dict(xarray_open_dataset_kwargs)
        user_xarray_open_dataset_kwargs = copy.deepcopy(user_xarray_open_dataset_kwargs)
        if user_xarray_open_dataset_kwargs and kwargs:
            raise ValueError("Cannot specify extra keyword arguments when xarray_open_dataset_kwargs is set.")

        if not user_xarray_open_dataset_kwargs:
            user_xarray_open_dataset_kwargs = dict(**kwargs)

        backend_kwargs = user_xarray_open_dataset_kwargs.pop("backend_kwargs", {})
        xr_kwargs = self._kwargs_for_xarray()
        for key in list(user_xarray_open_dataset_kwargs.keys()):
            if key not in xr_kwargs:
                if key in backend_kwargs:
                    raise ValueError(f"Duplicate keyword argument={key}")
                backend_kwargs[key] = user_xarray_open_dataset_kwargs.pop(key)
        user_xarray_open_dataset_kwargs["backend_kwargs"] = backend_kwargs

        return engines[engine](user_xarray_open_dataset_kwargs)

    def _to_xarray_earthkit(self, user_kwargs):
        xarray_open_dataset_kwargs = {}

        for key in ["backend_kwargs"]:
            xarray_open_dataset_kwargs[key] = Kwargs(
                user=user_kwargs.pop(key, {}),
                default={"errors": "raise"},
                forced={},
                logging_owner="xarray_open_dataset_kwargs",
                logging_main_key=key,
            )

        # print(f"{xarray_open_dataset_kwargs=}")

        default = dict()
        default.update(self._xarray_open_dataset_kwargs())

        xarray_open_dataset_kwargs.update(
            Kwargs(
                user=user_kwargs,
                default=default,
                forced={
                    # "errors": "raise",
                    "engine": "earthkit",
                },
                logging_owner="xarray_open_dataset_kwargs",
                warn_non_default=False,
            )
        )

        # print(f"{kwargs=}")
        # print(f"{xarray_open_dataset_kwargs=}")

        # separate backend_kwargs from other_kwargs
        backend_kwargs = xarray_open_dataset_kwargs.pop("backend_kwargs", None)
        other_kwargs = xarray_open_dataset_kwargs

        from earthkit.data.xr_engine.builder import from_earthkit

        return from_earthkit(self, backend_kwargs=backend_kwargs, other_kwargs=other_kwargs)

    def _to_xarray_cfgrib(self, user_kwargs):
        from earthkit.data.readers.grib.xarray import to_xarray_cfgrib

        return to_xarray_cfgrib(self, user_kwargs)

        # xarray_open_dataset_kwargs = {}

        # # until ignore_keys is included into cfgrib,
        # # it is implemented here directly
        # ignore_keys = user_kwargs.get("backend_kwargs", {}).pop("ignore_keys", [])

        # for key in ["backend_kwargs"]:
        #     xarray_open_dataset_kwargs[key] = Kwargs(
        #         user=user_kwargs.pop(key, {}),
        #         default={"errors": "raise", "squeeze": False},
        #         forced={},
        #         logging_owner="xarray_open_dataset_kwargs",
        #         logging_main_key=key,
        #     )

        # # default = dict(squeeze=False)  # TODO:Document me
        # default = dict()
        # default.update(self.xarray_open_dataset_kwargs())

        # xarray_open_dataset_kwargs.update(
        #     Kwargs(
        #         user=user_kwargs,
        #         default=default,
        #         forced={
        #             # "errors": "raise",
        #             "engine": "cfgrib",
        #         },
        #         logging_owner="xarray_open_dataset_kwargs",
        #         warn_non_default=False,
        #     )
        # )

        # open_object = IndexWrapperForCfGrib(self, ignore_keys=ignore_keys)

        # import xarray as xr

        # return xr.open_dataset(
        #     open_object,
        #     # decode_cf=False,
        #     **xarray_open_dataset_kwargs,
        # )
