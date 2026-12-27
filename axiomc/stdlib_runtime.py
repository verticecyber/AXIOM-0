"""F42 minimal standard library runtime (host adapter).

Five components with one documented contract each (see
docs/stdlib.md): owner-bound bytes/slices, a fixed 32-byte buffer, a
circular FIFO queue of eight records, a fixed eight-key map and exact
signed decimal cents (scale 2). Pure index/length arithmetic and
decimal add/sub inside the proved domain are executed by the shipped
@core capsules in axiomc/data/stdlib_*.ax (F39-proved); mutable state
(buffer contents, queue ring, map slots, owner lifetime) lives in
this adapter and is exercised at the boundary.

Error categories are library-local: BOUNDS, STALE_SLICE, FULL,
EMPTY, NOT_FOUND, INVALID_DECIMAL, OVERFLOW. Refusals never mutate
observable state and never consume a queue position or map slot.
"""
import re
from pathlib import Path

from .lexer_parser import parse_l1
from .semantic_oracle import TAG_OK, eval_node

CAP32 = 32
QUEUE_CAPACITY = 8
MAP_CAPACITY = 8
KEY_MAX = 2147483647
INT64_MIN = -(2 ** 63)
INT64_MAX = 2 ** 63 - 1
_FORMAL_BOUND = 4000000000000000000

_DATA_DIR = Path(__file__).resolve().parent / "data"
_CAPSULES = {}


class StdlibError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _capsule(filename: str):
    if filename not in _CAPSULES:
        text = (_DATA_DIR / filename).read_text(encoding="utf-8")
        prog = parse_l1(text)
        if len(prog.nodes) != 1:
            raise RuntimeError(f"stdlib capsule must contain one node: {filename}")
        _CAPSULES[filename] = (prog, prog.nodes[0].name)
    return _CAPSULES[filename]


def _eval_capsule(filename: str, args) -> int:
    prog, node = _capsule(filename)
    tag, _err, val = eval_node(prog, node, list(args))
    if tag != TAG_OK:
        raise RuntimeError(f"stdlib capsule trapped: {node}")
    return val


def _is_int(value) -> bool:
    return type(value) is int  # bool is not an integer here either


def _check_int64(value, code: str) -> int:
    if not _is_int(value):
        raise StdlibError(code, "value is not an integer")
    if value < INT64_MIN or value > INT64_MAX:
        raise StdlibError("OVERFLOW", "value outside signed 64-bit cents")
    return value


# ------------------------------------------------------------------ bytes/slice

class BytesOwner:
    """Immutable byte sequence of at most 32 bytes with explicit
    lifetime. Views created from it become stale on release."""

    def __init__(self, data):
        if not isinstance(data, (bytes, bytearray)):
            raise StdlibError("BOUNDS", "owner data must be bytes")
        data = bytes(data)
        if len(data) > CAP32:
            raise StdlibError("BOUNDS", "owner capacity is 32 bytes")
        self._data = data
        self._released = False

    @property
    def released(self) -> bool:
        return self._released

    def release(self) -> None:
        self._released = True

    def __len__(self) -> int:
        if self._released:
            raise StdlibError("STALE_SLICE", "owner already released")
        return len(self._data)

    def view(self, offset: int, length: int) -> "SliceView":
        if self._released:
            raise StdlibError("STALE_SLICE", "owner already released")
        if not _is_int(offset) or not _is_int(length) \
                or not (0 <= offset <= CAP32) or not (0 <= length <= CAP32):
            raise StdlibError("BOUNDS", "slice offset/length outside 0..32")
        end = _eval_capsule("stdlib_slice_range.ax",
                            [offset, length, len(self._data)])
        if end == -1:
            raise StdlibError("BOUNDS", "slice extends past the owner")
        return SliceView(self, offset, length)


class SliceView:
    """Zero-copy view (offset, length) bound to a BytesOwner."""

    def __init__(self, owner: BytesOwner, offset: int, length: int):
        self._owner = owner
        self._offset = offset
        self._length = length

    def _check_live(self) -> None:
        if self._owner._released:
            raise StdlibError("STALE_SLICE", "slice owner was released")

    def __len__(self) -> int:
        self._check_live()
        return self._length

    def read(self, index: int) -> int:
        self._check_live()
        if not _is_int(index) or index < 0 or index >= self._length:
            raise StdlibError("BOUNDS", "slice index out of range")
        return self._owner._data[self._offset + index]

    def bytes(self) -> bytes:
        self._check_live()
        start = self._offset
        return self._owner._data[start:start + self._length]


# ------------------------------------------------------------------ buffer

class Buffer:
    """Fixed-capacity 32-byte append buffer. Exceeding capacity
    refuses FULL without truncating or altering existing content."""

    CAPACITY = CAP32

    def __init__(self):
        self._data = bytearray()

    def append(self, data) -> None:
        if not isinstance(data, (bytes, bytearray)):
            raise StdlibError("BOUNDS", "buffer append expects bytes")
        data = bytes(data)
        if len(data) > CAP32:
            raise StdlibError("FULL", "single append exceeds buffer capacity")
        new_used = _eval_capsule("stdlib_buffer_advance.ax",
                                 [len(self._data), len(data), CAP32])
        if new_used == -1:
            raise StdlibError("FULL", "buffer capacity exceeded")
        self._data.extend(data)

    def used(self) -> int:
        return len(self._data)

    def get_bytes(self) -> bytes:
        return bytes(self._data)


# ------------------------------------------------------------------ queue

class Queue:
    """Circular FIFO queue of eight (key, cents) records. Index and
    count transitions are validated by the proved queue capsules;
    a refused push/pop consumes no position."""

    CAPACITY = QUEUE_CAPACITY

    def __init__(self):
        self._slots = [None] * QUEUE_CAPACITY
        self._head = 0
        self._count = 0

    def __len__(self) -> int:
        return self._count

    def push(self, key: int, cents: int) -> None:
        if not _is_int(key) or key < INT64_MIN or key > INT64_MAX:
            raise StdlibError("BOUNDS", "queue key outside signed 64-bit")
        _check_int64(cents, "BOUNDS")
        new_count = _eval_capsule("stdlib_queue_push.ax", [self._head, self._count])
        if new_count == -1:
            raise StdlibError("FULL", "queue is full")
        self._slots[(self._head + self._count) % QUEUE_CAPACITY] = (key, cents)
        self._count = new_count

    def pop(self):
        new_head = _eval_capsule("stdlib_queue_pop.ax", [self._head, self._count])
        if new_head == -1:
            raise StdlibError("EMPTY", "queue is empty")
        record = self._slots[self._head]
        self._slots[self._head] = None
        self._head = new_head
        self._count -= 1
        return record


# ------------------------------------------------------------------ map

class FixedMap:
    """Fixed eight-key map from non-negative int keys (<= 2^31-1) to
    signed 64-bit cents. Updating an occupied key always works; a
    ninth distinct key refuses FULL without eviction."""

    CAPACITY = MAP_CAPACITY

    def __init__(self):
        self._entries = {}

    def __len__(self) -> int:
        return len(self._entries)

    @staticmethod
    def _check_key(key) -> int:
        if not _is_int(key) or key < 0 or key > KEY_MAX:
            raise StdlibError("BOUNDS", "map key outside 0..2147483647")
        return key

    def get(self, key: int) -> int:
        self._check_key(key)
        try:
            return self._entries[key]
        except KeyError:
            raise StdlibError("NOT_FOUND", "map key absent") from None

    def put(self, key: int, cents: int) -> None:
        self._check_key(key)
        _check_int64(cents, "BOUNDS")
        if key not in self._entries and len(self._entries) >= MAP_CAPACITY:
            raise StdlibError("FULL", "map has no free slot")
        self._entries[key] = cents

    def keys(self):
        return sorted(self._entries)


# ------------------------------------------------------------------ decimal

_DECIMAL_RE = re.compile(r"-?(0|[1-9][0-9]*)\.[0-9]{2}")


def parse_cents(text) -> int:
    """Parse canonical decimal text (-?(0|[1-9][0-9]*)\\.[0-9]{2})
    into signed 64-bit cents. No plus sign, whitespace, exponent,
    float or rounding; negative zero is refused."""
    if type(text) is not str or _DECIMAL_RE.fullmatch(text) is None:
        raise StdlibError("INVALID_DECIMAL", "not canonical decimal text")
    negative = text.startswith("-")
    whole, frac = text.lstrip("-").split(".")
    if len(whole) > 17:
        raise StdlibError("INVALID_DECIMAL", "decimal outside signed 64-bit cents")
    magnitude = int(whole) * 100 + int(frac)
    if negative and magnitude == 0:
        raise StdlibError("INVALID_DECIMAL", "negative zero is not canonical")
    value = -magnitude if negative else magnitude
    if value < INT64_MIN or value > INT64_MAX:
        raise StdlibError("INVALID_DECIMAL", "decimal outside signed 64-bit cents")
    return value


def format_cents(value: int) -> str:
    if not _is_int(value):
        raise StdlibError("INVALID_DECIMAL", "cents value is not an integer")
    if value < INT64_MIN or value > INT64_MAX:
        raise StdlibError("OVERFLOW", "cents value outside signed 64-bit")
    sign = "-" if value < 0 else ""
    magnitude = abs(value)
    return f"{sign}{magnitude // 100}.{magnitude % 100:02d}"


def _decimal_operate(op: str, a: int, b: int) -> int:
    if not _is_int(a) or not _is_int(b):
        raise StdlibError("INVALID_DECIMAL", "decimal operands must be integers")
    if a < INT64_MIN or a > INT64_MAX or b < INT64_MIN or b > INT64_MAX:
        raise StdlibError("INVALID_DECIMAL", "decimal operand outside signed 64-bit cents")
    result = a + b if op == "add" else a - b
    if result < INT64_MIN or result > INT64_MAX:
        raise StdlibError("OVERFLOW", "decimal result outside signed 64-bit cents")
    if abs(a) <= _FORMAL_BOUND and abs(b) <= _FORMAL_BOUND:
        filename = "stdlib_decimal_add.ax" if op == "add" else "stdlib_decimal_sub.ax"
        proved = _eval_capsule(filename, [a, b])
        if proved != result:
            raise RuntimeError("decimal capsule disagrees with adapter result")
    return result


def dec_add(a: int, b: int) -> int:
    return _decimal_operate("add", a, b)


def dec_sub(a: int, b: int) -> int:
    return _decimal_operate("sub", a, b)
