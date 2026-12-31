# Copyright 2010-2026 The pygit2 contributors
#
# This file is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 2,
# as published by the Free Software Foundation.
#
# In addition to the permissions in the GNU General Public License,
# the authors give you unlimited permission to link the compiled
# version of this file into combinations with other programs,
# and to distribute those combinations without any restriction
# coming from the use of this file.  (The General Public License
# restrictions do apply in other respects; for example, they cover
# modification of the file, and distribution when not linked into
# a combined executable.)
#
# This file is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; see the file COPYING.  If not, write to
# the Free Software Foundation, 51 Franklin Street, Fifth Floor,
# Boston, MA 02110-1301, USA.

"""Tests for Odb backends."""

# Standard Library
import binascii
import subprocess
import sys
import weakref
import zlib
from collections.abc import Generator, Iterator
from pathlib import Path

import pytest

# pygit2
import pygit2
from pygit2 import Odb, Oid, Repository
from pygit2.enums import ObjectType

from . import utils

BLOB_HEX = 'af431f20fc541ed6d5afede3e2dc7160f6f01f16'
BLOB_RAW = binascii.unhexlify(BLOB_HEX.encode('ascii'))
BLOB_OID = pygit2.Oid(raw=BLOB_RAW)


@pytest.fixture
def odb_path(barerepo: Repository) -> Generator[tuple[Odb, Path], None, None]:
    yield barerepo.odb, Path(barerepo.path) / 'objects'


def test_pack(odb_path: tuple[Odb, Path]) -> None:
    odb, path = odb_path

    pack = pygit2.OdbBackendPack(path)
    assert len(list(pack)) > 0
    for obj in pack:
        assert obj in odb


def test_loose(odb_path: tuple[Odb, Path]) -> None:
    odb, path = odb_path

    pack = pygit2.OdbBackendLoose(path, 5, False)
    assert len(list(pack)) > 0
    for obj in pack:
        assert obj in odb


class ProxyBackend(pygit2.OdbBackend):
    def __init__(self, source: pygit2.OdbBackend | pygit2.OdbBackendPack) -> None:
        super().__init__()
        self.source = source

    def read_cb(self, oid: Oid | str) -> tuple[int, bytes]:
        return self.source.read(oid)

    def read_prefix_cb(self, oid: Oid | str) -> tuple[int, bytes, Oid]:
        return self.source.read_prefix(oid)

    def read_header_cb(self, oid: Oid | str) -> tuple[int, int]:
        typ, data = self.source.read(oid)
        return typ, len(data)

    def exists_cb(self, oid: Oid | str) -> bool:
        return self.source.exists(oid)

    def exists_prefix_cb(self, oid: Oid | str) -> Oid:
        return self.source.exists_prefix(oid)

    def refresh_cb(self) -> None:
        self.source.refresh()

    def __iter__(self) -> Iterator[Oid]:
        return iter(self.source)


class RaisingOdbBackend(pygit2.OdbBackend):
    """A backend whose callbacks always raise a configurable exception."""

    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.exc = exc

    def read_cb(self, oid: Oid | str) -> tuple[int, bytes]:
        raise self.exc

    def read_prefix_cb(self, oid: Oid | str) -> tuple[int, bytes, Oid]:
        raise self.exc

    def read_header_cb(self, oid: Oid | str) -> tuple[int, int]:
        raise self.exc

    def exists_cb(self, oid: Oid | str) -> bool:
        raise self.exc

    def exists_prefix_cb(self, oid: Oid | str) -> Oid:
        raise self.exc


#
# Test a custom object backend alone (without adding it to an ODB)
# This doesn't make much sense, but it's possible.
#


@pytest.fixture
def proxy(barerepo: Repository) -> Generator[ProxyBackend, None, None]:
    path = Path(barerepo.path) / 'objects'
    yield ProxyBackend(pygit2.OdbBackendPack(path))


def test_iterable(proxy: ProxyBackend) -> None:
    assert BLOB_HEX in [o for o in proxy]


def test_read(proxy: ProxyBackend) -> None:
    with pytest.raises(TypeError):
        proxy.read(123)  # type: ignore
    utils.assertRaisesWithArg(KeyError, '1' * 40, proxy.read, '1' * 40)

    ab = proxy.read(BLOB_OID)
    a = proxy.read(BLOB_HEX)
    assert ab == a
    assert (ObjectType.BLOB, b'a contents\n') == a


def test_read_prefix(proxy: ProxyBackend) -> None:
    a_hex_prefix = BLOB_HEX[:4]
    a3 = proxy.read_prefix(a_hex_prefix)
    assert (ObjectType.BLOB, b'a contents\n', BLOB_OID) == a3


def test_exists(proxy: ProxyBackend) -> None:
    with pytest.raises(TypeError):
        proxy.exists(123)  # type: ignore

    assert not proxy.exists('1' * 40)
    assert proxy.exists(BLOB_HEX)


def test_exists_prefix(proxy: ProxyBackend) -> None:
    a_hex_prefix = BLOB_HEX[:4]
    assert BLOB_HEX == proxy.exists_prefix(a_hex_prefix)


@pytest.fixture
def raising_backend() -> Generator[RaisingOdbBackend, None, None]:
    yield RaisingOdbBackend(RuntimeError('boom'))


def test_read_cb_raises_runtime_error(raising_backend: RaisingOdbBackend) -> None:
    # Regression test: a RuntimeError in read_cb must propagate as RuntimeError,
    # not be overwritten by a stale libgit2 error message.
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.OdbBackend.read(raising_backend, BLOB_OID)


def test_read_prefix_cb_raises_runtime_error(
    raising_backend: RaisingOdbBackend,
) -> None:
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.OdbBackend.read_prefix(raising_backend, BLOB_HEX[:4])


def test_read_header_over_2_gib(tmp_path: Path) -> None:
    size = 3 * 1024**3
    # Only the header is read, so the content can be missing
    loose_object = tmp_path / BLOB_HEX[:2] / BLOB_HEX[2:]
    loose_object.parent.mkdir()
    loose_object.write_bytes(zlib.compress(b'blob %d\0' % size))
    backend = pygit2.OdbBackendLoose(tmp_path, 5, False)
    assert backend.read_header(BLOB_OID) == (ObjectType.BLOB, size)


def test_read_header_cb_raises_runtime_error(
    raising_backend: RaisingOdbBackend,
) -> None:
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.OdbBackend.read_header(raising_backend, BLOB_OID)


def test_exists_cb_raises_runtime_error(raising_backend: RaisingOdbBackend) -> None:
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.OdbBackend.exists(raising_backend, BLOB_OID)


def test_exists_prefix_cb_raises_runtime_error(
    raising_backend: RaisingOdbBackend,
) -> None:
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.OdbBackend.exists_prefix(raising_backend, BLOB_HEX[:4])


#
# Test a custom object backend, through a Repository.
#


@pytest.fixture
def repo(barerepo: Repository) -> Generator[Repository, None, None]:
    odb = pygit2.Odb()

    path = Path(barerepo.path) / 'objects'
    backend_org = pygit2.OdbBackendPack(path)
    backend = ProxyBackend(backend_org)
    odb.add_backend(backend, 1)

    repo = pygit2.Repository()
    repo.set_odb(odb)
    yield repo


def test_repo_read(repo: Repository) -> None:
    with pytest.raises(TypeError):
        repo[123]  # type: ignore

    utils.assertRaisesWithArg(KeyError, '1' * 40, repo.__getitem__, '1' * 40)

    ab = repo[BLOB_OID]
    a = repo[BLOB_HEX]
    assert ab == a


class BadOidReadPrefixBackend(ProxyBackend):
    def read_prefix_cb(self, oid: Oid | str) -> tuple[int, bytes, Oid | str]:  # type: ignore[override]
        return (ObjectType.BLOB, b'bad', 'not-a-valid-oid')


class BadOidExistsPrefixBackend(ProxyBackend):
    def exists_prefix_cb(self, oid: Oid | str) -> Oid | str:  # type: ignore[override]
        return 'not-a-valid-oid'


class BadOidIterBackend(ProxyBackend):
    def __iter__(self) -> Iterator[Oid | str]:  # type: ignore[override]
        yield 'not-a-valid-oid'


def test_read_prefix_cb_bad_oid(barerepo: Repository) -> None:
    # Regression test (issue #1478): an ODB backend returning an invalid oid
    # from read_prefix_cb must raise InvalidError instead of silently returning
    # garbage data.
    path = Path(barerepo.path) / 'objects'
    backend = BadOidReadPrefixBackend(pygit2.OdbBackendPack(path))
    with pytest.raises(pygit2.InvalidError):
        backend.read_prefix(BLOB_HEX[:4])


def test_exists_prefix_cb_bad_oid(barerepo: Repository) -> None:
    # Regression test (issue #1478): an ODB backend returning an invalid oid
    # from exists_prefix_cb must raise InvalidError instead of silently returning
    # garbage data.
    path = Path(barerepo.path) / 'objects'
    backend = BadOidExistsPrefixBackend(pygit2.OdbBackendPack(path))
    with pytest.raises(pygit2.InvalidError):
        backend.exists_prefix(BLOB_HEX[:4])


def test_foreach_cb_bad_oid(barerepo: Repository) -> None:
    # Regression test (issue #1478): an ODB backend yielding an invalid oid
    # during iteration must raise InvalidError instead of crashing or returning
    # garbage data.
    path = Path(barerepo.path) / 'objects'
    backend = BadOidIterBackend(pygit2.OdbBackendPack(path))
    odb = pygit2.Odb()
    odb.add_backend(backend, 1)
    with pytest.raises(pygit2.InvalidError):
        next(iter(odb))


@utils.requires_refcount
def test_backend_get_no_leak(barerepo: Repository) -> None:
    path = Path(barerepo.path) / 'objects'
    backend = pygit2.OdbBackendPack(path)
    odb = pygit2.Odb()
    odb.add_backend(backend, 1)
    odb_before = sys.getrefcount(odb)
    plain = object()

    returned_backend = next(iter(odb.backends))
    # Returned backend doesn't leak
    assert sys.getrefcount(returned_backend) == sys.getrefcount(plain)
    # Returned backend keeps Odb alive
    assert sys.getrefcount(odb) == odb_before + 1


@utils.requires_refcount
def test_unregistered_backend_no_leak(barerepo: Repository) -> None:
    path = Path(barerepo.path) / 'objects'
    plain = object()
    expected = sys.getrefcount(plain)

    # Unregistered backends are owned
    backend: pygit2.OdbBackend = pygit2.OdbBackendPack(path)
    assert sys.getrefcount(backend) == expected

    backend = pygit2.OdbBackendLoose(path, 5, False)
    assert sys.getrefcount(backend) == expected

    source = pygit2.OdbBackendPack(path)
    backend = ProxyBackend(source)
    assert sys.getrefcount(backend) == expected


def test_registering_backend_twice(barerepo: Repository) -> None:
    path = Path(barerepo.path) / 'objects'
    backend = pygit2.OdbBackendPack(path)
    odb = pygit2.Odb()
    # Add backend moves ownership of backend to odb, so we can't add it twice.
    # Causes a double-free without the corresponding fix.
    odb.add_backend(backend, 1)
    with pytest.raises(ValueError):
        odb.add_backend(backend, 1)


def test_builtin_backend_outlives_odb(barerepo: Repository) -> None:
    # A built-in backend keeps its Odb, which owns the git_odb_backend, alive.
    path = Path(barerepo.path) / 'objects'

    def get_backend() -> pygit2.OdbBackendPack:
        backend = pygit2.OdbBackendPack(path)
        odb = pygit2.Odb()
        odb.add_backend(backend, 1)
        assert backend.exists(BLOB_OID)
        return backend

    backend = get_backend()
    assert backend.exists(BLOB_OID)


@utils.requires_refcount
def test_custom_backend_freed_with_odb(barerepo: Repository) -> None:
    # No reference cycle: the custom backend is freed once the Odb is gone.
    path = Path(barerepo.path) / 'objects'
    odb = pygit2.Odb()
    backend = ProxyBackend(pygit2.OdbBackendPack(path))
    odb.add_backend(backend, 1)

    ref = weakref.ref(backend)
    del backend
    assert ref() is not None

    del odb
    assert ref() is None


def test_add_uninitialized_backend() -> None:
    class NoInit(pygit2.OdbBackend):
        def __init__(self) -> None:
            pass

    odb = pygit2.Odb()
    with pytest.raises(pygit2.InvalidError):
        odb.add_backend(NoInit(), 1)


def test_custom_backend_reinit_keeps_odb(barerepo: Repository) -> None:
    path = Path(barerepo.path) / 'objects'
    backend = ProxyBackend(pygit2.OdbBackendPack(path))
    odb = pygit2.Odb()
    odb.add_backend(backend, 1)

    pygit2.OdbBackend.__init__(backend)
    with pytest.raises(ValueError):
        pygit2.Odb().add_backend(backend, 1)


#
# Test a custom object backend called back from a cffi function.
#

INDEX_ADD_SCRIPT = """
import sys
import pygit2
from pygit2.enums import ObjectType


class MemoryBackend(pygit2.OdbBackend):
    def __init__(self):
        super().__init__()
        self.objects = {}

    def read_cb(self, oid):
        return ObjectType.BLOB, self.objects[oid]

    def read_prefix_cb(self, prefix):
        raise KeyError(prefix)

    def read_header_cb(self, oid):
        return ObjectType.BLOB, len(self.objects[oid])

    def exists_cb(self, oid):
        return oid in self.objects

    def exists_prefix_cb(self, prefix):
        raise KeyError(prefix)

    def refresh_cb(self):
        pass

    def write_cb(self, oid, data, typ):
        self.objects[oid] = data


repo = pygit2.Repository(sys.argv[1])
backend = MemoryBackend()
repo.odb.add_backend(backend, 100)
repo.index.add('hello.txt')
assert backend.objects[repo.index['hello.txt'].id] == b'hello'
"""


def test_index_add(testrepo: Repository) -> None:
    # Index.add calls libgit2 through cffi, which releases the GIL: the backend
    # callbacks must acquire it. Without the GIL the interpreter crashes, so
    # run in a subprocess.
    (Path(testrepo.workdir) / 'hello.txt').write_bytes(b'hello')
    subprocess.run(
        [sys.executable, '-c', INDEX_ADD_SCRIPT, testrepo.workdir], check=True
    )


class WriteBackend(pygit2.OdbBackend):
    def __init__(self) -> None:
        super().__init__()
        self.written: list[tuple[Oid, bytes, int]] = []

    def exists_cb(self, oid: Oid | str) -> bool:
        return False

    def refresh_cb(self) -> None:
        pass

    def write_cb(self, oid: Oid, data: bytes, typ: int) -> None:
        self.written.append((oid, data, typ))


def test_write_cb(testrepo: Repository) -> None:
    backend = WriteBackend()
    testrepo.odb.add_backend(backend, 100)
    oid = testrepo.create_blob(b'hello')
    assert backend.written == [(oid, b'hello', ObjectType.BLOB)]
