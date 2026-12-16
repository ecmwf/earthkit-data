# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import logging
import warnings

from . import SimpleTarget

LOG = logging.getLogger(__name__)


class FDBTarget(SimpleTarget):
    _name = "fdb"

    def __init__(self, fdb=None, config=None, app_config=None, userconfig=None, **kwargs):
        super().__init__(**kwargs)

        if userconfig is not None:
            if app_config is not None:
                raise ValueError("Specify only one of 'app_config' or 'userconfig', not both.")
            warnings.warn(
                "'userconfig' is deprecated, use 'app_config' instead",
                DeprecationWarning,
                stacklevel=2,
            )
            app_config = userconfig

        self._fdb = fdb
        # named the earthkit-data way, see earthkit.data.sources.fdb.open_fdb()
        self._fdb_kwargs = {}
        if config is not None:
            self._fdb_kwargs["config"] = config
        if app_config is not None:
            self._fdb_kwargs["app_config"] = app_config

    @property
    def fdb(self):
        if self._fdb is None:
            from earthkit.data.sources.fdb import open_fdb

            self._fdb = open_fdb(self._fdb_kwargs)
        return self._fdb

    def close(self):
        """Close the target and flush the fdb.

        The target will not be able to write anymore.

        Raises
        ------
        ValueError: If the target is already closed.
        """
        self.flush()

    def flush(self):
        """Flush the fdb.

        Raises
        ------
        ValueError: If the target is already closed.
        """
        self._raise_if_closed()
        self.fdb.flush()

    def _write(self, data, **kwargs):
        r = self._encode(data, **kwargs)
        if hasattr(r, "__iter__"):
            for d in r:
                self.fdb.archive(d.to_bytes())
        else:
            self.fdb.archive(r.to_bytes())


target = FDBTarget
