# OpenCore AMD 타이머 · 500ms가 왜 116ms로 계산될까?

2022년 Ryzen 사용자들은 [오디오 끊김이 사라졌다고 보고했다](https://forum.amd-osx.com/threads/ryzen-7000-testing.3318/page-58). 당시 [OpenCore PR #396](https://github.com/acidanthera/OpenCorePkg/pull/396)이 바꾼 두 줄을 다시 살펴보니, 같은 500ms를 TSC 틱으로 바꿀 때 XNU 기준의 **23.28%**만 나온다.

| 500 ms → TSC | Ticks | ms at 2,096,060,040 Hz |
|:--|--:|--:|
| OpenCore 1.0.8 · AMD | 244,013,504 | **116.415** |
| XNU · candidate | 1,048,030,020 | **500.000** |

Ryzen 5 3500U의 기존 DEBUG 로그에서 주파수 하나를 고정해 두 식을 비교했다. **116.415ms는 계산한 대기 한도**다. 실제 인터럽트 시각이나 TLB 응답 기한을 측정한 값은 아니다.

[30초 검산](#quick-check) · [XNU 코드 대조](#kernel-paths) · [결과 공유](#replicate) · [English](README.md)

[패치 원문](pair.patch) · [검증 계획](TEST-PLAN.md) · [변경 이력](CHANGELOG.md) · [MIT](LICENSE)

![OpenCore 1.0.8](https://img.shields.io/badge/OpenCore-1.0.8-24292f) ![실기 부팅 완료](https://img.shields.io/badge/verification-single--host_boot-b45309) ![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-306998) ![MIT](https://img.shields.io/badge/license-MIT-167253)

**버스 주파수와 역변환 계수가 왜 같을까?** OpenCore 1.0.8 공식 DEBUG 로그에는 두 값이 모두 `104,803,360`으로 찍혔다. 같은 주파수를 일반 분기 식에 넣으면 역변환 계수는 **450,127,003**이 된다.

> **Real-hardware boot verified (single-host smoke test) · 2026-12-25**  
> 정적 검증을 마쳤고 AMD 한 대에서 부팅과 짧은 부하 시험을 통과했다. 장기 안정성, 반복 부팅, TLB 슛다운 패닉과의 인과관계는 아직 확인하지 못했다.

<a id="quick-check"></a>
## 30초 검산

Python 3만 있으면 된다. 아래 코드는 정수 나눗셈과 XNU의 32비트 우측 이동을 그대로 계산한다. 파일이나 펌웨어에 접근하지 않는다.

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
## 같은 계수가 어디까지 영향을 줄까?

- **타이머** — [Ventura](https://github.com/apple-oss-distributions/xnu/blob/xnu-8792.41.9/osfmk/i386/rtclock_native.c#L81-L135)와 [Tahoe](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/i386/rtclock_native.c#L81-L135)의 이 파일은 동일하다. LAPIC 단발 모드는 버스 계수를, TSC deadline 모드는 TSC 계수를 쓴다. 조기 인터럽트가 오디오 지연을 줄였다는 가설은 당시 하드웨어 측정이 있어야 검증할 수 있다.
- **커널 디버거(KDP)** — [초기화](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/i386/machine_routines.c#L960-L996)에서 기본 배포 커널의 500ms를 TSC 틱으로 바꾼다. [KDP](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/i386/mp.c#L1724-L1781)는 이 값으로 다른 CPU를 기다린다. 기존 패닉 4건에 기록된 한도는 244,013,300~244,014,009틱이었다. 위 계산과 가깝지만 부팅이 다르고 실제 경과 시간은 아니다.
- **TLB** — [pmap](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/osfmk/x86_64/pmap.c#L3055-L3085)은 절대시간으로 기한을 판정한다. 이 두 줄로 패닉 원인을 확정할 수 없다.

<a id="replicate"></a>
## 다른 Ryzen에서도 같은가?

기존 DEBUG 기록만으로도 참여할 수 있다. 저장소 **Issues → New issue**에서 CPU 모델, OS와 OpenCore 버전, 각 클록의 Hz와 두 계수만 적어 달라. 오디오가 나빠졌거나 차이가 없는 결과도 중요하다. 전체 로그와 EFI는 올리지 말고, 검증을 위해 패닉을 유도하지 말자.

## 로그에 나온 값 재현하기

저장소 최상위에서 Python 3.9 이상으로 실행한다. 계산에는 표준 라이브러리만 쓰므로 네트워크 연결이나 EFI 빌드 없이 결과를 확인할 수 있다.

```bash
python3 scripts/check-formula.py --bus-freq 104803360 --tsc-freq 2100000000
```

| 기준 클록 | 입력 Hz | 정변환 · 공통 | 역변환 · 기존 AMD | 역변환 · 일반 분기와 패치 적용 시 | 적용 후 / 전 |
|:--|--:|--:|--:|--:|--:|
| 버스 · 로그에서 관측 | 104,803,360 | 40,981,198,465 | 104,803,360 | **450,127,003** | 4.294967289 |
| TSC · 계산 예시 | 2,100,000,000 | 2,045,222,521 | 2,100,000,000 | **9,019,431,325** | 4.294967298 |

**패치 적용 시 예상값은 모두 계산 결과다.** TSC 2.1 GHz는 계산용 예시로 골랐다. 다른 로그와 비교하려면 각 로그에 찍힌 유효 주파수를 Hz 단위로 넣는다. 입력 범위는 1부터 `10⁹ × 2³²`까지의 정수다. 상한을 넘으면 첫 나눗셈의 몫이 0이 되어 역변환 계수를 구할 수 없다.

## 두 줄을 바꾼 이유

[`pair.patch`](pair.patch)는 OpenCorePkg **1.0.8**의 `Library/OcAppleKernelLib/CpuidPatches.c`에서 `PatchProvideCurrentCpuInfo()`의 분자 두 개를 바꾼다. AMD 분기에 들어가는 조건은 CPUID의 Family 필드가 `0xF`이고 ExtFamily가 `0x8`, `0xA`, `0xB` 중 하나인 경우다. 버스나 CPU 주파수가 0일 때 각각 100 MHz, 1 GHz를 대신 쓰는 처리도 그대로다. 설정 형식이나 부팅 정책에는 손댈 필요가 없다.

`S = 2³²`, `N = 10⁹`(1초의 나노초 수), `f`를 버스 또는 TSC의 유효 주파수라고 하자. `DivU64x64Remainder`를 호출할 때마다 나머지를 버리므로 **두 번의 내림**을 따로 계산해야 한다.

| 변환 | 1.0.8 AMD 분기 | 1.0.8 일반 분기 | 패치 적용 시 AMD 분기 |
|:--|:--|:--|:--|
| 틱 → 나노초 · `FCvtt2n` | `c = ⌊N·S / f⌋` | 동일 | 동일 |
| 나노초 → 틱 · `FCvtn2t` | `⌊N·S / c⌋` | `⌊(S²−1) / c⌋` | `⌊(S²−1) / c⌋` |
| 역변환 근삿값 | `f` | `f·S/N` | `f·S/N` |
| 일반 분기 대비 역변환 계수 | **약 0.23283배** | 1배 | 1배 |

두 역변환 호출 모두 `DivU64x64Remainder (0xFFFFFFFFFFFFFFFFULL, …)`를 쓴다. 버스와 TSC 각각의 정변환 몫이 두 번째 인자다.

양방향 고정소수점 계수에 각각 `S`가 들어가므로 두 계수의 곱은 `S²`에 가까워야 한다. AMD 분기처럼 정변환 분자를 한 번 더 쓰면 곱이 `N·S`에 가까워진다. 일반 분기에서 쓰는 부호 없는 64비트 최댓값은 `S²`보다 1 작다. 어셈블리에서는 이 값이 `-1`로 보인다.

이론상 배율은 `2³² / 10⁹ = 4.294967296`이고 그 역수는 `10⁹ / 2³² ≈ 0.23283064365`다. 표의 비율이 조금 다른 건 정수 나눗셈에서 나머지를 버리기 때문이다. `N·S = f·c + r`로 놓으면 기존 역변환 계수는 정확히 `f + ⌊r/c⌋`이다. 로그처럼 입력값으로 돌아오는 조건은 `r < c`다.

## 실기에서 확인한 로그

Ryzen 5 3500U 한 대(Family `0xF`, ExtFamily `0x8`, macOS 26.7.4)에서 **패치 전 공식 1.0.8 DEBUG**로 부팅했을 때의 기록이다. 당시 사용한 파일의 SHA-256은 아래 공식 DEBUG 항목과 일치했다. 식별 정보를 뺀 두 줄만 옮겼다.

```text
OC: Current version is DBG-108-2026-09-27
OCAK: BusFreq = 104803360Hz, BusFCvtt2n = 40981198465, BusFCvtn2t = 104803360
```

위 로그는 계산 예시에 사용한 별도의 패치 전 관측값이다. 빌드 구분에는 파일 해시를 쓴다. 아래는 같은 실기에서 따로 수집한 비교 자료다.

## 실기 부팅과 짧은 부하 시험

AMD 한 대에서 짧게 한 차례 시험했다. 기준은 OpenCore 1.0.8 공식 DEBUG였고, 직접 빌드한 1.0.8 DEBUG에는 소스 변경으로 `pair.patch`만 적용했다. 두 빌드의 도구 체인은 다를 수 있다.

패치 적용 파일 · SHA-256 `b6083cfcf114ad532fb1273400ceaa013d361c5d4c498d32a1dbc1a421de5b90`

**적용 전 · 공식 DEBUG**

```text
OCAK: BusFreq = 104803002Hz, BusFCvtt2n = 40981338454, BusFCvtn2t = 104803002
OCAK: TscFreq = 2096060040Hz, TscFCvtt2n = 2049066922, TscFCvtn2t = 2096060040
```

**적용 후 · 자체 DEBUG**

```text
OCAK: BusFreq = 104803224Hz, BusFCvtt2n = 40981251645, BusFCvtn2t = 450126419
OCAK: TscFreq = 2096064499Hz, TscFCvtt2n = 2049062563, TscFCvtn2t = 9002528476
```

버스 역변환 계수는 **104,803,002 → 450,126,419**, TSC 역변환 계수는 **2,096,060,040 → 9,002,528,476**으로 바뀌었다. 둘 다 약 4.295배다. 두 부팅에서 주파수가 조금 달라 단순 전후 비율에는 입력 차이도 반영된다. 각 로그의 주파수로 따로 계산하면 정변환과 역변환 계수가 모두 정확히 일치한다. 이론상 배율은 `2³² / 10⁹ = 4.294967296`이다.

macOS 26(Tahoe)이 정상 부팅했고 Metal 3 가속과 네트워크가 정상 동작했다. 작업자 8개로 익명 메모리 매핑을 사용해 약 10.2 GB에 접근했다. 짧은 부하 시험을 마쳤고 Pageouts 1,233, Swapouts 9,216을 기록했다. **새 커널 패닉 0건, GPU 재시작 0건**이었다.

```bash
python3 scripts/check-formula.py --bus-freq 104803002 --tsc-freq 2096060040
python3 scripts/check-formula.py --bus-freq 104803224 --tsc-freq 2096064499
```

## 어셈블리에서 분자 추적하기

아래는 X64 명령어 중 나눗셈과 관련된 부분을 발췌한 것이다. 주소는 16진수이며 중간 명령어 일부를 생략했다. 주소는 각 빌드 안에서만 비교한다.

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

공식 DEBUG와 RELEASE 모두 AMD 버스 역변환에서 `10⁹ << 32`를 다시 불러온다. 일반 분기에서는 모든 비트가 1인 값을 쓴다. 공식 DEBUG의 TSC 역변환 명령어(`0x7b8a3`)는 `0x7b89e`에서 `%r8`을 거쳐 `%rax`에 넣은 값을 쓴다. 어느 분기를 탔는지에 따라 `%r8` 값이 달라진다.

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

패치 전 RELEASE의 AMD 분기에서는 `%r13`에 정변환 분자가 들어 있다. 일반 분기는 이미 `-1`을 쓴다. 패치를 적용하면 두 분기의 식이 같아져 LLVM이 뒷부분을 `0x3d360`에서 시작하는 공통 코드로 합친다. 정변환은 `%r8`의 값을 쓰고, 두 역변환은 `%r9`의 64비트 최댓값을 `%rax`에 옮겨 쓴다. `%rdx`는 0으로 비운다. 일반 분기는 코드 위치가 바뀌어도 계산식이 같다.

**함수를 식별한 근거**는 패치 전 자체 RELEASE의 문자열 참조다. 버스와 CPU 주파수가 0일 때 쓰는 안내문(`0x79305`, `0x79340`)과 `_tscFCvtt2n`, `_tscFCvtn2t` 심볼명(`0x767de`, `0x75d3c`)을 같은 함수에서 참조한다. 여기에 CPU 분기 조건과 나눗셈 순서를 대조해 `PatchProvideCurrentCpuInfo()`를 찾았다. `.pdata`로는 함수의 경계만 알 수 있다.

## 정적 검증 결과

각 빌드 쌍에서 차이가 난 블록은 모두 패치 전후 각각 하나의 `.pdata` 함수 범위 안에 있었다. 범위는 시작 주소를 포함하고 끝 주소를 제외한다. 명령어 수는 주소를 정규화한 뒤 집계했다.

| 모드 | 일치한 명령어 / 패치 후 전체 | 차이 블록 | 패치 전 범위 | 패치 후 범위 | 함수 크기 변화 |
|:--|--:|--:|:--|:--|--:|
| RELEASE | 113,013 / 113,100 | 43 | `0x3c1f0..0x3e90b` | `0x3c1f0..0x3e8ed` | 10,011 → 9,981 B (−30 B) |
| DEBUG | 135,820 / 135,832 | 10 | `0x49dea..0x4c9f7` | `0x49dea..0x4c9f1` | 11,277 → 11,271 B (−6 B) |

각 빌드 쌍에서 섹션 테이블까지의 PE 헤더가 일치했다(PE32+, X64, EFI 애플리케이션, 진입점 `0x1018`). 함수가 짧아져도 정렬된 섹션 크기는 같아 파일 크기도 같다. 비교 도구는 `.text` 대상 주소 표기, RIP 상대 변위, 주석, 공백 차이를 정규화하고 마지막 `.pdata` 함수 끝까지만 비교한다. 같은 명령어로 집계돼도 실제 참조 대상이 다를 수 있고, 일부 리프 함수는 언와인드 표에 빠질 수 있다. 이 결과로 변경 위치를 좁힐 수 있지만 실행 중 동작까지 보장할 수는 없다.

## 검증에 쓴 파일의 지문

SHA-256은 X64 `OpenCore.efi` 파일 자체를 기준으로 계산했다. 같은 빌드 모드끼리 비교해야 한다. 공식 배포본과 자체 빌드는 크기와 해시가 모두 다르다. 소스 버전이 같아도 도구와 빌드 환경에 따라 결과가 달라질 수 있다.

| X64 | 파일 | 바이트 | SHA-256 |
|:--|:--|--:|:--|
| RELEASE · 대조군 | `OpenCore-unpatched.efi` | 630,784 | `836aa0c7754df65bcc09074e799aeae31dc99b28c774f9e4d002f71172ccdd84` |
| RELEASE · 패치 | `OpenCore-patched-023283.efi` | 630,784 | `29a0d5ac8804808b90dfc2036e4c222199e9efea0e729db7ee2eb153b13f355d` |
| DEBUG · 대조군 | `OpenCore-debug-unpatched.efi` | 823,296 | `b546a2beb9846c42c8410fb67fd965c8c83ce9d1d09ab0f15cbb6f833b3008e2` |
| DEBUG · 패치 | `OpenCore-patched-023283-DEBUG.efi` | 823,296 | `b6083cfcf114ad532fb1273400ceaa013d361c5d4c498d32a1dbc1a421de5b90` |
| 공식 DEBUG | `OpenCore.efi` | 868,352 | `11ba0b763d765fb82187214d1fa2ee5a9330f851461c12e34d532b7b91097875` |
| 공식 RELEASE | `OpenCore.efi` | 626,688 | `9ef21f9d846a992c030fa5858736a6d9efa70a3b4ad88b8d747338bb457b14d4` |

패치 자체의 SHA-256 · `e89b072ebbab33f17b32e4795d6a592ad48b187aaeda36b9496018e9391a1f4b`

## 직접 빌드하고 비교하기

[`build-reference.sh`](scripts/build-reference.sh)는 외부 소스를 받으므로 네트워크 연결이 필요하다. 저장소 밖에 공백이 없고 **아직 존재하지 않는** 디렉터리 경로를 지정한다. 스크립트는 OpenCore 커밋을 확인하고 EDK II 서브모듈과 업스트림 패치 다섯 개를 준비한다. `git apply --check`를 통과하면 대조군 두 개를 먼저 빌드하고 후보 패치를 적용해 두 모드를 다시 빌드한다. 마지막에 해시를 출력하고 소스는 패치된 상태로 남긴다. 공개본을 정리하면서 빌드 스크립트는 구문만 확인했다. 표의 수치는 앞서 수행한 빌드에서 얻었다.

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

[`verify_diff.py`](scripts/verify_diff.py)를 쓰려면 PATH에 `llvm-objdump`가 있어야 한다. 세 번째 인자로 파일명을 주면 화면에 나오는 보고서를 그대로 저장한다. 종료 코드 0은 비교가 끝났다는 뜻이다. 개수가 일치해도 변경 범위와 나눗셈의 피제수를 직접 확인한다. LLVM 출력 형식이 바뀌면 비교 결과도 달라질 수 있다. 결과가 다르면 소스 커밋, 기준 시각, 컴파일러 버전부터 대조한다. [정적 검증 명령](TEST-PLAN.md#layer-a)

## 아직 모르는 것과 복구 방법

AMD 한 대에서 짧게 관찰한 결과다. 30분 이상 연속 운전, 반복 콜드 부팅, 같은 세션에서 패치 전후로 패닉이 날 때까지 부하를 주는 비교는 하지 않았다. 타이머 정확도와 장기 안정성은 미검증이다. TLB 슛다운 관련 패닉이나 다른 불안정 증상이 줄거나 사라진다는 가설은 입증되지 않았다. DEBUG에서 로그를 켜면 계수를 확인할 수 있다. RELEASE에는 해당 디버그 메시지가 없다. CI는 파이썬 테스트와 공개 검사를 수행하며 EFI 빌드와 부팅은 다루지 않는다.

실험 전에 EFI 폴더 전체를 백업하고 파일별 SHA-256을 기록한다. 펌웨어 Boot Override나 부팅 메뉴로 복구용 OS에 직접 들어갈 수 있는지 먼저 확인한다. 시험용 저장 장치에 복사한 파일의 해시를 직접 빌드한 원본과 대조한다. 같은 환경에서 만든 DEBUG 쌍을 쓰고 `OpenCore.efi`만 바꾼다. 부팅 실패, 예상과 다른 계수, 시계 오차, 멈춤, 패닉이 발생하면 즉시 중단한다. 복구용 OS에서 백업을 복원하고 해시와 정상 부팅을 확인한다. [실기 시험 계획과 복구 순서](TEST-PLAN.md#layer-b)

복구할 때는 시험용 볼륨의 `EFI/OC/OpenCore.efi`를 백업 원본으로 덮어쓰고 파일 해시를 확인한다. 다른 파일까지 달라졌다면 EFI 폴더 전체를 복원한다. 자동 복귀가 실패하면 펌웨어의 **Boot Override**에서 복구용 OS를 직접 고른다.

## 공개 전 검사

```bash
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -v
python3 scripts/check-formula.py
python3 scripts/scan_publication.py
```

[검사 스크립트](scripts/scan_publication.py)는 최상위 Git 메타데이터를 제외하고 숨김 파일과 무시된 파일까지 이름과 UTF-8 본문을 검사한다. 심볼릭 링크, 바이너리, 압축 파일, 파이썬 바이트코드 등 빌드 산출물이 있으면 실패한다. 깨끗한 작업 사본을 쓰거나 캐시를 저장소 밖에 둔다. 민감한 내용이 다시 노출되지 않도록 경로와 일치 문자열을 숨기고 유형과 줄 번호만 출력한다. 검사 대상을 늘리려면 `FRAGMENTS`에 나눠 쓴 문자열을, `RULES`에 분류명과 정규식을, `ARTIFACTS`에 확장자를 추가한 뒤 [테스트](tests/test_publication.py)에서 실행 중 예시를 조합한다. 자동 검사가 모든 식별자를 잡을 수는 없으니 공개할 변경분을 직접 검토하고 원본 로그, 설정 파일, 로컬 보고서는 따로 보관한다.

## 출처와 책임 범위

이 프로젝트가 작성한 부분은 [MIT](LICENSE)로 제공한다. 패치 대상은 [acidanthera/OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) 1.0.8(BSD-3-Clause)이며 빌드에는 [acidanthera/audk](https://github.com/acidanthera/audk)의 EDK II(BSD-2-Clause/BSD-3-Clause)를 사용했다. 각 업스트림 저작물에는 원래 라이선스가 적용된다. 패치 적용에 필요한 최소한의 문맥만 담았으며 OpenCorePkg 소스 트리나 개별 소스 파일, 펌웨어, 외부 바이너리는 배포하지 않는다.

업스트림과 독립적으로 진행한 실험이다. 부팅에 실패하면 설치된 OS에 접근하지 못할 수 있다. [MIT 라이선스](LICENSE)에 따라 보증 없이 제공한다. [릴리스 노트](RELEASE_NOTES_v1.0.0.md) · [변경 이력](CHANGELOG.md) · [검증 계획](TEST-PLAN.md)
