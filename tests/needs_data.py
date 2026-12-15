"""The case packet is not in the repository. Tests that read it skip when data/ is empty.

Put the eight CSV files of the case packet in data/ to run them; CI does the same.
"""
import os
import unittest

from billpay.io import FILES

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
HAVE_DATA = all(os.path.isfile(os.path.join(DATA, name)) for name in FILES.values())
WHY = "case packet not found in data/ (it is not in the repository; copy the eight CSV files there)"

requires_data = unittest.skipUnless(HAVE_DATA, WHY)


def module_requires_data(*also):
    """Skip the whole module without the packet (or without any extra file named in `also`)."""
    if not HAVE_DATA:
        raise unittest.SkipTest(WHY)
    for path in also:
        if not os.path.isfile(path):
            raise unittest.SkipTest("%s not found (it is not in the repository)" % os.path.relpath(path))
