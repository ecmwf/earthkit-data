Deprecations
=============

.. _deprecated-1.4.1:

Version 1.4.1
-----------------

.. _deprecated-fdb-user-config:

The ``user_config`` option of the ``fdb`` source and target has been renamed to ``app_config``
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

``pyfdb`` has renamed the ``user_config`` option of ``pyfdb.FDB()`` to ``app_config``, and earthkit-data follows it. The ``user_config`` and ``userconfig`` kwargs of the ``fdb`` source and of the ``fdb`` target are still available for backward compatibility but are deprecated and will be removed in a future release. Use ``app_config`` instead. earthkit-data passes the configuration to ``pyfdb`` under the name the installed version expects, so ``app_config`` works with older ``pyfdb`` versions too. Note that before 1.4.1 the ``fdb`` target accepted neither ``app_config`` nor ``user_config``: such a kwarg was silently ignored when the target was created directly and raised an error when it was passed to :func:`to_target`. See :ref:`here <data-sources-fdb>` and :ref:`here <targets-fdb>` for details.

.. _deprecated-1.1.1:

Version 1.1.1
-----------------

.. _deprecated-wekeocds:

The ``wekecds`` source has been renamed to ``wekeo-cds``
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

This ``wekeocds`` source has been renamed to ``wekeo-cds``. The old name is still available for backward compatibility but will be removed in a future release. Users are encouraged to migrate the code to use the new name instead. See :ref:`here <data-sources-wekeo-cds>` for details on how to use the new source.

.. _deprecated-fdb-userconfig:

The ``userconfig`` option of the ``fdb`` source has been renamed to ``user_config``
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The ``userconfig`` kwarg of the ``fdb`` source has been renamed to ``user_config``. The old kwarg is still available for backward compatibility but is deprecated and will be removed in a future release. Users are encouraged to update their code to avoid using this kwarg. See :ref:`here <data-sources-fdb>` for details on how to use the new kwarg.


.. _deprecated-1.1.0:

Version 1.1.0
-----------------

.. _deprecated-levtype-grib-encoder:


The usage of the ``levtype`` ecCodes key is deprecated in the :ref:`grib_encoder`
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The usage of the ``levtype`` ecCodes key is deprecated in the :ref:`grib_encoder`. It has been read-only since ecCodes 2.33.0 and its use is discouraged. Use ``typeOfLevel`` instead. For backwards compatibility, the values ``'sfc'``, ``'pl'``, ``'ml'``, ``'pt'``, and ``'pv'`` are still accepted and silently mapped to the equivalent ``typeOfLevel`` value,
but this mapping will be removed in a future release.


.. _deprecated-multi-data-sources:

``MultiData.sources`` is deprecated
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The ``sources`` property of the :py:class:`earthkit.data.data.multi.MultiData` class is deprecated and will be removed in a future release. Access to the underlying sources in MultiData is no longer part of the public API.


.. _deprecated-0.15.0:

Version 0.15.0
-----------------

.. _deprecated-ens-dim-role:

The "ens" dimension role has been renamed to "number"
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The name of the ensemble member :ref:`dimension role <xr_dim_roles>` changed to "number" from "ens" in the ``dim_roles`` option of :py:meth:`~earthkit.data.indexing.xarray.XarrayMixIn.to_xarray`. The old name is still available for backward compatibility but will be removed in a future release.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_ens_dim_role.py

   * - New code
   * -

        .. literalinclude:: include/migrated_ens_dim_role.py


.. _deprecated-xarray-accessor-to-grib:

The "to_grib" method on the earthkit Xarray accessor is deprecated
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The :func:`to_grib` method on the ``earthkit`` Xarray accessor is deprecated. Use :func:`to_target` instead. The method is still available for backward compatibility but will be removed in a future release. See :ref:`/tutorials/xr_engine/xarray_engine_to_grib.ipynb` notebook for details on how to use the new API.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_xarray_earthkit_to_grib.py

   * - New code
   * -

        .. literalinclude:: include/migrated_xarray_earthkit_to_grib.py



.. _deprecated-0.13.0:

Version 0.13.0
-----------------

.. _deprecated-settings:

The "settings" has been renamed to :ref:`config <config>`
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The API did not change with the exception of ``settings.auto_save_settings``, which now is ``config.autosave``.
The "settings" object is still available for backward compatibility but will be removed in a future release.
Users are encouraged to migrate the code to use :ref:`config <config>` instead.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_settings.py

   * - New code
   * -

        .. literalinclude:: include/migrated_settings.py


.. _deprecated-auto-save-settings:

``settings.auto_save_settings`` is now ``config.autosave``
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

See details :ref:`here <deprecated-settings>`.


.. _deprecated-data-save:

Data object :func:`save` is deprecated
++++++++++++++++++++++++++++++++++++++++++++

This functionality is replaced by the :ref:`targets <targets>`.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_data_save.py

   * - New code
   * -

        .. literalinclude:: include/migrated_data_save.py


.. _deprecated-data-write:

Data object :func:`write` is deprecated
++++++++++++++++++++++++++++++++++++++++++++

This functionality is now replaced by the :ref:`targets <targets>`.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

       .. literalinclude:: include/deprec_data_write.py

   * - New code
   * -

       .. literalinclude:: include/migrated_data_write.py



.. _deprecated-new-grib-output:

:func:`new_grib_output` is deprecated
++++++++++++++++++++++++++++++++++++++++++++

:func:`new_grib_output` returns a new :py:class:`GribOutput` object. Its functionality is replaced by the :ref:`targets <targets>`.

.. warning::

    When using :func:`new_grib_output`, if the specified metadata does not contain the ``generatingProcessIdentifier`` key it is automatically set to ``255`` for the saved GRIB message. The new API does not have this behavior.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_new_grib_output.py

   * - New code
   * -

        .. literalinclude:: include/migrated_new_grib_output.py


The ``split_output=True`` option of  :func:`new_grib_output` is not supported by the :ref:`file <targets-file>` target but implemented by the :ref:`file-pattern <targets-file-pattern>` target.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_new_grib_output_split.py

   * - New code
   * -

        .. literalinclude:: include/migrated_new_grib_output_split.py


.. warning::

    When using :func:`new_grib_output` the ``{param}`` pattern substitutes the value of the ``"param"`` ecCodes key from the GRIB header. However, with the :ref:`targets <targets>` the ``{param}`` pattern substitutes the value of the ``"shortName"`` key. This is to match the behaviour of ``Field.metadata("param")``, which always returns the value of the ``"shortName"``. If you still want to use the value of the ``"param"`` ecCodes key you need to use the ``{mars.param}`` pattern instead.


    .. code-block:: python

        # Deprecated code
        new_grib_output("file", "output_{param}.grib", split_output=True)
        ...

        # New code
        to_target("file-pattern", "output_{mars.param}.grib")



.. _deprecated-griboutput:

:py:class:`GribOutput` is deprecated
++++++++++++++++++++++++++++++++++++++++++++

Its functionality is replaced by the :ref:`targets <targets>` instead. For details see :ref:`migrating new_grib_output() <deprecated-new-grib-output>`.


.. _deprecated-new-grib-coder:

:func:`new_grib_coder` is deprecated
++++++++++++++++++++++++++++++++++++++++++++

:func:`new_grib_coder` returns a new :py:class:`GribCoder` object. Its functionality is replaced by the :ref:`targets <targets>`.

.. warning::

    When using :func:`new_grib_coder`, if the specified metadata does not contain the ``generatingProcessIdentifier`` key it is automatically set to ``255`` in the generated GRIB message. The new API does not have this behavior.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_new_grib_coder.py


   * - New code
   * -

        .. literalinclude:: include/migrated_new_grib_coder.py


.. _deprecated-gribcoder:

:py:class:`GribCoder` is deprecated
++++++++++++++++++++++++++++++++++++++++++++

Its functionality is replaced by the :ref:`encoders <encoders>`. For details see :ref:`migrating new_grib_coder() <deprecated-new-grib-coder>`.


.. _deprecated-0.19.0:

Version 0.19.0
-----------------

.. _deprecated-array-backend-kwarg:

The ``array_backend`` kwarg is deprecated
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The ``array_backend`` kwarg is now deprecated and ``array_namespace`` should be used instead. This affects the following methods: :func:`Field.to_array`, :func:`Field.copy`,  :func:`Field.clone`, :func:`FieldList.to_array`, :func:`FieldList.to_fieldlist`, :func:`to_xarray`. The old kwarg is still available for backward compatibility but will be removed in a future release.


.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_array_backend_kwarg.py

   * - New code
   * -

        .. literalinclude:: include/migrated_array_namespace_kwarg.py



.. _deprecated-field-array-backend-attribute:

The ``Field.array_backend`` attribute is deprecated
++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

The ``Field.array_backend`` attribute is now deprecated and ``Field.array_namespace`` should be used instead. The old attribute is still available for backward compatibility but will be removed in a future release.

.. list-table::
   :header-rows: 0

   * - Deprecated code
   * -

        .. literalinclude:: include/deprec_field_array_backend_attribute.py

   * - New code
   * -

        .. literalinclude:: include/migrated_field_array_namespace_attribute.py
