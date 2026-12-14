"""Phase 25 (P1-23/P0-26): honest BPE token accounting for eval runs.

The billable cost of an eval loop is the TOTAL cognitive-loop cost in BPE
tokens: primer + scoped GBNF + briefing/task prompt + every model output +
every !AXIOM-DELTA/feedback report — never just the final capsule size.

Counting modes (always labeled in reports/logs):
- ``tiktoken:cl100k_base`` — real BPE via tiktoken when installed.
- ``injected`` — a caller-supplied counter (tests); proves mechanics only,
  never evidence.
- ``unavailable`` — no tiktoken and no injected counter: token fields are
  ``None`` and any empirical claim is blocked. Character counts are still
  recorded, labeled as chars, never presented as tokens.
"""
from typing import Callable, Optional, Tuple


class TokenizerUnavailableError(RuntimeError):
    pass


def resolve_counter(counter: Optional[Callable[[str], int]] = None) -> Tuple[Callable[[str], int], str]:
    """Return (counter_fn, mode). Raises TokenizerUnavailableError if no real
    counter is available and none was injected."""
    if counter is not None:
        return counter, "injected"
    try:
        import tiktoken
    except ImportError as exc:
        raise TokenizerUnavailableError(
            "tiktoken is not installed; real BPE accounting unavailable "
            "(install the eval extra / requirements.lock tiktoken pin)") from exc
    enc = tiktoken.get_encoding("cl100k_base")

    def _count(text: str) -> int:
        return len(enc.encode(text))

    return _count, "tiktoken:cl100k_base"


def try_resolve_counter(counter: Optional[Callable[[str], int]] = None) -> Tuple[Optional[Callable[[str], int]], str]:
    """Like resolve_counter but returns (None, 'unavailable') instead of raising."""
    try:
        return resolve_counter(counter)
    except TokenizerUnavailableError:
        return None, "unavailable"


def total_loop_cost_bpe(counter: Callable[[str], int], parts) -> int:
    """Sum BPE over every text part fed into / returned by the loop."""
    return sum(counter(p) for p in parts if p)
