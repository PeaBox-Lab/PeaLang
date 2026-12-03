"""Transactional state rollback for speculative execution.

``StateTransaction`` gives speculative code a small explicit undo log. Callers
snapshot the state they intend to mutate; ``rollback()`` restores the recorded
state in reverse order, ``commit()`` drops the undo log, and both operations are
idempotent. The primitive is exception-agnostic, so the same path covers explicit
failure, cancellation, timeouts, and a lost speculative race.

Example::

    from pealang.error_recovery import StateTransaction

    env = {"value": "committed"}
    tx = StateTransaction().snapshot(env, "value")
    try:
        env["value"] = "speculative"
        ...  # work that may fail
        tx.commit()
    except Exception:
        tx.rollback()
        raise

The ``transactional()`` context manager commits on success and rolls back on any
exception, including cancellation and timeout.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

_MISSING = object()


@dataclass(frozen=True)
class _Snapshot:
    """One recorded undo entry: the value a container/attribute had before."""

    owner: Any
    key: Any
    present: bool
    previous: Any


class StateTransaction:
    """An explicit undo log for speculative state mutations.

    Supported owners are mapping-like objects (dicts and compatible mappings),
    list-like sequences (integer indexes), and ordinary objects (attribute
    names). Anything else raises ``TypeError`` at snapshot time so a caller does
    not silently believe a mutation is protected.
    """

    __slots__ = ('_undo', '_state', '_reason')

    def __init__(self) -> None:
        self._undo: list[_Snapshot] = []
        self._state = 'open'
        self._reason: Any = None

    @property
    def state(self) -> str:
        """Return ``open``, ``committed``, or ``rolled_back``."""
        return self._state

    @property
    def pending(self) -> int:
        """Return the number of undo entries still available to roll back."""
        return len(self._undo)

    @property
    def reason(self) -> Any:
        """Return the optional reason passed to ``rollback()``."""
        return self._reason

    def _require_open(self) -> None:
        if self._state != 'open':
            raise RuntimeError(f'transaction is {self._state}')

    @staticmethod
    def _is_mapping(owner: Any) -> bool:
        return hasattr(owner, '__getitem__') and hasattr(owner, '__setitem__') \
            and hasattr(owner, 'keys') and hasattr(owner, '__delitem__')

    @staticmethod
    def _is_sequence(owner: Any) -> bool:
        return isinstance(owner, list)

    def snapshot(self, owner: Any, key: Any) -> 'StateTransaction':
        """Record the current value of ``owner[key]`` or ``owner.key``.

        The method records the value once; later mutations by the caller are
        undone by ``rollback()``. Snapshotting the same location twice records
        two entries, so nested speculative writes unwind in reverse order.
        """
        self._require_open()
        if self._is_mapping(owner):
            present = key in owner
            previous = owner[key] if present else _MISSING
        elif self._is_sequence(owner):
            if not isinstance(key, int):
                raise TypeError('sequence snapshots require an integer index')
            present = 0 <= key < len(owner)
            previous = owner[key] if present else _MISSING
        elif hasattr(owner, '__dict__') or hasattr(owner, '__slots__'):
            if not isinstance(key, str):
                raise TypeError('attribute snapshots require a string name')
            present = hasattr(owner, key)
            previous = getattr(owner, key) if present else _MISSING
        else:
            raise TypeError(
                f'cannot snapshot {type(owner).__name__}: expected mapping, '
                'list, or attribute owner'
            )
        self._undo.append(_Snapshot(owner, key, present, previous))
        return self

    def _restore(self, entry: _Snapshot) -> None:
        owner, key, present, previous = (
            entry.owner, entry.key, entry.present, entry.previous)
        if self._is_mapping(owner):
            if present:
                owner[key] = previous
            elif key in owner:
                del owner[key]
            return
        if self._is_sequence(owner):
            if present:
                if key < len(owner):
                    owner[key] = previous
                else:
                    owner.append(previous)
            elif 0 <= key < len(owner):
                del owner[key]
            return
        if present:
            setattr(owner, key, previous)
        elif hasattr(owner, key):
            delattr(owner, key)

    def commit(self) -> 'StateTransaction':
        """Accept the speculative mutations and discard the undo log."""
        if self._state == 'committed':
            return self
        self._require_open()
        self._undo.clear()
        self._state = 'committed'
        return self

    def rollback(self, reason: Any = None) -> 'StateTransaction':
        """Restore every recorded value in reverse order.

        Idempotent: a second call after a rollback does nothing. Calling
        ``rollback()`` after ``commit()`` is a no-op because the committed undo
        log is already empty and the transaction is final.
        """
        if self._state == 'committed':
            return self
        if self._state == 'rolled_back':
            return self
        while self._undo:
            self._restore(self._undo.pop())
        self._reason = reason
        self._state = 'rolled_back'
        return self


@contextmanager
def transactional() -> Iterator[StateTransaction]:
    """Run a block in a transaction, committing on success and rolling back on
    any exception (including cancellation and timeout)."""
    transaction = StateTransaction()
    try:
        yield transaction
    except BaseException as exc:
        transaction.rollback(reason=exc)
        raise
    else:
        transaction.commit()


# Backward-compatible aliases for earlier private prototype imports.
_StateTransaction = StateTransaction
_transactional = transactional

__all__ = ['StateTransaction', 'transactional']
