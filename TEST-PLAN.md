# Test plan · OpenCore 1.0.8 X64

[English](README.md) · [한국어](README.ko.md) · [Patch](pair.patch)

**Layer A complete. Layer B partially executed.** Only the short smoke test below has been performed on patched hardware.

<a id="layer-a"></a>
## A · Static checks completed

### Inputs and method

Use a fresh checkout at the revisions below. Run the Python checks from the package root. For an independent applicability check point `OC` at a clean upstream 1.0.8 tree. The build script performs the same check before applying the patch in a separate checkout.

```bash
git -C "$OC" apply --check "$PWD/pair.patch"
git -C "$OC" apply --stat "$PWD/pair.patch"
python3 scripts/check-formula.py --bus-freq 104803360 --tsc-freq 2100000000
```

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

For manual review, use the addresses in the [assembly walkthrough](README.md#follow-the-dividend) only when the files match the recorded hashes. Use the log strings to locate the function again if the layout differs.

```bash
llvm-objdump -h "$WORKDIR/OpenCore-unpatched.efi"
llvm-objdump -d --no-show-raw-insn "$WORKDIR/OpenCore-unpatched.efi" > "$WORKDIR/before.asm"
llvm-objdump -d --no-show-raw-insn "$WORKDIR/OpenCore-patched-023283.efi" > "$WORKDIR/after.asm"
strings -t x "$WORKDIR/OpenCore-unpatched.efi" | grep -E 'FSBFrequency is zero|CPUFrequency is zero|_tscFCvt'
sha256sum "$WORKDIR"/*.efi
```

### Acceptance record

| Check | Observation | Scope |
|:--|:--|:--|
| Patch application | Clean on 1.0.8, two replacements in `CpuidPatches.c` | AMD inverse numerators only |
| Build controls | Both RELEASE files 630,784 B each, both DEBUG files 823,296 B each | Same inputs and epoch within each pair |
| PE structure | PE headers through the section table agree within each pair | X64 EFI application, PE32+ |
| Function identity | Both fallback messages and both TSC symbol names referenced | Consistent with `PatchProvideCurrentCpuInfo()` |
| Division operands | AMD inverse changes from `0x3b9aca0000000000` to unsigned all ones for bus and TSC | Generic scale and zero-frequency fallbacks retained |
| Numeric replay | Bus forward 40,981,198,465 and inverse 104,803,360 match the control log | Candidate prediction 450,127,003 for that input |
| Official images | Live file hash equals official DEBUG. Official DEBUG and RELEASE show the two numerator choices | Independent confirmation of the original path |
| Configuration | `ocvalidate` 1.0.8 accepted the sample and three unchanged trial configurations | An AArch64 validation-only build used a stub for `GetInterruptState` and a little-endian define. No configuration parser change or boot inference |

| Mode | Equal / patched instructions | Edit blocks | Original range | Candidate range | Function size change |
|:--|--:|--:|:--|:--|--:|
| RELEASE | 113,013 / 113,100 | 43 | `0x3c1f0..0x3e90b` | `0x3c1f0..0x3e8ed` | 10,011 → 9,981 B (−30 B) |
| DEBUG | 135,820 / 135,832 | 10 | `0x49dea..0x4c9f7` | `0x49dea..0x4c9f1` | 11,277 → 11,271 B (−6 B) |

For both sides, check every nonempty edit against its own half-open `.pdata` range. Insertions or deletions have an empty side. A report with no edits, unmapped edits or multiple regions requires investigation. Inspect differences in branch destinations and relocated data references manually because normalization masks them. The final unwind entry is a cutoff heuristic. An instruction after it could be real code. File hashes and PE fields do not establish runtime safety.

The [artifact table](README.md#artifact-fingerprints) identifies the four local images and the two official controls. For an independent check, extract the X64 file from each official 1.0.8 archive outside the repository, hash the extracted file and inspect it with the same disassembler. Do not use official versus local builds as a one-variable test.

### Repository checks

```bash
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -v
python3 scripts/check-formula.py
python3 scripts/scan_publication.py
```

The optional integration test accepts `OC_BEFORE` and `OC_AFTER` pointing at a local pair with `llvm-objdump` installed. Standard CI exercises the arithmetic, CLI, synthetic PE buffers and publication policy. CI does not rebuild the images or validate the extracted constants on hardware.

<a id="layer-b"></a>
## B · Hardware observations and planned controls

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

- No continuous run of 30 minutes or longer and no repeated cold-boot matrix.
- No same-session stress-to-panic comparison with the unpatched build. Coverage is limited to one AMD host.
- Long-term stability and timer accuracy remain untested. Any reduction in TLB-shootdown panics or other instability is a hypothesis. This smoke test does not validate a fix.

The following preconditions and acceptance gates govern future controlled trials. They were not all documented in the smoke session.

### Before a trial

- Use expendable test media and an independent recovery system. Back up the entire working EFI tree, hash the original loader and verify a read-back of the backup. Keep the stable entry first in the normal boot order.
- Test firmware setup, the one-time boot menu and Boot Override to an independent OS such as Windows Boot Manager. Confirm that recovery can mount and restore the test volume even when OpenCore cannot load. Verify any hardware watchdog and automatic return path in advance. Use AC power and local console access.
- Check the configuration with matching `ocvalidate`. Respect the existing signing, vault and firmware policies. If the candidate cannot be tested under them, stop. Prepare paired DEBUG builds, enable the necessary logging on both and compare the copied file's SHA-256 with the corresponding local output. Keep kexts, boot arguments, power policy, security settings, OS build and graphics acceleration fixed.
- Define an independent clock reference, the workload and the observation window before starting. Save work, confirm sufficient memory headroom and arrange a safe stop. Omit unsafe workloads and label coverage incomplete.

### Trial order and acceptance gates

| Step | Procedure | Planned criterion | Observed status |
|:--|:--|:--|:--|
| Control | Select the unpatched local DEBUG from the firmware menu. Record build hash, effective input frequencies, log constants and baseline behaviour. | Reach the desktop or a remote shell. Both conversions agree with the old formula. | Official DEBUG constants recorded. Matched local control planned. |
| Candidate | Change only `OpenCore.efi` on test media, verify the copy and select it once. Record the same fields. | Reach the same point. For a bus at 104,803,360 Hz expect forward 40,981,198,465 and inverse 450,127,003. Recalculate bus and TSC for the actual inputs. Missing lines leave this gate open. | Boot and both logged conversions passed. Metal 3 and networking active. |
| Timing | Compare elapsed time against the independent reference for 10 minutes without clock corrections. Sample `mach_absolute_time` and record wake behaviour if sleep is included. | Absolute drift below 1 second, no backward step and no unexplained jump. A coarse screen cannot certify TSC synchronization. | Planned |
| Repetition | Repeat cold starts under the same conditions. | Three consecutive successful cold boots with no panic, hang or watchdog recovery. | Planned |
| Memory pressure | On a suitably provisioned test system, run the same anonymous mapping workload on each side, 14 GB with eight threads. Track pageouts, swapouts and new panic reports. | Complete 24 of 24 iterations without a new panic or hang. This is a proposed workload, with no stress harness bundled. | Short trial completed, about 10.2 GB touched by eight workers. Pageouts 1,233 and Swapouts 9,216. Zero new panics or GPU restarts. Full paired workload planned. |
| Sustained run | Keep integrated graphics acceleration active on both sides and record elapsed uptime. | At least 30 continuous minutes with no new panic or recovery event. | Planned |
| Return control | Restore the unpatched control and repeat the same safe workload. Then restore the stable backup. | Confirm the original SHA-256 and normal boot. Retain failures and aborted trials in the denominator. | Planned |

### Stop and restore

Stop immediately after a failed boot, log mismatch, timer anomaly, hang, panic, unsafe memory pressure or watchdog reset. Do not keep retrying a failed image. Use the verified fallback OS. If automatic return fails, enter firmware Setup → Boot Override or use the one-time boot menu and select the known-good entry directly. Restore the saved EFI tree, verify the original loader hash and boot the baseline. Confirm the default boot entry and remove any pending one-shot selection. Keep raw logs offline. Share only reviewed, de-identified values.

### Questions for upstream review

- Does the AMD kernel path expect the same fixed-point reciprocal as the generic path? Is there a historical reason to use the forward numerator or a different rounding convention?
- Do the values actually reach both kernel locations, and how do they affect timekeeping, timer interrupts and cross-core TSC synchronization?
- Can a controlled comparison reproduce TLB flush or IPI timeouts with graphics acceleration held constant? Do they recur when the control is restored?
- Do other supported extended families or RELEASE builds behave differently? Repeat each comparison with a matched pair. DEBUG logging can itself affect timing.
