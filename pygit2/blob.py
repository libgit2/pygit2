import io
import threading
from contextlib import AbstractContextManager
from queue import Empty, Queue
from typing import Optional

from ._pygit2 import Blob, Oid
from .enums import BlobFilter

# Seconds. The writer thread signals EOF via `_writer_closed`, not through
# the queue, so consumers wait with a timeout and re-check it. The bounded
# wait is what makes a lost wakeup self-heal instead of deadlocking.
_POLL_TIMEOUT = 0.1


class _BlobIO(io.RawIOBase):
    """Low-level wrapper for streaming blob content.

    The underlying libgit2 git_writestream filter chain will be run
    in a separate thread. The GIL will be released while running
    libgit2 filtering.
    """

    def __init__(
        self,
        blob: Blob,
        as_path: Optional[str] = None,
        flags: BlobFilter = BlobFilter.CHECK_FOR_BINARY,
        commit_id: Optional[Oid] = None,
    ):
        super().__init__()
        self._blob = blob
        self._queue: Optional[Queue] = Queue(maxsize=1)
        self._ready = threading.Event()
        self._writer_closed = threading.Event()
        self._chunk: Optional[bytes] = None
        self._thread = threading.Thread(
            target=self._blob._write_to_queue,
            args=(self._queue, self._ready, self._writer_closed),
            kwargs={
                'as_path': as_path,
                'flags': int(flags),
                'commit_id': commit_id,
            },
            daemon=True,
        )
        self._thread.start()

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def isatty(self):
        return False

    def readable(self):
        return True

    def writable(self):
        return False

    def seekable(self):
        return False

    def readinto(self, b, /):
        try:
            while self._chunk is None:
                if self._writer_closed.is_set():
                    try:
                        chunk = self._queue.get_nowait()
                    except Empty:
                        # EOF
                        return 0
                else:
                    # The bounded wait is what makes a lost wakeup
                    # self-heal instead of deadlocking.
                    try:
                        chunk = self._queue.get(timeout=_POLL_TIMEOUT)
                    except Empty:
                        continue
                if chunk:
                    self._chunk = chunk
                elif self._writer_closed.is_set():
                    # EOF
                    return 0

            if len(self._chunk) <= len(b):
                bytes_written = len(self._chunk)
                b[:bytes_written] = self._chunk
                self._chunk = None
                return bytes_written
            bytes_written = len(b)
            b[:] = self._chunk[:bytes_written]
            self._chunk = self._chunk[bytes_written:]
            return bytes_written
        except KeyboardInterrupt:
            return 0

    def close(self) -> None:
        if self._queue is None:
            # Already closed
            return
        try:
            # The writer thread may be blocked in queue.put() because the
            # queue (maxsize=1) still holds chunks that were never consumed
            # (e.g. the reader stopped before reaching EOF). Draining the
            # queue must happen while waiting for `_writer_closed`,
            # otherwise the writer can never make progress to reach its
            # close callback and this would deadlock.
            while True:
                try:
                    while not self._writer_closed.is_set():
                        # The bounded wait is what makes a lost wakeup
                        # self-heal instead of deadlocking.
                        self._queue.get(timeout=_POLL_TIMEOUT)
                    # The writer is closed, so all chunks have been written
                    # already and can be drained without waiting.
                    while True:
                        self._queue.get_nowait()
                except Empty:
                    pass
                if self._writer_closed.is_set() or not self._thread.is_alive():
                    # Done: the writer either reached its close callback or
                    # died, in both cases no more data will come.
                    break
            self._thread.join()
        except KeyboardInterrupt:
            pass
        self._queue = None


class BlobIO(io.BufferedReader, AbstractContextManager):
    """Read-only wrapper for streaming blob content.

    Supports reading both raw and filtered blob content.
    Implements io.BufferedReader.

    Example:

        >>> with BlobIO(blob) as f:
        ...     while True:
        ...         # Read blob data in 1KB chunks until EOF is reached
        ...         chunk = f.read(1024)
        ...         if not chunk:
        ...             break

    By default, `BlobIO` will stream the raw contents of the blob, but it
    can also be used to stream filtered content (i.e. to read the content
    after applying filters which would be used when checking out the blob
    to the working directory).

    Example:

        >>> with BlobIO(blob, as_path='my_file.ext') as f:
        ...     # Read the filtered content which would be returned upon
        ...     # running 'git checkout -- my_file.txt'
        ...     filtered_data = f.read()
    """

    def __init__(
        self,
        blob: Blob,
        as_path: Optional[str] = None,
        flags: BlobFilter = BlobFilter.CHECK_FOR_BINARY,
        commit_id: Optional[Oid] = None,
    ):
        """Wrap the specified blob.

        Parameters:
            blob: The blob to wrap.
            as_path: Filter the contents of the blob as if it had the specified
                path. If `as_path` is None, the raw contents of the blob will
                be read.
            flags: A combination of enums.BlobFilter constants
                (only applicable when `as_path` is set).
            commit_id: Commit to load attributes from when
                ATTRIBUTES_FROM_COMMIT is specified in `flags`
                (only applicable when `as_path` is set).
        """
        raw = _BlobIO(blob, as_path=as_path, flags=flags, commit_id=commit_id)
        super().__init__(raw)

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


io.RawIOBase.register(_BlobIO)
io.BufferedIOBase.register(BlobIO)
