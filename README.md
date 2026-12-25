# OpenCore on AMD · Why does a 500 ms timeout convert to 116 ms?

In 2022, Ryzen users [reported smoother audio](https://forum.amd-osx.com/threads/ryzen-7000-testing.3318/page-58) after a timer change. Revisiting the two inverse conversions in [OpenCore PR #396](https://github.com/acidanthera/OpenCorePkg/pull/396) reveals a second effect. For the same 500 ms input, the AMD path produces **23.28% of XNU’s TSC ticks**.

| 500 ms → TSC | Ticks | ms at 2,096,060,040 Hz |
|:--|--:|--:|
| OpenCore 1.0.8 · AMD | 244,013,504 | **116.415** |
| XNU · candidate | 1,048,030,020 | **500.000** |

Both rows use one frequency from the unpatched Ryzen 5 3500U DEBUG log below. **116.415 ms is a calculated wait budget.** Actual interrupt timing and the TLB shootdown deadline are separate questions.

[Verify in 30 seconds](#quick-check) · [Trace the XNU code](#kernel-paths) · [Share a result](#replicate) · [한국어](README.ko.md)

[Two-line patch](pair.patch) · [Test plan](TEST-PLAN.md) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)

![OpenCore 1.0.8](https://img.shields.io/badge/OpenCore-1.0.8-24292f) ![Single-host boot](https://img.shields.io/badge/verification-single--host_boot-b45309) ![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-306998) ![MIT](https://img.shields.io/badge/license-MIT-167253)

**Why does the inverse bus conversion equal the bus frequency?** An unpatched OpenCore DEBUG log shows `104,803,360` for both. Feed the same input to the generic branch and the inverse becomes **450,127,003**.

> **Real-hardware boot verified (single-host smoke test) · 2026-12-25**  
> Static verification complete. One short session passed. Long-term stability, repeated boots and a causal link to TLB-shootdown panics remain unverified. This is a candidate patch.

<a id="quick-check"></a>
## Verify in 30 seconds

Paste into a POSIX shell with Python 3. This reproduces integer division and the [x86-64 shift](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/x86_64/machine_routines_asm.s#L76-L88) without reading files or touching firmware.

```bash
python3 - <<'PY'
hz = 2_096_060_040
forward = (10**9 << 32) // hz
for name, numerator in [('OC AMD', 10**9 << 32), ('XNU', 2**64 - 1)]:
    inverse = numerator // forward
    ticks = (500_000_000 * inverse) >> 32
    print(f'{name:6}  {ticks:13,} ticks  {ticks * 1000 / hz:7.3f} ms')
PY
```

<a id="kernel-paths"></a>
## Which clock is waiting?

- **Timer interrupts** — [Ventura](https://github.com/apple-oss-distributions/xnu/blob/xnu-8792.41.9/osfmk/i386/rtclock_native.c#L81-L135) and [Tahoe](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/i386/rtclock_native.c#L81-L135) have identical `rtclock_native.c` files at these tags. LAPIC one-shot uses the bus inverse. TSC deadline mode uses the TSC inverse. Earlier interrupts could have masked audio latency. Testing that explanation requires hardware timing data from the affected systems.
- **Kernel debugger (KDP)** — [Initialization](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/i386/machine_routines.c#L960-L996) converts the release kernel’s default 500 ms into TSC ticks. [KDP](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/i386/mp.c#L1724-L1781) uses that budget to wait for other CPUs. Four earlier panic reports printed limits of **244,013,300–244,014,009 ticks**. Those limits agree closely with the model. They come from separate boots and do not measure elapsed time.
- **TLB shootdown** — [pmap](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/x86_64/pmap.c#L3055-L3085) checks an absolute deadline. The conversion discrepancy alone cannot explain a TLB panic.

<a id="replicate"></a>
## Does your Ryzen match?

An existing DEBUG log is enough to contribute. Open **Issues → New issue** with the CPU model, OS and OpenCore versions, and the frequency and two conversion factors for each clock. Audio regressions and unchanged results are especially useful. Keep raw logs and EFI private. Never induce a panic for this study.

## Reproduce the discrepancy

Run from the repository root with Python 3.9+ and its standard library. No build, network or firmware access is needed for the arithmetic.

```bash
python3 scripts/check-formula.py --bus-freq 104803360 --tsc-freq 2100000000
```

| Clock | Input Hz | Forward · both | Inverse · AMD before | Inverse · generic and candidate | After / before |
|:--|--:|--:|--:|--:|--:|
| Bus · logged input | 104,803,360 | 40,981,198,465 | 104,803,360 | **450,127,003** | 4.294967289 |
| TSC · illustrative input | 2,100,000,000 | 2,045,222,521 | 2,100,000,000 | **9,019,431,325** | 4.294967298 |

The **after** column is computed. The TSC example is independent of the observed bus line. Substitute the effective frequencies from your own DEBUG log in Hz. The calculator accepts positive integers through `10⁹ × 2³²`. Above that limit, the forward divisor for the second step would be zero.

## What changes and why

[`pair.patch`](pair.patch) changes two numerators in `PatchProvideCurrentCpuInfo()` in `Library/OcAppleKernelLib/CpuidPatches.c`, targeting OpenCorePkg **1.0.8**. The AMD condition checks the raw Family field `0xF` and ExtFamily `0x8`, `0xA` or `0xB`. The AMD fallbacks for a zero bus or CPU frequency stay at 100 MHz and 1 GHz respectively. The patch leaves frequency selection, the generic formula, configuration schema and boot policy alone.

Let `S = 2³²`, `N = 10⁹` nanoseconds per second, and `f` be the effective bus or TSC frequency. OpenCore uses `DivU64x64Remainder` and discards the remainder at **each** step.

| Conversion | AMD in 1.0.8 | Generic in 1.0.8 | AMD candidate |
|:--|:--|:--|:--|
| ticks → ns · `FCvtt2n` | `c = ⌊N·S / f⌋` | same | same |
| ns → ticks · `FCvtn2t` | `⌊N·S / c⌋` | `⌊(S²−1) / c⌋` | `⌊(S²−1) / c⌋` |
| Approximate inverse | `f` | `f·S/N` | `f·S/N` |
| Fraction of generic inverse | **≈ 0.23283×** | 1× | 1× |

Both inverse calls use `DivU64x64Remainder (0xFFFFFFFFFFFFFFFFULL, …)`. The second argument is the already truncated forward constant for that clock.

A fixed-point multiplier for each direction carries its own factor of `S`. Their product should therefore approach `S²`. Reusing the forward numerator instead makes the product approach `N·S`. The generic branch uses the largest unsigned 64-bit integer, one below `S²`. In x86-64 assembly this appears as `-1`.

The ideal scale is `2³² / 10⁹ = 4.294967296`, with reciprocal `10⁹ / 2³² ≈ 0.23283064365`. The measured input yields a slightly different **computed** ratio because of truncation. In fact, if `N·S = f·c + r` then the old inverse is exactly `f + ⌊r/c⌋`. It equals `f` when `r < c`. This explains the round trip without assuming it holds at every frequency.

## What was actually logged

One Ryzen 5 3500U system (Family `0xF`, ExtFamily `0x8`, macOS 26.7.4) ran the **unpatched official 1.0.8 DEBUG** image. Its SHA-256 matched the official DEBUG entry below. The sanitized observation was:

```text
OC: Current version is DBG-108-2026-09-27
OCAK: BusFreq = 104803360Hz, BusFCvtt2n = 40981198465, BusFCvtn2t = 104803360
```

This earlier unpatched observation supplies the calculator default. Use hashes to identify builds. The following comparison has its own baseline.

## Single-host boot and memory pressure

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

```bash
python3 scripts/check-formula.py --bus-freq 104803002 --tsc-freq 2096060040
python3 scripts/check-formula.py --bus-freq 104803224 --tsc-freq 2096064499
```

## Follow the dividend

These are selected X64 instructions, with gaps omitted and addresses in hex. The official assets are independent controls. Compare addresses **within** each build.

```asm
# Official DEBUG · AMD bus / generic bus / shared TSC
7b7f3: movabsq $0x3b9aca0000000000, %rax
7b7ff: divq %r14
7b85d: movq $-0x1, %rax
7b866: divq %r14
7b89e: movq %r8, %rax
7b8a3: divq %r12

# Official RELEASE · AMD bus / generic bus
61f16: movabsq $0x3b9aca0000000000, %rax
61f22: divq %r8
61f28: pushq $-0x1
61f31: divq %r14
```

In both official images the AMD bus inverse reloads `10⁹ << 32` while the generic path selects all ones. In official DEBUG, the TSC inverse at `0x7b8a3` takes its numerator from `%r8` via `%rax` at `0x7b89e`. The selected branch supplies that register.

```asm
# RELEASE · before · AMD bus / generic bus / AMD TSC
3d2fc: movabsq $0x3b9aca0000000000, %r13
3d33d: movq %r13, %rax
3d342: divq %r8
3d348: movq %r13, %rax
3d34b: xorl %edx, %edx
3d34d: divq %r14
3d3b0: pushq $-0x1
3d3b2: popq %r13
3d3b4: movq %r13, %rax
3d3b9: divq %r14
3d3df: movq %r13, %rax
3d3e2: xorl %edx, %edx
3d3e4: divq %rdi

# RELEASE · after · shared bus and TSC
3d33f: jmp 0x3d360 <.text+0x3c360>
3d360: movabsq $0x3b9aca0000000000, %r8
3d36a: movq %r8, %rax
3d36f: divq %rsi
3d375: pushq $-0x1
3d377: popq %r9
3d379: movq %r9, %rax
3d37c: xorl %edx, %edx
3d37e: divq %rdi
3d384: movq %r8, %rax
3d389: divq %rcx
3d38f: movq %r9, %rax
3d392: xorl %edx, %edx
3d394: divq %r13
```

In the unpatched RELEASE, `%r13` holds the forward numerator on AMD. The generic path already loads `-1`. In the candidate, LLVM tail-merges the paths at `0x3d360`. The forward divisions still use `%r8` as the numerator source. Both inverse divisions load the full-width all-ones value from `%r9` into `%rax` with a zero high half in `%rdx`. The generic arithmetic survives the change in layout.

**Function identification.** The local unpatched RELEASE references the FSB and CPU fallback messages at `0x79305` and `0x79340` and the strings `_tscFCvtt2n` and `_tscFCvtn2t` at `0x767de` and `0x75d3c`. Together with the branch checks and divisions, these identify `PatchProvideCurrentCpuInfo()` in the stripped image. The unwind table supplies boundaries, not names.

## Static results

All edits in each pair fall inside one `.pdata` function on each side. The ranges below are half-open RVAs. Counts refer to normalized instructions.

| Mode | Equal / patched instructions | Edit blocks | Original range | Candidate range | Function size change |
|:--|--:|--:|:--|:--|--:|
| RELEASE | 113,013 / 113,100 | 43 | `0x3c1f0..0x3e90b` | `0x3c1f0..0x3e8ed` | 10,011 → 9,981 B (−30 B) |
| DEBUG | 135,820 / 135,832 | 10 | `0x49dea..0x4c9f7` | `0x49dea..0x4c9f1` | 11,277 → 11,271 B (−6 B) |

Within each pair, the PE headers through the section table match (PE32+, X64, EFI application, entry `0x1018`). The smaller function fits the same aligned sections, so file sizes stay equal. The verifier masks annotated `.text` targets, RIP-relative displacements, comments and spacing, then compares instructions before the final `.pdata` end. Matching rows can hide different targets. Unwind entries can omit leaf code. This is evidence about the location of edits, not a proof of equivalent execution or identical section contents.

## Artifact fingerprints

SHA-256 covers each X64 `OpenCore.efi` itself. Compare within a build mode. The official downloads and local controls differ in size and hash. Toolchain and build environment can change bytes even at the same version.

| X64 | File | Bytes | SHA-256 |
|:--|:--|--:|:--|
| RELEASE · control | `OpenCore-unpatched.efi` | 630,784 | `836aa0c7754df65bcc09074e799aeae31dc99b28c774f9e4d002f71172ccdd84` |
| RELEASE · candidate | `OpenCore-patched-023283.efi` | 630,784 | `29a0d5ac8804808b90dfc2036e4c222199e9efea0e729db7ee2eb153b13f355d` |
| DEBUG · control | `OpenCore-debug-unpatched.efi` | 823,296 | `b546a2beb9846c42c8410fb67fd965c8c83ce9d1d09ab0f15cbb6f833b3008e2` |
| DEBUG · candidate | `OpenCore-patched-023283-DEBUG.efi` | 823,296 | `b6083cfcf114ad532fb1273400ceaa013d361c5d4c498d32a1dbc1a421de5b90` |
| Official DEBUG | `OpenCore.efi` | 868,352 | `11ba0b763d765fb82187214d1fa2ee5a9330f851461c12e34d532b7b91097875` |
| Official RELEASE | `OpenCore.efi` | 626,688 | `9ef21f9d846a992c030fa5858736a6d9efa70a3b4ad88b8d747338bb457b14d4` |

SHA-256 of the unchanged [patch](pair.patch) · `e89b072ebbab33f17b32e4795d6a592ad48b187aaeda36b9496018e9391a1f4b`

## Rebuild and inspect

[`build-reference.sh`](scripts/build-reference.sh) needs network access for upstream checkouts. Use a **new** directory outside the repository, with a path free of spaces. The script checks the OpenCore revision, prepares EDK II submodules and the five upstream patches, runs `git apply --check`, builds both controls, applies the candidate and rebuilds both modes. It prints hashes and leaves the source patched in that directory. The recipe was syntax-checked here. The recorded builds predate this packaging run.

- OpenCorePkg 1.0.8 · `6fe4d15cb66596d99d8cfedce69d8fc6dad71886`
- acidanthera/audk · `0672a009e9ca85753d240324d761341adf0291b3`
- X64 EDK II CLANGPDB · `SOURCE_DATE_EPOCH=1790545475`
- Linux aarch64 · Python 3.9.25 · GCC 11 · Clang / lld-link / llvm-lib / llvm-rc 22.1.8 · NASM 2.16.03 · iasl 20210604
- Bash · Git · Make · zip · sha256sum · LLVM (`/usr/bin/`) · llvm-objdump

```bash
WORKDIR="$PWD/../oc-build"
bash scripts/build-reference.sh "$WORKDIR"
python3 scripts/verify_diff.py "$WORKDIR/OpenCore-unpatched.efi" \
  "$WORKDIR/OpenCore-patched-023283.efi" "$WORKDIR/release.md"
python3 scripts/verify_diff.py "$WORKDIR/OpenCore-debug-unpatched.efi" \
  "$WORKDIR/OpenCore-patched-023283-DEBUG.efi" "$WORKDIR/debug.md"
```

[`verify_diff.py`](scripts/verify_diff.py) needs `llvm-objdump` on PATH. The optional third argument saves the same report printed to stdout. Exit zero means the comparison ran. Inspect the changed ranges and the actual divisions even when the counts agree. LLVM output formatting can change the alignment. For a mismatch, compare source revisions, epoch and compiler versions before interpreting the diff. See [static checks and inspection commands](TEST-PLAN.md#layer-a).

## Safety and unanswered questions

- No continuous run of 30 minutes or longer and no repeated cold-boot matrix.
- No same-session stress-to-panic comparison with the unpatched build. Coverage is limited to one AMD host.
- Long-term stability and timer accuracy remain untested. Any reduction in TLB-shootdown panics or other instability is a hypothesis. This smoke test does not validate a fix.

Use DEBUG with logging enabled for these lines. RELEASE omits them. CI runs Python tests and publication checks without building or booting EFI.

Before any future experiment, back up the complete EFI tree and record its SHA-256 manifest. Prove you can reach a fallback OS via firmware Boot Override or the boot menu. Verify the staged file against your own build hash. Use matched DEBUG controls and change only `OpenCore.efi`. Stop on a failed boot, unexpected constants, drift, hang or panic. Boot the fallback, restore the backup, verify its hash and confirm normal boot. [Planned trial and rollback](TEST-PLAN.md#layer-b).

For rollback, restore the saved `EFI/OC/OpenCore.efi` on the test volume and verify its SHA-256. Restore the complete EFI backup if other files changed. If automatic recovery fails, use firmware **Boot Override** to select the fallback OS directly.

## Publication check

```bash
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -v
python3 scripts/check-formula.py
python3 scripts/scan_publication.py
```

[The scanner](scripts/scan_publication.py) checks names and UTF-8 content, including hidden and ignored paths, except root Git metadata. It rejects links, binaries, archives and build outputs, including generated bytecode. Use a clean checkout or a cache location outside it. Findings show categories and line numbers without printing matches or paths. Extend `FRAGMENTS` with split literals, `RULES` with tagged expressions or `ARTIFACTS` with suffixes, then add runtime-generated cases to [the tests](tests/test_publication.py). Review changes manually too. Pattern checks cannot recognize every identifier. Keep raw logs, configuration and local reports private.

## Credits and scope

Original project work is [MIT](LICENSE). The patch targets [acidanthera/OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) 1.0.8 (BSD-3-Clause). [acidanthera/audk](https://github.com/acidanthera/audk) supplies EDK II (BSD-2-Clause/BSD-3-Clause). Upstream licenses govern their respective material. No OpenCorePkg source tree, standalone source files, firmware or third-party binaries are redistributed here. The diff includes the minimal context needed to apply it.

Independent research, without upstream endorsement. A boot failure can make an installation inaccessible. The [MIT license](LICENSE) provides no warranty. [Release notes](RELEASE_NOTES_v1.0.0.md) · [Change history](CHANGELOG.md) · [Test plan](TEST-PLAN.md)
