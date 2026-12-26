"""Linux restrictions for the final, disposable evaluation child.

Install before opening any repository code, wheels or checkpoint. The trusted
parent must exec a fresh, single-threaded interpreter with a minimal environment,
no credentials, private directories, bounded pipes and external resource limits.
No GPU device ioctl is authorized by this baseline. Never use a successful CPU
fixture as permission to execute arbitrary code in a shared Space.
"""
import ctypes as c
import errno
import os
import platform
import stat
import sys
from pathlib import Path

MAX_SCRATCH_BYTES = 64 * 1024**2
MAX_SCRATCH_FILES = 16
MAX_SCRATCH_DIRS = 64


class _Rule(c.Structure):
    _pack_ = 1
    _fields_ = [('access', c.c_uint64), ('parent_fd', c.c_int32)]


def _roots(source, scratch):
    roots = []
    for value in (source, scratch):
        path = Path(value)
        if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir():
            raise ValueError('invalid_child_directory')
        roots.append(path)
    a, b = roots
    if a == b or a in b.parents or b in a.parents or os.path.samefile(a, b):
        raise ValueError('overlapping_child_directories')
    return roots


def _output_slots(scratch):
    """Only the trusted stager can create files in this empty, private tree."""
    files = []
    dirs = [scratch]
    for folder in dirs:
        for path in folder.iterdir():
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode) and len(dirs) < MAX_SCRATCH_DIRS:
                dirs.append(path)
            elif (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == 0
                  and len(files) < MAX_SCRATCH_FILES):
                files.append(path)
            else:
                raise ValueError('invalid_scratch_entry')
    if not files:
        raise ValueError('empty_scratch')
    return files


def _filesystem(libc, source, scratch, slots):
    # ABI 3 adds TRUNCATE. ABI 5 adds IOCTL_DEV. No execute, device creation,
    # cross-directory refer, symlink creation or device ioctl grants.
    abi = libc.syscall(444, None, 0, 1)
    if abi < 3:
        raise RuntimeError('landlock_unavailable')
    mask = c.c_uint64((1 << (16 if abi >= 5 else 15)) - 1)
    rules = libc.syscall(444, c.byref(mask), c.sizeof(mask), 0)
    if rules < 0:
        raise RuntimeError('landlock_create_failed')
    try:
        read = (1 << 2) | (1 << 3)
        # WRITE_FILE and TRUNCATE apply only to the finite set of output
        # inodes. Never grant create/remove/rename or directory-wide write.
        write = (1 << 1) | (1 << 14)
        for root, rights in [(source, read), (scratch, read), *((slot, write) for slot in slots)]:
            flags = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
            fd = os.open(root, flags | (os.O_DIRECTORY if rights == read else 0))
            try:
                if libc.syscall(445, rules, 1, c.byref(_Rule(rights, fd)), 0):
                    raise RuntimeError('landlock_rule_failed')
            finally:
                os.close(fd)
        if libc.syscall(446, rules, 0):
            raise RuntimeError('landlock_apply_failed')
    finally:
        os.close(rules)


def _syscalls(lib):
    # Native architecture only. No socket, task creation, exec, signalling
    # other processes, ptrace, descriptor passing or asynchronous I/O APIs.
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_init.argtypes = [c.c_uint32]
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_load.argtypes = [c.c_void_p]
    lib.seccomp_release.argtypes = [c.c_void_p]
    lib.seccomp_release.restype = None
    ctx = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not ctx:
        raise RuntimeError('seccomp_create_failed')
    try:
        # Refuse unnamed temporary inodes even on filesystems supporting them.
        class Compare(c.Structure):
            _fields_ = [('arg', c.c_uint), ('op', c.c_int), ('mask', c.c_uint64), ('value', c.c_uint64)]
        lib.seccomp_rule_add_array.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint, c.POINTER(Compare)]
        mask = os.O_TMPFILE & ~os.O_DIRECTORY
        condition = Compare(2, 7, mask, 0)  # SCMP_CMP_MASKED_EQ, openat flags
        call = lib.seccomp_syscall_resolve_name(b'openat')
        if not mask or call < 0 or lib.seccomp_rule_add_array(ctx, 0x7fff0000, call, 1, c.byref(condition)):
            raise RuntimeError('seccomp_open_failed')
        names = b"""read write readv writev pread64 pwrite64 close lseek
            newfstatat fstat statx getdents64
            ftruncate fsync fdatasync fcntl getcwd readlinkat mmap munmap
            mremap brk madvise mprotect futex clock_gettime clock_nanosleep
            gettimeofday getrandom getpid gettid getuid geteuid getgid getegid
            sched_yield rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack
            restart_syscall exit exit_group""".split()
        for name in names:
            number = lib.seccomp_syscall_resolve_name(name)
            if number < 0 or lib.seccomp_rule_add(ctx, 0x7fff0000, number, 0):
                raise RuntimeError('seccomp_rule_failed')
        if lib.seccomp_load(ctx):
            raise RuntimeError('seccomp_load_failed')
    finally:
        lib.seccomp_release(ctx)


def _limit_resources(slot_count=1):
    """The sum of the immutable per-inode ceilings cannot exceed the run cap."""
    import resource
    if type(slot_count) is not int or not 1 <= slot_count <= MAX_SCRATCH_FILES:
        raise ValueError('invalid_slot_count')
    for ident, ceiling in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_CPU, 60),
                           (resource.RLIMIT_NOFILE, 64), (resource.RLIMIT_AS, 1024**3),
                           (resource.RLIMIT_FSIZE, MAX_SCRATCH_BYTES // slot_count)):
        soft, hard = resource.getrlimit(ident)
        limit = min([ceiling] + [v for v in (soft, hard) if v != resource.RLIM_INFINITY])
        resource.setrlimit(ident, (limit, limit))
        if resource.getrlimit(ident) != (limit, limit):
            raise RuntimeError('child_resource_limit_unconfirmed')


def restrict_child(source, scratch):
    """Irreversible. Any exception must terminate the worker before evaluation."""
    if sys.platform != 'linux' or platform.machine() != 'x86_64':
        raise RuntimeError('unsupported_child_platform')
    source, scratch = _roots(source, scratch)
    libc = c.CDLL(None, use_errno=True)
    seccomp = c.CDLL('libseccomp.so.2')
    if os.listdir('/proc/self/task') != [str(os.getpid())]:
        raise RuntimeError('threaded_child')
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(4, 0, 0, 0, 0):
        raise RuntimeError('child_privileges')
    os.chdir(scratch)
    os.umask(0o077)
    for fd in os.listdir('/proc/self/fd'):
        if int(fd) > 2:
            try:
                os.close(int(fd))
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
    slots = _output_slots(scratch)
    _limit_resources(len(slots))
    _filesystem(libc, source, scratch, slots)
    _syscalls(seccomp)
