#!/usr/bin/env python3
"""Static verification of the OpenCore 1.0.8 AMD inverse-timer patch build.

Reports normalized differences in X64 OpenCore pairs. Target masking and
unwind ranges are heuristics and cannot establish semantic equivalence.
"""
import argparse
from pathlib import Path
import difflib
import hashlib
import re
import struct
import subprocess
import sys


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pe(path):
    """Read an X64 PE32+ file and validate offsets used by the report."""
    return parse_headers(Path(path).read_bytes())


def parse_headers(data):
    """Parse a byte buffer, rejecting truncated tables and section payloads."""
    if len(data) < 64:
        raise ValueError("truncated DOS header")
    if data[:2] != b"MZ":
        raise ValueError("not MZ")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if pe < 64 or pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not PE")
    machine, nsec, timedate, _, _, optsz, chars = struct.unpack_from(
        "<HHIIIHH", data, pe + 4)
    opt = pe + 24
    if optsz < 112 or opt + optsz + 40 * nsec > len(data):
        raise ValueError("truncated PE headers")
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic != 0x20B or machine != 0x8664:
        raise ValueError("expected X64 PE32+")
    entry = struct.unpack_from("<I", data, opt + 16)[0]
    subsystem = struct.unpack_from("<H", data, opt + 68)[0]
    numdir = struct.unpack_from("<I", data, opt + 108)[0]
    if 112 + 8 * numdir > optsz:
        raise ValueError("invalid data directory count")
    dirs = []
    for i in range(numdir):
        rva, size = struct.unpack_from("<II", data, opt + 112 + 8 * i)
        dirs.append((rva, size))
    secs = []
    sec_off = opt + optsz
    for i in range(nsec):
        name = data[sec_off + 40 * i:sec_off + 40 * i + 8].rstrip(b"\0").decode()
        vsize, vaddr, rsize, rptr = struct.unpack_from(
            "<IIII", data, sec_off + 40 * i + 8)
        if rsize and rptr + rsize > len(data):
            raise ValueError("truncated section")
        secs.append(dict(name=name, vsize=vsize, vaddr=vaddr,
                         rsize=rsize, rptr=rptr))
    return dict(data=data, headers=data[:sec_off + nsec * 40],
                machine=machine, nsec=nsec, timedate=timedate,
                chars=chars, magic=magic, entry=entry, subsystem=subsystem,
                dirs=dirs, secs=secs)


def pdata_functions(pe):
    """Return list of (begin, end) RVA ranges from the PE .pdata section."""
    data = pe["data"]
    out = []
    for s in pe["secs"]:
        if s["name"] != ".pdata":
            continue
        size = s["vsize"] or s["rsize"]
        if size > s["rsize"] or any(data[s["rptr"] + size - size % 12:s["rptr"] + size]):
            raise ValueError("invalid .pdata size")
        for k in range(size // 12):
            off = s["rptr"] + 12 * k
            b, e, u = struct.unpack_from("<III", data, off)
            if b == 0 and e == 0:
                continue
            if b >= e:
                raise ValueError("invalid .pdata range")
            out.append((b, e))
    return sorted(out)


INSN_RE = re.compile(r"^\s*([0-9a-fA-F]+):\s+(\S.*)$")
TARGET_RE = re.compile(r"0x[0-9a-f]+ <\.text\+0x[0-9a-f]+>")
TARGET_RE2 = re.compile(r"<\.text\+0x[0-9a-f]+>")
RIP_RE = re.compile(r"-?0x[0-9a-f]+\(%rip\)")
COMMENT_RE = re.compile(r"\s*#.*$")


def normalize(text):
    """Mask annotated code addresses and RIP offsets, retaining literal operands."""
    text = COMMENT_RE.sub("", text).strip()
    text = TARGET_RE.sub("<ADDR>", text)
    text = TARGET_RE2.sub("<ADDR>", text)
    text = RIP_RE.sub("<RIP>(%rip)", text)
    return re.sub(r"\s+", " ", text)


def disassemble(path):
    out = subprocess.run(
        ["llvm-objdump", "-d", "--no-show-raw-insn", str(Path(path).resolve())],
        check=True, capture_output=True, text=True).stdout
    return parse_instructions(out)


def parse_instructions(out):
    """Return address, normalized text and comment-free original per instruction."""
    ins = []
    for line in out.splitlines():
        m = INSN_RE.match(line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        raw = m.group(2)
        ins.append((addr, normalize(raw), COMMENT_RE.sub("", raw).strip()))
    if not ins:
        raise ValueError("empty disassembly")
    return ins


def containing_function(functions, addresses):
    """Return the unique half-open range covering all edits on one side."""
    if not addresses:
        return None
    lo, hi = min(addresses), max(addresses)
    matches = [(b, e) for b, e in functions if b <= lo and hi < e]
    return matches[0] if len(matches) == 1 else None


def compare(a_path, b_path):
    """Print and return Markdown. Review both edit ranges even on successful exit."""
    out_lines = []

    def w(s=""):
        out_lines.append(s)
        print(s)

    pa, pb = parse_pe(a_path), parse_pe(b_path)
    w("# OpenCore 1.0.8 AMD inverse-timer patch - static verification")
    w()
    w("## 1. Files and PE headers")
    for label, p, path in (("unpatched", pa, a_path), ("patched", pb, b_path)):
        w(f"- {label}: `{path}`")
        w(f"  - size={len(p['data'])} sha256={sha256(path)}")
        w(f"  - PE magic=0x{p['magic']:x} machine=0x{p['machine']:x} "
          f"subsystem={p['subsystem']} entry=0x{p['entry']:x} "
          f"TimeDateStamp=0x{p['timedate']:x} characteristics=0x{p['chars']:x}")
        w("  - sections: " + ", ".join(
            f"{s['name']}(vsize=0x{s['vsize']:x},rva=0x{s['vaddr']:x},"
            f"rsize=0x{s['rsize']:x})" for s in p["secs"]))
    w(f"- PE headers through section table identical: {pa['headers'] == pb['headers']}")
    w(f"- section layout identical: {pa['secs'] == pb['secs']}")
    w()

    ia, ib = disassemble(a_path), disassemble(b_path)
    fa, fb = pdata_functions(pa), pdata_functions(pb)
    # Match the reference cutoff. Leaf code can exist after this point.
    if not fa or not fb:
        raise ValueError("missing .pdata functions")
    end_a = max(e for b, e in fa)
    end_b = max(e for b, e in fb)
    ia_pad = [x for x in ia if x[0] >= end_a]
    ib_pad = [x for x in ib if x[0] >= end_b]
    ia = [x for x in ia if x[0] < end_a]
    ib = [x for x in ib if x[0] < end_b]
    if not ia or not ib:
        raise ValueError("no instructions before .pdata cutoff")
    w("## 2. Instruction-level diff (addresses and RIP/call targets normalized)")
    w(f"- .text code end (last .pdata function end): unpatched=0x{end_a:x} "
      f"patched=0x{end_b:x} (delta {end_b - end_a:+d} bytes)")
    w(f"- instructions excluded beyond cutoff: unpatched={len(ia_pad)} "
      f"patched={len(ib_pad)}")
    w(f"- instruction counts (code only): unpatched={len(ia)} patched={len(ib)}")
    na = [x[1] for x in ia]
    nb = [x[1] for x in ib]
    sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
    blocks = [b for b in sm.get_opcodes() if b[0] != "equal"]
    w(f"- differing blocks: {len(blocks)}")

    changed_a, changed_b = [], []
    for tag, i1, i2, j1, j2 in blocks:
        a_lo = ia[i1][0] if i1 < len(ia) else None
        a_hi = ia[i2 - 1][0] if i2 > i1 else None
        b_lo = ib[j1][0] if j1 < len(ib) else None
        b_hi = ib[j2 - 1][0] if j2 > j1 else None
        apart = (f"0x{a_lo:x}..0x{a_hi:x}" if a_lo is not None and a_hi is not None
                 else "(none)")
        bpart = (f"0x{b_lo:x}..0x{b_hi:x}" if b_lo is not None and b_hi is not None
                 else "(none)")
        w(f"- block `{tag}`: unpatched instr [{i1}:{i2}] ({apart}) -> "
          f"patched instr [{j1}:{j2}] ({bpart})")
        changed_a.extend(x[0] for x in ia[i1:i2])
        changed_b.extend(x[0] for x in ib[j1:j2])
        w("  - unpatched side:")
        for k in range(i1, i2):
            w(f"    - `{ia[k][0]:x}: {ia[k][2]}`")
        w("  - patched side:")
        for k in range(j1, j2):
            w(f"    - `{ib[k][0]:x}: {ib[k][2]}`")

    w()
    w("## 3. Change containment (.pdata function table)")
    for label, functions, addresses in (("unpatched", fa, changed_a),
                                        ("patched", fb, changed_b)):
        region = containing_function(functions, addresses)
        if region:
            start, end = region
            w(f"- {label}: 0x{start:x}..0x{end:x} ({end-start} bytes)")
        elif addresses:
            w(f"- {label}: edits not contained in a single function")
        else:
            w(f"- {label}: no changed instructions")
    equal = sum(size for _, _, size in sm.get_matching_blocks())
    w(f"- equal instructions={equal} of {len(nb)} after normalization")
    return "\n".join(out_lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unpatched", type=Path)
    parser.add_argument("patched", type=Path)
    parser.add_argument("outfile", nargs="?", type=Path, help="optional duplicate report")
    args = parser.parse_args(argv)
    try:
        if args.outfile and args.outfile.resolve() in (
                args.unpatched.resolve(), args.patched.resolve()):
            parser.error("report would overwrite input")
        report = compare(args.unpatched, args.patched)
        if args.outfile:
            args.outfile.write_text(report, encoding="utf-8")
    except subprocess.CalledProcessError as exc:
        parser.error(f"llvm-objdump failed: {exc.stderr.strip()}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
