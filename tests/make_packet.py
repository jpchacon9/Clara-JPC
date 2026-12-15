"""Write a synthetic packet (eight CSV files, invented from scratch) for CI and for trying the app.

    python3 tests/make_packet.py <folder> [seed] [companies]

The case packet is not in the repository; this one has the same files and columns, with
companies placed around every window edge of Annex 1.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402
from test_reference_match import random_packet  # noqa: E402


def main(argv):
    if not argv:
        print(__doc__.strip())
        return 2
    folder = argv[0]
    seed = int(argv[1]) if len(argv) > 1 else 7
    n = int(argv[2]) if len(argv) > 2 else 300
    os.makedirs(folder, exist_ok=True)
    fx.write_packet(folder=folder, **random_packet(seed, n))
    print("wrote a synthetic packet: %d companies in %s (seed %d)" % (n, folder, seed))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
