.. _vertical_component:

Vertical component and metadata keys
===========================================

Every :py:class:`~earthkit.data.core.field.Field` carries a *vertical component* that describes
where in the atmosphere, ocean, or land the field is defined. The vertical component is accessible
via the :attr:`vertical` attribute of a field and is represented by a
:py:class:`~earthkit.data.field.component.vertical.Vertical` object (or its parametric subclass
for hybrid levels).

.. code-block:: python

    >>> import earthkit.data as ekd
    >>> field = ekd.from_source("sample", "tuv_pl.grib").to_fieldlist()[0]
    >>> field.vertical.level()
    1000
    >>> field.vertical.level_type()
    'pressure'
    >>> field.vertical.units()
    hPa
    >>> field.vertical.positive()
    'down'

The same information is available through the generic :meth:`~earthkit.data.core.field.Field.get`
interface using the ``"vertical."`` prefix:

.. code-block:: python

    >>> field.get("vertical.level")
    1000
    >>> field.get("vertical.level_type")
    'pressure'

The vertical component is **immutable**. Use the :meth:`~earthkit.data.field.component.vertical.Vertical.set`
method (or :meth:`~earthkit.data.core.field.Field.set` on the field) to derive a modified copy:

.. code-block:: python

    >>> new_field = field.set({"vertical.level": 500})
    >>> new_field.vertical.level()
    500


Level types
-----------

The *level type* classifies the nature of the vertical coordinate. It is represented by a
:py:class:`~earthkit.data.field.component.level_type.LevelType` object, which carries the
following metadata:

- **name** – canonical identifier used throughout earthkit-data (e.g. ``"pressure"``)
- **abbreviation** – short label (e.g. ``"pl"``)
- **standard_name** – CF standard name (e.g. ``"air_pressure"``)
- **long_name** – human-readable description
- **units** – native units of the level value
- **layer** – ``True`` only when both the bottom and top bounding surfaces are defined, i.e. the level type describes a proper layer between two bounds; ``False`` when only one or neither bounding surface is specified (see for example ``"low_cloud_layer"`` vs ``"medium_cloud_layer"``)
- **level** – indicates which bound is the *representative* level: ``"top"``, ``"bottom"``, or ``None``  when undefined
- **positive** – vertical direction in which values increase: ``"up"``, ``"down"``, or ``None`` when undefined

When earthkit-data encounters a level type that is not in the predefined list below, it is
automatically registered at runtime so that arbitrary model-specific level types are handled
transparently.


Predefined level types
~~~~~~~~~~~~~~~~~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 22 16 14 14 8 6 8 12

   * - Name
     - CF standard name
     - Long name
     - Abbreviation
     - Units
     - Layer
     - Level
     - Positive
   * - ``abstract_single_level``
     -
     - abstract single level
     - ``abstractSingleLevel``
     -
     - No
     -
     -
   * - ``cloud_base``
     -
     - cloud base
     - ``cloudBase``
     -
     - No
     -
     -
   * - ``depth_below_land_layer``
     - depth
     - soil depth
     - ``d_bll_layer``
     - m
     - Yes
     - top
     - down
   * - ``depth_below_land_level``
     - depth
     - soil depth
     - ``d_bll``
     - m
     - No
     -
     - down
   * - ``depth_below_sea_layer``
     - depth
     - depth
     - ``d_bsl_layer``
     - m
     - Yes
     - bottom
     - down
   * - ``entire_atmosphere``
     -
     - entire atmosphere
     - ``entire_atmosphere``
     -
     - No
     -
     -
   * - ``entire_lake``
     -
     - entire lake
     - ``entireLake``
     -
     - No
     -
     -
   * - ``entire_melt_pond``
     -
     - entire melt pond
     - ``entireMeltPond``
     -
     - No
     -
     -
   * - ``general``
     -
     - general
     - ``gen``
     - 1
     - No
     -
     - down
   * - ``height_above_ground_level``
     - height
     - height above the surface
     - ``h_agl``
     - m
     - No
     -
     - up
   * - ``height_above_mean_sea_level``
     - height_above_mean_sea_level
     - height above mean sea level
     - ``h_asl``
     - m
     - No
     -
     - up
   * - ``high_cloud_layer``
     -
     - high cloud layer
     - ``highCloudLayer``
     - hPa
     - No
     -
     - down
   * - ``hybrid``
     - model_level_number
     - model level number
     - ``ml``
     - 1
     - No
     -
     - down
   * - ``ice_layer_on_water``
     -
     - ice layer on water
     - ``iceLayerOnWater``
     -
     - No
     -
     -
   * - ``ice_top_on_water``
     -
     - ice top on water
     - ``iceTopOnWater``
     -
     - No
     -
     -
   * - ``lake_bottom``
     -
     - lake bottom
     - ``lakeBottom``
     -
     - No
     -
     -
   * - ``low_cloud_layer``
     -
     - low cloud layer
     - ``lowCloudLayer``
     - hPa
     - No
     - bottom
     - down
   * - ``mean_sea``
     -
     - mean sea level
     - ``mean_sea``
     -
     - No
     -
     -
   * - ``medium_cloud_layer``
     -
     - medium cloud layer
     - ``mediumCloudLayer``
     - hPa
     - Yes
     - bottom
     - down
   * - ``mixed_layer_depth_by_density``
     -
     - mixed layer depth by density
     - ``mixedLayerDepthByDensity``
     - kg m-3
     - No
     -
     - down
   * - ``mixed_layer_parcel``
     -
     - mixed layer parcel
     - ``mixedLayerParcel``
     - Pa
     - No
     -
     - down
   * - ``mixing_layer``
     - mixing_layer
     - mixing layer
     - ``mixingLayer``
     -
     - No
     -
     -
   * - ``most_unstable_parcel``
     -
     - most unstable parcel
     - ``mostUnstableParcel``
     -
     - No
     -
     -
   * - ``nominal_top_of_atmosphere``
     -
     - nominal top of atmosphere
     - ``nominalTopOfAtmosphere``
     -
     - No
     -
     -
   * - ``ocean_model``
     -
     - ocean model
     - ``oceanModel``
     - 1
     - No
     -
     - down
   * - ``ocean_model_layer``
     -
     - ocean model layer
     - ``oceanModelLayer``
     - 1
     - Yes
     - bottom
     - down
   * - ``ocean_surface``
     -
     - ocean surface
     - ``ocean_surface``
     -
     - No
     -
     -
   * - ``ocean_surface_to_bottom``
     -
     - ocean surface to bottom
     - ``oceanSurfaceToBottom``
     -
     - No
     -
     -
   * - ``potential_temperature``
     - air_potential_temperature
     - air_potential temperature
     - ``pt``
     - K
     - No
     -
     -
   * - ``potential_vorticity``
     - ertel_potential_vorticity
     - potential vorticity
     - ``pv``
     - nK m2 kg-1 s-1
     - No
     -
     -
   * - ``pressure``
     - air_pressure
     - pressure
     - ``pl``
     - hPa
     - No
     -
     - down
   * - ``pressure_layer``
     - air_pressure
     - pressure
     - ``p_layer``
     - hPa
     - Yes
     - top
     - down
   * - ``sea_ice_layer``
     -
     - sea ice layer
     - ``seaIceLayer``
     - 1
     - Yes
     - bottom
     - down
   * - ``snow``
     -
     - snow layer
     - ``snow``
     - 1
     - Yes
     - bottom
     - down
   * - ``snow_layer_over_ice_on_water``
     -
     - snow layer over ice on water
     - ``snowLayerOverIceOnWater``
     -
     - No
     -
     -
   * - ``soil_layer``
     -
     - soil layer
     - ``soilLayer``
     - 1
     - Yes
     - bottom
     - down
   * - ``stratosphere``
     -
     - stratosphere
     - ``stratosphere``
     -
     - No
     -
     -
   * - ``surface``
     - surface
     - surface
     - ``sfc``
     -
     - No
     -
     -
   * - ``temperature``
     - air_temperature
     - temperature
     - ``isothermal``
     - K
     - No
     -
     -
   * - ``tropopause``
     -
     - tropopause
     - ``tropopause``
     -
     - No
     -
     -
   * - ``troposphere``
     -
     - troposphere
     - ``troposphere``
     -
     - No
     -
     -
   * - ``unknown``
     -
     - unknown
     - ``unknown``
     -
     - No
     -
     -
   * - ``water_surface_to_isothermal_ocean_layer``
     -
     - water surface to isothermal ocean layer
     - ``waterSurfaceToIsothermalOceanLayer``
     -
     - No
     -
     -


Layers
------

When ``layer`` is ``True``, the vertical component stores two bounding level values rather than a
single value. The ``level`` attribute (and the ``"vertical.level"`` key) returns the *representative*
scalar level, derived from either the top or the bottom bound depending on the *Level* column in the
table above. The full pair of bounds is available via
:meth:`~earthkit.data.field.component.vertical.Vertical.layer`.


Parametric levels
-----------------

The ``hybrid`` level type is *parametric*: the actual pressure at any grid point must be computed
from a set of coefficients (``A`` and ``B``) together with the surface pressure field. For hybrid
levels the vertical component exposes the following additional methods:

- :meth:`~earthkit.data.field.component.vertical.VerticalBase.coefficients` – the ``A`` and ``B``
  coefficient arrays
- :meth:`~earthkit.data.field.component.vertical.VerticalBase.coefficient_names` – the names of
  the coefficients (``("A", "B")``)
- :meth:`~earthkit.data.field.component.vertical.VerticalBase.number_of_levels` – total number of
  model levels

Reading CF hybrid levels
~~~~~~~~~~~~~~~~~~~~~~~~

Fields read from CF-netCDF or xarray (e.g. with ``from_source("file", "x.nc")`` or
``from_object(xarray_dataset)``) get a hybrid vertical when the model levels are described in one of
the following two ways:

- the layout generated by the xarray engine: a dimension coordinate holding the integer model level numbers,
  with ``standard_name="model_level_number"``, and an auxiliary coordinate (called ``eta`` by earthkit-data) on
  the same dimension with ``standard_name="atmosphere_hybrid_sigma_pressure_coordinate"`` and a ``formula_terms``
  attribute. The hybrid vertical is decoded from the auxiliary coordinate and attached to the dimension coordinate.
  For writing such coordinates with the xarray engine see :ref:`xr_hybrid_level_cf`.
- the CMIP style: the dimension coordinate itself has
  ``standard_name="atmosphere_hybrid_sigma_pressure_coordinate"`` and a ``formula_terms`` attribute. Its values are
  the dimensionless values ``ap/p0 + b`` (e.g. ``lev`` in CMIP6 files). The hybrid vertical is decoded from
  this coordinate.

The following rules apply to both:

- A dimension coordinate with the hybrid ``standard_name`` is a hybrid level coordinate, whatever its name is, so
  the level type is ``"hybrid"`` (a dimension coordinate called ``level`` is not read as pressure levels). Only the
  ``standard_name`` is needed to recognise it, but the ``formula_terms`` attribute is needed to decode it. An auxiliary
  coordinate (such as ``eta``) or a scalar coordinate with this ``standard_name`` is not a level coordinate.
- Each coordinate is decoded once per dataset and the result is shared by all the fields. If the dimension coordinate has
  its own ``formula_terms`` it is decoded, and an auxiliary coordinate on the same dimension is not used.
- ``vertical.level`` is the model level number whenever it can be determined: from a ``model_level_number``
  coordinate on the same dimension, from integer coordinate values, or from a complete set of levels (the levels
  are then numbered 1..N in the order of increasing coordinate value, whatever the order they are stored in). In the CMIP style
  this means that ``vertical.level`` is an integer, not the dimensionless value of the coordinate. When the model level numbers cannot be
  determined (e.g. a subset of the model levels without a ``model_level_number`` coordinate), ``vertical.level`` is
  the value of the coordinate, and the level type is still ``"hybrid"``.
- When the ``formula_terms`` have no ``p0`` term, ``p0`` is taken as 100000 Pa.
- ``vertical.coefficients()`` returns the half-level ``(A, B)`` (as a ``ParametricVertical``) only when
  the whole model is present, i.e. all levels 1..N with bounds. Otherwise it is ``None``, e.g. for a
  subset of levels written by ``to_xarray()`` such as model levels 1, 5, ..., 137.
- The completeness check is conservative: the lowest half level must be the surface (``b = 1``,
  ``ap = 0``). When the level numbers are not known, the half level at the other end must also be a model top:
  ``b = 0``, with any pressure ``ap >= 0``. The top does not have to be at zero pressure, because it is not in every
  model (e.g. ``ap`` is 50 Pa at the top of the CMIP model CanESM5). A chain of levels whose top half level
  has ``b > 0`` (for example the last two levels of a 137 level model) is treated as a subset of the model and gets no
  coefficients and no level numbers.
- Known limitation: without level numbers, a file that holds only the lowest levels of a model whose upper half levels
  have ``b = 0`` cannot be told apart from the whole model, and it is numbered 1..N as if it were the whole model.
  For example in the 137 level model of ERA5 ``b`` is 0 on the half levels 0 to 53, so levels 30 to 137 stored
  without level numbers are read as a model of 108 levels. Levels 55 to 137, 100 to 137 or 136 to 137 are not affected.
  Level numbers (a ``model_level_number`` coordinate or integer coordinate values) avoid the problem.
- The orientation is taken from the ``positive`` attribute of the decoded coordinate (``"down"`` when it is
  missing). For ``positive="up"`` the levels are read but no coefficients are attached, because the
  earthkit hybrid level type is positive down.
- The surface pressure (the ``ps`` term of ``formula_terms``) is not read, only its name is kept. In a CMIP6 file the
  surface pressure ``ps`` is a data variable, so it is read as a field with an unknown level type.
- Model levels without ``formula_terms`` (e.g. cfgrib output) are read as
  before, without coefficients. If the ``formula_terms`` cannot be decoded (e.g. they refer to a missing variable), a
  warning is logged and the levels are read without coefficients.


List of vertical metadata keys
--------------------------------

Supported keys:

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Key
     - Description
   * - ``vertical.level``
     - Scalar level value in the native units of the level type
   * - ``vertical.level_type``
     - Level type name as a string (e.g. ``"pressure"``)
   * - ``vertical.layer``
     - Layer bounds as a ``(bottom, top)`` tuple, or ``None`` for non-layer types
   * - ``vertical.abbreviation``
     - Abbreviation of the level type (e.g. ``"pl"``)
   * - ``vertical.units``
     - Units of the level value
   * - ``vertical.positive``
     - Positive direction of the coordinate (``"up"``, ``"down"``, or ``None``)
   * - ``vertical.cf``
     - Dictionary of CF metadata (``standard_name``, ``long_name``, ``units``, ``positive``)
   * - ``vertical.parametric``
     - ``True`` if the level type is parametric (e.g. hybrid levels)
   * - ``vertical.coefficients``
     - Coefficient arrays for parametric level types, ``None`` otherwise
   * - ``vertical.coefficient_names``
     - Names of the coefficients for parametric level types, ``None`` otherwise
   * - ``vertical.number_of_levels``
     - Number of model levels for parametric level types, ``None`` otherwise


Tutorials / How-tos
-------------------

- :ref:`/tutorials/field/field_overview.ipynb`
- :ref:`/tutorials/grib/grib_overview.ipynb`
- :ref:`/tutorials/xr_engine/xarray_engine_level.ipynb`
- :ref:`/tutorials/xr_engine/xarray_engine_field_dims.ipynb`
