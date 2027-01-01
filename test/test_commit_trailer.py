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

from collections.abc import Generator
from pathlib import Path

import pytest

import pygit2
from pygit2 import Commit, Repository

from . import utils


@pytest.fixture
def repo(tmp_path: Path) -> Generator[Repository, None, None]:
    with utils.TemporaryRepository('trailerrepo.zip', tmp_path) as path:
        yield pygit2.Repository(path)


def test_get_trailers_array(repo: Repository) -> None:
    commit_hash = '010231b2fdaee6b21da4f06058cf6c6a3392dd12'
    expected_trailers = {
        'Bug': '1234',
        'Signed-off-by': 'Tyler Cipriani <tyler@tylercipriani.com>',
    }
    commit = repo.get(commit_hash)
    assert isinstance(commit, Commit)
    with pytest.warns(
        DeprecationWarning, match='Commit.message_trailers is deprecated'
    ):
        trailers = commit.message_trailers

    assert trailers['Bug'] == expected_trailers['Bug']
    assert trailers['Signed-off-by'] == expected_trailers['Signed-off-by']


def _create_commit(
    repo: Repository, message: str | bytes, encoding: str = 'utf-8'
) -> Commit:
    author = pygit2.Signature('Alice', 'alice@example.com')
    tree = repo.TreeBuilder().write()
    oid = repo.create_commit(None, author, author, message, tree, [], encoding)
    commit = repo[oid]
    assert isinstance(commit, Commit)
    return commit


def test_message_trailers_list_repeated_keys(repo: Repository) -> None:
    commit = _create_commit(
        repo,
        'Add feature\n\n'
        'Signed-off-by: Alice <alice@example.com>\n'
        'Bug: 1234\n'
        'Signed-off-by: Bob <bob@example.com>\n',
    )

    with pytest.warns(
        DeprecationWarning, match='Commit.message_trailers is deprecated'
    ):
        assert commit.message_trailers == {
            'Bug': '1234',
            'Signed-off-by': 'Bob <bob@example.com>',
        }
    assert commit.message_trailers_list == [
        ('Signed-off-by', 'Alice <alice@example.com>'),
        ('Bug', '1234'),
        ('Signed-off-by', 'Bob <bob@example.com>'),
    ]


def test_message_trailers_list_empty(repo: Repository) -> None:
    commit = _create_commit(repo, 'Add feature\n')

    assert commit.message_trailers_list == []


def test_message_trailers_list_encoding(repo: Repository) -> None:
    commit = _create_commit(repo, 'Add feature\n\nAcked-by: José\n', 'iso-8859-1')

    assert b'Jos\xe9' in commit.raw_message
    with pytest.warns(DeprecationWarning):
        assert commit.message_trailers == {'Acked-by': 'José'}
    assert commit.message_trailers_list == [('Acked-by', 'José')]


def test_message_trailers_invalid_encoding(repo: Repository) -> None:
    commit = _create_commit(repo, b'Add feature\n\nAcked-by: \xff\n')

    with (
        pytest.warns(DeprecationWarning),
        pytest.raises(UnicodeDecodeError),
    ):
        commit.message_trailers
    with pytest.raises(UnicodeDecodeError):
        commit.message_trailers_list
