"""Anchored task I/O: pinned Windows directories or POSIX directory descriptors."""
import ctypes
import hashlib
import os
import stat
import uuid
from pathlib import Path


def _win_open(path, *, directory=False, deleting=False):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel.CreateFileW.restype = ctypes.c_void_p
    # FILE_READ_ATTRIBUTES alone does not participate in Windows delete-sharing
    # protection. Include directory read/list access to make the pin effective.
    access = 0x80000000 if directory else 0x80000000 | (0x10000 if deleting else 0)
    # Directory handles deny replacement; artifact handles also deny edits.
    share = 3 if directory else 1
    handle = kernel.CreateFileW(str(path), access, share, None, 3,
        0x00200000 | (0x02000000 if directory else 0), None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    class Attributes(ctypes.Structure):
        _fields_ = [('attributes', ctypes.c_uint32), ('tag', ctypes.c_uint32)]
    info = Attributes()
    kernel.GetFileInformationByHandleEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    if (not kernel.GetFileInformationByHandleEx(handle, 9, ctypes.byref(info), ctypes.sizeof(info))
            or info.attributes & 0x400 or bool(info.attributes & 0x10) != directory):
        kernel.CloseHandle(handle)
        raise ValueError('task_path_escape')
    return kernel, handle


def _win_read(path, maximum, expected=None):
    import msvcrt
    kernel, handle = _win_open(path, deleting=expected is not None)
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(descriptor, 'rb') as stream:
        content = stream.read(maximum + 1)
        if expected is not None:
            if len(content) > maximum or hashlib.sha256(content).hexdigest() != expected:
                raise ValueError('task_artifact_changed')
            class Disposition(ctypes.Structure):
                _fields_ = [('delete', ctypes.c_ubyte)]
            disposition = Disposition(1)
            kernel.SetFileInformationByHandle.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
            if not kernel.SetFileInformationByHandle(handle, 4, ctypes.byref(disposition), ctypes.sizeof(disposition)):
                raise ctypes.WinError(ctypes.get_last_error())
        return content


class Directory:
    def __init__(self, vault, task_id, *, create=False):
        self.path = Path(vault).resolve() / '.knowledge_tasks' / task_id
        self.handles, self.chain, self.fd = [], [], None
        root = Path(vault).resolve()
        try:
            if os.name == 'nt':
                current = Path(root.anchor)
                self._pin_windows(current)
                for part in root.parts[1:]:
                    current = current / part
                    if create:
                        current.mkdir(exist_ok=True)
                    self._pin_windows(current)
                for part in ('.knowledge_tasks', task_id):
                    current = current / part
                    if create:
                        current.mkdir(exist_ok=True)
                    self._pin_windows(current)
            else:
                fd = os.open(root.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                self.handles.append(fd)
                for part in (*root.parts[1:], '.knowledge_tasks', task_id):
                    if create:
                        try:
                            os.mkdir(part, dir_fd=fd)
                        except FileExistsError:
                            pass
                    child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    self.handles.append(child)
                    self.chain.append((fd, part, child))
                    fd = child
                self.fd = fd
            self.check()
        except BaseException:
            self.close()
            raise

    def _pin_windows(self, path):
        kernel, handle = _win_open(path, directory=True)
        self.handles.append((kernel, handle))

    def close(self):
        for handle in reversed(self.handles):
            if os.name == 'nt':
                handle[0].CloseHandle(handle[1])
            else:
                os.close(handle)
        self.handles = []

    def check(self):
        if os.name != 'nt':
            for parent, name, child in self.chain:
                try:
                    current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                except OSError as error:
                    raise ValueError('task_path_escape') from error
                opened = os.fstat(child)
                if not stat.S_ISDIR(current.st_mode) or (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino):
                    raise ValueError('task_path_escape')

    def exists(self, name):
        self.check()
        try:
            value = (self.path / name).lstat() if os.name == 'nt' else os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(value.st_mode) or getattr(value, 'st_file_attributes', 0) & 0x400:
            raise ValueError('task_path_escape')
        return True

    def read(self, name, maximum):
        self.check()
        if os.name == 'nt':
            content = _win_read(self.path / name, maximum)
        else:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=self.fd)
            with os.fdopen(fd, 'rb') as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise ValueError('task_path_escape')
                content = stream.read(maximum + 1)
        if len(content) > maximum:
            raise ValueError('task_too_large')
        self.check()
        return content

    def atomic(self, name, content):
        self.check()
        temporary = '.tmp-' + uuid.uuid4().hex
        if os.name == 'nt':
            from selfos.storage.files import _atomic_write
            return _atomic_write(self.path / name, content)
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(content); stream.flush(); os.fsync(stream.fileno())
            self.check()
            os.replace(temporary, name, src_dir_fd=self.fd, dst_dir_fd=self.fd)
            self.check()
        finally:
            try:
                os.unlink(temporary, dir_fd=self.fd)
            except FileNotFoundError:
                pass

    def publish(self, content):
        self.check()
        temporary = '.tmp-' + uuid.uuid4().hex
        if os.name == 'nt':
            from selfos.storage.files import _atomic_write
            temporary_path = self.path / temporary
            _atomic_write(temporary_path, content)
            try:
                os.link(temporary_path, self.path / 'brief.md')
            finally:
                temporary_path.unlink(missing_ok=True)
        else:
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(content); stream.flush(); os.fsync(stream.fileno())
                self.check()
                os.link(temporary, 'brief.md', src_dir_fd=self.fd, dst_dir_fd=self.fd, follow_symlinks=False)
                self.check()
            finally:
                os.unlink(temporary, dir_fd=self.fd)

    def remove(self, name):
        self.check()
        if os.name == 'nt':
            (self.path / name).unlink(missing_ok=True)
        else:
            try:
                os.unlink(name, dir_fd=self.fd)
            except FileNotFoundError:
                pass

    def exclusive(self, name, content):
        self.check()
        if os.name == 'nt':
            fd = os.open(self.path / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        else:
            fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)

    def remove_unchanged(self, expected):
        self.check()
        if os.name == 'nt':
            _win_read(self.path / 'brief.md', 128 * 1024, expected)
            return
        # Rename the actual file atomically, not an earlier checked pathname.
        # Retain the quarantine as recovery evidence: even a writer holding an
        # old descriptor cannot lose its concurrent edits through our unlink.
        quarantine = '.undo-' + uuid.uuid4().hex + '.md'
        os.rename('brief.md', quarantine, src_dir_fd=self.fd, dst_dir_fd=self.fd)
        try:
            content = self.read(quarantine, 128 * 1024)
            if hashlib.sha256(content).hexdigest() != expected:
                raise ValueError('task_artifact_changed')
        except BaseException:
            try:
                os.link(quarantine, 'brief.md', src_dir_fd=self.fd, dst_dir_fd=self.fd, follow_symlinks=False)
            except FileExistsError:
                pass
            raise
