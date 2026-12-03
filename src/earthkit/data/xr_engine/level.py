# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

GRIB_LEVEL_TYPES = [
    "depthBelowMeanSea",
    "depthBelowSurface",
    "entireAtmosphere",
    "generalVerticalLayer",
    "heightAboveGround",
    "hybrid",
    "iceLayerOnWater",
    "isobaricInhPa",
    "isobaricInPa",
    "isobaricLayer",
    "isothermal",
    "meanSea",
    "mixedLayerDepthByDensity",
    "oceanSurface",
    "potentialVorticity",
    "snowLayer",
    "surface",
    "theta",
]

MARS_LEVEL_TYPES = ["pl", "ml", "sfc", "pt", "pv", "sol"]

KNOWN_LEVEL_TYPE_NAMES = GRIB_LEVEL_TYPES + MARS_LEVEL_TYPES

# The xarray engine treats the GRIB parameter lnsp (logarithm of surface pressure) as a surface
# variable, although it is encoded on the model level 1 of the hybrid levels.
LNSP_VARIABLE = "lnsp"
LNSP_VERTICAL_VALUES = {"vertical.level_type": "surface", "vertical.level": None}


def is_level_type(name):
    if name in KNOWN_LEVEL_TYPE_NAMES:
        return True
    else:
        from earthkit.data.field.component.level_type import _LEVEL_TYPES

        return name in _LEVEL_TYPES

    return False


def is_lnsp(get):
    """Check if a field is an lnsp field.

    The rule is based on the ``parameter.variable`` of the field itself, so it does not depend
    on the ``variable_key`` of the profile.

    Parameters
    ----------
    get: callable
        Getter of the field, with the signature ``get(key, default=None)``, e.g. ``field.get``.
    """
    return get("parameter.variable", default=None) == LNSP_VARIABLE


def override_lnsp_vertical(get):
    """Wrap a field getter so that an lnsp field is read as a surface field.

    The wrapped getter returns ``vertical.level_type`` = "surface" and ``vertical.level`` = None for
    an lnsp field. Any other key, and any other field, are read as before. ``parameter.variable`` is
    only read for the two vertical keys.

    Parameters
    ----------
    get: callable
        Getter of a field with the signature ``get(key, **kwargs)``.
    """

    def wrapped(name, **kwargs):
        if name in LNSP_VERTICAL_VALUES and is_lnsp(get):
            return LNSP_VERTICAL_VALUES[name]
        return get(name, **kwargs)

    return wrapped
