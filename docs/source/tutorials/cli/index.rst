.. _cli_examples:

Command line interface
++++++++++++++++++++++

These pages describe the commands earthkit-data provides through the shared
``earthkit`` command line interface, with examples of using them. See
:ref:`cli` for the principles all the commands follow, and
:ref:`cli_sources_targets` for the ways to give their sources and targets.

.. toctree::
    :maxdepth: 1

    ls
    convert
    sel
    isel
    order_by

The commands can be chained with pipes, using ``-`` as the source or target:

.. code-block:: bash

   cat input.grib | earthkit order_by - - --key vertical.level | earthkit sel - selected.grib --parameter.variable t

Use ``earthkit COMMAND --help`` to display the syntax and options of a command,
and ``earthkit info`` to list the commands of all the installed earthkit
packages.
