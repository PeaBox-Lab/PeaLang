"""Private v5.34.0 transactional state rollback prototype.

This module is private: every top-level name that callers can import is
underscore-prefixed, so the module adds no symbols to the public API snapshot,
frozen core surfaces, or analysis namespaces. It continues the R3b error-handling
arc after the structured-error, throw, resource-scope, and append prototypes by
giving speculative execution a small undo log.

Callers explicitly snapshot the state they intend to mutate. ``rollback()``
restores the recorded state in reverse order, ``commit()`` drops the undo log,
and both operations are idempotent. The primitive is exception-agnostic, so the
same path covers explicit failure, cancellation, timeouts, and a lost
speculative race.

It does not intercept arbitrary Python objects automatically, produce a native
binary, or complete R3b. No evidence, approval, or GA claim is created here.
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


class _StateTransaction:
    """A private undo log for speculative state mutations.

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

    def snapshot(self, owner: Any, key: Any) -> '_StateTransaction':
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

    def commit(self) -> '_StateTransaction':
        """Accept the speculative mutations and discard the undo log."""
        if self._state == 'committed':
            return self
        self._require_open()
        self._undo.clear()
        self._state = 'committed'
        return self

    def rollback(self, reason: Any = None) -> '_StateTransaction':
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
def _transactional() -> Iterator[_StateTransaction]:
    """Run a block in a transaction, committing on success and rolling back on
    any exception (including cancellation and timeout)."""
    transaction = _StateTransaction()
    try:
        yield transaction
    except BaseException as exc:
        transaction.rollback(reason=exc)
        raise
    else:
        transaction.commit()
