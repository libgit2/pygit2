import codecs
import gc
import sys
import threading
import weakref
from collections.abc import Callable, Generator
from io import BytesIO
from pathlib import Path

import pytest

import pygit2
from pygit2 import Blob, Filter, FilterSource, Repository
from pygit2.enums import BlobFilter, FilterMode
from pygit2.errors import Passthrough

from . import utils


def _rot13(data: bytes) -> bytes:
    return codecs.encode(data.decode('utf-8'), 'rot_13').encode('utf-8')


class _Rot13Filter(pygit2.Filter):
    attributes = 'text'

    def write(
        self,
        data: bytes,
        src: FilterSource,
        write_next: Callable[[bytes], None],
    ) -> None:
        return super().write(_rot13(data), src, write_next)


class _BufferedFilter(pygit2.Filter):
    attributes = 'text'

    def __init__(self) -> None:
        super().__init__()
        self.buf = BytesIO()

    def write(
        self,
        data: bytes,
        src: FilterSource,
        write_next: Callable[[bytes], None],
    ) -> None:
        self.buf.write(data)

    def close(self, write_next: Callable[[bytes], None]) -> None:
        write_next(_rot13(self.buf.getvalue()))


class _FailingWriteFilter(pygit2.Filter):
    attributes = 'text'

    def write(
        self,
        data: bytes,
        src: FilterSource,
        write_next: Callable[[bytes], None],
    ) -> None:
        raise ValueError('failed to write')


class _FailingCloseFilter(_BufferedFilter):
    def close(self, write_next: Callable[[bytes], None]) -> None:
        raise ValueError('failed to close')


class _PassthroughFilter(_Rot13Filter):
    def check(self, src: FilterSource, attr_values: list[str | None]) -> None:
        assert attr_values == [None]
        assert src.repo
        raise Passthrough


class _TrackedPassthroughFilter(_PassthroughFilter):
    created = 0
    alive: weakref.WeakSet[Filter] = weakref.WeakSet()

    def __init__(self) -> None:
        super().__init__()
        _TrackedPassthroughFilter.created += 1
        _TrackedPassthroughFilter.alive.add(self)


class _UnmatchedFilter(_Rot13Filter):
    attributes = 'filter=rot13'


def _filter_fixture(name: str, filter: type[Filter]) -> Generator[None, None, None]:
    pygit2.filter_register(name, filter)
    yield

    # Collect any FilterLists that may use this filter before unregistering it
    gc.collect()

    pygit2.filter_unregister(name)


@pytest.fixture
def rot13_filter() -> Generator[None, None, None]:
    yield from _filter_fixture('rot13', _Rot13Filter)


@pytest.fixture
def passthrough_filter() -> Generator[None, None, None]:
    yield from _filter_fixture('passthrough-rot13', _PassthroughFilter)


@pytest.fixture
def tracked_passthrough_filter() -> Generator[None, None, None]:
    _TrackedPassthroughFilter.created = 0
    yield from _filter_fixture('tracked-passthrough', _TrackedPassthroughFilter)


@pytest.fixture
def buffered_filter() -> Generator[None, None, None]:
    yield from _filter_fixture('buffered-rot13', _BufferedFilter)


@pytest.fixture
def unmatched_filter() -> Generator[None, None, None]:
    yield from _filter_fixture('unmatched-rot13', _UnmatchedFilter)


def test_filter(testrepo: Repository, rot13_filter: Filter) -> None:
    blob_oid = testrepo.create_blob_fromworkdir('bye.txt')
    blob = testrepo[blob_oid]
    assert isinstance(blob, Blob)
    flags = BlobFilter.CHECK_FOR_BINARY | BlobFilter.ATTRIBUTES_FROM_HEAD
    assert b'olr jbeyq\n' == blob.data
    with pygit2.BlobIO(blob) as reader:
        assert b'olr jbeyq\n' == reader.read()
    with pygit2.BlobIO(blob, as_path='bye.txt', flags=flags) as reader:
        assert b'bye world\n' == reader.read()


def test_filter_buffered(testrepo: Repository, buffered_filter: Filter) -> None:
    blob_oid = testrepo.create_blob_fromworkdir('bye.txt')
    blob = testrepo[blob_oid]
    assert isinstance(blob, Blob)
    flags = BlobFilter.CHECK_FOR_BINARY | BlobFilter.ATTRIBUTES_FROM_HEAD
    assert b'olr jbeyq\n' == blob.data
    with pygit2.BlobIO(blob) as reader:
        assert b'olr jbeyq\n' == reader.read()
    with pygit2.BlobIO(blob, 'bye.txt', flags=flags) as reader:
        assert b'bye world\n' == reader.read()


@pytest.mark.parametrize('filter', [_FailingWriteFilter, _FailingCloseFilter])
def test_blobio_filter_error(testrepo: Repository, filter: type[Filter]) -> None:
    # Regression test: reading must raise when a filter fails, neither wait
    # forever nor end as if the blob was empty. It runs in a thread so a
    # regression fails the test instead of hanging the test suite.
    blob = testrepo[testrepo.create_blob_fromworkdir('bye.txt')]
    assert isinstance(blob, Blob)
    results: list[bytes | Exception] = []

    def read(reader: pygit2.BlobIO) -> None:
        try:
            results.append(reader.read())
        except Exception as exc:
            results.append(exc)

    fixture = _filter_fixture('failing', filter)
    next(fixture)
    try:
        with pygit2.BlobIO(blob, as_path='bye.txt') as reader:
            thread = threading.Thread(target=read, args=(reader,), daemon=True)
            thread.start()
            thread.join(timeout=10)
            assert not thread.is_alive()
    finally:
        next(fixture, None)

    assert len(results) == 1
    assert isinstance(results[0], OSError)


def test_filter_passthrough(testrepo: Repository, passthrough_filter: Filter) -> None:
    blob_oid = testrepo.create_blob_fromworkdir('bye.txt')
    blob = testrepo[blob_oid]
    assert isinstance(blob, Blob)
    flags = BlobFilter.CHECK_FOR_BINARY | BlobFilter.ATTRIBUTES_FROM_HEAD
    assert b'bye world\n' == blob.data
    with pygit2.BlobIO(blob) as reader:
        assert b'bye world\n' == reader.read()
    with pygit2.BlobIO(blob, 'bye.txt', flags=flags) as reader:
        assert b'bye world\n' == reader.read()


@utils.requires_refcount
def test_filter_check_unset_attribute_none_refcount(
    testrepo: Repository, passthrough_filter: Filter
) -> None:
    # None is immortal from Python 3.12, so this only catches a missing
    # incref on 3.11. Unrelated objects may release a few references to None
    # meanwhile; a missing incref loses one per check() call.
    before = sys.getrefcount(None)
    for _ in range(1000):
        testrepo.load_filter_list('bye.txt')
    after = sys.getrefcount(None)
    assert before - after < 100


@utils.requires_refcount
def test_filter_passthrough_frees_payload(
    testrepo: Repository, tracked_passthrough_filter: Filter
) -> None:
    for _ in range(3):
        testrepo.load_filter_list('bye.txt')
    gc.collect()
    assert _TrackedPassthroughFilter.created == 3
    assert len(_TrackedPassthroughFilter.alive) == 0


def test_filter_unmatched(testrepo: Repository, unmatched_filter: Filter) -> None:
    blob_oid = testrepo.create_blob_fromworkdir('bye.txt')
    blob = testrepo[blob_oid]
    assert isinstance(blob, Blob)
    flags = BlobFilter.CHECK_FOR_BINARY | BlobFilter.ATTRIBUTES_FROM_HEAD
    assert b'bye world\n' == blob.data
    with pygit2.BlobIO(blob) as reader:
        assert b'bye world\n' == reader.read()
    with pygit2.BlobIO(blob, as_path='bye.txt', flags=flags) as reader:
        assert b'bye world\n' == reader.read()


def test_filter_cleanup(dirtyrepo: Repository, rot13_filter: Filter) -> None:
    # Indirectly test that pygit2_filter_cleanup has the GIL
    # before calling pygit2_filter_payload_free.
    dirtyrepo.diff()


def test_filterlist_none(testrepo: Repository) -> None:
    fl = testrepo.load_filter_list('hello.txt')
    assert fl is None

    class StrPathLike:
        def __fspath__(self) -> str:
            return 'hello.txt'

    class BytesPathLike:
        def __fspath__(self) -> bytes:
            return b'hello.txt'

    fl = testrepo.load_filter_list(StrPathLike())
    assert fl is None

    fl = testrepo.load_filter_list(BytesPathLike())
    assert fl is None


def test_filterlist_apply_to_buffer_crlf_clean(testrepo: Repository) -> None:
    testrepo.config['core.autocrlf'] = True

    fl = testrepo.load_filter_list('whatever.txt', mode=FilterMode.CLEAN)
    assert fl is not None
    assert len(fl) == 1
    assert 'crlf' in fl
    assert 'bogus_filter_name' not in fl
    with pytest.raises(TypeError):
        1234 in fl  # type: ignore

    filtered = fl.apply_to_buffer(b'hello\r\nworld\r\n')
    assert filtered == b'hello\nworld\n'


def test_filterlist_apply_to_buffer_crlf_smudge(testrepo: Repository) -> None:
    testrepo.config['core.autocrlf'] = True

    fl = testrepo.load_filter_list('whatever.txt', mode=FilterMode.SMUDGE)
    assert fl is not None
    assert len(fl) == 1
    assert 'crlf' in fl

    filtered = fl.apply_to_buffer(b'hello\nworld\n')
    assert filtered == b'hello\r\nworld\r\n'


def test_filterlist_dangerous_unregister(testrepo: Repository) -> None:
    pygit2.filter_register('rot13', _Rot13Filter)

    fl = testrepo.load_filter_list('hello.txt')
    assert fl is not None
    assert len(fl) == 1
    assert 'rot13' in fl

    # Unregistering a filter that's still in use in a FilterList is dangerous!
    # Our built-in check (that raises RuntimeError) may avert a segfault.
    with pytest.raises(RuntimeError):
        pygit2.filter_unregister('rot13')

    # Delete any FilterLists that use the filter, and only then is it safe
    # to unregister the filter.
    del fl
    gc.collect()
    pygit2.filter_unregister('rot13')


def test_filterlist_apply_to_file(testrepo: Repository, rot13_filter: Filter) -> None:
    fl = testrepo.load_filter_list('bye.txt')
    assert fl is not None
    assert len(fl) == 1
    assert 'rot13' in fl

    filtered = fl.apply_to_file(testrepo, 'bye.txt')
    assert filtered == b'olr jbeyq\n'

    class StrPathLike:
        def __fspath__(self) -> str:
            return 'bye.txt'

    class BytesPathLike:
        def __fspath__(self) -> bytes:
            return b'bye.txt'

    assert fl.apply_to_file(testrepo, StrPathLike()) == filtered
    assert fl.apply_to_file(testrepo, BytesPathLike()) == filtered


def test_filterlist_apply_to_blob(testrepo: Repository, rot13_filter: Filter) -> None:
    fl = testrepo.load_filter_list('whatever.txt')
    assert fl is not None
    assert len(fl) == 1
    assert 'rot13' in fl

    blob_oid = testrepo.create_blob(b'bye world\n')
    blob = testrepo[blob_oid]
    assert isinstance(blob, Blob)

    filtered = fl.apply_to_blob(blob)
    assert filtered == b'olr jbeyq\n'


def test_filterlist_apply_to_buffer_multiple(
    testrepo: Repository, rot13_filter: Filter
) -> None:
    testrepo.config['core.autocrlf'] = True

    fl = testrepo.load_filter_list('whatever.txt')
    assert fl is not None
    assert len(fl) == 2
    assert 'crlf' in fl
    assert 'rot13' in fl

    filtered = fl.apply_to_buffer(b'bye\r\nworld\r\n')
    assert filtered == b'olr\njbeyq\n'


def test_filterlist_keeps_nul_bytes(testrepo: Repository) -> None:
    testrepo.config['core.autocrlf'] = True
    fl = testrepo.load_filter_list('whatever.bin')
    assert fl is not None

    # Binary data passes through the crlf filter unchanged
    data = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
    assert fl.apply_to_buffer(data) == data

    Path(testrepo.workdir, 'whatever.bin').write_bytes(data)
    assert fl.apply_to_file(testrepo, 'whatever.bin') == data

    blob = testrepo[testrepo.create_blob(data)]
    assert isinstance(blob, Blob)
    assert fl.apply_to_blob(blob) == data
