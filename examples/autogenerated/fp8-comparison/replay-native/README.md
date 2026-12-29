# Signed FP8 checks on ARM/Thumb and x86-64

The eight ARM arithmetic examples all produced the specified result bytes when run as generated x86-64 ELF images. For binary32 conversion the x86 machine code and reference codec agreed with each other on all 14 inputs. They agreed on 13 of the 14 expected bytes. The exception was quiet NaN `0x7fc00000`. ARM specifies E5M2 `0x7e` and x86 returns `0x7d`. Both encode NaN. A consumer comparing exact payloads will see the difference.

[The ARM verification job](https://github.com/fuego-ironworks/idric-arm-thumb/actions/runs/38206828460/job/114672046569) ran the original self-test under Cortex-A9 QEMU with the [historical Idriç compiler](https://github.com/isomorphisms/Idric/commit/ad674be3e2f0eade5cd007c419a0f0c048548d6a). This replay reads that fixture and runs the x86 backend on Linux. It does not rerun QEMU. The fourteen direct primitive tests load raw binary32 bits into XMM0, emit the pinned saturating quantizer, execute each ELF image and check the byte against both the x86 reference codec and the ARM fixture. The eight arithmetic cases and the separate 1,024 multiplications also execute generated machine code.

## Reproduce the table

Use a Linux x86-64 host with Git, Python 3.13 and a temporary directory that allows executable files. Ithon's checked host frontend uses Python. The x86 backend, ELF writer and existing test launcher are imported as foreign modules from pinned Git objects. No installation or network access is performed by the replay.

| Directory argument | Repository | Required commit |
| --- | --- | --- |
| Ithon checkout | [dilapidated-shed/ithon](https://github.com/dilapidated-shed/ithon/commit/74ab6d6044b07b76a910978437a34a6b5ac6acda) | `74ab6d6044b07b76a910978437a34a6b5ac6acda` |
| ARM repository | [fuego-ironworks/idric-arm-thumb](https://github.com/fuego-ironworks/idric-arm-thumb/commit/0a71c5ea3c40528ed49e7afbfcfaf38737f7a33e) | `0a71c5ea3c40528ed49e7afbfcfaf38737f7a33e` |
| x86 repository | [fuego-ironworks/idric-x86-aggressive-backend](https://github.com/fuego-ironworks/idric-x86-aggressive-backend/commit/51f0e87e6686665d83c285484f056c03fc3ae47f) | `51f0e87e6686665d83c285484f056c03fc3ae47f` |

Check out Ithon at its listed commit. The other two repositories need only contain the listed commits. Replace the four absolute paths in this invocation with the corresponding local paths.

`/usr/bin/python3 -I -B /absolute/ithon/ithon_host.py /absolute/replay/compare-fp8.pi /absolute/arm /absolute/x86`

The verifier reads the exact four files from Git and checks their SHA-256 digests before importing the x86 implementation. Compare standard output to `results.tsv`. Exit status zero requires the recorded NaN difference and all other comparisons to match. Only the last two rows summarize multiple cases. The original execution used Python 3.13.5 with Ithon. Its whole-module check is in `checked.jsonl`.

## Independent multiplication test

For each format multiply every byte by both 1.5 and −1.5 in saturating mode. Express the magnitude of each finite input in integer units of the smallest subnormal. The spacing doubles at each new normal exponent after the first. Find the closest representable result by comparing three times the input magnitude to twice each candidate. An exact tie selects the even code. Treat signed zeros, infinities and NaNs separately. The run exercised 372 halfway cases and 32 finite products above maximum magnitude.

Five temporary mutations each exited 1. Flipping the input sign bit only in the native converter caused a mismatch with the reference codec. An incorrect digest was rejected before execution. Substituting E5M2 for E4M3 failed the first addition. Rounding ties to odd failed on E4M3 byte `0x01` times `0x3c`. Substituting the infinity code for the expected NaN failed the `0x7fc00000` check.

The [compiler work record](https://github.com/isomorphisms/flexible-pipes/issues/83) also calls for independent ai-ci acceptance and the ordinary checked-source compiler path. These local comparisons do not establish those results or physical device execution.
