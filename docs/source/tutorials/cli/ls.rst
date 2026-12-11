Listing data with ls
====================

``earthkit ls`` prints a metadata summary table of the contents of a source:
the fields of GRIB or NetCDF data, or the messages of BUFR data. It is the
command line counterpart of the ``ls`` method of a FieldList or a FeatureList.

Syntax
------

.. code-block:: bash

   earthkit ls SOURCE [--num N] [--keys KEYS] [--extra-keys KEYS] [--cubes]

See :ref:`cli_sources_targets` for the forms of ``SOURCE``.

Options
-------

``--num N``
   Number of items to list. A positive value lists from the front, a negative
   value from the back. All items are listed if not given.

``--keys KEYS``
   Metadata keys to show **instead of** the default set. Comma-separated or
   repeated, so ``--keys parameter.variable,vertical.level`` is the same as
   ``--keys parameter.variable --keys vertical.level``.

``--extra-keys KEYS``
   Metadata keys to show **on top of** the default set. Comma-separated or
   repeated.

``--cubes``
   Group the items into hypercubes, instead of printing a table. Each hypercube
   lists the values of each key, and the items of a hypercube are all the
   combinations of these values. When several items have the same values for
   all the keys, the number of items is shown above the hypercube.

Examples
--------

.. code-block:: bash

   earthkit ls input.grib
   earthkit ls input.grib --num 5
   earthkit ls input.grib --num -2
   earthkit ls input.grib --keys parameter.variable,vertical.level
   earthkit ls input.grib --extra-keys metadata.paramId
   earthkit ls input.grib --cubes
   earthkit ls 'data/*.grib'
   cat input.grib | earthkit ls -

With ``tuv_pl.grib``, which has the variables ``t``, ``u`` and ``v`` on 6
pressure levels, ``--cubes`` groups the 18 fields into a single hypercube:

.. code-block:: bash

   earthkit ls tuv_pl.grib --keys parameter.variable,vertical.level --cubes

.. code-block:: text

   parameter.variable  [t, u, v]
   vertical.level      [300, 400, 500, 700, 850, 1000]
