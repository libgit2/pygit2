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

"""Tests for note objects."""

import pytest

from pygit2 import Blob, Repository, Signature

NOTE = ('6c8980ba963cad8b25a9bcaf68d4023ee57370d8', 'note message')

NOTES = [
    (
        'ab533997b80705767be3dae8cbb06a0740809f79',
        'First Note - HEAD\n',
        '784855caf26449a1914d2cf62d12b9374d76ae78',
    ),
    (
        'd879714d880671ed84f8aaed8b27fca23ba01f27',
        'Second Note - HEAD~1\n',
        'f5e5aa4e36ab0fe62ee1ccc6eb8f79b866863b87',
    ),
]


def test_create_note(barerepo: Repository) -> None:
    annotated_id = barerepo.revparse_single('HEAD~3').id
    author = committer = Signature('Foo bar', 'foo@bar.com', 12346, 0)
    note_id = barerepo.create_note(NOTE[1], author, committer, str(annotated_id))
    assert NOTE[0] == note_id

    note = barerepo[note_id]
    assert isinstance(note, Blob)
    # check the note blob
    assert NOTE[1].encode() == note.data


def test_create_note_bytes(barerepo: Repository) -> None:
    annotated_id = barerepo.revparse_single('HEAD~3').id
    author = committer = Signature('Foo bar', 'foo@bar.com', 12346, 0)
    message = 'caf\xe9\n'.encode('latin-1')  # Not valid UTF-8
    note_id = barerepo.create_note(message, author, committer, str(annotated_id))

    note = barerepo[note_id]
    assert isinstance(note, Blob)
    assert message == note.data
    assert note_id == barerepo.lookup_note(str(annotated_id)).id


@pytest.mark.parametrize('message', ['foo\0bar', b'foo\0bar'])
def test_create_note_null_byte(barerepo: Repository, message: str | bytes) -> None:
    annotated_id = barerepo.revparse_single('HEAD~3').id
    author = committer = Signature('Foo bar', 'foo@bar.com', 12346, 0)
    with pytest.raises(ValueError):
        barerepo.create_note(message, author, committer, str(annotated_id))
    with pytest.raises(KeyError):
        barerepo.lookup_note(str(annotated_id))


def test_create_note_bad_message_type(barerepo: Repository) -> None:
    annotated_id = barerepo.revparse_single('HEAD~3').id
    author = committer = Signature('Foo bar', 'foo@bar.com', 12346, 0)
    with pytest.raises(TypeError):
        barerepo.create_note(None, author, committer, str(annotated_id))  # type: ignore[arg-type]


def test_lookup_note(barerepo: Repository) -> None:
    annotated_id = str(barerepo.head.target)
    note = barerepo.lookup_note(annotated_id)
    assert NOTES[0][0] == note.id
    assert NOTES[0][1] == note.message


def test_remove_note(barerepo: Repository) -> None:
    head = barerepo.head
    note = barerepo.lookup_note(str(head.target))
    author = committer = Signature('Foo bar', 'foo@bar.com', 12346, 0)
    note.remove(author, committer)
    with pytest.raises(KeyError):
        barerepo.lookup_note(str(head.target))


def test_iterate_notes(barerepo: Repository) -> None:
    for i, note in enumerate(barerepo.notes()):
        note_id, message, annotated_id = NOTES[i]
        assert note_id == note.id
        assert message == note.message
        assert annotated_id == note.annotated_id


def test_iterate_notes_temporary_ref(barerepo: Repository) -> None:
    annotated_id = barerepo.revparse_single('HEAD~3').id
    author = committer = Signature('Foo bar', 'foo@bar.com', 12346, 0)
    barerepo.create_note(
        NOTE[1], author, committer, str(annotated_id), 'refs/notes/custom'
    )

    # Build the ref name at runtime so it is freed as soon as notes()
    # returns: the iterator and its notes must not keep pointing into it.
    notes = barerepo.notes(''.join(['refs/notes/', 'custom']))
    # Reuse the freed memory
    _spray = [''.join(['x'] * 17) for _ in range(1000)]

    note = next(notes)
    del notes
    assert note.annotated_id == annotated_id
    assert note.message == NOTE[1]


def test_iterate_non_existing_ref(barerepo: Repository) -> None:
    with pytest.raises(KeyError):
        barerepo.notes('refs/notes/bad_ref')
