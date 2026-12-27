"""Cross-platform structural and Linux-native tests of direct I/O codegen."""

import os
import platform
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.elf64 import CODE_OFFSET, ELF_BASE, NETBSD_10_ABI_VERSION, netbsd_ident_note, write_elf
from backend.native_file_io import BUFFER_BYTES, SYSCALLS, cross_compile


class NetBSDFileIOTests(unittest.TestCase):
    def test_syscall_numbers_are_target_specific(self):
        self.assertEqual(SYSCALLS['netbsd-x86_64'],
                         dict(exit=1, read=3, write=4, open=5, close=6, fstat=440))
        self.assertEqual(SYSCALLS['linux-x86_64'],
                         dict(exit=60, read=0, write=1, open=2, close=3, fstat=5))

    def test_netbsd_descriptor_identity_in_machine_code(self):
        # Inspect emitted amd64 bytes independently of the instruction listing.
        # __fstat50(fd, rsp), branch on carry, then test st_mode at +8.
        code = cross_compile('netbsd-x86_64')[0][CODE_OFFSET:]
        fstat = bytes.fromhex('48 8d 34 24 48 b8 b8 01 00 00 00 00 00 00 0f 05 0f 82')
        self.assertEqual(code.count(fstat), 2)
        self.assertTrue(code.startswith(bytes.fromhex('48 83 3c 24 02 0f 85')))  # argc != 2
        self.assertEqual(code.count(bytes.fromhex('8b 84 24 08 00 00 00 25 00 f0 00 00')), 2)
        self.assertEqual(code.count(bytes.fromhex('48 3d 00 80 00 00 0f 85')), 2)
        # Preserve and compare all 64 bits of st_dev at +0 and st_ino at +16.
        self.assertIn(bytes.fromhex('4c 8b a4 24 00 00 00 00 4c 8b ac 24 10 00 00 00'), code)
        self.assertIn(bytes.fromhex('48 8b 84 24 00 00 00 00 4c 39 e0 0f 85'), code)
        self.assertIn(bytes.fromhex('48 8b 84 24 10 00 00 00 4c 39 e8 0f 84'), code)

    def test_netbsd_note_segment(self):
        binary, listing = cross_compile('netbsd-x86_64')
        self.assertEqual(binary[:7], b'\x7fELF\x02\x01\x01')
        self.assertEqual(struct.unpack_from('<H', binary, 18)[0], 62)
        self.assertEqual(struct.unpack_from('<H', binary, 56)[0], 2)
        self.assertEqual(struct.unpack_from('<Q', binary, 24)[0], ELF_BASE + CODE_OFFSET)
        self.assertEqual(struct.unpack_from('<Q', binary, 40)[0], 0)
        self.assertEqual(binary[0x200:0x218], netbsd_ident_note())
        self.assertEqual(len(netbsd_ident_note()), 24)
        # Second ELF64 program header is a four-byte-aligned PT_NOTE.
        self.assertEqual(struct.unpack_from('<IIQQQQQQ', binary, 120),
                         (4, 4, 0x200, ELF_BASE+0x200, ELF_BASE+0x200, 24, 24, 4))
        self.assertIn('jc read_error', listing)
        self.assertIn('jc write_error', listing)
        self.assertIn('jc open_error', listing)
        self.assertIn('syscall ; close', listing)
        self.assertIn('cmp rax, 4', listing)  # EINTR
        self.assertNotIn('cmp rax, -4095', listing)
        self.assertEqual(binary, cross_compile('netbsd-x86_64')[0])

    def test_linux_elf_is_backwards_compatible(self):
        image, listing = cross_compile('linux-x86_64')
        self.assertEqual(struct.unpack_from('<H', image, 56)[0], 1)
        self.assertNotIn(b'NetBSD\0', image)
        self.assertIn('cmp rax, -4095', listing)
        self.assertIn('cmp rax, -4', listing)  # EINTR
        self.assertNotIn('jc read_error', listing)
        code=b'\x0f\x0b'
        previous=(b'\x7fELF\x02\x01\x01'+b'\x00'*9
                  +struct.pack('<HHIQQQIHHHHHH',2,62,1,ELF_BASE+CODE_OFFSET,64,0,0,64,56,1,0,0,0)
                  +struct.pack('<IIQQQQQQ',1,5,0,ELF_BASE,ELF_BASE,CODE_OFFSET+len(code),CODE_OFFSET+len(code),4096))
        self.assertEqual(write_elf(code), previous.ljust(CODE_OFFSET,b'\x00')+code)

    def test_bad_abi_version_fails_closed(self):
        for invalid in (-1, 0, 2**32):
            with self.assertRaises(ValueError):
                cross_compile('netbsd-x86_64', netbsd_abi_version=invalid)
        with self.assertRaises(ValueError):
            cross_compile('windows-x86_64')

    @unittest.skipUnless(platform.system()=='Linux' and platform.machine()=='x86_64',
                         'native execution requires Linux x86-64')
    def test_linux_native_binary_file_copy_and_errors(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            elf = folder/'file-reader'
            elf.write_bytes(cross_compile('linux-x86_64')[0])
            elf.chmod(0o755)
            for content in (b'', b'abc', bytes(range(256)),
                            b'\x00\xff\r\nFrom thing\n'+os.urandom(BUFFER_BYTES*3+19)):
                source=folder/'binary-file'
                source.write_bytes(content)
                result=subprocess.run([elf,source],capture_output=True,check=False,timeout=3)
                self.assertEqual(result.returncode,0,(result.stdout[:80],result.stderr))
                self.assertEqual(result.stdout,content)
                self.assertEqual(result.stderr,b'')
            missing = folder / 'not-here'
            for args, status in (([], 64), ([source, 'extra'], 64), ([missing, 'extra'], 64),
                                 ([missing], 66)):
                with self.subTest(args=args):
                    result = subprocess.run([elf, *args], capture_output=True, timeout=3)
                    self.assertEqual((result.returncode, result.stdout, result.stderr),
                                     (status, b'', b''))

    @unittest.skipUnless(platform.system()=='Linux' and platform.machine()=='x86_64',
                         'native execution requires Linux x86-64')
    def test_descriptor_errors_refuse_even_before_an_empty_copy(self):
        def close_both():
            os.close(0)
            os.close(1)

        with tempfile.TemporaryDirectory() as root:
            reader = Path(root) / 'reader'
            reader.write_bytes(cross_compile('linux-x86_64')[0])
            reader.chmod(0o755)
            source = Path(root) / 'empty'
            source.touch()
            # open gets fd 1 if stdout alone is closed. With both closed it
            # gets fd 0 and the second fstat must diagnose the missing stdout.
            for setup in (lambda: os.close(1), close_both):
                for path in (source, os.devnull):
                    with self.subTest(setup=setup, path=path):
                        result = subprocess.run([reader, path], stdin=subprocess.DEVNULL,
                                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                                preexec_fn=setup, timeout=3)
                        self.assertEqual((result.returncode, result.stderr), (74, b''))
            # Force the first fstat to fail with ENOSYS instead of returning metadata.
            with patch.dict(SYSCALLS['linux-x86_64'], fstat=0x7fffffff):
                reader.write_bytes(cross_compile('linux-x86_64')[0])
            source.write_bytes(b'must not be emitted')
            result = subprocess.run([reader, source], capture_output=True, timeout=3)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (74, b'', b''))

    @unittest.skipUnless(platform.system()=='Linux' and platform.machine()=='x86_64',
                         'native execution requires Linux x86-64')
    def test_regular_file_aliases_are_refused_before_first_write(self):
        import resource

        def bound_file_growth():
            # A regression could repeatedly copy the data it just appended.
            resource.setrlimit(resource.RLIMIT_FSIZE, (4096, 4096))

        def identity(stat):
            return stat.st_dev, stat.st_ino

        content = b'\x00\xff\r\nAB'
        separate = b'123456'

        def check(kind, probe):
            with self.subTest(kind=kind, probe=probe), tempfile.TemporaryDirectory() as root:
                folder = Path(root)
                source = folder / 'source'
                source.write_bytes(content)
                original = identity(source.stat())
                path = folder / 'out'
                if kind == 'same':
                    path = source
                elif kind == 'symlink':
                    path.symlink_to(source)
                elif kind == 'distinct':
                    path.write_bytes(separate)
                else:
                    path.hardlink_to(source)
                with path.open('ab') as destination:
                    opened = identity(os.fstat(destination.fileno()))
                    alias = kind != 'distinct'
                    self.assertEqual(original == opened, alias)
                    if kind == 'renamed':
                        path.rename(folder / 'moved')
                        path.write_bytes(separate)
                        self.assertNotEqual(identity(path.stat()), opened)
                    reader = folder / 'reader'
                    # In the probe, write(1, ...) becomes exit(1). The distinct
                    # file exercises the probe and aliases must never reach it.
                    overrides = {'write': 60} if probe else {}
                    with patch.dict(SYSCALLS['linux-x86_64'], overrides):
                        reader.write_bytes(cross_compile('linux-x86_64')[0])
                    reader.chmod(0o755)
                    result = subprocess.run([reader, source], stdout=destination,
                                            stderr=subprocess.PIPE, timeout=3,
                                            preexec_fn=bound_file_growth)
                    self.assertEqual(identity(source.stat()), original)
                    self.assertEqual(source.stat().st_size, len(content))
                    self.assertEqual(source.read_bytes(), content)
                    after = os.fstat(destination.fileno())
                    self.assertEqual(identity(after), opened)
                    expected = content if alias else separate
                    status = 74 if alias else 1
                    if not alias and not probe:
                        expected += content
                        status = 0
                    self.assertEqual((after.st_size, destination.tell()), (len(expected), len(expected)))
                    self.assertEqual(path.read_bytes(), separate if kind == 'renamed' else expected)
                    self.assertEqual((result.returncode, result.stderr), (status, b''))

        for kind in ('same', 'hardlink', 'symlink', 'renamed', 'distinct'):
            check(kind, probe=False)
            check(kind, probe=True)

    @unittest.skipUnless(platform.system()=='Linux' and platform.machine()=='x86_64',
                         'native execution requires Linux x86-64')
    def test_error_paths_reach_close_with_the_opened_input(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            reader = folder / 'reader'
            source = folder / 'source'
            source.write_bytes(b'ab')
            destination = folder / 'destination'
            destination.touch()
            # The real reader must exit 74 on both errors. An instrumented
            # copy turns close(fd) into exit(fd) to observe attempted cleanup.
            # With all three standard fds open and close_fds=True, open gets 3.
            for close_number, expected in ((3, 74), (60, 3)):
                with patch.dict(SYSCALLS['linux-x86_64'], close=close_number):
                    reader.write_bytes(cross_compile('linux-x86_64')[0])
                reader.chmod(0o755)
                for path in (folder, source):
                    with self.subTest(probe=close_number, path=path), destination.open('rb') as readonly:
                        # Reading a directory fails. Reading a file succeeds
                        # but writing to this read-only stdout fails.
                        result = subprocess.run([reader, path], stdin=subprocess.DEVNULL,
                                                stdout=readonly, stderr=subprocess.PIPE,
                                                close_fds=True, timeout=3)
                        self.assertEqual((result.returncode, result.stderr), (expected, b''))


if __name__=='__main__':
    unittest.main()
