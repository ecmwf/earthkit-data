Converting data to Xarray with convert
======================================

``earthkit convert`` converts a source to an Xarray dataset with the earthkit
Xarray engine, and writes it to a target, e.g. a NetCDF or Zarr store. It is the
command line counterpart of :ref:`to_xarray() <xr_engine>`.

Syntax
------

.. code-block:: bash

   earthkit convert SOURCE TARGET [-p PROFILE ...]

See :ref:`cli_sources_targets` for the forms of ``SOURCE`` and ``TARGET``. The target suffix
determines the output format, e.g. ``.nc`` for NetCDF. With ``-`` as the
target, the dataset is written to stdout as NetCDF, which needs
`h5netcdf <https://h5netcdf.org>`_ or `SciPy <https://scipy.org>`_ to be
installed.

Profiles
--------

``-p/--profile`` selects the :ref:`profile <xr_profile>` used by the earthkit
Xarray engine. It can be:

* the name of a built-in profile, e.g. ``earthkit``, ``mars`` or ``grib``
* the path of a YAML or JSON file holding a custom profile

The option can be repeated, in which case the profiles are layered in order,
each overriding the options of the previous ones. The earthkit-data default
profile is used when no profile is given.

Profiles apply to GRIB data. Giving ``--profile`` with NetCDF input is an error,
as NetCDF data is opened with the standard Xarray NetCDF engine.

Examples
--------

.. code-block:: bash

   earthkit convert input.grib output.nc
   earthkit convert input.grib output.nc --profile mars
   earthkit convert input.grib output.nc -p earthkit -p my_profile.yaml
   cat input.grib | earthkit convert - output.nc

where ``my_profile.yaml`` overrides some options of the ``earthkit`` profile,
e.g.:

.. code-block:: yaml

   rename_variables:
     t: temperature
   add_valid_time_coord: true
