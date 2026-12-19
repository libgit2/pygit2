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

"""Tests for Refdb objects."""

import gc
import subprocess
import sys
import weakref
from collections.abc import Generator, Iterator
from pathlib import Path

import pytest

import pygit2
from pygit2 import Commit, Oid, Reference, Repository, Signature

from . import utils


# Note: the refdb abstraction from libgit2 is meant to provide information
# which libgit2 transforms into something more useful, and in general YMMV by
# using the backend directly. So some of these tests are a bit vague or
# incomplete, to avoid hitting the semi-valid states that refdbs produce by
# design.
class ProxyRefdbBackend(pygit2.RefdbBackend):
    def __init__(self, source: pygit2.RefdbBackend) -> None:
        super().__init__()
        self.source = source

    def __iter__(self) -> 'ProxyRefdbBackend':
        return self

    def __next__(self) -> Reference:
        raise StopIteration

    def exists(self, ref: str) -> bool:
        return self.source.exists(ref)

    def lookup(self, ref: str) -> Reference:
        return self.source.lookup(ref)

    def write(
        self,
        ref: Reference,
        force: bool,
        who: Signature,
        message: str,
        old: None | str | Oid,
        old_target: None | str,
    ) -> None:
        return self.source.write(ref, force, who, message, old, old_target)

    def rename(
        self,
        old_name: str,
        new_name: str,
        force: bool,
        who: Signature,
        message: str | None,
    ) -> Reference:
        return self.source.rename(old_name, new_name, force, who, message)

    def delete(
        self, ref_name: str, old_id: Oid | str | None, old_target: str | None
    ) -> None:
        return self.source.delete(ref_name, old_id, old_target)

    def compress(self) -> None:
        return self.source.compress()

    def has_log(self, ref_name: str) -> bool:
        return self.source.has_log(ref_name)

    def ensure_log(self, ref_name: str) -> bool:
        return self.source.ensure_log(ref_name)


@pytest.fixture
def repo(testrepo: Repository) -> Generator[Repository, None, None]:
    testrepo.backend = ProxyRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    yield testrepo


class CachedRefdbBackend(ProxyRefdbBackend):
    """A backend that caches and reuses the Reference objects it returns."""

    def __init__(self, source: pygit2.RefdbBackend) -> None:
        super().__init__(source)
        self.cache: dict[str, Reference] = {}

    def lookup(self, ref: str) -> Reference:
        if ref not in self.cache:
            self.cache[ref] = self.source.lookup(ref)
        return self.cache[ref]


class IterRefdbBackend(ProxyRefdbBackend):
    """A backend whose iterator yields cached Reference objects."""

    def __init__(self, source: pygit2.RefdbBackend) -> None:
        super().__init__(source)
        self.cache: list[Reference] | None = None
        self.refs: Iterator[Reference] = iter([])

    def __iter__(self) -> 'IterRefdbBackend':
        if self.cache is None:
            self.cache = [
                self.source.lookup('refs/heads/master'),
                self.source.lookup('refs/heads/i18n'),
                Reference('refs/heads/symbolic', 'refs/heads/master'),
            ]
        self.refs = iter(self.cache)
        return self

    def __next__(self) -> Reference:
        return next(self.refs)


def test_exists(repo: Repository) -> None:
    assert not repo.backend.exists('refs/heads/does-not-exist')
    assert repo.backend.exists('refs/heads/master')


class RaisingRefdbBackend(ProxyRefdbBackend):
    """A backend whose callbacks always raise RuntimeError."""

    def __init__(self, source: pygit2.RefdbBackend, exc: Exception) -> None:
        super().__init__(source)
        self.exc = exc

    def exists(self, ref: str) -> bool:
        raise self.exc

    def lookup(self, ref: str) -> Reference:
        raise self.exc


def test_exists_callback_raises_runtime_error(testrepo: Repository) -> None:
    # Regression test: when the exists callback raises RuntimeError, the C
    # wrapper must propagate the original Python exception, not overwrite it
    # with a stale libgit2 error message.
    backend = RaisingRefdbBackend(pygit2.RefdbFsBackend(testrepo), RuntimeError('boom'))
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.RefdbBackend.exists(backend, 'refs/heads/master')


def test_lookup_callback_raises_runtime_error(testrepo: Repository) -> None:
    # Regression test: when the lookup callback raises RuntimeError, the C
    # wrapper must propagate the original Python exception.
    backend = RaisingRefdbBackend(pygit2.RefdbFsBackend(testrepo), RuntimeError('boom'))
    with pytest.raises(RuntimeError, match='boom'):
        pygit2.RefdbBackend.lookup(backend, 'refs/heads/master')


def test_lookup(repo: Repository) -> None:
    assert repo.backend.lookup('refs/heads/does-not-exist') is None
    assert repo.backend.lookup('refs/heads/master').name == 'refs/heads/master'


def test_lookup_cached_callback(testrepo: Repository) -> None:
    # Regression test: a backend may cache and return the same Reference
    # object on every lookup; the callback must not invalidate it, and
    # repeated lookups through libgit2 must keep working.
    backend = CachedRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    refdb = pygit2.Refdb.new(testrepo)
    refdb.set_backend(backend)
    testrepo.set_refdb(refdb)

    target = testrepo.references['refs/heads/master'].target
    assert testrepo.references['refs/heads/master'].target == target
    assert backend.cache['refs/heads/master'].name == 'refs/heads/master'


def test_iterator_callback(testrepo: Repository) -> None:
    # Exercise the custom backend's iterator callback through libgit2's
    # git_reference_iterator; the Python attribute alone doesn't install it.
    backend = IterRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    refdb = pygit2.Refdb.new(testrepo)
    refdb.set_backend(backend)
    testrepo.set_refdb(refdb)

    names = sorted(ref.name for ref in testrepo.references.iterator())
    assert names == ['refs/heads/i18n', 'refs/heads/master', 'refs/heads/symbolic']

    # The backend's cached objects must still be usable after iteration.
    assert backend.cache is not None
    assert [ref.name for ref in backend.cache] == [
        'refs/heads/master',
        'refs/heads/i18n',
        'refs/heads/symbolic',
    ]


@utils.requires_refcount
def test_iterator_callback_no_leak(testrepo: Repository) -> None:
    # Iterating must not leak the Reference objects the backend yields.
    backend = IterRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    refdb = pygit2.Refdb.new(testrepo)
    refdb.set_backend(backend)
    testrepo.set_refdb(refdb)

    list(testrepo.references.iterator())
    assert backend.cache is not None
    refcount = sys.getrefcount(backend.cache[0])
    list(testrepo.references.iterator())
    # Keep the getrefcount call out of the assert: pytest's assertion
    # rewriting holds the subscript result in a frame temporary, which
    # inflates the refcount on some Python versions (e.g. 3.11).
    new_refcount = sys.getrefcount(backend.cache[0])
    assert new_refcount == refcount


@utils.requires_refcount
@pytest.mark.parametrize('kind', ['open', 'new', 'repo.refdb'])
def test_refdb_after_delete_repo(testrepo: Repository, kind: str) -> None:
    repo = Repository(testrepo.path)
    repo_ref = weakref.ref(repo)
    if kind == 'open':
        refdb = pygit2.Refdb.open(repo)
    elif kind == 'new':
        refdb = pygit2.Refdb.new(repo)
        refdb.set_backend(pygit2.RefdbFsBackend(repo))
    else:
        refdb = repo.refdb

    refdb.compress()
    del repo
    gc.collect()

    # Refdb keeps the repository alive after our reference is dropped.
    assert repo_ref() is not None
    refdb.compress()

    del refdb
    gc.collect()
    assert repo_ref() is None


def test_write(repo: Repository) -> None:
    master = repo.backend.lookup('refs/heads/master')
    commit = repo[master.target]
    ref = pygit2.Reference('refs/heads/test-write', master.target, None)
    repo.backend.write(ref, False, commit.author, 'Create test-write', None, None)
    assert repo.backend.lookup('refs/heads/test-write').target == master.target


def test_write_invalid_old_type(repo: Repository) -> None:
    # Regression test (issue #1478): RefdbBackend.write must raise TypeError
    # when old is not a valid oid, not silently ignore the bad argument.
    master = repo.backend.lookup('refs/heads/master')
    commit = repo[master.target]
    ref = pygit2.Reference('refs/heads/test-write', master.target, None)
    with pytest.raises(TypeError):
        repo.backend.write(ref, False, commit.author, 'Create test-write', 1234, None)  # type: ignore


def test_write_invalid_old_str(repo: Repository) -> None:
    # Regression test (issue #1478): RefdbBackend.write must raise InvalidError
    # when old is a malformed oid string, not silently ignore the bad argument.
    master = repo.backend.lookup('refs/heads/master')
    commit = repo[master.target]
    ref = pygit2.Reference('refs/heads/test-write', master.target, None)
    with pytest.raises(pygit2.InvalidError):
        repo.backend.write(
            ref, False, commit.author, 'Create test-write', 'not-a-valid-oid', None
        )


def test_delete_invalid_old_type(repo: Repository) -> None:
    # Regression test (issue #1478): RefdbBackend.delete must raise TypeError
    # when old_id is not a valid oid, not silently ignore the bad argument.
    with pytest.raises(TypeError):
        repo.backend.delete('refs/heads/master', 1234, None)  # type: ignore


def test_delete_invalid_old_str(repo: Repository) -> None:
    # Regression test (issue #1478): RefdbBackend.delete must raise InvalidError
    # when old_id is a malformed oid string, not silently ignore the bad argument.
    with pytest.raises(pygit2.InvalidError):
        repo.backend.delete('refs/heads/master', 'not-a-valid-oid', None)


def test_rename(repo: Repository) -> None:
    old_ref = repo.backend.lookup('refs/heads/i18n')
    target = repo.get(old_ref.target)
    assert isinstance(target, Commit)
    repo.backend.rename(
        'refs/heads/i18n', 'refs/heads/intl', False, target.committer, target.message
    )
    assert repo.backend.lookup('refs/heads/intl').target == target.id


def test_rename_callback(repo: Repository) -> None:
    # Exercise the custom backend's rename callback through libgit2's
    # git_reference_rename; calling repo.backend.rename() directly bypasses it.
    refdb = pygit2.Refdb.new(repo)
    refdb.set_backend(repo.backend)
    repo.set_refdb(refdb)
    ref = repo.references['refs/heads/i18n']
    target = ref.target
    ref.rename('refs/heads/intl')
    assert repo.references['refs/heads/intl'].target == target


def test_write_callback(repo: Repository) -> None:
    # Exercise the custom backend's write callback through libgit2's
    # git_reference_set_target; calling repo.backend.write() directly
    # bypasses it.
    refdb = pygit2.Refdb.new(repo)
    refdb.set_backend(repo.backend)
    repo.set_refdb(refdb)
    master = repo.references['refs/heads/master']
    i18n = repo.references['refs/heads/i18n']
    i18n.set_target(master.target)
    assert repo.references['refs/heads/i18n'].target == master.target


def test_write_callback_create(repo: Repository) -> None:
    # Exercise the custom backend's write callback through libgit2's
    # git_reference_create, which passes old=NULL for new references.
    refdb = pygit2.Refdb.new(repo)
    refdb.set_backend(repo.backend)
    repo.set_refdb(refdb)
    master = repo.references['refs/heads/master']
    repo.references.create('refs/heads/test-write', master.target)
    assert repo.references['refs/heads/test-write'].target == master.target


def test_delete(repo: Repository) -> None:
    old = repo.backend.lookup('refs/heads/i18n')
    repo.backend.delete('refs/heads/i18n', old.target, None)
    assert not repo.backend.lookup('refs/heads/i18n')


def test_compress(repo: Repository) -> None:
    repo = repo
    packed_refs_file = Path(repo.path) / 'packed-refs'
    assert not packed_refs_file.exists()
    repo.backend.compress()
    assert packed_refs_file.exists()


def test_delete_callback(repo: Repository) -> None:
    # Exercise the custom backend's delete callback through libgit2's
    # git_reference_delete; it used to call the rename callback instead.
    refdb = pygit2.Refdb.new(repo)
    refdb.set_backend(repo.backend)
    repo.set_refdb(refdb)
    repo.references.delete('refs/heads/i18n')
    assert repo.backend.lookup('refs/heads/i18n') is None
    assert repo.backend.lookup('refs/heads/master') is not None


def test_delete_callback_symbolic(repo: Repository) -> None:
    # libgit2 passes no old id when deleting a symbolic reference.
    repo.references.create('refs/heads/symbolic', 'refs/heads/master')
    refdb = pygit2.Refdb.new(repo)
    refdb.set_backend(repo.backend)
    repo.set_refdb(refdb)
    repo.references['refs/heads/symbolic'].delete()
    assert repo.backend.lookup('refs/heads/symbolic') is None


def test_compress_callback(repo: Repository) -> None:
    # Exercise the custom backend's compress callback through libgit2's
    # git_refdb_compress; it used to call the rename callback instead.
    packed_refs_file = Path(repo.path) / 'packed-refs'
    assert not packed_refs_file.exists()
    refdb = pygit2.Refdb.new(repo)
    refdb.set_backend(repo.backend)
    refdb.compress()
    assert packed_refs_file.exists()


class WriteResultRefdbBackend(ProxyRefdbBackend):
    """A backend whose write callback returns an object."""

    def __init__(self, source: pygit2.RefdbBackend) -> None:
        super().__init__(source)
        self.result = object()

    def write(  # type: ignore[override]
        self,
        ref: Reference,
        force: bool,
        who: Signature,
        message: str,
        old: None | str | Oid,
        old_target: None | str,
    ) -> object:
        super().write(ref, force, who, message, old, old_target)
        return self.result


@utils.requires_refcount
def test_write_callback_no_leak(testrepo: Repository) -> None:
    # The value returned by the write callback must be released.
    backend = WriteResultRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    refdb = pygit2.Refdb.new(testrepo)
    refdb.set_backend(backend)
    testrepo.set_refdb(refdb)
    refcount = sys.getrefcount(backend.result)
    master = testrepo.references['refs/heads/master']
    for i in range(3):
        testrepo.references.create(f'refs/heads/test-write-{i}', master.target)
    new_refcount = sys.getrefcount(backend.result)
    assert new_refcount == refcount


class IterRaisingRefdbBackend(ProxyRefdbBackend):
    def __iter__(self) -> 'IterRaisingRefdbBackend':
        raise RuntimeError('boom')


def test_iterator_callback_raises(testrepo: Repository) -> None:
    # An exception raised by __iter__ must propagate, not crash the
    # interpreter.
    backend = IterRaisingRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    refdb = pygit2.Refdb.new(testrepo)
    refdb.set_backend(backend)
    testrepo.set_refdb(refdb)
    with pytest.raises(RuntimeError, match='boom'):
        list(testrepo.references.iterator())


@utils.requires_refcount
def test_iterator_callback_raises_no_leak(testrepo: Repository) -> None:
    # A failed iterator setup must not leak the iterator wrapper object.
    backend = IterRaisingRefdbBackend(pygit2.RefdbFsBackend(testrepo))
    refdb = pygit2.Refdb.new(testrepo)
    refdb.set_backend(backend)
    testrepo.set_refdb(refdb)

    def fail() -> None:
        try:
            testrepo.references_iterator_init()
        except RuntimeError:
            pass

    for _ in range(100):
        fail()
    blocks = sys.getallocatedblocks()
    for _ in range(10000):
        fail()
    new_blocks = sys.getallocatedblocks()
    # One leaked object per call would add about 10000 blocks
    assert new_blocks - blocks < 1000


def test_has_log(repo: Repository) -> None:
    assert repo.backend.has_log('refs/heads/master')
    assert not repo.backend.has_log('refs/heads/does-not-exist')


def test_ensure_log(repo: Repository) -> None:
    assert not repo.backend.has_log('refs/heads/new-log')
    repo.backend.ensure_log('refs/heads/new-log')
    assert repo.backend.has_log('refs/heads/new-log')


#
# Test a custom refdb backend called back from a cffi function.
#

CHECKOUT_HEAD_SCRIPT = """
import sys
import pygit2


class ProxyRefdbBackend(pygit2.RefdbBackend):
    def __init__(self, source):
        super().__init__()
        self.source = source
        self.lookups = 0

    def __iter__(self):
        return self

    def __next__(self):
        raise StopIteration

    def exists(self, ref):
        return self.source.exists(ref)

    def lookup(self, ref):
        self.lookups += 1
        return self.source.lookup(ref)

    def write(self, ref, force, who, message, old, old_target):
        return self.source.write(ref, force, who, message, old, old_target)

    def rename(self, old_name, new_name, force, who, message):
        return self.source.rename(old_name, new_name, force, who, message)

    def delete(self, ref_name, old_id, old_target):
        return self.source.delete(ref_name, old_id, old_target)

    def compress(self):
        return self.source.compress()

    def has_log(self, ref_name):
        return self.source.has_log(ref_name)

    def ensure_log(self, ref_name):
        return self.source.ensure_log(ref_name)


repo = pygit2.Repository(sys.argv[1])
backend = ProxyRefdbBackend(pygit2.RefdbFsBackend(repo))
refdb = pygit2.Refdb.new(repo)
refdb.set_backend(backend)
repo.set_refdb(refdb)
repo.checkout_head()
assert backend.lookups > 0
"""


def test_checkout_head(testrepo: Repository) -> None:
    # Repository.checkout_head calls libgit2 through cffi, which releases the
    # GIL: the backend callbacks must acquire it. Without the GIL the
    # interpreter crashes, so run in a subprocess.
    subprocess.run(
        [sys.executable, '-c', CHECKOUT_HEAD_SCRIPT, testrepo.workdir], check=True
    )
