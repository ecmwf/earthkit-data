.. _migrating_from_cfgrib:

Migrating from cfgrib
=====================

This page is for users of :xref:`cfgrib` who want to read GRIB data into xarray with earthkit-data. It shows the same task in both libraries, side by side, and explains where the results differ.

earthkit-data has its own xarray engine, called "earthkit". Like cfgrib, it reads GRIB data with ecCodes. But it builds the xarray Dataset in its own way. So variable names, dimension names, attributes and data types are different by default. You can change most of these defaults with the options of :py:meth:`~earthkit.data.indexing.xarray.XarrayMixIn.to_xarray`.

How to read this page:

- Every topic shows the cfgrib code first and then the earthkit-data code.
- The earthkit-data code is complete. It is run by the documentation tests, so it works as shown.
- The earthkit-data examples download small sample files with ``from_source("sample", ...)``, so you need network access to run them. By default earthkit-data does not cache downloads, so the files are downloaded again every time (see :ref:`caching <caching>`).
- The cfgrib code is only shown. The documentation tests do not run it. The file names in the cfgrib code are the names of the same sample files, unless a comment says otherwise.
- In earthkit-data, one GRIB message is a *field*, and a list of fields is a *fieldlist*.
- xarray needs a *hypercube*: for every combination of the dimension values (for example every date, step and level) there must be exactly one field. Several topics below are about files that do not form a hypercube.

The page was checked with cfgrib 0.9.15.1 and with the development version of earthkit-data that follows release 1.4.0. The earthkit-data options used on this page exist in release 1.3 and later.


.. _cfgrib_open:

Quick start
-----------

With cfgrib, you open a GRIB file with xarray and the engine "cfgrib".

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            ds = xr.open_dataset("tuv_pl.grib", engine="cfgrib")

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_open.py
           :language: python
           :end-before: # checks

With earthkit-data, you have two ways to get the Dataset. You can convert a fieldlist with ``to_xarray()``. Or you can call ``xr.open_dataset()`` with ``engine="earthkit"``. The input of ``open_dataset()`` is the path of a GRIB file or a fieldlist. The three calls in the example give the same Dataset.

**Step by step: the "cfgrib" engine**

You can also ask ``to_xarray()`` to use cfgrib: ``fl.to_xarray(engine="cfgrib")``. Then earthkit-data reads the GRIB messages and cfgrib builds the Dataset. The result has cfgrib's names and data type. This is a good first step when you migrate: you keep the cfgrib result while you change how the data are read. Then you switch to the "earthkit" engine and compare.

**Differences**

- cfgrib: the dimensions are ``isobaricInhPa`` (6 values), ``latitude`` and ``longitude``. The coordinates ``number``, ``time``, ``step`` and ``valid_time`` have one value each, so cfgrib keeps them as scalar coordinates. The variables ``t``, ``u`` and ``v`` are ``float32``.
- earthkit-data: the dimensions are ``level`` (6 values), ``latitude`` and ``longitude``. The dimensions of size 1 are dropped. The variables ``t``, ``u`` and ``v`` are ``float64``.
- ``to_xarray(engine="cfgrib")`` has other defaults than ``xr.open_dataset(path, engine="cfgrib")``. It sets ``squeeze=False``. So the dimensions ``number``, ``time`` and ``step`` stay as dimensions of size 1. The dataset also has a ``valid_time`` coordinate, and the variables are ``float32``.
- ``to_xarray(engine="cfgrib")`` also sets ``errors="raise"``. So a file where one variable is on other levels raises a ``DatasetBuildError``. Plain cfgrib skips that variable and only logs a message (see :ref:`cfgrib_holes`).
- If you set ``squeeze=True`` in ``backend_kwargs``, you get a Dataset that is equal to the one from plain cfgrib. But earthkit-data warns that this is not recommended.
- Give the cfgrib options in ``backend_kwargs``, as you do with xarray. For example, ``backend_kwargs={"filter_by_keys": {"dataType": "pf"}}`` works with ``to_xarray(engine="cfgrib")``.
- The "cfgrib" engine has the same limits as cfgrib. For a file with control and perturbed members (``ens_cf_pf.grib``), it raises the same ``DatasetBuildError`` as cfgrib. The "earthkit" engine puts all members in one dataset (see :ref:`cfgrib_ensemble`).
- The option ``ignore_keys`` works with ``to_xarray(engine="cfgrib")``. It lists GRIB keys that are ignored when the messages are read. The "earthkit" engine has no such option.


.. _cfgrib_differences:

Key differences at a glance
---------------------------

The table lists the most important differences between the default results. The last column links to the section with the details.

.. list-table::
   :header-rows: 1
   :widths: 18 29 38 15

   * - Topic
     - cfgrib
     - earthkit-data
     - Details
   * - Variable names
     - ``t2m`` (the ecCodes key ``cfVarName``)
     - ``2t`` (the ecCodes key ``shortName``). Use ``variable_key="metadata.cfVarName"`` to get ``t2m``.
     - :ref:`cfgrib_varnames`
   * - Reference time dimension
     - ``time``
     - ``forecast_reference_time``
     - :ref:`cfgrib_time`
   * - ``valid_time`` coordinate
     - Always added
     - Not added by default. Use ``add_valid_time_coord=True``.
     - :ref:`cfgrib_time`
   * - Ensemble dimension
     - ``number``
     - ``member``
     - :ref:`cfgrib_ensemble`
   * - Ensemble labels
     - Integers
     - Strings, for example ``"0"``, ``"1"``. Use ``dim_roles`` to get integers.
     - :ref:`cfgrib_ensemble`
   * - Vertical dimension
     - Named after the level type, for example ``isobaricInhPa``
     - ``level`` for all level types. Use ``level_dim_mode`` for other names.
     - :ref:`cfgrib_levels`
   * - Level coordinate
     - ``float64``. Pressure levels are in decreasing order.
     - ``int64`` in the examples. Levels are in increasing order.
     - :ref:`cfgrib_levels`
   * - Dimensions of size 1
     - Kept as scalar coordinates
     - Dropped. Use ``ensure_dims`` or ``dims_as_attrs`` to keep them.
     - :ref:`cfgrib_squeeze`
   * - Data type
     - ``float32``
     - ``float64``. Use ``dtype="float32"`` to change it.
     - :ref:`cfgrib_dtype_lazy`
   * - Missing fields
     - Fills a hole with NaN. Skips a variable that is on other levels than the rest.
     - Raises an error. Use ``allow_holes=True`` or ``split_dims``.
     - :ref:`cfgrib_holes`
   * - Files that are not one hypercube
     - ``cfgrib.open_datasets()`` splits the file by itself
     - Use ``split_dims`` with the keys to split on
     - :ref:`cfgrib_split`
   * - Attributes
     - ``GRIB_*`` attributes on variables and on the dataset
     - CF attributes, ``level_type`` and ``_earthkit``. No ``GRIB_*`` attributes.
     - :ref:`cfgrib_attrs`
   * - Units
     - ``K``, ``Pa``
     - ``kelvin``, ``pascal``
     - :ref:`cfgrib_attrs`
   * - ``Conventions``
     - ``CF-1.7``
     - ``CF-1.8``
     - :ref:`cfgrib_attrs`
   * - Index files
     - Writes ``.idx`` files next to the GRIB file
     - Writes no index files
     - :ref:`cfgrib_index`
   * - Command line
     - ``python -m cfgrib``
     - No command-line tool
     - :ref:`cfgrib_cli`


.. _cfgrib_options:

cfgrib options and their equivalents
------------------------------------

The table maps each cfgrib option and helper to its earthkit-data equivalent.

.. list-table::
   :header-rows: 1
   :widths: 24 56 20

   * - cfgrib
     - earthkit-data
     - Details
   * - ``filter_by_keys``
     - ``fl.sel(...)`` before ``to_xarray()``
     - :ref:`cfgrib_select`
   * - ``read_keys``
     - ``variable_attrs`` and ``global_attrs``, with keys like ``"metadata.<key>"``
     - :ref:`cfgrib_attrs`
   * - ``encode_cf``
     - No equivalent. The options ``decode_times``, ``decode_timedelta`` and ``add_geo_coords`` switch off parts of the decoding, but the result is not the same.
     - :ref:`cfgrib_attrs`
   * - ``squeeze``
     - ``squeeze``, with ``ensure_dims`` and ``dims_as_attrs``. Dimensions of size 1 are dropped, not kept as scalar coordinates.
     - :ref:`cfgrib_squeeze`
   * - ``time_dims``
     - ``time_dims``, with other names: ``forecast_reference_time``, ``step``, ``valid_time``, ``date`` and ``time``
     - :ref:`cfgrib_time`
   * - ``errors``
     - No equivalent. Use ``allow_holes`` or ``split_dims`` instead.
     - :ref:`cfgrib_holes`
   * - ``indexpath``
     - No equivalent. earthkit-data writes no index files.
     - :ref:`cfgrib_index`
   * - ``extra_coords``
     - ``aux_coords``. For ``valid_time`` use ``add_valid_time_coord=True``.
     - :ref:`cfgrib_time`
   * - ``coords_as_attributes``
     - ``dims_as_attrs``
     - :ref:`cfgrib_squeeze`
   * - ``values_dtype``
     - ``dtype``
     - :ref:`cfgrib_dtype_lazy`
   * - ``ignore_keys``
     - No equivalent in the "earthkit" engine. It works with ``to_xarray(engine="cfgrib")``.
     - :ref:`cfgrib_open`
   * - ``cache_geo_coords``
     - No equivalent
     -
   * - ``lock``
     - No equivalent
     -
   * - ``drop_variables``
     - ``drop_variables`` (the same name)
     -
   * - ``chunks``
     - ``chunks`` (the same name). It works with ``to_xarray()`` and with ``xr.open_dataset()``.
     - :ref:`cfgrib_dtype_lazy`
   * - ``cfgrib.open_datasets()``
     - ``split_dims``
     - :ref:`cfgrib_split`
   * - ``cfgrib.open_file()``
     - The fieldlist methods. For example, ``dict(fl.to_xarray().sizes)`` gives the sizes of the dimensions.
     - :ref:`cfgrib_lowlevel`
   * - ``FileStream``
     - Iterate over a fieldlist and use ``field.get()``
     - :ref:`cfgrib_lowlevel`
   * - ``cf2cdm.translate_coords()``
     - ``rename_dims`` and xarray methods
     - :ref:`cfgrib_rename`
   * - ``to_grib()``
     - ``to_target("file", ...)``
     - :ref:`cfgrib_write`
   * - Command line (``python -m cfgrib``)
     - No equivalent. Use the Python code.
     - :ref:`cfgrib_cli`


.. _cfgrib_varnames:

Variable names
--------------

cfgrib names the variables with the ecCodes key ``cfVarName``. For the 2 metre temperature this is ``t2m``.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            ds = xr.open_dataset("test.grib", engine="cfgrib")
            # variables: t2m, msl

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_varnames.py
           :language: python
           :end-before: # checks

**Differences**

- earthkit-data names the variables with the ecCodes key ``shortName``. For the 2 metre temperature this is ``2t``. The name ``2t`` is not a valid Python name, so write ``ds["2t"]`` and not ``ds.2t``.
- Set ``variable_key="metadata.cfVarName"`` to get the cfgrib names. The data in ``ds["2t"]`` and ``ds_cf["t2m"]`` are the same.


.. _cfgrib_select:

Selecting fields (filter_by_keys)
---------------------------------

With cfgrib, ``filter_by_keys`` reads only the messages that match. A list of values means "any of these values".

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            path = "mixed_pl_sfc.grib"

            # by parameter
            ds_t = xr.open_dataset(
                path, engine="cfgrib", backend_kwargs={"filter_by_keys": {"shortName": "t"}}
            )

            # by level
            ds_500 = xr.open_dataset(
                path, engine="cfgrib", backend_kwargs={"filter_by_keys": {"level": 500}}
            )

            # by a list of values, combining two keys
            ds_tu = xr.open_dataset(
                path,
                engine="cfgrib",
                backend_kwargs={"filter_by_keys": {"shortName": ["t", "u"], "level": [500, 850]}},
            )

            # by any ecCodes key
            ds_sfc = xr.open_dataset(
                path, engine="cfgrib", backend_kwargs={"filter_by_keys": {"typeOfLevel": "surface"}}
            )

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_select.py
           :language: python
           :end-before: # checks

**Differences**

- In earthkit-data you select the fields first with ``fl.sel()`` and convert them afterwards with ``to_xarray()``.
- ``sel()`` accepts the earthkit-data keys, such as ``parameter.variable`` and ``vertical.level``. For any other ecCodes key, add the prefix ``metadata.``, for example ``metadata.typeOfLevel``.
- A list of values means "any of these values", as in cfgrib. Several keys are combined: a field must match all of them.
- When only one level is selected, the ``level`` dimension is dropped. In cfgrib it stays as a scalar coordinate (``isobaricInhPa=500.0``).
- The names of the variables follow the rules in :ref:`cfgrib_varnames`. For example, the surface selection gives ``2t`` and ``msl`` in earthkit-data and ``t2m`` and ``msl`` in cfgrib.
- If a file does not form a hypercube, cfgrib suggests ``filter_by_keys`` in its error message. In earthkit-data see :ref:`cfgrib_split`.


.. _cfgrib_time:

Time dimensions and valid_time
------------------------------

By default, cfgrib uses the dimensions ``time`` (the reference time) and ``step``. It always adds the coordinate ``valid_time``, the sum of the two. The option ``time_dims`` changes the dimensions.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            # dimensions time and step, coordinate valid_time
            ds = xr.open_dataset("pl.grib", engine="cfgrib")

            # one dimension with the valid time
            ds = xr.open_dataset(
                "pl.grib", engine="cfgrib", backend_kwargs={"time_dims": ("valid_time",)}
            )

            # date and time as separate dimensions
            ds = xr.open_dataset(
                "pl.grib",
                engine="cfgrib",
                backend_kwargs={"time_dims": ("dataDate", "dataTime", "step")},
            )

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_time.py
           :language: python
           :end-before: # checks

**Differences**

- The reference time dimension is called ``forecast_reference_time``, not ``time``. Its values are ``datetime64``, and the ``step`` values are ``timedelta64``.
- earthkit-data does not add ``valid_time`` by default. Use ``add_valid_time_coord=True``. The new coordinate has the dimensions ``(forecast_reference_time, step)``. The dimensions of the dataset do not change.
- ``time_dims=["valid_time"]`` gives one dimension with all valid times (8 in the example). It is the equivalent of the cfgrib setting ``("valid_time",)``. The cfgrib setting ``("time", "valid_time")`` is different: it makes both ``time`` and ``valid_time`` dimensions.
- The names that ``time_dims`` accepts are ``forecast_reference_time``, ``step``, ``valid_time``, ``date`` and ``time``.
- With ``time_dims=["date", "time", "step"]``, ``date`` has ``datetime64`` values, and ``time`` and ``step`` have ``timedelta64`` values (here 0 and 12 hours, and 0 and 6 hours). In cfgrib, ``dataDate`` and ``dataTime`` are plain integers (for example ``20240603`` and ``1200``).
- If you set ``decode_times=False``, the dimensions ``date`` and ``time`` hold Python ``datetime.date`` and ``datetime.time`` objects. They hold integers only with ``profile="grib"``.
- The cfgrib option ``extra_coords`` adds a coordinate from a GRIB key. In earthkit-data use ``aux_coords``. For ``valid_time`` it is simpler to use ``add_valid_time_coord=True``. See the tutorial :ref:`/tutorials/xr_engine/xarray_engine_aux_coords.ipynb`.


.. _cfgrib_levels:

Vertical levels
---------------

cfgrib names the vertical dimension after the level type. For pressure levels the name is ``isobaricInhPa``. The values are ``float64``. Pressure levels are in decreasing order.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            ds = xr.open_dataset("tuv_pl.grib", engine="cfgrib")
            # dimension isobaricInhPa: 1000, 850, 700, 500, 400, 300

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_levels.py
           :language: python
           :end-before: # checks

**Differences**

- By default, the dimension is called ``level`` for all level types. The values are integers in increasing order (300, 400, ..., 1000). To get the cfgrib order, use ``ds.sortby("level", ascending=False)``.
- ``level_dim_mode="level_per_type"`` makes one dimension per level type, named after the earthkit-data level type. For pressure levels the name is ``pressure``.
- With ``profile="grib"`` and ``level_dim_mode="level_per_type"``, the name is the ecCodes key ``typeOfLevel``, as in cfgrib: ``isobaricInhPa``.
- ``level_dim_mode="level_and_type"`` makes one dimension, called ``level_and_type``, with string values such as ``"500pressure"``.
- For more details see :ref:`level dimension modes <xr_level_dim_modes>`.


.. _cfgrib_ensemble:

Ensemble members
----------------

In cfgrib, the ensemble dimension is called ``number``, and its labels are integers. A control forecast and perturbed members have a different ``dataType``. So cfgrib cannot put them in one Dataset.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import cfgrib
            import xarray as xr

            # without filter_by_keys this file raises
            # DatasetBuildError: multiple values for unique key

            # perturbed members 1 and 2: dimension "number" with the labels 1 and 2
            ds_pf = xr.open_dataset(
                "ens_cf_pf.grib", engine="cfgrib", backend_kwargs={"filter_by_keys": {"dataType": "pf"}}
            )

            # control forecast: "number" is a scalar coordinate with the value 0
            ds_cf = xr.open_dataset(
                "ens_cf_pf.grib", engine="cfgrib", backend_kwargs={"filter_by_keys": {"dataType": "cf"}}
            )

            # or both, as a list of two datasets
            datasets = cfgrib.open_datasets("ens_cf_pf.grib")

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_ensemble.py
           :language: python
           :end-before: # checks

**Differences**

- earthkit-data puts the control forecast and the perturbed members into one Dataset. The dimension is called ``member``. Its labels are strings: ``"0"``, ``"1"`` and ``"2"``. Select a member with ``ds["t"].sel(member="1")``.
- To get cfgrib's integer labels and the name ``number``, take the labels from the ecCodes key ``number`` with ``dim_roles={"member": "metadata.number"}``. Then rename the dimension with ``rename_dims={"member": "number"}``. The name of the dimension role is ``member``.
- With ``profile="grib"`` or ``profile="mars"``, the labels of the ``member`` dimension are integers too.
- See :ref:`ensemble member dimension <xr_ensemble_member_dim>` for more details.


.. _cfgrib_squeeze:

Dimensions of size 1 (squeeze)
------------------------------

By default (``squeeze=True``), cfgrib does not make a dimension of size 1. It keeps the coordinate as a scalar coordinate, so no information is lost. With ``coords_as_attributes``, cfgrib stores the value in a variable attribute instead.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            # number, time, step and valid_time are scalar coordinates
            ds = xr.open_dataset("tuv_pl.grib", engine="cfgrib")

            # all of them are dimensions of size 1
            ds = xr.open_dataset(
                "tuv_pl.grib", engine="cfgrib", backend_kwargs={"squeeze": False}
            )

            # step becomes the variable attribute GRIB_step
            ds = xr.open_dataset(
                "tuv_pl.grib", engine="cfgrib", backend_kwargs={"coords_as_attributes": ["step"]}
            )

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_squeeze.py
           :language: python
           :end-before: # checks

**Differences**

- By default, earthkit-data drops a dimension of size 1 completely. The dataset has no ``step`` and no ``forecast_reference_time`` coordinate. The values are not kept as scalar coordinates.
- ``squeeze=False`` keeps all of them as dimensions of size 1. earthkit-data has more of these than cfgrib: in the example ``member``, ``forecast_reference_time``, ``step`` and ``level_type``. cfgrib has ``number``, ``time`` and ``step``.
- ``ensure_dims=["step"]`` keeps only the listed dimensions.
- ``dims_as_attrs=["forecast_reference_time"]`` stores the value of the dropped dimension in the attributes of the variables. This is similar to the cfgrib option ``coords_as_attributes``. In cfgrib the attribute name has the prefix ``GRIB_``, and its value is a list. In earthkit-data the attribute name is the name of the dimension, and the value is the dropped value, for example ``"2018-08-01T12:00:00"``.
- With cfgrib ``coords_as_attributes=["step"]``, the coordinate ``valid_time`` also disappears, because cfgrib needs ``step`` to make it.
- For more details see :ref:`squeeze and ensure_dims <xr_squeeze_and_ensure_dims>` and :ref:`dims as attributes <xr_dims_as_attrs>`.


.. _cfgrib_attrs:

Attributes (read_keys, encode_cf)
---------------------------------

cfgrib puts the values of many GRIB keys into the attributes, with the prefix ``GRIB_``. The option ``read_keys`` adds more keys.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr

            # variable attributes: GRIB_* keys, long_name, units, standard_name
            # dataset attributes: GRIB_edition, GRIB_centre, ..., Conventions, institution, history
            ds = xr.open_dataset("test.grib", engine="cfgrib")

            # adds the variable attribute GRIB_experimentVersionNumber
            ds = xr.open_dataset(
                "test.grib",
                engine="cfgrib",
                backend_kwargs={"read_keys": ["experimentVersionNumber"]},
            )

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_attrs.py
           :language: python
           :end-before: # checks

**Differences**

- By default, earthkit-data does not write ``GRIB_*`` attributes. The variables have the CF attributes ``long_name``, ``units`` and ``standard_name`` (when there is one), the attribute ``level_type`` and the attribute ``_earthkit``. The dataset has ``Conventions`` and ``institution``.
- The units are spelled differently: ``kelvin`` and ``pascal`` in earthkit-data, ``K`` and ``Pa`` in cfgrib.
- ``Conventions`` is ``CF-1.8`` and ``institution`` is ``ECMWF``. In cfgrib, ``Conventions`` is ``CF-1.7``, ``institution`` is the long name of the centre, and there is also a ``history`` attribute.
- cfgrib sets ``standard_name`` to ``unknown`` when GRIB has no CF name. earthkit-data leaves the attribute out. For example, ``2t`` has no ``standard_name``, and ``msl`` has ``air_pressure_at_mean_sea_level``.
- The cfgrib option ``read_keys`` is ``variable_attrs`` in earthkit-data. The name of the attribute is the key without the prefix ``metadata.``. The list replaces the default list, so name the CF attributes again if you want to keep them. The option ``global_attrs`` does the same for the attributes of the dataset. An entry such as ``{"Conventions": "CF-1.8"}`` sets a fixed value.
- If a key has different values in different fields, cfgrib ``read_keys`` and earthkit-data ``variable_attrs`` both use the value of the first field. To keep all the values, make the key a dimension with ``extra_dims``. In the example, the data hold two experiments. Without ``extra_dims`` the call fails, because the fields do not form a hypercube. cfgrib reads only one of two such experiments, without a message. To select one, use ``filter_by_keys``.
- The attribute ``_earthkit`` holds a GRIB message and is long. earthkit-data needs it to write GRIB from the dataset (see :ref:`cfgrib_write`). Use ``add_earthkit_attrs=False`` if you do not need it.
- ``profile="grib"`` adds the ecCodes key ``typeOfLevel`` instead of ``level_type``.
- cfgrib ``encode_cf`` chooses which parts of the data are converted to CF. With ``encode_cf=()``, cfgrib gives GRIB-style names, such as ``dataDate`` and ``dataTime``, and a flat ``values`` dimension for the grid. earthkit-data has no equivalent option. The options ``decode_times``, ``decode_timedelta`` and ``add_geo_coords`` switch off parts of the decoding, but the names of the dimensions stay the same.
- See the profiles for more details: :ref:`earthkit profile <xr_profile_earthkit>`, :ref:`grib profile <xr_profile_grib>` and :ref:`mars profile <xr_profile_mars>`.


.. _cfgrib_split:

Files that are not one hypercube (open_datasets)
------------------------------------------------

Some files cannot be one Dataset. For example, the file has pressure levels and model levels, or fields on different grids. ``xr.open_dataset()`` raises a ``DatasetBuildError`` for them. ``cfgrib.open_datasets()`` splits the file by itself and returns a list of datasets. It splits on several GRIB keys, such as ``paramId``, ``typeOfLevel``, ``stepType``, ``gridType``, ``numberOfPoints`` and ``dataType``.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import cfgrib

            # pressure levels and model levels: a list of 2 datasets
            datasets = cfgrib.open_datasets("mixed_pl_ml.grib")

            # three different grids: a list of 3 datasets
            datasets = cfgrib.open_datasets("grids_3.grib")

            # two latitude-longitude grids with different resolutions: a list of 2 datasets
            datasets = cfgrib.open_datasets("different_grid_resolutions.grib")

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_split.py
           :language: python
           :end-before: # checks

**Differences**

- earthkit-data does not split by itself. You give the keys with ``split_dims``. It works with ``to_xarray()`` but not with ``xr.open_dataset()``.
- The result is a tuple. The first item is the list of datasets. The second item is a list with the key values of each dataset.
- Without ``split_dims``, earthkit-data raises a ``ValueError``. For mixed level types the message is ``Dimension 'level_type' of variable 't' cannot have multiple values``. For fields on different grids it is ``Fields do not have the same grid geometry``.
- Mixed level types: split on ``vertical.level_type``. The example gives 2 datasets, with the keys ``hybrid`` and ``pressure``. Each has the variables ``t`` and ``u``.
- Different grids: split on ``geography.unique_grid_id``. It gives 3 datasets for ``grids_3.grib`` and 2 datasets for ``different_grid_resolutions.grib``. The key values are hash strings, so do not rely on the order of the datasets.
- ``geography.grid_type`` separates grids of different types. It works for ``grids_3.grib``. It does not work for two grids of the same type with different resolutions. Use ``geography.unique_grid_id`` there.
- In ``grids_3.grib``, the two grids that are not latitude-longitude grids (reduced Gaussian and HEALPix) give a flat ``values`` dimension (5248 and 3072 values). cfgrib gives the same.
- Variables on different levels are another case. See :ref:`cfgrib_holes`.
- See also the tutorial :ref:`/tutorials/xr_engine/xarray_engine_split.ipynb`.


.. _cfgrib_holes:

Missing fields (holes)
----------------------

cfgrib fills a true hole with NaN, without a message. A true hole is one missing field in an otherwise complete set of fields. A variable that is on other levels than the rest is a different case: cfgrib skips it and logs an error message. With ``errors="raise"``, cfgrib raises a ``DatasetBuildError`` instead.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import cfgrib
            import xarray as xr

            # holey.grib is not a sample file: it is a copy of pl.grib without its
            # first field (t at 700 hPa, first time, step 0).
            # The missing field is filled with NaN, without a message.
            ds = xr.open_dataset("holey.grib", engine="cfgrib")

            # t and v are on 6 levels, u on 2 levels: the dataset has t and v only.
            # cfgrib logs "skipping variable: paramId==131 shortName='u'"
            ds = xr.open_dataset("tuv_pl_holes.grib", engine="cfgrib")

            # a list of 2 datasets: t and v (6 levels), and u (2 levels)
            datasets = cfgrib.open_datasets("tuv_pl_holes.grib")

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_holes.py
           :language: python
           :end-before: # checks

**Differences**

- A true hole: earthkit-data raises a ``ValueError`` ("Input does not form a full hypercube"). With ``allow_holes=True`` it fills the hole with NaN. In the example, ``t`` has exactly one field of NaN (19 x 36 = 684 values), at the first time, step 0 and level 700. The variable ``r`` has no NaN.
- Variables on different levels: earthkit-data raises a ``ValueError`` (``Variable "u" has inconsistent dimension "vertical.level"``). With ``allow_holes=True``, ``u`` is NaN on the levels where it is missing (300, 400, 850 and 1000 hPa in the example). The variables ``t`` and ``v`` have no NaN.
- Or split the data, so that each variable gets its own dataset: ``split_dims=["parameter.variable"]``. In the example the datasets have 6, 2 and 6 levels. This is similar to ``cfgrib.open_datasets()``.
- The cfgrib option ``errors`` does not change how cfgrib treats a true hole: it fills the hole with NaN for ``"ignore"``, ``"warn"`` and ``"raise"``. earthkit-data has no equivalent of ``errors``. Use ``allow_holes`` or ``split_dims``.
- See also the tutorial :ref:`/tutorials/xr_engine/xarray_engine_holes.ipynb`.


.. _cfgrib_dtype_lazy:

Data type, lazy loading and dask
--------------------------------

cfgrib reads the data as ``float32``. The data are loaded lazily, when you use them. With ``chunks``, xarray makes dask arrays.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import numpy as np
            import xarray as xr

            # float32 data
            ds = xr.open_dataset("pl.grib", engine="cfgrib")

            # float64 data
            ds = xr.open_dataset(
                "pl.grib", engine="cfgrib", backend_kwargs={"values_dtype": np.dtype("float64")}
            )

            # dask arrays, one chunk per level
            ds = xr.open_dataset("pl.grib", engine="cfgrib", chunks={"isobaricInhPa": 1})

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_dtype_lazy.py
           :language: python
           :end-before: # checks

**Differences**

- The default data type is ``float64``, not ``float32``. Use ``dtype="float32"`` to change it. In the example, the largest difference between the two is below 0.001 (for values of about 250 K).
- Both libraries load the data lazily by default. In earthkit-data, ``lazy_load=False`` reads all the data into memory at once.
- ``chunks`` works with ``to_xarray()`` and with ``xr.open_dataset(fl, engine="earthkit", chunks=...)``. The result is a dask array. In the example, ``chunks={"level": 1}`` gives the chunks ``((4,), (2,), (1, 1), (19,), (36,))``. The values do not change.
- With cfgrib, use ``np.dtype("float64")`` and not ``np.float64`` in ``values_dtype``. With cfgrib 0.9.15.1 and xarray 2026.12.0 the second form raised a ``TypeError``.
- For more details see the tutorial :ref:`/tutorials/xr_engine/xarray_engine_chunks.ipynb`.


.. _cfgrib_rename:

Renaming like cf2cdm
--------------------

The function ``cf2cdm.translate_coords()`` renames the dimensions of a cfgrib Dataset. It follows the model of ECMWF or of the Climate Data Store (CDS). ``cf2cdm.ECMWF`` renames the vertical dimension to ``level`` (in hPa, in decreasing order) and keeps ``time`` and ``number``. ``cf2cdm.CDS`` does more. It renames ``time`` to ``forecast_reference_time``, ``step`` to ``leadtime``, ``isobaricInhPa`` to ``plev``, ``latitude`` to ``lat``, ``longitude`` to ``lon``, ``number`` to ``realization`` and ``valid_time`` to ``time``. It also converts the pressure to Pa and makes the latitude increasing.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import cf2cdm
            import xarray as xr

            ds = xr.open_dataset("pl.grib", engine="cfgrib")
            ds_ecmwf = cf2cdm.translate_coords(ds, cf2cdm.ECMWF)
            ds_cds = cf2cdm.translate_coords(ds, cf2cdm.CDS)

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_rename.py
           :language: python
           :end-before: # checks

**Differences**

- ``rename_dims`` only renames. It does not convert units, change the order of the values or rename coordinates that are not dimensions. Use xarray methods for these tasks, as the example does.
- ECMWF names: the vertical dimension is already called ``level`` in earthkit-data. Rename ``forecast_reference_time`` to ``time`` with ``rename_dims``. The levels are 500, 700 (increasing). ``sortby("level", ascending=False)`` makes them 700, 500, as in cfgrib.
- CDS names: ``rename_dims`` gives the dimensions ``forecast_reference_time``, ``leadtime``, ``plev``, ``lat`` and ``lon``. But ``plev`` is still in hPa (500, 700), and ``lat`` still starts at 90.
- The xarray lines of the example do the rest. They multiply ``plev`` by 100 and set its ``units`` to ``Pa``. They sort ``lat`` in increasing order and ``plev`` in decreasing order. After that, ``plev`` is 70000, 50000 and ``lat`` runs from -90 to 90.
- ``valid_time`` is a coordinate, not a dimension, so ``rename_dims`` does not change it. Use the xarray method ``rename_vars``. The example gives it the name ``time``. It has the dimensions ``(forecast_reference_time, leadtime)``.
- This file has no ensemble members. For ensemble data, add the member dimension to ``rename_dims``. For the dimension ``member`` see :ref:`cfgrib_ensemble`.


.. _cfgrib_write:

Writing netCDF and GRIB
-----------------------

With cfgrib, you write netCDF with the xarray method ``to_netcdf()``. cfgrib can also write GRIB with ``to_grib()``, but this function is experimental. In our tests with cfgrib 0.9.15.1 and xarray 2026.12.0 it failed with ``AttributeError: module 'xarray.backends.api' has no attribute '_validate_dataset_names'``.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import xarray as xr
            from cfgrib.xarray_to_grib import to_grib

            ds = xr.open_dataset("tuv_pl.grib", engine="cfgrib")

            # netCDF: the GRIB_* attributes are written to the file
            ds.to_netcdf("cfgrib.nc")

            # GRIB: experimental
            to_grib(ds, "cfgrib.grib")

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_write.py
           :language: python
           :end-before: # checks

**Differences**

- netCDF: ``ds.to_netcdf()`` works as before. The attribute ``_earthkit`` of the variables is written to the file too. ``ds.earthkit.to_netcdf(path, remove_earthkit_attrs=True)`` leaves it out and does not change the dataset. Or use ``add_earthkit_attrs=False`` in ``to_xarray()``. The unit stays ``kelvin``.
- GRIB: use ``to_target("file", path)``. It writes the fields of a fieldlist. The target ``"file"`` also works for a dataset made by earthkit-data: ``ds.earthkit.to_target("file", path)``. Then the attribute ``_earthkit`` provides the GRIB metadata, and the values come from the dataset. See :ref:`targets <targets>` and :ref:`Converting Xarray to GRIB <xr_to_grib>`.
- Without the attribute ``_earthkit`` a dataset cannot be written as GRIB. The call raises a ``ValueError`` that names the attribute.
- In the example, both GRIB files have 18 fields with the same values. The dataset writes the fields ordered by variable and then by level. This is not the order of the original file, so order the fields (for example with ``order_by()``) before you compare them.
- See also :ref:`Converting GRIB to NetCDF <xr_grib_to_netcdf>`.


.. _cfgrib_lowlevel:

Low-level access
----------------

With cfgrib, you can loop over the GRIB messages of a file with ``FileStream``. You must use ``.items()``: a loop over the stream itself raises ``NotImplementedError``. The function ``cfgrib.open_file()`` returns a cfgrib ``Dataset``. It is not an xarray Dataset. It has the attributes ``dimensions`` and ``variables``.

.. list-table::
   :header-rows: 0

   * - cfgrib
   * -

        .. code-block:: python

            import cfgrib
            from cfgrib.messages import FileStream

            for offset, msg in FileStream("tuv_pl.grib").items():
                print(offset, msg["shortName"], msg["level"], msg["typeOfLevel"], msg["paramId"])

            ds = cfgrib.open_file("tuv_pl.grib")
            print(ds.dimensions)

   * - earthkit-data
   * -

        .. literalinclude:: include/cfgrib_lowlevel.py
           :language: python
           :end-before: # checks

**Differences**

- A fieldlist is a sequence of fields. Loop over it, or slice it, for example ``fl[:3]``. Use ``field.get(key)`` to read a value.
- For any ecCodes key, add the prefix ``metadata.``, for example ``metadata.shortName``. To read several keys at once, give a list of keys. ``metadata.offset`` is the position of the message in the file. For the first three messages of the example it is 0, 240 and 480, as with ``FileStream.items()``.
- A key that does not exist gives the ``default`` if you set one, and ``None`` if you do not. There is no error.
- ``fl.unique()``, ``fl.sel()``, ``fl.order_by()`` and ``fl.ls()`` replace most of the loops you write with cfgrib. ``fl.unique()`` returns a dict. ``fl.ls()`` returns a pandas DataFrame with one row per field.
- ``fl.unique("vertical.level")`` lists the levels in the order of the file (1000, 850, ..., 300). The dataset has them in increasing order.
- ``cfgrib.open_file(path).dimensions`` is ``dict(fl.to_xarray().sizes)`` in earthkit-data.


.. _cfgrib_index:

Index files
-----------

cfgrib writes an index file next to the GRIB file, for example ``tuv_pl.grib.5b7b6.idx``. It reads the index again the next time you open the file, if the GRIB file is not newer. The option ``indexpath`` sets the path. With ``indexpath=""`` cfgrib does not read or write an index file.

earthkit-data writes no index files and no other files next to the GRIB file. So you can remove ``indexpath`` from your code. There is nothing to configure.

earthkit-data can store the positions of the GRIB messages in its cache directory. This is off by default. You switch it on with the config option ``use-message-position-index-cache``, and it needs an active cache, for example the cache policy ``user``. It does not write files next to the GRIB file. See :ref:`caching <caching>` and :ref:`config <config>`.


.. _cfgrib_cli:

Command-line tools
------------------

cfgrib has a command-line tool. For example, ``python -m cfgrib to_netcdf input.grib -o output.nc`` converts a GRIB file to netCDF, and ``python -m cfgrib dump input.grib`` prints the Dataset.

earthkit-data has no command-line tool for this. Use Python instead.

.. code-block:: python

    import earthkit.data as ekd

    ds = ekd.from_source("file", "input.grib").to_fieldlist().to_xarray()
    ds.to_netcdf("output.nc")

    # or, without the "_earthkit" attribute in the file
    ds.earthkit.to_netcdf("output_clean.nc", remove_earthkit_attrs=True)

See :ref:`cfgrib_write` for the attribute ``_earthkit``.


Migration checklist
-------------------

- Open the data with ``xr.open_dataset(path, engine="earthkit")`` or with ``fl.to_xarray()``. To migrate step by step, start with ``fl.to_xarray(engine="cfgrib")`` and compare the results (:ref:`cfgrib_open`).
- Check the names of the variables. Use ``variable_key="metadata.cfVarName"`` to keep the cfgrib names (:ref:`cfgrib_varnames`).
- Check the names of the dimensions: ``time`` is ``forecast_reference_time``, ``number`` is ``member``, and the level dimension is ``level``. Change them with ``rename_dims``, ``dim_roles`` and ``level_dim_mode`` (:ref:`cfgrib_time`, :ref:`cfgrib_levels`, :ref:`cfgrib_ensemble`).
- Add ``add_valid_time_coord=True`` if your code uses ``valid_time``.
- Replace ``filter_by_keys`` with ``fl.sel()`` (:ref:`cfgrib_select`).
- Replace ``cfgrib.open_datasets()`` with ``split_dims``, and give the keys to split on. Read the error message if the call fails (:ref:`cfgrib_split`).
- For files with missing fields, use ``allow_holes=True`` or ``split_dims=["parameter.variable"]`` (:ref:`cfgrib_holes`).
- Dimensions of size 1 are dropped, and there are no scalar coordinates. Use ``ensure_dims`` to keep a dimension, or ``dims_as_attrs`` to keep its value as an attribute (:ref:`cfgrib_squeeze`).
- Check the data type. Use ``dtype="float32"`` if you need the cfgrib type, for example to save memory (:ref:`cfgrib_dtype_lazy`).
- Replace the ``GRIB_*`` attributes with ``variable_attrs`` and ``global_attrs``. The units are spelled differently, and the data have the attribute ``_earthkit`` (:ref:`cfgrib_attrs`).
- Write GRIB with ``to_target("file", path)``. Write netCDF with ``to_netcdf()``. Use ``remove_earthkit_attrs=True`` if you do not want ``_earthkit`` in the file (:ref:`cfgrib_write`).
- Remove ``indexpath`` and any code that reads ``.idx`` files (:ref:`cfgrib_index`).
- Replace the loops over ``FileStream`` with loops over the fieldlist (:ref:`cfgrib_lowlevel`).


Further reading
---------------

- :ref:`Xarray engine: overview <xr_engine>`
- :ref:`Predefined dimensions and dimension roles <xr_dim_roles>`
- :ref:`Temporal dimensions <xr_time_dims>`
- :ref:`Level dimension modes <xr_level_dim_modes>`
- :ref:`Squeeze and ensure_dims <xr_squeeze_and_ensure_dims>`
- :ref:`Dimensions as attributes <xr_dims_as_attrs>`
- :ref:`Xarray engine: profiles <xr_profile>`, with the :ref:`earthkit <xr_profile_earthkit>`, :ref:`grib <xr_profile_grib>` and :ref:`mars <xr_profile_mars>` profiles
- :ref:`Xarray engine examples <xr_engine_examples>`
- The :xref:`cfgrib` documentation
