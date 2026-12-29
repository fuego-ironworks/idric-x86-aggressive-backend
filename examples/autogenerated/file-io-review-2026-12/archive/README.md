# Idriç native file I/O review

27 December 2026 · [Evidence and issue index](https://github.com/isomorphisms/ai-ci/issues/439#issuecomment-8124681476)

**The checked file reader still does not produce an executable.** Six closure examples and nine Linux argument cases passed. For the actual reader, both targets rejected the recursive call in `takeUntil` while constructing the program's argument list. No file was opened by that reader. The independent stream-copy fixture is a different program.

## Why these tests

The original request concerned a cross-compiled Idriç program for verified plaintext indexes on SDF. The team chose a prefix copy to exercise the route. A 33-byte input distinguishes three claims that got separated during development. The checked example should return only the first 32 bytes. The independent fixture copies all 33. An indexer would need offsets and records, including a way to distinguish EOF from a partial failure. None of the smaller examples proves successful indexing.

The direct fixture can modify its input through an inherited stdout. A caller can select the wrong generated image by supplying a bare filename. Both are reproducible even while the original focused tests pass. The checks use disposable files and bounded output. No account, mailbox, live data, or NetBSD machine was accessed.

## Reproduce

Use Linux x86-64 with Python 3.11 or later, Git, GNU readelf and AWK. Use a temporary filesystem that permits execution. Run `verify.py` with two directory arguments in the order below. Absolute paths work from any directory. The program verifies the exact files in `source-files.tsv`, copies only those files to a private temporary directory and applies the patches there. It performs no network requests and writes nothing to either checkout.

1. [Backend b3ed328](https://github.com/fuego-ironworks/idric-x86-aggressive-backend/commit/b3ed328e6882ef164a8196b72ddfd3db00e29902)
2. [Frontend 29420f7](https://github.com/isomorphisms/Idric/commit/29420f7e5a954ba0a66f622f0311298f823fbfff)

This is a replay of real compiler outputs. It does not rebuild the frontend. The original archive from the [December 27 exact-head run](https://github.com/fuego-ironworks/idric-x86-aggressive-backend/actions/runs/52133486665/job/161205580522) had SHA-256 `011ffc1208f53ba09f3dbc8b46f9257d33f776dc592bc4de09297aff7454e299`. The eight input handoffs in this package were extracted from that archive. The digest table also identifies repeated files and historical outputs. Executables are regenerated locally and compared to those digests. Only unchanged, supported programs are executed in the compiler replay. Altered handoffs are inspected or lowered for refusal tests.

A successful audit reproduces the known defects on the original revision and recognizes the specified improvements in the candidate. It does **not** mean native file I/O is implemented. The two target rejections are expected historical observations. A future backend that emits a reader needs new execution evidence and a changed test.

## Local patch review

These patches are unpublished. All four apply in numbered order against the backend above. Evaluate them separately before integration.

| Patch | Reproduced change | Remaining limit |
|---|---|---|
| 01 · output path | A local AB binary runs even when a BA program shares its basename on PATH. An expectation of BA fails correctly. | No proof against replacement of the file between generation and execution. |
| 02 · standalone reader | Refuses regular-file aliases, checks the argument count and attempts cleanup on returned errors. The original grew a six-byte file to the 4 KiB child limit. | Linux runtime only. NetBSD instruction and ELF inspection only. The check starts after any shell truncation. A signal may still terminate the process. |
| 03 · foreign declarations | Requires the pinned output declaration before specializing a direct or partial call. Six altered argument-program cases on two targets now fail. | Scoped to the supported compiler spelling. Deliberate future ABI changes need separate compatibility review. |
| 04 · argument checks | Rejects a deliberately wrong expected answer in normal and optimized Python. | The rest of the repository still needs a sweep for removable assertions. |

The five focused test modules passed 36 tests before and 41 after. This covers the supplied local candidate only. No new hosted checks, merge, deployment, or approval followed from these patches.

## Evidence

- `results/replay.txt` contains the observed comparison. `probe_checks.py` replays the same checked input in place of compiler emission so only the observer is under test.
- `results/mutation-results.tsv` gives the AWK result for each modified handoff. A correct but unused comparison defeated the original predicate. The original source used the intended targets.
- `source_check.py` pairs a source header with another body. The backend emits the original body's image. This shows why source checking needs independent production evidence.
- `probe.c` and `runtime-blobs.tsv` document a separate Linux host-support experiment. The unchanged C support routines were tested with glibc 2.41 and GCC 14.2.0. `results/host-results.txt` records the results. The Python replay does not build or run this probe. The probe is diagnostic only and supplied no output for the direct backend.
- `source-files.tsv` identifies each reviewed file. `SHA256SUMS` covers the package contents.

## Filed in ai-ci

- [439 · Can a passing compiler regression still leave the original file reader unable to open a file?](https://github.com/isomorphisms/ai-ci/issues/439)
- [440 · The execution receipt gives AB’s digest to the program that printed BA](https://github.com/isomorphisms/ai-ci/issues/440)
- [441 · A read-only file test let the reader append to its own input through stdout](https://github.com/isomorphisms/ai-ci/issues/441)
- [442 · An unused correct comparison hides the wrong call in the Idriç emitter regression](https://github.com/isomorphisms/ai-ci/issues/442)
- [443 · Check every reachable foreign declaration before accepting a native compiler result](https://github.com/isomorphisms/ai-ci/issues/443)
- [444 · Can the proposed reference reader distinguish EOF from a failed read?](https://github.com/isomorphisms/ai-ci/issues/444)
- [445 · The x86 argument test records all nine cases even when the expected answer is never checked](https://github.com/isomorphisms/ai-ci/issues/445)
- [446 · The checked compiler handoff accepts one program’s source with another program’s body](https://github.com/isomorphisms/ai-ci/issues/446)

Further observations went to [the existing compiler compatibility issue](https://github.com/isomorphisms/ai-ci/issues/7#issuecomment-8124646890) and [the destination-filter issue](https://github.com/isomorphisms/ai-ci/issues/436#issuecomment-8124574721).
