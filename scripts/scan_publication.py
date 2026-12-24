#!/usr/bin/env python3
"""Check a source tree before publication. Never print matched content or paths."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import sys

# Split literal fragments so the policy itself contains no complete identifier.
# Add a pair of fragments here, or a labelled expression to RULES below.
FRAGMENTS = (
    ("kwj", "8677"), ("bong", "duk"), ("pic", "kle"),
    ("thu", "ggy"), ("tte", "ugi"), ("떠", "기"), ("yeon", "jin"),
    ("kim", "yeon" + "jin"), ("humi", "lity"), ("youth", "farm"),
    ("macbook", "pro"), ("x51", "2da"), ("ha", "n-"), ("yf", "tahoe"),
    ("han", "wdt"), ("win", "return3"), ("evidence/", "57"),
    ("evidence/", "58"), ("ste", "ve58"), ("local-codex", "-bridge"),
    ("hand", "-mcp"), ("hand", "_dispatch"), ("hand", "-cloud"),
    ("codex", "-control"),
)
DENY = tuple(a + b for a, b in FRAGMENTS)
RULES = {
    "local path": r"[/\\](?:home|users)[/\\]",
    "mail": r"(?<![\w.+%-])[\w.+%-]+@[\w.-]+\.[a-z]{2,}",
    "issue": r"\bha[n]-\d+",
    "phone": r"(?<!\w)(?:\+\d{1,3}[-. ]?)?\(?\d{2,4}\)?[-. ]\d{3,4}[-. ]\d{4}\b|(?<![\w.])\+?\d{10,15}\b",
    "network address": r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])",
    "unique id": r"\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b",
    "hardware address": r"(?<![0-9a-f])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f])",
    "device id": r"\b(?:serial(?:number)?|systemserialnumber|mlb|rom|systemuuid)\s*[:=]",
    "credential": r"""(?:api[_-]?key|password|access[_-]?token|secret|token)\s*['"]?\s*[:=]\s*['"]?[\w./+=-]{6,}""",
    "key material": r"-----BEGIN [A-Z ]*PRIVATE KEY|(?:gh[pousr]_|github_pat_|sk-|AKIA|xox[baprs]-)[\w-]{12,}|\bbearer\s+\S{10,}",
}
PATTERNS = {label: re.compile(expr, re.I) for label, expr in RULES.items()}
ARTIFACTS = set("""
.efi .kext .aml .img .iso .dmg .zip .7z .rar .tar .xz .bz2 .gz .tgz .zst
.bin .rom .exe .dll .dylib .so .obj .o .a .lib .pdb .pyc .pyo .class .jar
.vhd .vhdx .qcow2 .raw .lz4 .lzma .cab .whl .pkg .dat .pfx .der .crt .wasm\n.pdf .png .jpg .jpeg .gif .webp .plist .pem .key .p12 .mobileconfig .deb .rpm
""".split())


def classify(line):
    """Yield categories without revealing sensitive text."""
    if any(part in line.casefold() for part in DENY):
        yield "restricted term"
    # Exact public numeric inputs in the build recipe, log and command examples.
    # Fixed epoch and published bus/TSC examples, including the measured pairs.
    public_numbers = r"\b(?:2100000000|1790545475|40981198465|2049062563|2049066922|2096060040|2096064499|40981251645|40981338454|9002528476)\b"
    for label, pattern in PATTERNS.items():
        subject = re.sub(public_numbers, "0", line) if label == "phone" else line
        if pattern.search(subject):
            yield label
    for candidate in re.findall(r"[\da-fA-F:]{3,}", line):
        if candidate.count(":") < 2:
            continue
        try:
            ipaddress.IPv6Address(candidate)
        except ValueError:
            continue
        yield "network address"
        break


def scan(root):
    """Walk hidden and ignored files too. Reject links without following them."""
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        yield "invalid root"
        return

    def fail(error):
        raise error

    for base, dirs, files in os.walk(root, onerror=fail):
        if Path(base) == root:
            for entries in (dirs, files):
                if ".git" in entries and not (root / ".git").is_symlink():
                    entries.remove(".git")
        for name in sorted(dirs + files):
            path = Path(base) / name
            yield from classify(path.relative_to(root).as_posix())
            if path.is_symlink():
                yield "symbolic link"
                continue
            if path.suffix.lower() in ARTIFACTS or name.lower() in ARTIFACTS:
                yield "artifact"
            if name in dirs:
                continue
            if not path.is_file():
                yield "special file"
                continue
            try:
                with path.open(encoding="utf-8") as source:
                    for number, line in enumerate(source, 1):
                        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", line):
                            yield "binary"
                            break
                        for label in classify(line):
                            yield f"{label} (line {number})"
            except UnicodeDecodeError:
                yield "binary"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    try:
        findings = list(scan(args.root))
    except OSError:
        parser.error("cannot read entire tree")
    for finding in findings:
        print(finding, file=sys.stderr)
    print(f"Publication scan: {len(findings)} findings")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
