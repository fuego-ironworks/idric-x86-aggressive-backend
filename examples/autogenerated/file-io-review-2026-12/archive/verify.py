"""Reproduce the pinned audit in private temporary directories on Linux x86-64."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent

def require(condition, message):
    if not condition:
        raise SystemExit('FAIL  ' + message)

def run(command, directory, expected=0):
    result = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, timeout=40)
    require(result.returncode == expected, f'{command!r}, exit {result.returncode}\n{result.stdout}')
    return result.stdout

def copy_sources(source, output):
    for row in (root/'source-files.tsv').read_text().splitlines():
        owner, digest, relative = row.split('\t')
        src = source[owner]/relative
        require(hashlib.sha256(src.read_bytes()).hexdigest() == digest, f'wrong input {src}')
        dest = output/relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)

def check_observer(tree):
    for options in ([], ['-O']):
        command = [sys.executable, *options, root/'probe_checks.py', tree]
        valid = run([*command, 'correct'], tree)
        require('second-argument\t3\t2159\t0' in valid, 'original output missing')
        escaped = bool(options) and tree.name == 'before'
        changed = run([*command, 'wrong'], tree, 0 if escaped else 1)
        require('second-argument' in changed, 'wrong failure reason')
        if tree.name == 'candidate':
            require("expected b'!N', observed b'!Y'" in changed, 'wrong expected/observed pair')
        print(tree.name, 'optimized' if options else 'ordinary', 'wrong expectation',
              'MISSED' if escaped else 'rejected')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backend', type=Path, help='x86 backend checkout at b3ed328')
    parser.add_argument('frontend', type=Path, help='Idriç checkout at 29420f7')
    args = parser.parse_args()
    require((platform.system(),platform.machine()) == ('Linux','x86_64'), 'Linux x86-64 required')
    require(sys.flags.optimize == 0, 'start in normal Python mode for the two-mode comparison')
    with TemporaryDirectory() as temp:
        base = Path(temp)
        before = base/'before'
        candidate = base/'candidate'
        copy_sources({'backend':args.backend.resolve(),'frontend':args.frontend.resolve()},before)
        shutil.copytree(before,candidate)
        for patch in sorted((root/'patches').glob('*.patch')):
            run(['git','apply','--check',patch],candidate)
            run(['git','apply',patch],candidate)
        for directory,count in ((before,36),(candidate,41)):
            tests = run([sys.executable, '-m','unittest','discover','-s','tests'],directory)
            require(f'Ran {count} tests' in tests and tests.rstrip().endswith('OK'),tests)
            print(directory.name, count, 'focused unit tests passed')
            out = run([sys.executable,root/'replay.py',directory],directory)
            print(out,end='')
            old = directory == before
            require(out.count('ACCEPTED identical ELF True') == (6 if old else 0), 'foreign case count')
            require(out.count('REJECTED unsupported_putchar_declaration') == (0 if old else 6), 'foreign diagnosis')
            require(out.count('REJECTED unsupported_call') == 2, 'argument declaration control')
            require(('semantic_result\tPASS\t4241' if old else 'semantic_result\tFAIL\texpected=4241,actual=4142') in out,'competing executable')
            check_observer(directory)
        binding = run([sys.executable,root/'source_check.py',before],base)
        require('same ELF as original: True same ELF as claimed source: False' in binding,binding)
        print(binding,end='')
        result = run([sys.executable,root/'run_mutations.py',before],base)
        expected = (root/'results/mutation-results.tsv').read_text().splitlines()[1:]
        require([x.split() for x in result.splitlines()]==[x.split() for x in expected],result)
        print('Reproduced emitter outcomes including the unused comparison.')
        # Run the new, bounded reader tests against the original runtime too.
        shutil.copyfile(candidate/'tests/test_native_file_io.py',before/'tests/test_native_file_io.py')
        alias_test = run([sys.executable,'-m','unittest','discover','-s','tests','-p',
                          'test_native_file_io.py','-k','regular_file_aliases'],before,1)
        require('failures=2' in alias_test and 'hardlink' in alias_test,alias_test)
        print('Original reader failed both bounded alias controls. Patched reader passed.')
        print('Audit reproduced. File reader still stopped before ELF generation. NetBSD execution was not attempted.')

if __name__ == '__main__':
    main()
