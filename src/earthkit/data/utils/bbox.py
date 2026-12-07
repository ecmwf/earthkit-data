# (C) Copyright 2020 ECMWF.
#
# This software is licensed under the terms of the Apache Licence Version 2.0
# which can be obtained at http://www.apache.org/licenses/LICENSE-2.0.
# In applying this licence, ECMWF does not waive the privileges and immunities
# granted to it by virtue of its status as an intergovernmental organisation
# nor does it submit to any jurisdiction.
#

import math


def _normalise(lon, minimum):
    r"""Shift ``lon`` by multiples of 360 into ``[minimum, minimum + 360)``.

    The result is the one the loop of shifts this replaces gives for every
    finite value it terminates on, but computed in constant time: a step of
    360 does not change a float as large as the netCDF fill value 9.97e36
    (360 is far below the spacing of the floats around it) and cannot bound an
    infinity, so that loop never ended for those values. A NaN ``lon`` and the
    infinities, which have no normalised value, return NaN.
    """
    if minimum <= lon < minimum + 360.0:
        # in the range already, exactly as the loop would have left it
        return lon

    if math.isnan(lon):
        # the value itself, and not a fresh NaN: a box of NaNs (see
        # BoundingBox.make_invalid) is then made of one and the same NaN
        # object, which the tuple equality of its values compares by identity
        return float(lon)

    if not math.isfinite(lon) or not math.isfinite(minimum):
        # an infinity, of the lon or of the minimum it should be shifted into
        # the range of (a west which itself had no normalised value): no
        # normalised longitude exists
        return float("nan")

    # the multiple of 360 which shifts lon into the range: for a finite lon
    # this quotient is exact or off by one, so the shift leaves the result in
    # the range or one step outside it (and for a lon so large that the
    # quotient is far from exact, several steps outside it)
    shifted = lon - 360.0 * math.floor((lon - minimum) / 360.0)

    if shifted < minimum:
        shifted += 360.0
    elif shifted >= minimum + 360.0:
        shifted -= 360.0

    if not minimum <= shifted < minimum + 360.0:
        # the quotient missed by more than one step: the loop hung on values
        # like this one. The float remainder is exact and puts lon in the
        # range modulo 360, where only the shift back can round
        shifted = (lon - minimum) % 360.0 + minimum
        if shifted >= minimum + 360.0:
            shifted -= 360.0

    return shifted


class BoundingBox:
    r"""Represent a geographic bounding box.

    Parameters
    ----------
    north: number
        Northern latitude (degrees)
    west: number
        Western longitude (degrees)
    south: number
        Southern latitude (degrees)
    east: number
        Eastern longitude (degrees)
    """

    def __init__(self, *, north, west, south, east, check=True):
        # Convert to float as these values may come from Numpy
        self.north = min(float(north), 90.0)
        self.south = max(float(south), -90.0)

        self.is_periodic_west_east = (east - west) == 360
        self.west = _normalise(float(west), -180)  # Or 0?

        if self.is_periodic_west_east:
            self.east = self.west + 360
        else:
            self.east = _normalise(float(east), self.west)

        if self.north < self.south and check:
            raise ValueError(f"Invalid bounding box, north={self.north} < south={self.south}")

        if self.west > self.east and check:
            raise ValueError(f"Invalid bounding box, west={self.west} > east={self.east}")

        if self.east > self.west + 360 and check:
            raise ValueError(f"Invalid bounding box, east={self.east} > west={self.west}+360")

    def __repr__(self):
        return "BoundingBox(north=%g,west=%g,south=%g,east=%g)" % (
            self.north,
            self.west,
            self.south,
            self.east,
        )

    def __eq__(self, other):
        if self.__class__ is not other.__class__:
            return False

        return self.as_tuple() == other.as_tuple()

    @classmethod
    def make_invalid(cls):
        import numpy as np

        return cls(north=np.nan, west=np.nan, south=np.nan, east=np.nan)

    @property
    def width(self):
        """number: Returns the East-West size (degrees)."""
        return self.east - self.west

    @property
    def height(self):
        """number: Returns the North-South size (degrees)."""
        return self.north - self.south

    @classmethod
    def union(cls, bboxes):
        """Generates the union of a list of :obj:`BoundingBox` objects.

        Parameters
        ----------
        bboxes: list
            Input  :obj:`BoundingBox` objects.

        Returns
        -------
        :obj:`BoundingBox`
            Union of input objects.

        See Also
        --------
        :obj:`union_with`

        """
        north = max(z.north for z in bboxes)
        south = min(z.south for z in bboxes)

        first = bboxes[0]

        origin = first.east % 360
        full = BoundingBox(
            north=north,
            west=first.west,
            south=south,
            east=first.west + 360,
        )

        # Build the list of provided [west, east] intervals

        boundaries = list()
        stacked_intervals = set()  # To keep track of overlapping intervals
        for i, b in enumerate(bboxes):
            if b.east - b.west == 360:
                return full

            west = (b.west - origin) % 360
            east = (b.east - origin) % 360

            if west > east:
                stacked_intervals.add(i)

            boundaries.append((west, True, i))
            boundaries.append((east, False, i))

        boundaries = sorted(boundaries)

        start = 0
        best = -1
        west = 0
        east = 0

        # Find the longest interval *outside* the provided [west, east] intervals
        # It's complement will be the result

        for cursor, entering, interval in boundaries:
            if entering:
                if not stacked_intervals:
                    distance = cursor - start
                    if distance > best:
                        best = distance
                        west = cursor
                        east = start

                    start = None

                stacked_intervals.add(interval)

            else:  # exiting
                stacked_intervals.remove(interval)
                if not stacked_intervals:
                    start = cursor

        if best <= 0:
            return full

        return BoundingBox(
            north=north,
            west=origin + west,
            south=south,
            east=origin + east,
        )

    def union_with(self, other):
        """Generates the union of the current object and ``other``.

        Parameters
        ----------
        other: :obj:`BoundingBox`
            The object to make the union with.

        Returns
        -------
        :obj:`BoundingBox`
            New object containing the union.

        See Also
        --------
        :obj:`union`

        """
        return self.union([self, other])

    def add_margins(self, margins):
        """Generates a new :obj:`BoundingBox` object with adjusted ``margins``.

        Parameters
        ----------
        margins: str or number
            The margin to be added to each side. When it is a ``str`` must specify a percentage
            in terms of the current size like "50%", while a ``number`` must specify degrees.

        Returns
        -------
        :obj:`BoundingBox`
            New object with adjusted ``margins``.
        """
        if isinstance(margins, str) and margins[-1] == "%":
            margins = int(margins[:-1]) / 100.0
            margins = max((self.north - self.south) * margins, (self.east - self.west) * margins)

        # TODO:check east/west
        margins_lat = margins
        margins_lon = margins

        if self.east - self.west > 360 - 2 * margins:
            margins = (360 - (self.east - self.west)) / 2.0

        return BoundingBox(
            north=self.north + margins_lat,
            west=self.west - margins_lon,
            south=self.south - margins_lat,
            east=self.east + margins_lon,
        )

    def as_list(self):
        return [self.north, self.west, self.south, self.east]

    def as_tuple(self):
        return (self.north, self.west, self.south, self.east)

    def as_dict(self):
        return dict(north=self.north, west=self.west, south=self.south, east=self.east)

    @classmethod
    def from_geopandas(cls, gdf):
        try:
            bb = gdf.crs.area_of_use.bounds
            return BoundingBox(east=bb[0], south=bb[1], west=bb[2], north=bb[3])
        except AttributeError:
            return BoundingBox.make_invalid()


def bounding_box(obj, check=True):
    if isinstance(obj, BoundingBox):
        return obj

    if isinstance(obj, (list, tuple)):
        return BoundingBox(
            north=obj[0],
            west=obj[1],
            south=obj[2],
            east=obj[3],
            check=check,
        )

    from earthkit.data.data.wrappers import from_object

    obj = from_object(obj)

    if hasattr(obj, "geography"):
        return bounding_box(obj.geography.bounding_box())
    else:
        return bounding_box(obj.bounding_box())
