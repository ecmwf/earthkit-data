.. _cli:

Command line interface
======================

Installing earthkit-data makes a set of commands available through the shared
``earthkit`` command line interface. This page describes the principles these
commands follow. For the commands available, their options and examples of using
them, see the :ref:`command line interface tutorials <cli_examples>`.

One entry point for all earthkit packages
-----------------------------------------

The ``earthkit`` command itself, and the ``earthkit info`` command listing the
installed earthkit packages and their commands, are provided by earthkit-utils.
Each earthkit package registers its own commands on it, so the commands of all
the installed packages are run as ``earthkit COMMAND``, and share the same
conventions for their arguments. Use ``earthkit COMMAND --help`` to display the
syntax and options of a command.

Counterparts of the Python API
------------------------------

The commands are thin wrappers around the earthkit-data Python API, and behave
as the methods they mirror do. For example, ``earthkit ls`` corresponds to the
``ls()`` method of a FieldList, ``earthkit sel`` to ``sel()``,
``earthkit order_by`` to ``order_by()`` and ``earthkit convert`` to
:ref:`to_xarray() <xr_engine>`.

The source is read with the same :ref:`data sources <data-sources>` as
:func:`from_source`, and its format decides how it is handled: GRIB data is
processed as a FieldList, BUFR data as a FeatureList and NetCDF data as an Xarray
dataset. Options use the metadata keys accepted by the corresponding Python
methods. Arguments that only make sense in Python, such as remapping
dictionaries or callables, are not exposed on the command line.

.. _cli_sources_targets:

Sources and targets
-------------------

The commands take a ``SOURCE`` and, apart from ``ls``, a ``TARGET``, given in
the same way as for the other ``earthkit`` commands, as ``[NAME:]VALUE``:

* A file path, e.g. ``input.grib``, is the same as ``file:input.grib``. Glob
  patterns such as ``'data/*.grib'`` are allowed for the source.
* Any other earthkit-data source can be used, e.g. ``url:https://myhost.int/file.grib``
  or a JSON request such as ``'mars:{"param": "2t", "levtype": "sfc"}'``.
* Several sources are merged, e.g. ``earthkit sel a.grib b.grib selected.grib ...``.
* ``-`` reads GRIB data from stdin, or writes to stdout.

A target file must differ from the source files, including through symbolic or
hard links. An existing target file may be overwritten. The target suffix
determines the output format through the available file encoders; use the same
format as the source when selecting or reordering without format conversion.

Composable commands
-------------------

Each command does one thing, and reading from stdin and writing to stdout lets
commands be chained with pipes, and combined with other command line tools:

.. code-block:: bash

   cat input.grib | earthkit order_by - - --key vertical.level | earthkit sel - selected.grib --parameter.variable t

See the :ref:`command line interface tutorials <cli_examples>` for each command
in detail.
