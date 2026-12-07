.. _xr_dim:

Dimensions
==================

One of the most important aspect of the :ref:`Xarray engine <xr_engine>` is how it generates dimensions in the Xarray dataset with :py:meth:`~earthkit.data.indexing.xarray.XarrayMixIn.to_xarray`.

.. _xr_dim_roles:
.. _xr_predefined_dims:


Predefined dimensions and dimension roles
-------------------------------------------

By default, the following predefined dimensions are generated, in the following order:

- ensemble forecast member dimension
- aerosol type, or atmospheric chemical or physical constituent type
  (discrete dimension, applicable for chemical parameters; see details :ref:`here <xr_chem_optical_dims>`)
- optical depth or wavelength range or colour channel (applicable for optical parameters,
  simulated satellite images, etc.; see details :ref:`here <xr_chem_optical_dims>`)
- direction and frequency of sea waves (applicable for 2D wave spectra parameters;
  see details :ref:`here <xr_wave_spectra_dims>`)
- temporal dimensions, controlled by ``time_dims``  (see details :ref:`here <xr_time_dims>`)
- vertical dimensions, controlled by ``level_dim_mode`` (see details :ref:`here <xr_level_dim_modes>`)

The predefined dimensions are based on the ``dim_roles``, which is a mapping between the "roles" and the metadata keys. This mapping is defined for each :ref:`profile <xr_profile>` and can be customised by the user. The possible roles are as follows:

.. list-table:: Default dimension roles
   :header-rows: 1

   * - Dimension role
     - Description
     - Metadata key (in default profile: :ref:`earthkit <xr_profile_earthkit>`)
   * - "member"
     - Ensemble forecast member
     - "ensemble.member"
   * - "chem"
     - Aerosol type, or chemical or physical constituent type
     - "parameter.chem"
   * - "wavelength"
     - Optical wavelength (e.g. for aerosol optical depth)
     - "parameter.wavelength"
   * - "wave_direction"
     - Wave direction (for 2D wave spectra)
     - "parameter.wave_direction"
   * - "wave_frequency"
     - Wave frequency (for 2D wave spectra)
     - "parameter.wave_frequency"
   * - "forecast_reference_time"
     - Forecast reference time (base datetime). Can be a single metadata key, or a list/tuple of two metadata keys representing the "date" and "time" parts of the forecast reference time. Alternatively, it can be a dict with "date" and "time" keys specifying the corresponding metadata keys. Used when ``"forecast_reference_time"`` is in ``time_dims``.
     - "time.forecast_reference_time"
   * - "step"
     - Forecast step
     - "time.step"
   * - "valid_time"
     - Valid datetime. Used when ``"valid_time"`` is in ``time_dims`` or ``add_valid_time_coord=True``.
     - "time.valid_datetime"
   * - "date"
     - Date part of the forecast reference time. Used when ``"date"`` is in ``time_dims``.
     - "time.base_date"
   * - "time"
     - Time part of the forecast reference time. Used when ``"time"`` is in ``time_dims``.
     - "time.base_time"
   * - "level"
     - Level
     - "vertical.level"
   * - "level_type"
     - Level type
     - "vertical.level_type"

By default, the dimension names are the same as the role names. To use the associated metadata keys instead use the ``dim_name_from_role_name=False`` option.

.. .. note::

..     For GRIB data, ``"step_timedelta"`` is a generated metadata key (by earthkit-data), which is the representation of the value of the ``"endStep"`` key as a ``datetime.timedelta``.


.. _xr_ensemble_member_dim:

Ensemble member dimension
----------------------------

The ensemble member dimension is a single dimension named ``"member"`` by default, unless ``dim_name_from_role_name=False`` and ``dim_roles`` defines it differently.

.. _xr_time_dims:

Temporal dimensions
--------------------------------------

The temporal dimensions can be generated in multiple ways, and can be represented by multiple individual dimensions in an Xarray dataset.
The ``time_dims`` option explicitly specifies which time dimensions are constructed and their order,
while ``dim_roles`` (together with ``dim_name_from_role_name``) controls their names and the way their coordinates are formed.

Each element of ``time_dims`` is a role name (e.g. ``"forecast_reference_time"``, ``"step"``, ``"valid_time"``, ``"date"``, ``"time"``).

.. list-table:: Common ``time_dims`` configurations
   :header-rows: 1

   * - ``time_dims``
     - Dimensions generated
   * - ["forecast_reference_time", "step"] (default)
     - "forecast_reference_time", "step"
   * - ["valid_time"]
     - "valid_time"
   * - ["date", "time", "step"]
     - "date", "time", "step"


The following examples demonstrate the temporal dimensions modes:

- :ref:`/tutorials/xr_engine/xarray_engine_temporal.ipynb`
- :ref:`/tutorials/xr_engine/xarray_engine_seasonal.ipynb`


.. _xr_level_dim_modes:

Vertical dimension modes
--------------------------------------

The vertical dimensions can be generated in multiple ways, and can be represented by multiple individual dimensions in an Xarray dataset.
The ``level_dim_mode`` option controls what vertical dimensions are generated in the Xarray dataset,
while ``dim_roles`` (together with ``dim_name_from_role_name``) controls their names and the way their coordinates are formed.


.. list-table:: Vertical dimensions modes
   :header-rows: 1

   * - ``level_dim_mode``
     - Dimensions generated
     - Remarks
   * - "level" (default)
     - "level", "level_type"
     - The "level_type" dimension usually has size 1, so it is squeezed by default.
   * - "level_per_type"
     - "<level_per_type>"
     - Uses a template dimension that is materialised in the Xarray dataset
       under the name given by the value of the metadata key referenced by
       "dim_roles["level_type"]" (for example "surface",
       "mean_sea", "pressure", "hybrid").
   * - "level_and_type"
     - "level_and_type"
     - Creates a single dimension whose coordinates are formed by
       concatenating the values of the metadata keys
       "dim_roles["level"]" and "dim_roles["level_type"]"
       (for example "850pressure", "137hybrid",
       "0surface").


The following example demonstrates the vertical dimensions modes:

- :ref:`/tutorials/xr_engine/xarray_engine_level.ipynb`


.. note::

    In ECMWF MARS archive, the logarithm of the surface pressure (``lnsp``) is usually stored on model (hybrid) level 1.
    The Xarray engine treats it as a surface variable instead: it reads the field with the level type
    "surface" and no level. The metadata of the field itself is not changed.
    The ``level_type`` attribute of the ``lnsp`` variable still says "hybrid".

    ``lnsp`` is also used to compute the ``ps`` coordinate for hybrid levels, see :ref:`xr_hybrid_level_ps`.


.. _xr_hybrid_level_cf:

Hybrid levels and the CF vertical coordinate
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When the vertical dimension is made of hybrid (model) levels and the fields carry the hybrid
A/B coefficients (e.g. the ``pv`` array in GRIB), the Xarray dataset also describes the vertical coordinate
following the CF convention for the ``atmosphere_hybrid_sigma_pressure_coordinate``. This is always
done, there is no option to switch it off. The dimension coordinate keeps the integer model level numbers, while
the CF parametric coordinate is stored in the auxiliary coordinate ``eta``. It applies to:

- the ``"level"`` dimension when ``level_dim_mode="level"``
- the ``"hybrid"`` dimension when ``level_dim_mode="level_per_type"``

It is not applied

- when ``level_dim_mode="level_and_type"``
- when a single hybrid level is squeezed away (see :ref:`xr_squeeze_and_ensure_dims`)
- when the fields have no hybrid coefficients
- when the variables on the dimension have different A/B coefficients. In this case a warning is logged.

The dimension coordinate (``level`` or ``hybrid``) holds the integer model level numbers, so selections such as
``ds.sel(level=137)`` keep working and the dataset stays compatible with cfgrib. It has no ``bounds`` or
``formula_terms`` and gets the following attributes (also when the fields have no hybrid coefficients, in which
case there is no ``eta``):

.. code-block:: python

    {
        "standard_name": "model_level_number",
        "long_name": "model level number",
        "units": "1",
        "positive": "down",
    }

The CF parametric coordinate is the auxiliary coordinate ``eta`` defined on the level dimension. Its values are
``ap/p0 + b`` (float64), as defined by CF, and it gets the following attributes:

.. code-block:: python

    {
        "standard_name": "atmosphere_hybrid_sigma_pressure_coordinate",
        "long_name": "hybrid level",
        "units": "1",
        "positive": "down",
        "axis": "Z",
        "computed_standard_name": "air_pressure",
        "formula_terms": "ap: ap b: b ps: ps p0: p0",
        "bounds": "eta_bnds",
    }

The ``ps`` term of ``formula_terms`` is the name of the surface pressure variable, which is not always ``ps`` (see :ref:`xr_hybrid_level_ps`).
The name ``eta`` is used for all the level dimension modes (``"level"`` and ``"level_per_type"``). The terms of the
formula and the bounds are added to the dataset as coordinates (not as data variables):

.. list-table:: Coordinates added for hybrid levels
   :header-rows: 1

   * - Coordinate
     - Dimensions
     - Description
   * - ``eta``
     - ``level``
     - The CF parametric coordinate, ``ap/p0 + b``, with the attributes above
   * - ``ap``
     - ``level``
     - Pressure coefficient in Pa on the full levels (mean of the values on the two adjacent half levels)
   * - ``b``
     - ``level``
     - Dimensionless coefficient on the full levels (mean of the values on the two adjacent half levels)
   * - ``p0``
     - scalar
     - Reference pressure, 101325 Pa
       (``standard_name="reference_air_pressure_for_atmosphere_vertical_coordinate"``)
   * - ``ap_bnds``, ``b_bnds``
     - ``level``, ``bnds``
     - ``ap`` and ``b`` on the half levels, i.e. the bounds of the full levels
   * - ``eta_bnds``
     - ``level``, ``bnds``
     - Bounds of ``eta``, ``ap_bnds/p0 + b_bnds``, with its own
       ``formula_terms="ap: ap_bnds b: b_bnds ps: ps p0: p0"``. There is no bounds variable for the level
       dimension coordinate itself.
   * - ``ps``
     - the dimensions of the logarithm of the surface pressure (e.g. ``latitude``, ``longitude`` or ``values``)
     - Surface pressure in Pa (``standard_name="surface_air_pressure"``), computed as ``exp(lnsp)``. It is only added when the
       variable with the logarithm of the surface pressure is found with the ``surface_pressure`` option, see :ref:`xr_hybrid_level_ps`.
       Otherwise there is no ``ps`` coordinate.

The coordinates are written as variables when the dataset is saved to netCDF, so the file describes the hybrid
coordinate following CF through ``eta``. The ``ps`` term refers to a variable of the file when the surface pressure was found,
see :ref:`xr_hybrid_level_ps`.

The names above are resolved against the final dataset, after any renaming of the variables and dimensions. When a name is already
taken, the existing variable is reused if it is identical to the new one, otherwise the new variable is renamed
``<name>_1``, ``<name>_2``, etc. (e.g. ``b_1`` or ``eta_1``) and ``formula_terms`` and ``bounds`` are updated accordingly.
The surface pressure follows the same rule (e.g. ``ps_1``), see below.

.. note::

    The A/B coefficients are taken from the first field of each variable on the vertical dimension. A change of A/B
    within a single variable is not detected.


.. _xr_hybrid_level_ps:

Surface pressure in the formula
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The pressure on the full levels is ``p = ap + b * ps``. A field knows the A/B coefficients but not the surface pressure, so
the ``ps`` term of ``formula_terms`` is filled from a surface pressure variable of the dataset. The variable is found with the
``surface_pressure`` option, which describes it with conditions on the metadata of the input fields. The search is done in
the dataset that has been built (after the variables and the dimensions were renamed or dropped), before the coordinates above are added.
The ``standard_name`` attribute and the names of the data variables of the dataset are not used.

``surface_pressure`` is a profile key. It can be specified as a keyword argument of ``to_xarray()`` and of
``xarray.open_dataset(..., engine="earthkit")``. Its value is a dict with the optional keys

- ``"lnsp"``: the conditions for the variable with the logarithm of the surface pressure (e.g. the GRIB parameter ``lnsp``)
- ``"sp"``: the conditions for the variable with the surface pressure (e.g. the GRIB parameter ``sp``)

The value of each key is a dict or a list of dicts. A dict is a set of ``metadata key: value`` conditions, all of which must be met (AND).
The items of a list are alternatives (OR). The metadata keys are the ones available for the fields, e.g. ``metadata.paramId`` or ``parameter.variable``.
The default value is defined in the profiles (the same for all the built-in profiles):

.. code-block:: yaml

    surface_pressure:
      lnsp:
        - metadata.paramId: 152
        - parameter.variable: lnsp
      sp:
        - parameter.standard_name: surface_air_pressure
        - metadata.paramId: 134
        - parameter.variable: sp

Here ``parameter.standard_name`` is the metadata of the field, not the attribute of the Xarray variable. earthkit-data does not set a
standard name for the GRIB parameter ``lnsp`` (``parameter.standard_name`` is None, since ecCodes has no CF standard name for it),
so by default it is recognised by its paramId or by ``parameter.variable``.

The value of the option is used in the following way:

- A value replaces the default as a whole, it is not merged with it. For example ``{"sp": ...}`` looks only for an ``sp`` variable and
  ``lnsp`` is not looked for any more.
- ``False``, ``{}`` and ``[]`` disable the search: the ``ps`` term refers to a variable that is not in the dataset (see below) and
  no warning is emitted.
- ``None``, or not specifying the option, means the default value.
- An invalid value (e.g. a key other than ``"lnsp"`` and ``"sp"``, or a condition that is not a non-empty dict with ``str`` keys)
  raises a ``ValueError``.

The search is done in this order: the keys of the dict (``"lnsp"`` comes first in the default), then the conditions of the key
(in the order of the list), then the data variables in the order they have in the dataset. The first variable that matches wins.
A variable matches a condition when both of the following are true:

- the first input field of the variable has the value given in the condition for each of the keys. Only the first field is looked
  at, the other fields of the variable are not checked. The values are compared for equality (``==``), so use scalar values
  (numbers or strings). A key that is missing from the field reads as ``None``: it only matches the condition value ``None``.
- the dimensions of the variable are those of every hybrid level variable without the level dimension and without the level type
  dimension (in the same order), e.g. ``(latitude, longitude)`` for ``t(level, latitude, longitude)``.

A variable that matches the condition but not the dimensions is skipped, and the search goes on with the next variable, the next
condition and the next key.

.. code-block:: python

    # only look for the surface pressure (not for its logarithm), which is identified by its paramId
    ds = fl.to_xarray(surface_pressure={"sp": {"metadata.paramId": 134}})

    # the conditions in a dict must all be met, the items in a list are alternatives
    ds = fl.to_xarray(
        surface_pressure={
            "lnsp": {"parameter.variable": "lnsp"},
            "sp": [{"parameter.variable": "psurf"}, {"parameter.variable": "sp", "parameter.units": "Pa"}],
        }
    )

    # do not look for the surface pressure
    ds = fl.to_xarray(surface_pressure=False)

.. list-table:: The ``ps`` term
   :header-rows: 1

   * - Key of the matching variable
     - ``ps`` term
     - Added to the dataset
   * - ``"sp"``
     - the name of the variable
     - Nothing. The variable stays a data variable and a field.
   * - ``"lnsp"``
     - ``ps``
     - The new coordinate ``ps`` = ``exp(lnsp)``.
   * - none (or the search is disabled)
     - ``ps`` (or the next free name)
     - Nothing: the term refers to a variable that is not in the dataset (see below).

When the variable with the logarithm of the surface pressure is found, the new coordinate ``ps`` has the dimensions and the data type of the logarithm and the attributes
``standard_name="surface_air_pressure"``, ``units="Pa"``, ``long_name="surface air pressure"`` and ``comment="computed as exp(<name of lnsp>)"``.
The logarithm itself is unchanged. As ``ps`` is a coordinate, ``ds.earthkit.to_fieldlist()`` does not get an extra field. It follows ``lazy_load``:

- ``lazy_load=True``: the exponential is computed lazily, when the values are read. Reading ``ps`` reads the values of the logarithm again.
- ``lazy_load=False``: ``ps`` is computed in memory when the dataset is generated.

If the name ``ps`` is already used in the dataset (by a variable, a coordinate or a dimension), the next free name from ``ps_1``, ``ps_2``, etc. is used instead,
both for the coordinate and for the term.

When there is no matching variable, no ``ps`` variable is created. The ``ps`` term then refers to a variable that is not in the dataset, so the
parametric coordinate is not fully CF-compliant, and a ``UserWarning`` that mentions the ``surface_pressure`` option is emitted for each hybrid level dimension.
No warning is emitted when the search is disabled (``surface_pressure=False``, ``{}`` or ``[]``), the ``ps`` term is the same as when no variable matches.
To make the formula usable assign a variable with the name given by the ``ps`` term, e.g. the surface pressure in Pa on the horizontal dimensions of the data.

.. code-block:: python

    from earthkit.data.field.cf import parse_formula_terms

    # the data has no surface pressure variable: do not look for it (no UserWarning)
    ds = fl.to_xarray(surface_pressure=False)

    # the name of the variable the ps term refers to
    ps_name = parse_formula_terms(ds["eta"].attrs["formula_terms"])["ps"]
    ds = ds.assign_coords({ps_name: surface_pressure})  # a DataArray in Pa on the horizontal grid

    # pressure on the full levels
    p = ds["ap"] + ds["b"] * ds[ps_name]

The matching has the following limits:

- The surface pressure is matched by dimensions only, not by the values of the coordinates. A dimension that has a single value is squeezed
  (see :ref:`xr_squeeze_and_ensure_dims`) and leaves no coordinate, so it is not compared: for example ``t`` of one ensemble member and ``sp`` of
  another single member have the same dimensions and match.
- The conditions are checked on the first field of the variable, as read from the input, so the keys defined by ``remapping`` are not available
  and ``parameter.variable`` is the name before ``rename_variables`` is applied. The search does not depend on the names of the variables or on their attributes
  in the dataset, so ``rename_variables``, ``variable_key``, ``variable_attrs`` and ``rename_attrs`` have no effect on it.
- When the dataset is split (see ``split_dims``) the surface pressure can end up in another dataset than the hybrid level variables. The dataset
  with the hybrid levels then has no surface pressure and the warning is emitted for it.
- A surface pressure on another grid than the hybrid level variables is an error when the dataset is generated, as for any other variables on different grids.

.. note::

    When a netCDF file with a ``ps`` term that refers to a missing variable is opened with ``xarray.open_dataset(path, decode_coords="all")``, xarray warns and removes
    the ``formula_terms`` attribute of ``eta``. The default value of ``decode_coords`` is not affected, and neither are the datasets with a surface pressure variable.


.. _xr_chem_optical_dims:

Chemical and optical dimensions
------------------------------------------------

The following dimensions are applicable for chemical and optical parameters (see for example CAMS datasets):

- ``"chem"``: Indicates an aerosol type, chemical specie, etc. (for example, for the parameter representing *mass mixing ratio*, the coordinates can be ``"CO"``, ``"O3"``, etc.).

- ``"wavelength"``: Wavelength at which the optical parameter is measured, modelled or reported.

The following notebook illustrates the use of the above dimensions in a CAMS dataset containing chemical and optical parameters:

- :ref:`/tutorials/xr_engine/xarray_engine_chem.ipynb`


.. _xr_wave_spectra_dims:

2D wave spectra dimensions
------------------------------------------------

The following dimensions are applicable for 2D wave spectra parameters:

- ``"wave_direction"``: Direction from which the waves propagate, expressed in degrees clockwise from true north.

- ``"wave_frequency"``: Wave frequency corresponding to the spectral component.

The following notebook presents an example 2D wave spectra dataset:

- :ref:`/tutorials/xr_engine/xarray_engine_wave_spectra.ipynb`


.. _xr_squeeze_and_ensure_dims:


Squeezing/ensuring dimensions
----------------------------------

By default, the dimensions are squeezed. This means that if a dimension has only one value, it is removed from the dataset.
This can be controlled with the ``squeeze`` option. Alternatively, the ``ensure_dims`` option can be used to ensure that certain dimensions are always present in the dataset, even if they have only one value. This is useful when you want to keep the dimensions for consistency or for further processing.

See the following notebook for examples of how this works:

- :ref:`/tutorials/xr_engine/xarray_engine_squeeze.ipynb`


.. _xr_dims_as_attrs:


Size-1 dimensions as variable attributes
---------------------------------------------

As an alternative to squeezing, a size-1 dimension can be converted into
a variable attribute using the ``dims_as_attrs`` option. This is
particularly useful when working with single-level variables defined on
different vertical levels (for example,
``"mean_sea": 0``).

Like ``squeeze=True``, this approach avoids issues caused by incompatible
coordinates on size-1 dimensions. In addition, it preserves the
associated coordinate information by storing it as a variable
attribute.

The ``dims_as_attrs`` option can also be combined with ``ensure_dims``,
allowing a size-1 dimension to be both preserved as a dimension and
exposed as a variable attribute.

For a detailed discussion and examples, see the following notebook:

- :ref:`/tutorials/xr_engine/xarray_engine_dims_as_attrs.ipynb`


Extra dimensions
----------------------

The ``extra_dims`` option allows additional dimensions to be introduced
into the resulting Xarray dataset, beyond :ref:`the predefined dimensions <xr_predefined_dims>`.

Each entry in ``extra_dims`` refers to a metadata key whose values are
used as the coordinates of a newly created dimension.

Extra dimensions are handled in the same way as predefined dimensions: if an extra dimension has size 1, it can be
:ref:`squeezed or ensured <xr_squeeze_and_ensure_dims>`, or :ref:`converted into a variable attribute <xr_dims_as_attrs>`.

.. _xr_extra_dims_collision:

Collision with predefined dimensions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When an ``extra_dims`` entry refers to a metadata key that belongs to a
:ref:`predefined dimension <xr_predefined_dims>` that is **not** part of
the current ``time_dims`` or ``level_dim_mode`` selection, the entry is
silently ignored. This prevents the same underlying metadata from
appearing twice — once through the predefined dimension machinery and
once as an extra dimension — which would lead to conflicts or duplicate
axes.

For example, when ``time_dims=["valid_time"]`` is used, only the
``"valid_time"`` role is selected. The other time-related roles
(``"forecast_reference_time"``, ``"step"``, ``"date"``, ``"time"``) and
all their associated metadata keys are excluded. If any of those
metadata keys are listed in ``extra_dims``, they will **not** be added
as dimensions:

.. code-block:: python

   # "time.step" belongs to the "step" time role, which is not in
   # time_dims, so it is suppressed even though it appears in extra_dims.
   ds = fl.to_xarray(
       profile="earthkit",
       time_dims=["valid_time"],
       extra_dims=["time.step"],
   )
   assert "valid_time" in ds.dims
   assert "step" not in ds.dims       # blocked – collides with excluded predefined dim
   assert "time.step" not in ds.dims  # blocked as well

This rule applies to all predefined dimension roles listed in the
:ref:`dimension roles table <xr_dim_roles>`, not only temporal ones.

For a detailed discussion and examples, see the following notebook:

- :ref:`/tutorials/xr_engine/xarray_engine_extra_dims.ipynb`


Remapping
-------------

The ``remapping`` option allows virtual metadata keys to be defined by combining existing metadata keys.
These virtual keys can then be used in the same way as native metadata keys throughout the Xarray engine configuration.

In particular, a virtual metadata key can be used:

- as a dimension, by including it in ``extra_dims`` or ``ensure_dims``; once defined as a dimension,
  it can also be referenced in ``dims_as_attrs`` like any other dimension;

- as a custom variable name, by specifying it in the ``variable_key`` option.

For a detailed discussion and examples, see the following notebook:

- :ref:`/tutorials/xr_engine/xarray_engine_remapping.ipynb`
