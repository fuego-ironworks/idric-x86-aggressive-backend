# Native process arguments

A process supplies its argument count and a vector of terminated byte strings at entry. The count includes the executable name. The program reads a supplied argument only after checking that its index lies within the vector. Its observable result is one character indicating which command line it received.

The checked source declares the same count and indexed-string foreign contracts as the private bindings behind System.getArgs. The backend must preserve the entry stack across output and nested calls. A count is a scalar. An argument string can be compared with a literal without exposing its native address as an integer.

Compile this source with the checked one-step emitter from isomorphisms/Idric revision `29420f7e5a954ba0a66f622f0311298f823fbfff`. The existing checked-closure acceptance job runs `scripts/check_process_arguments.py` with that compiler. It regenerates the handoff twice, generates both targets twice, and runs one Linux ELF against nine argument vectors. With exactly two user arguments its second argument determines whether it writes `!Y` or `!N`. Other counts produce `!-`. The initial write happens before the process reads its count.

The emitted entry saves the original stack pointer across those writes. Indexed access checks the index against argc using an unsigned comparison, so negative indices and indices at or above argc exit with status 2 before reading a pointer. The string equality operation compares an argv value and an unescaped literal as terminated UTF-8 bytes. Unit regressions cover argv[0], non-ASCII and empty literals, read bounds, raw-address misuse, and both branches of a runtime range proof. NetBSD evidence is cross-generation and ELF inspection.

## Checked argument lists

The compiler also implements `System.getArgs` by constructing a finite index range and traversing it with argument reads. The backend proves the last and successor cases for that range, then checks the empty and nonempty cases of the traversal. The latter must read the head index once before applying the tail action once. An extra effect, an unproved predicate, a different successor or a changed foreign contract prevents this optimization.

The emitted executable branches on the actual argument count. This bounded specialization requires one count read and one argument-list action. The zero and singleton branches must independently return an empty list without reads and a singleton with exactly one read at index zero. For larger counts each demanded list cell uses the original bounds-checked process argument operation. The backend allocates no list, and the checked specialization budget covers the first attempt and the retry together. Arbitrary recursion and escaping lists remain unsupported.

`fixtures/closures/ListPath.one-step` is unmodified output of isomorphisms/Idric at `22c55e878269f42c0720a9b57bdd52ab2eec9712` from `ListPath.idric`. The retained handoff SHA-256 is `3a39b97f8d7bac816917c6dd7ba35515852febf5cb41b0193543928e136e1583`. To replay it run `python3 -m unittest discover -s tests -p 'test_argument_lists.py' -v`. The checked closure job also regenerates ListPath, Prefix and PairMatch twice from source and checks fresh handoffs against independent expected stdout, stderr and status on Linux. The cases cover exact and prefix matches, empty strings, non-ASCII arguments, ordering and 1,024 user arguments. A separate startup harness places a zero count and empty vectors on the entry stack. PairMatch then writes 0, while an ordinary invocation with no user arguments writes Z.

Both targets still reject the original 158-definition `BinaryFilePrefix.idric` handoff (SHA-256 `09780efc1a45ebb599df1b7cc11c35a088e8735da56fd20629c5ca2eac84f38d`). The argument traversal and explicit exit on the wrong-arity branch now specialize. The next rejection is `closure_case_result` in `Prelude.Interfaces.when`. Checked native file operations and NetBSD execution remain unverified.

## Explicit process exit experiment

The exact checked `System.prim__exit` foreign declaration, an erased world and a proved status in 0 through 255 permit a direct exit syscall. This backend writes directly and has no buffered streams or cleanup callbacks. Arbitrary C exit semantics, unwinding and cleanup remain outside this experiment.

ExitImmediate writes ! and exits 74 before a trailing X. ExitPath exits 64 for a wrong argument count, exits 66 for an empty path and writes Y with status 0 for a nonempty path. Neither witness opens a file. The two retained handoffs are direct output of isomorphisms/Idric `22c55e878269f42c0720a9b57bdd52ab2eec9712`. Replay with `python3 -m unittest discover -s tests -p 'test_checked_exit.py' -v`. Linux execution and NetBSD image generation are distinct checks.
