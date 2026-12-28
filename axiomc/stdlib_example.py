"""F42 consumer example: local batch consolidation over the stdlib.

Reads ASCII lines ``key,decimal`` through the 32-byte Buffer and
owner-bound slices, enqueues (key, cents) records in the circular
queue, consolidates per key in the fixed map with exact decimal
arithmetic, and prints sorted ``key = total`` lines plus the grand
total. Any stdlib refusal (for example INVALID_DECIMAL) aborts with
the typed code on stderr and no partial success output on stdout.
No network, no permanent storage.
"""
import sys

from .stdlib_runtime import (Buffer, BytesOwner, FixedMap, Queue,
                             StdlibError, dec_add, format_cents, parse_cents)


def _parse_line(line: bytes):
    try:
        text = line.decode("ascii")
    except UnicodeDecodeError:
        raise StdlibError("INVALID_DECIMAL", "line is not ASCII") from None
    parts = text.split(",")
    if len(parts) != 2:
        raise StdlibError("INVALID_DECIMAL", "line must be key,decimal")
    key_text, decimal_text = parts
    if not key_text or not key_text.isdigit():
        raise StdlibError("INVALID_DECIMAL", "key must be unsigned decimal digits")
    if len(key_text) > 10:
        raise StdlibError("BOUNDS", "key outside the fixed map range")
    return int(key_text), parse_cents(decimal_text)


def process(data: bytes) -> str:
    queue = Queue()
    totals = FixedMap()
    grand_box = [0]

    def _consolidate():
        while len(queue):
            key, cents = queue.pop()
            try:
                current = totals.get(key)
            except StdlibError as exc:
                if exc.code != "NOT_FOUND":
                    raise
                current = 0
            totals.put(key, dec_add(current, cents))
            grand_box[0] = dec_add(grand_box[0], cents)

    def _ingest(line: bytes) -> None:
        if len(line) > Buffer.CAPACITY:
            raise StdlibError("FULL", "record exceeds the 32-byte buffer capacity")
        queue.push(*_parse_line(line))
        if len(queue) == Queue.CAPACITY:
            _consolidate()

    pending = b""
    for start in range(0, len(data), 32) or [0]:
        chunk = data[start:start + 32]
        buffer = Buffer()
        buffer.append(chunk)
        owner = BytesOwner(buffer.get_bytes())
        view = owner.view(0, len(owner))
        segment_start = 0
        segment = pending
        for i in range(len(view)):
            if view.read(i) == 0x0A:
                segment += view.bytes()[segment_start:i]
                _ingest(segment)
                segment = b""
                segment_start = i + 1
        pending = segment + view.bytes()[segment_start:]
        owner.release()
        if len(pending) > Buffer.CAPACITY:
            raise StdlibError("FULL", "record exceeds the 32-byte buffer capacity")
    if pending:
        _ingest(pending)
    _consolidate()
    grand = grand_box[0]
    lines = [f"{key} = {format_cents(totals.get(key))}" for key in totals.keys()]
    lines.append(f"total = {format_cents(grand)}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python -m axiomc.stdlib_example <input-file>", file=sys.stderr)
        return 2
    try:
        with open(args[0], "rb") as fh:
            data = fh.read()
        sys.stdout.write(process(data))
        return 0
    except StdlibError as exc:
        print(f"error: {exc.code}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
