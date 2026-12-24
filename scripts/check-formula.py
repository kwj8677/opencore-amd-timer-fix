#!/usr/bin/env python3
"""Compare OpenCore 1.0.8 timer constants using unsigned integer division."""
import argparse
from typing import NamedTuple

SCALE = 1 << 32
NANO = 1_000_000_000
FORWARD = NANO * SCALE
MAX_U64 = (1 << 64) - 1


class Constants(NamedTuple):
    """Forward, AMD inverse and generic inverse, all truncated independently."""
    forward: int
    before: int
    after: int


def calculate(freq: int) -> Constants:
    """Model the divisions for an effective frequency in Hz, after fallbacks."""
    if type(freq) is not int or not 1 <= freq <= FORWARD:
        raise ValueError(f"frequency must be an integer from 1 to {FORWARD} Hz")
    cvt = FORWARD // freq
    return Constants(cvt, FORWARD // cvt, MAX_U64 // cvt)


def frequency(value: str) -> int:
    """Validate both inputs before printing either row."""
    try:
        hz = int(value)
        calculate(hz)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"expected integer Hz in the range 1..{FORWARD}") from exc
    return hz


def row(name: str, freq: int) -> None:
    """Print one clock's values. Only display ratios use floating point."""
    cvt, before, after = calculate(freq)
    print(f"{name}: freq={freq}")
    print(f"  forward  {name}FCvtt2n = (1e9<<32)/freq      = {cvt}")
    print(f"  before   {name}FCvtn2t = (1e9<<32)/cvt      = {before}")
    print(f"  after    {name}FCvtn2t = (2^64-1)/cvt       = {after}")
    print(f"  ratio after/before = {after / before:.9f}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--bus-freq", type=frequency, default=104803360,
                        help="bus frequency in Hz from the unpatched log")
    parser.add_argument("--tsc-freq", type=frequency, default=2100000000,
                        help="example TSC frequency in Hz")
    args = parser.parse_args(argv)
    row("bus", args.bus_freq)
    print()
    row("tsc", args.tsc_freq)
    print()
    print(f"scale factor 2^32/1e9 = {SCALE / NANO:.9f}; "
          f"inverse 1e9/2^32 = {NANO / SCALE:.11f} (the 0.23283 ratio)")


if __name__ == "__main__":
    main()
