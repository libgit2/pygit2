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

import gc
import weakref

import pytest

import pygit2
from pygit2 import Blob, Repository

from . import utils

BLOB_OLD_SHA = 'a520c24d85fbfc815d385957eed41406ca5a860b'
BLOB_NEW_SHA = '3b18e512dba79e4c8300dd08aeb37f8e728b8dad'
BLOB_OLD_CONTENT = b"""hello world
hola mundo
bonjour le monde
"""
BLOB_NEW_CONTENT = b'foo bar\n'

BLOB_OLD_PATH = 'a/file'
BLOB_NEW_PATH = 'b/file'

BLOB_PATCH2 = """diff --git a/a/file b/b/file
index a520c24..3b18e51 100644
--- a/a/file
+++ b/b/file
@@ -1,3 +1 @@
 hello world
-hola mundo
-bonjour le monde
"""

BLOB_PATCH = """diff --git a/a/file b/b/file
index a520c24..d675fa4 100644
--- a/a/file
+++ b/b/file
@@ -1,3 +1 @@
-hello world
-hola mundo
-bonjour le monde
+foo bar
"""

BLOB_PATCH_ADDED = """diff --git a/a/file b/b/file
new file mode 100644
index 0000000..d675fa4
--- /dev/null
+++ b/b/file
@@ -0,0 +1 @@
+foo bar
"""

BLOB_PATCH_DELETED = """diff --git a/a/file b/b/file
deleted file mode 100644
index a520c24..0000000
--- a/a/file
+++ /dev/null
@@ -1,3 +0,0 @@
-hello world
-hola mundo
-bonjour le monde
"""


def test_patch_create_from_buffers() -> None:
    patch = pygit2.Patch.create_from(
        BLOB_OLD_CONTENT,
        BLOB_NEW_CONTENT,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH


def test_patch_create_from_buffers_delete() -> None:
    old_copy = bytes(bytearray(BLOB_OLD_CONTENT))
    new_copy = bytes(bytearray(BLOB_NEW_CONTENT[::]))
    assert old_copy is not BLOB_OLD_CONTENT
    assert isinstance(old_copy, bytes)
    assert new_copy is not BLOB_NEW_CONTENT
    assert isinstance(new_copy, bytes)
    patch = pygit2.Patch.create_from(
        old_copy,
        new_copy,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    # Test that also old/new as bytes are correctly refcounted by patch
    del old_copy
    del new_copy

    # Create new objects to more reliably crash.
    # Should trigger buffer reuse and let the assert fail consistently
    # if the patch does not keep a strong reference to either of the buffers.
    _spray1 = bytes(bytearray(b'o' * len(BLOB_OLD_CONTENT) + b'\n'))
    _spray2 = bytes(bytearray(b'n' * len(BLOB_NEW_CONTENT) + b'\n'))
    assert patch.text == BLOB_PATCH


def test_patch_create_from_blobs(testrepo: Repository) -> None:
    old_blob = testrepo[BLOB_OLD_SHA]
    new_blob = testrepo[BLOB_NEW_SHA]
    assert isinstance(old_blob, Blob)
    assert isinstance(new_blob, Blob)

    patch = pygit2.Patch.create_from(
        old_blob,
        new_blob,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH2


def test_patch_create_from_blob_buffer(testrepo: Repository) -> None:
    old_blob = testrepo[BLOB_OLD_SHA]
    assert isinstance(old_blob, Blob)
    patch = pygit2.Patch.create_from(
        old_blob,
        BLOB_NEW_CONTENT,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH


def test_patch_create_from_blob_buffer_add(testrepo: Repository) -> None:
    patch = pygit2.Patch.create_from(
        None,
        BLOB_NEW_CONTENT,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH_ADDED


def test_patch_create_from_blob_buffer_delete(testrepo: Repository) -> None:
    old_blob = testrepo[BLOB_OLD_SHA]
    assert isinstance(old_blob, Blob)

    patch = pygit2.Patch.create_from(
        old_blob,
        None,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH_DELETED


def test_patch_create_from_bad_old_type_arg(testrepo: Repository) -> None:
    with pytest.raises(TypeError):
        pygit2.Patch.create_from(testrepo, BLOB_NEW_CONTENT)  # type: ignore


def test_patch_create_from_bad_new_type_arg(testrepo: Repository) -> None:
    with pytest.raises(TypeError):
        pygit2.Patch.create_from(None, testrepo)  # type: ignore


def test_context_lines(testrepo: Repository) -> None:
    old_blob = testrepo[BLOB_OLD_SHA]
    new_blob = testrepo[BLOB_NEW_SHA]
    assert isinstance(old_blob, Blob)
    assert isinstance(new_blob, Blob)

    patch = pygit2.Patch.create_from(
        old_blob,
        new_blob,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text is not None
    context_count = len(
        [line for line in patch.text.splitlines() if line.startswith(' ')]
    )

    assert context_count != 0


def test_no_context_lines(testrepo: Repository) -> None:
    old_blob = testrepo[BLOB_OLD_SHA]
    new_blob = testrepo[BLOB_NEW_SHA]
    assert isinstance(old_blob, Blob)
    assert isinstance(new_blob, Blob)

    patch = pygit2.Patch.create_from(
        old_blob,
        new_blob,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
        context_lines=0,
    )

    assert patch.text is not None
    context_count = len(
        [line for line in patch.text.splitlines() if line.startswith(' ')]
    )

    assert context_count == 0


def test_patch_create_blob_blobs(testrepo: Repository) -> None:
    old_blob = testrepo[testrepo.create_blob(BLOB_OLD_CONTENT)]
    new_blob = testrepo[testrepo.create_blob(BLOB_NEW_CONTENT)]
    assert isinstance(old_blob, Blob)
    assert isinstance(new_blob, Blob)

    patch = pygit2.Patch.create_from(
        old_blob,
        new_blob,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH


def test_patch_create_blob_buffer(testrepo: Repository) -> None:
    blob = testrepo[testrepo.create_blob(BLOB_OLD_CONTENT)]
    assert isinstance(blob, Blob)
    patch = pygit2.Patch.create_from(
        blob,
        BLOB_NEW_CONTENT,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH


def test_patch_create_blob_delete(testrepo: Repository) -> None:
    blob = testrepo[testrepo.create_blob(BLOB_OLD_CONTENT)]
    assert isinstance(blob, Blob)
    patch = pygit2.Patch.create_from(
        blob,
        None,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH_DELETED


def test_patch_create_blob_add(testrepo: Repository) -> None:
    blob = testrepo[testrepo.create_blob(BLOB_NEW_CONTENT)]
    assert isinstance(blob, Blob)
    patch = pygit2.Patch.create_from(
        None,
        blob,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    assert patch.text == BLOB_PATCH_ADDED


def test_patch_delete_blob(testrepo: Repository) -> None:
    blob = testrepo[BLOB_OLD_SHA]
    assert isinstance(blob, Blob)
    patch = pygit2.Patch.create_from(
        blob,
        None,
        old_as_path=BLOB_OLD_PATH,
        new_as_path=BLOB_NEW_PATH,
    )

    # Make sure that even after deleting the blob the patch still has the
    # necessary references to generate its patch
    del blob
    assert patch.text == BLOB_PATCH_DELETED


def test_patch_multi_blob(testrepo: Repository) -> None:
    blob = testrepo[BLOB_OLD_SHA]
    assert isinstance(blob, Blob)
    patch = pygit2.Patch.create_from(blob, None)
    patch_text = patch.text

    blob = testrepo[BLOB_OLD_SHA]
    assert isinstance(blob, Blob)
    patch2 = pygit2.Patch.create_from(blob, None)
    patch_text2 = patch.text

    assert patch_text == patch_text2
    assert patch_text == patch.text
    assert patch_text2 == patch2.text
    assert patch.text == patch2.text


@utils.requires_refcount
@pytest.mark.parametrize('kind', ['index', 'iter'])
def test_patch_delete_repo(testrepo: Repository, kind: str) -> None:
    repo = pygit2.Repository(testrepo.path)
    repo_ref = weakref.ref(repo)
    diff = repo.diff('HEAD~1', 'HEAD')
    if kind == 'index':
        patch = diff[0]
    else:
        patch = next(iter(diff))
    assert isinstance(patch, pygit2.Patch)
    before = patch.text
    del diff, repo
    gc.collect()

    # Patch keeps the repository alive after our reference is dropped.
    assert repo_ref() is not None
    assert patch.text == before

    del patch
    gc.collect()
    assert repo_ref() is None
