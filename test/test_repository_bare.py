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

import binascii
import os
import pathlib
import sys
import tempfile
from pathlib import Path

import pytest

import pygit2
from pygit2 import Branch, Commit, Oid, Repository
from pygit2.enums import FileMode, ObjectType

from . import utils

HEAD_SHA = '784855caf26449a1914d2cf62d12b9374d76ae78'
PARENT_SHA = 'f5e5aa4e36ab0fe62ee1ccc6eb8f79b866863b87'  # HEAD^
BLOB_HEX = 'af431f20fc541ed6d5afede3e2dc7160f6f01f16'
BLOB_RAW = binascii.unhexlify(BLOB_HEX.encode('ascii'))
BLOB_OID = pygit2.Oid(raw=BLOB_RAW)


def test_is_empty(barerepo: Repository) -> None:
    assert not barerepo.is_empty


def test_is_bare(barerepo: Repository) -> None:
    assert barerepo.is_bare


def test_head(barerepo: Repository) -> None:
    head = barerepo.head
    assert HEAD_SHA == head.target
    assert type(head) is pygit2.Reference
    assert not barerepo.head_is_unborn
    assert not barerepo.head_is_detached


def test_set_head(barerepo: Repository) -> None:
    # Test setting a detached HEAD.
    barerepo.set_head(pygit2.Oid(hex=PARENT_SHA))
    assert barerepo.head.target == PARENT_SHA
    # And test setting a normal HEAD.
    barerepo.set_head('refs/heads/master')
    assert barerepo.head.name == 'refs/heads/master'
    assert barerepo.head.target == HEAD_SHA


def test_set_head_commit(barerepo: Repository) -> None:
    commit = barerepo.revparse_single('HEAD^')
    assert isinstance(commit, Commit)
    barerepo.set_head(commit)
    assert barerepo.head_is_detached
    assert barerepo.head.target == PARENT_SHA


def test_set_head_tag(barerepo: Repository) -> None:
    tag = barerepo.revparse_single('refs/tags/root')
    assert isinstance(tag, pygit2.Tag)
    barerepo.set_head(tag)
    assert barerepo.head_is_detached
    assert barerepo.head.target == tag.peel(Commit).id


@pytest.mark.parametrize('revspec', ['HEAD^{tree}', BLOB_HEX])
def test_set_head_non_commit_object(barerepo: Repository, revspec: str) -> None:
    obj = barerepo.revparse_single(revspec)
    with pytest.raises(pygit2.InvalidSpecError, match='peeled into a commit'):
        barerepo.set_head(obj)
    assert not barerepo.head_is_detached


def test_read(barerepo: Repository) -> None:
    with pytest.raises(TypeError):
        barerepo.odb.read(123)  # type: ignore
    utils.assertRaisesWithArg(KeyError, '1' * 40, barerepo.odb.read, '1' * 40)

    ab = barerepo.odb.read(BLOB_OID)
    a = barerepo.odb.read(BLOB_HEX)
    assert ab == a
    assert (ObjectType.BLOB, b'a contents\n') == a

    a2 = barerepo.odb.read('7f129fd57e31e935c6d60a0c794efe4e6927664b')
    assert (ObjectType.BLOB, b'a contents 2\n') == a2

    a_hex_prefix = BLOB_HEX[:4]
    a3 = barerepo.odb.read(a_hex_prefix)
    assert (ObjectType.BLOB, b'a contents\n') == a3


def test_write(barerepo: Repository) -> None:
    data = b'hello world'
    # invalid object type
    with pytest.raises(ValueError):
        barerepo.odb.write(ObjectType.ANY, data)

    oid = barerepo.odb.write(ObjectType.BLOB, data)
    assert type(oid) is pygit2.Oid


def test_contains(barerepo: Repository) -> None:
    with pytest.raises(TypeError):
        123 in barerepo  # type: ignore
    assert BLOB_OID in barerepo
    assert BLOB_HEX in barerepo
    assert BLOB_HEX[:10] in barerepo
    assert ('a' * 40) not in barerepo
    assert ('a' * 20) not in barerepo


def test_iterable(barerepo: Repository) -> None:
    oid = pygit2.Oid(hex=BLOB_HEX)
    assert oid in [obj for obj in barerepo]


def test_lookup_blob(barerepo: Repository) -> None:
    with pytest.raises(TypeError):
        barerepo[123]  # type: ignore
    assert barerepo[BLOB_OID].id == BLOB_HEX
    a = barerepo[BLOB_HEX]
    assert b'a contents\n' == a.read_raw()
    assert BLOB_HEX == a.id
    assert int(ObjectType.BLOB) == a.type


def test_lookup_blob_prefix(barerepo: Repository) -> None:
    a = barerepo[BLOB_HEX[:5]]
    assert b'a contents\n' == a.read_raw()
    assert BLOB_HEX == a.id
    assert int(ObjectType.BLOB) == a.type


def test_lookup_commit(barerepo: Repository) -> None:
    commit_sha = '5fe808e8953c12735680c257f56600cb0de44b10'
    commit = barerepo[commit_sha]
    assert commit_sha == commit.id
    assert int(ObjectType.COMMIT) == commit.type
    assert isinstance(commit, Commit)
    assert commit.message == (
        'Second test data commit.\n\nThis commit has some additional text.\n'
    )


def test_lookup_commit_prefix(barerepo: Repository) -> None:
    commit_sha = '5fe808e8953c12735680c257f56600cb0de44b10'
    commit_sha_prefix = commit_sha[:7]
    too_short_prefix = commit_sha[:3]
    commit = barerepo[commit_sha_prefix]
    assert commit_sha == commit.id
    assert int(ObjectType.COMMIT) == commit.type
    assert isinstance(commit, Commit)
    assert (
        'Second test data commit.\n\n'
        'This commit has some additional text.\n' == commit.message
    )
    with pytest.raises(ValueError):
        barerepo.__getitem__(too_short_prefix)


def test_expand_id(barerepo: Repository) -> None:
    commit_sha = '5fe808e8953c12735680c257f56600cb0de44b10'
    expanded = barerepo.expand_id(commit_sha[:7])
    assert commit_sha == expanded


@utils.requires_refcount
def test_lookup_commit_refcount(barerepo: Repository) -> None:
    start = sys.getrefcount(barerepo)
    commit_sha = '5fe808e8953c12735680c257f56600cb0de44b10'
    commit = barerepo[commit_sha]
    del commit
    end = sys.getrefcount(barerepo)
    assert start == end


def test_get_path(barerepo_path: tuple[Repository, Path]) -> None:
    barerepo, path = barerepo_path

    directory = pathlib.Path(barerepo.path).resolve()
    assert directory == path.resolve()


def test_get_workdir(barerepo: Repository) -> None:
    assert barerepo.workdir is None


def test_revparse_single(barerepo: Repository) -> None:
    parent = barerepo.revparse_single('HEAD^')
    assert parent.id == PARENT_SHA


def test_hash(barerepo: Repository) -> None:
    data = 'foobarbaz'
    hashed_sha1 = pygit2.hash(data)
    written_sha1 = barerepo.create_blob(data)
    assert hashed_sha1 == written_sha1


def test_hashfile(barerepo: Repository) -> None:
    data = 'bazbarfoo'
    handle, tempfile_path = tempfile.mkstemp()
    with os.fdopen(handle, 'w') as fh:
        fh.write(data)
    hashed_sha1 = pygit2.hashfile(tempfile_path)
    pathlib.Path(tempfile_path).unlink()
    written_sha1 = barerepo.create_blob(data)
    assert hashed_sha1 == written_sha1


def test_conflicts_in_bare_repository(barerepo: Repository) -> None:
    def create_conflict_file(repo: Repository, branch: Branch, content: str) -> Oid:
        oid = repo.create_blob(content.encode('utf-8'))
        tb = repo.TreeBuilder()
        tb.insert('conflict', oid, FileMode.BLOB)
        tree = tb.write()

        sig = pygit2.Signature('Author', 'author@example.com')
        commit = repo.create_commit(
            branch.name, sig, sig, 'Conflict', tree, [branch.target]
        )
        assert commit is not None
        return commit

    head_peeled = barerepo.head.peel()
    assert isinstance(head_peeled, Commit)
    b1 = barerepo.create_branch('b1', head_peeled)
    c1 = create_conflict_file(barerepo, b1, 'ASCII - abc')
    head_peeled = barerepo.head.peel()
    assert isinstance(head_peeled, Commit)
    b2 = barerepo.create_branch('b2', head_peeled)
    c2 = create_conflict_file(barerepo, b2, 'Unicode - äüö')

    index = barerepo.merge_commits(c1, c2)
    assert index.conflicts is not None

    # ConflictCollection does not allow calling len(...) on it directly so
    # we have to calculate length by iterating over its entries
    assert sum(1 for _ in index.conflicts) == 1

    (a, t, o) = index.conflicts['conflict']
    diff = barerepo.merge_file_from_index(a, t, o)
    assert (
        diff.contents
        == """<<<<<<< conflict
ASCII - abc
=======
Unicode - äüö
>>>>>>> conflict
"""
    )
