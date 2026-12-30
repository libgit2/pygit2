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

"""Tests for merging and information about it."""

from pathlib import Path

import pytest

import pygit2
from pygit2 import Commit, Repository
from pygit2.enums import FileMode, RepositoryState


def test_cherrypick_none(mergerepo: Repository) -> None:
    with pytest.raises(TypeError):
        mergerepo.cherrypick(None)  # type: ignore


def test_cherrypick_invalid_hex(mergerepo: Repository) -> None:
    branch_head_hex = '12345678'
    with pytest.raises(KeyError):
        mergerepo.cherrypick(branch_head_hex)


def test_cherrypick_already_something_in_index(mergerepo: Repository) -> None:
    branch_head_hex = '03490f16b15a09913edb3a067a3dc67fbb8d41f1'
    branch_object = mergerepo.get(branch_head_hex)
    assert branch_object is not None
    branch_oid = branch_object.id
    with (Path(mergerepo.workdir) / 'inindex.txt').open('w') as f:
        f.write('new content')
    mergerepo.index.add('inindex.txt')
    with pytest.raises(pygit2.GitError):
        mergerepo.cherrypick(branch_oid)


def test_cherrypick_remove_conflicts(mergerepo: Repository) -> None:
    assert mergerepo.state() == RepositoryState.NONE
    assert not mergerepo.message

    other_branch_tip = '1b2bae55ac95a4be3f8983b86cd579226d0eb247'
    mergerepo.cherrypick(other_branch_tip)

    assert mergerepo.state() == RepositoryState.CHERRYPICK
    assert mergerepo.message.startswith('commit to provoke a conflict')

    idx = mergerepo.index
    conflicts = idx.conflicts
    assert conflicts is not None
    conflicts['.gitignore']
    del idx.conflicts['.gitignore']
    with pytest.raises(KeyError):
        conflicts.__getitem__('.gitignore')
    assert idx.conflicts is None

    mergerepo.state_cleanup()
    assert mergerepo.state() == RepositoryState.NONE
    assert not mergerepo.message


def make_commit(repo: Repository, files: dict[str, bytes], *parents: Commit) -> Commit:
    builder = repo.TreeBuilder()
    for name, content in files.items():
        builder.insert(name, repo.create_blob(content), FileMode.BLOB)
    signature = pygit2.Signature('Author', 'author@example.com')
    oid = repo.create_commit(
        None, signature, signature, 'Commit', builder.write(), [p.id for p in parents]
    )
    return repo[oid].peel(Commit)


@pytest.mark.parametrize('bare', [False, True])
def test_cherrypick_commit(tmp_path: Path, bare: bool) -> None:
    repo = pygit2.init_repository(tmp_path, bare=bare, initial_head='main')
    base = {'base': b'z'}
    z = make_commit(repo, base)
    y = make_commit(repo, base | {'y': b'intermediate y'}, z)
    x_files = base | {'y': b'intermediate y', 'x': b'intermediate x'}
    x = make_commit(repo, x_files, y)
    a = make_commit(repo, x_files | {'picked': b'a'}, x)
    b_files = base | {'target': b'b'}
    b = make_commit(repo, b_files, z)
    expected = make_commit(repo, b_files | {'picked': b'a'}, b)
    repo.create_reference('refs/heads/main', z.id)

    if not bare:
        repo.checkout('refs/heads/main')
        work_file = tmp_path / 'base'
        work_file.write_bytes(b'staged')
        repo.index.add('base')
        repo.index.write()
        work_file.write_bytes(b'unstaged')
        index_path = Path(repo.path) / 'index'
        original_index = index_path.read_bytes()
        original_status = repo.status()

    index = repo.cherrypick_commit(a, b)

    assert index.conflicts is None
    assert index.write_tree(repo) == expected.tree.id
    assert repo.head.name == 'refs/heads/main'
    assert repo.head.target == z.id
    assert repo.state() == RepositoryState.NONE
    if not bare:
        assert index_path.read_bytes() == original_index
        assert work_file.read_bytes() == b'unstaged'
        assert repo.status() == original_status


def test_cherrypick_commit_conflicts(emptyrepo: Repository) -> None:
    base = make_commit(emptyrepo, {'file': b'base\n'})
    ours = make_commit(emptyrepo, {'file': b'ours\n'}, base)
    cherry = make_commit(emptyrepo, {'file': b'cherry\n'}, base)

    index = emptyrepo.cherrypick_commit(cherry, ours)

    conflicts = index.conflicts
    assert conflicts is not None
    ancestor, our_entry, their_entry = conflicts['file']
    assert ancestor is not None and ancestor.id == base.tree['file'].id
    assert our_entry is not None and our_entry.id == ours.tree['file'].id
    assert their_entry is not None and their_entry.id == cherry.tree['file'].id


def test_cherrypick_commit_mainline(emptyrepo: Repository) -> None:
    base = make_commit(emptyrepo, {'base': b'base'})
    first = make_commit(emptyrepo, {'base': b'base', 'first': b'first'}, base)
    second = make_commit(emptyrepo, {'base': b'base', 'second': b'second'}, base)
    merge = make_commit(
        emptyrepo,
        {'base': b'base', 'first': b'first', 'second': b'second'},
        first,
        second,
    )

    with pytest.raises(pygit2.GitError, match='mainline'):
        emptyrepo.cherrypick_commit(merge, base)

    index = emptyrepo.cherrypick_commit(merge, base, mainline=1)
    assert index.conflicts is None
    assert index.write_tree(emptyrepo) == second.tree.id


def test_cherrypick_commit_wrong_type(emptyrepo: Repository) -> None:
    commit = make_commit(emptyrepo, {'file': b'content'})
    with pytest.raises(TypeError):
        emptyrepo.cherrypick_commit(commit.tree, commit)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        emptyrepo.cherrypick_commit(commit, commit.tree)  # type: ignore[arg-type]
