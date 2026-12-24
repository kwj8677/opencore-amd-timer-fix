# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions identify the experiment package independently of the targeted OpenCore version.

## [v1.0.0](RELEASE_NOTES_v1.0.0.md) · 2026-12-25

### Added

- First public source package for OpenCorePkg 1.0.8. The candidate changes the AMD bus and TSC inverse dividends in `PatchProvideCurrentCpuInfo()` to match the generic path.
- Integer calculator, X64 PE and instruction comparison, paired build recipe, synthetic tests, publication checks and Python CI.
- [English](README.md) and [Korean](README.ko.md) walkthroughs with the original unpatched observation, official asset fingerprints, assembly excerpts and a [two-layer test plan](TEST-PLAN.md).

### Static checks

- The patch applied cleanly. Local X64 RELEASE and DEBUG pairs built successfully. Each pair showed normalized edits within one unwind range. The logged unpatched bus constants agree with integer division.

### Verified so far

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

### Not verified yet

- No continuous run of 30 minutes or longer and no repeated cold-boot matrix.
- No same-session stress-to-panic comparison with the unpatched build. Coverage is limited to one AMD host.
- Long-term stability and timer accuracy remain untested. Any reduction in TLB-shootdown panics or other instability is a hypothesis. This smoke test does not validate a fix.

### Licensing

Original project work is [MIT](LICENSE). The patch targets [acidanthera/OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) 1.0.8 (BSD-3-Clause). [acidanthera/audk](https://github.com/acidanthera/audk) supplies EDK II (BSD-2-Clause/BSD-3-Clause). Upstream licenses govern their respective material. No OpenCorePkg source tree, standalone source files, firmware or third-party binaries are redistributed here. The diff includes the minimal context needed to apply it.
