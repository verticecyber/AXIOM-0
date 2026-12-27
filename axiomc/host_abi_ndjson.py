"""Strict NDJSON framing shared by the F41 host supervisor and its peer.

Frames are single-line JSON objects terminated by LF. The hard limit is
16,384 bytes per frame including the LF, enforced while reading and
before writing, on both the supervisor stdin/stdout boundary and the
local peer socketpair bridge. Duplicate object keys, invalid UTF-8,
NaN/Infinity constants and trailing data are rejected at parse time.
"""
import json
import os
import re

FRAME_LIMIT_BYTES = 16384

_ID_KEY_RE = re.compile(r"[A-Za-z0-9._-]+")


class NdjsonError(ValueError):
    """Frame-level protocol violation (bad bytes, dup keys, oversize)."""


def canonical_bytes(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False) + "\n").encode("utf-8")


def _reject_constant(value):
    raise NdjsonError(f"non-JSON constant: {value}")


def strict_parse(data: bytes):
    """Parse one frame payload (without LF) into a dict, rejecting
    duplicate keys, invalid UTF-8 and non-object top levels."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise NdjsonError(f"frame is not valid UTF-8: {exc}")

    def _no_dupes(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise NdjsonError(f"duplicate key: {k}")
            obj[k] = v
        return obj

    try:
        obj = json.loads(text, object_pairs_hook=_no_dupes,
                         parse_constant=_reject_constant)
    except NdjsonError:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise NdjsonError(f"invalid JSON frame: {exc}")
    except ValueError as exc:
        # Includes the runtime digit limit for giant integer literals
        # (e.g. a 5000-digit amount): a malformed frame, never a crash.
        raise NdjsonError(f"invalid numeric literal in frame: {exc}")
    if not isinstance(obj, dict):
        raise NdjsonError("frame top level is not a JSON object")
    return obj


def valid_id_or_key(value) -> bool:
    return (type(value) is str and 1 <= len(value) <= 64
            and _ID_KEY_RE.fullmatch(value) is not None)


def is_int(value) -> bool:
    return type(value) is int  # bool is not an integer in this ABI


class FrameDeadlineExceeded(TimeoutError):
    """The absolute frame deadline passed while receiving."""


class FrameCancelled(Exception):
    """Cancellation was signalled while receiving a frame."""


class FrameReader:
    """Buffered LF frame reader with a hard size cap.

    Yields ("frame", payload_without_lf), ("too_large", None) once per
    oversize frame (bytes discarded through the next LF), ("incomplete",
    partial_bytes) for a trailing partial frame at EOF, then ("eof", None).
    The internal buffer never holds more than FRAME_LIMIT_BYTES plus one
    read chunk, regardless of peer behaviour. ``recv_fn`` returns bytes,
    b"" at EOF, and may raise BlockingIOError (non-blocking source) or
    socket timeouts (timed source); both propagate to the caller.
    """

    def __init__(self, recv_fn, fd: int = -1):
        self._recv = recv_fn
        self.fd = fd
        self._buf = bytearray()
        self._eof = False
        self._discarding = False

    @classmethod
    def from_fd(cls, fd: int):
        return cls(lambda n: os.read(fd, n), fd)

    @classmethod
    def from_socket(cls, sock):
        return cls(sock.recv, sock.fileno())

    def _fill(self) -> bool:
        chunk = self._recv(65536)
        if not chunk:
            self._eof = True
            return False
        self._buf.extend(chunk)
        return True

    def next_frame_nb(self):
        """Non-blocking variant: ("need_more", None) instead of blocking."""
        try:
            return self._next_frame_inner(nonblocking=True)
        except BlockingIOError:
            return ("need_more", None)

    def next_frame(self, deadline_abs: float = None, clock=None, cancelled=None):
        """Blocking read of one frame under an absolute deadline.

        ``clock`` (monotonic, seconds) and ``cancelled`` (predicate)
        are consulted before every fill and again before a completed
        frame is consumed: intermediate fragments never renew the
        budget. Raises FrameDeadlineExceeded / FrameCancelled.
        """
        return self._next_frame_inner(nonblocking=False, deadline_abs=deadline_abs,
                                      clock=clock, cancelled=cancelled)

    def _check_limits(self, deadline_abs, clock, cancelled):
        if cancelled is not None and cancelled():
            raise FrameCancelled("frame reception cancelled")
        if deadline_abs is not None and clock is not None and clock() > deadline_abs:
            raise FrameDeadlineExceeded("frame deadline exceeded")

    def _next_frame_inner(self, nonblocking: bool, deadline_abs=None, clock=None,
                          cancelled=None):
        while True:
            self._check_limits(deadline_abs, clock, cancelled)
            nl = self._buf.find(b"\n")
            if nl >= 0:
                total = nl + 1
                payload = bytes(self._buf[:nl])
                del self._buf[: total]
                if self._discarding:
                    self._discarding = False
                    return ("too_large", None)
                if total > FRAME_LIMIT_BYTES:
                    return ("too_large", None)
                return ("frame", payload)
            if len(self._buf) > FRAME_LIMIT_BYTES:
                keep = bytes(self._buf[FRAME_LIMIT_BYTES:])
                del self._buf[:]
                self._buf.extend(keep)
                self._discarding = True
                continue
            if self._eof or not self._fill():
                if self._discarding:
                    self._discarding = False
                    return ("too_large", None)
                if self._buf:
                    partial = bytes(self._buf)
                    del self._buf[:]
                    return ("incomplete", partial)
                return ("eof", None)


def write_frame(fd: int, obj) -> None:
    data = canonical_bytes(obj)
    if len(data) > FRAME_LIMIT_BYTES:
        raise NdjsonError(f"outgoing frame exceeds {FRAME_LIMIT_BYTES} bytes")
    view = memoryview(data)
    while view:
        sent = os.write(fd, view)
        view = view[sent:]


def write_frame_file(fobj, obj) -> None:
    data = canonical_bytes(obj)
    if len(data) > FRAME_LIMIT_BYTES:
        raise NdjsonError(f"outgoing frame exceeds {FRAME_LIMIT_BYTES} bytes")
    fobj.write(data)
    fobj.flush()
