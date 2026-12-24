# v1.0.0 · AMD inverse timer experiment for OpenCore 1.0.8

**Real-hardware boot verified (single-host smoke test).** [Two source lines](pair.patch) align the AMD inverse timer constants with the generic branch. Long-term stability and effects on TLB-shootdown panics remain unverified.

## Try the arithmetic

```bash
python3 scripts/check-formula.py --bus-freq 104803360 --tsc-freq 2100000000
```

Python 3.9+ is enough. The package includes a paired build recipe, an LLVM-based comparison tool, tests and a publication scanner. All EFI files stay outside the release.

## Static evidence

Both X64 build pairs passed the recorded PE layout checks. All normalized edit blocks map to one function in each pair.

| Mode | Equal / patched instructions | Edit blocks | Original range | Candidate range | Function size change |
|:--|--:|--:|:--|:--|--:|
| RELEASE | 113,013 / 113,100 | 43 | `0x3c1f0..0x3e90b` | `0x3c1f0..0x3e8ed` | 10,011 → 9,981 B (−30 B) |
| DEBUG | 135,820 / 135,832 | 10 | `0x49dea..0x4c9f7` | `0x49dea..0x4c9f1` | 11,277 → 11,271 B (−6 B) |

Hashes below cover individual files. The official controls are separate from the paired builds.

| X64 | File | Bytes | SHA-256 |
|:--|:--|--:|:--|
| RELEASE · control | `OpenCore-unpatched.efi` | 630,784 | `836aa0c7754df65bcc09074e799aeae31dc99b28c774f9e4d002f71172ccdd84` |
| RELEASE · candidate | `OpenCore-patched-023283.efi` | 630,784 | `29a0d5ac8804808b90dfc2036e4c222199e9efea0e729db7ee2eb153b13f355d` |
| DEBUG · control | `OpenCore-debug-unpatched.efi` | 823,296 | `b546a2beb9846c42c8410fb67fd965c8c83ce9d1d09ab0f15cbb6f833b3008e2` |
| DEBUG · candidate | `OpenCore-patched-023283-DEBUG.efi` | 823,296 | `b6083cfcf114ad532fb1273400ceaa013d361c5d4c498d32a1dbc1a421de5b90` |
| Official DEBUG | `OpenCore.efi` | 868,352 | `11ba0b763d765fb82187214d1fa2ee5a9330f851461c12e34d532b7b91097875` |
| Official RELEASE | `OpenCore.efi` | 626,688 | `9ef21f9d846a992c030fa5858736a6d9efa70a3b4ad88b8d747338bb457b14d4` |

## Verified so far

**Real-hardware boot verified (single-host smoke test) · 2026-12-25**

One short session on one AMD host compared official OpenCore 1.0.8 DEBUG with a local 1.0.8 DEBUG build whose sole source change was `pair.patch`. The official and local toolchains may differ.

Patched file · SHA-256 `b6083cfcf114ad532fb1273400ceaa013d361c5d4c498d32a1dbc1a421de5b90`

**Before · official DEBUG**

```text
OCAK: BusFreq = 104803002Hz, BusFCvtt2n = 40981338454, BusFCvtn2t = 104803002
OCAK: TscFreq = 2096060040Hz, TscFCvtt2n = 2049066922, TscFCvtn2t = 2096060040
```

**After · patched DEBUG**

```text
OCAK: BusFreq = 104803224Hz, BusFCvtt2n = 40981251645, BusFCvtn2t = 450126419
OCAK: TscFreq = 2096064499Hz, TscFCvtt2n = 2049062563, TscFCvtn2t = 9002528476
```

The bus inverse changed **104,803,002 → 450,126,419** and the TSC inverse **2,096,060,040 → 9,002,528,476**. Both rose by about 4.295×. The input frequencies differed slightly between boots, so direct ratios include that difference. Replaying each line with its own frequency reproduces every forward and inverse integer exactly, consistent with the ideal scale `2³² / 10⁹ = 4.294967296`.

macOS 26 (Tahoe) booted normally with Metal 3 acceleration active and healthy networking. A short eight-worker anonymous mmap workload touched about 10.2 GB and completed with **0 new kernel panics and 0 GPU restarts**. Recorded counters were Pageouts 1,233 and Swapouts 9,216.

## Not verified yet

- No continuous run of 30 minutes or longer and no repeated cold-boot matrix.
- No same-session stress-to-panic comparison with the unpatched build. Coverage is limited to one AMD host.
- Long-term stability and timer accuracy remain untested. Any reduction in TLB-shootdown panics or other instability is a hypothesis. This smoke test does not validate a fix.

[Analysis and reproduction](README.md) · [한국어](README.ko.md) · [Planned hardware tests](TEST-PLAN.md#layer-b) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)
