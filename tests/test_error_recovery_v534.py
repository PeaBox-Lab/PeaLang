"""v5.34.0 transactional state rollback prototype tests.

These tests exercise the private ``_StateTransaction`` undo log and
``_transactional`` context manager. They do not create release evidence and do
not change the public API snapshot.
"""
from __future__ import annotations

import asyncio

import pytest

from pealang.error_recovery import _StateTransaction, _transactional
from pealang.rc_stabilization import public_api_snapshot


def test_mapping_snapshot_rolls_back_existing_value():
    env = {'x': 1}
    tx = _StateTransaction().snapshot(env, 'x')
    env['x'] = 99
    assert env['x'] == 99
    tx.rollback()
    assert env == {'x': 1}
    assert tx.state == 'rolled_back'
    assert tx.pending == 0


def test_rollback_removes_mapping_entry_created_after_snapshot():
    env = {}
    tx = _StateTransaction().snapshot(env, 'added')
    env['added'] = 'speculative'
    tx.rollback()
    assert 'added' not in env


def test_commit_keeps_mutations_and_drops_undo_log():
    env = {'x': 1}
    tx = _StateTransaction().snapshot(env, 'x')
    env['x'] = 2
    tx.commit()
    assert env == {'x': 2}
    assert tx.pending == 0
    assert tx.state == 'committed'
    tx.rollback()
    assert env == {'x': 2}


def test_list_snapshot_restores_item_and_removes_appended_item():
    items = ['a', 'b']
    tx = _StateTransaction().snapshot(items, 0)
    items[0] = 'changed'
    tx.rollback()
    assert items == ['a', 'b']

    tx2 = _StateTransaction().snapshot(items, 2)
    items.append('extra')
    tx2.rollback()
    assert items == ['a', 'b']


def test_attribute_snapshot_restores_value_and_removes_new_attribute():
    class Target:
        value = 1

    target = Target()
    tx = _StateTransaction().snapshot(target, 'value')
    target.value = 2
    tx.rollback()
    assert target.value == 1

    tx2 = _StateTransaction().snapshot(target, 'fresh')
    target.fresh = 'speculative'
    tx2.rollback()
    assert not hasattr(target, 'fresh')


def test_rollback_on_explicit_failure():
    env = {'value': 'committed'}
    tx = _StateTransaction().snapshot(env, 'value')
    try:
        env['value'] = 'speculative'
        raise ValueError('boom')
    except ValueError:
        tx.rollback(reason='boom')
    assert env['value'] == 'committed'
    assert tx.reason == 'boom'


def test_rollback_on_cancellation():
    env = {'value': 'committed'}
    tx = _StateTransaction().snapshot(env, 'value')
    with pytest.raises(asyncio.CancelledError):
        env['value'] = 'speculative'
        raise asyncio.CancelledError('task cancelled')
    tx.rollback()
    assert env['value'] == 'committed'


def test_rollback_on_timeout():
    env = {'value': 'committed'}
    tx = _StateTransaction().snapshot(env, 'value')
    with pytest.raises(TimeoutError):
        env['value'] = 'speculative'
        raise TimeoutError('deadline exceeded')
    tx.rollback()
    assert env['value'] == 'committed'


def test_failed_speculative_race_rolls_back_only_loser():
    shared = {'winner': None}
    winner = _StateTransaction().snapshot(shared, 'winner')
    shared['winner'] = 'alpha'
    winner.commit()
    loser = _StateTransaction().snapshot(shared, 'winner')
    shared['winner'] = 'beta'
    loser.rollback()
    assert shared['winner'] == 'alpha'


def test_nested_transactions_unwind_in_reverse_order():
    env = {'x': 0}
    outer = _StateTransaction().snapshot(env, 'x')
    env['x'] = 1
    inner = _StateTransaction().snapshot(env, 'x')
    env['x'] = 2
    inner.rollback()
    assert env['x'] == 1
    outer.rollback()
    assert env['x'] == 0


def test_rollback_is_idempotent():
    env = {'x': 1}
    tx = _StateTransaction().snapshot(env, 'x')
    env['x'] = 2
    tx.rollback()
    tx.rollback()
    assert env['x'] == 1
    assert tx.pending == 0


def test_snapshot_after_final_state_raises():
    tx = _StateTransaction()
    tx.commit()
    with pytest.raises(RuntimeError):
        tx.snapshot({}, 'x')


def test_transactional_context_manager_commits_on_success():
    env = {'x': 1}
    with _transactional() as tx:
        tx.snapshot(env, 'x')
        env['x'] = 2
    assert env['x'] == 2
    assert tx.state == 'committed'


def test_transactional_context_manager_rolls_back_on_error():
    env = {'x': 1}
    with pytest.raises(RuntimeError):
        with _transactional() as tx:
            tx.snapshot(env, 'x')
            env['x'] = 2
            raise RuntimeError('fail')
    assert env['x'] == 1
    assert tx.state == 'rolled_back'


def test_transactional_context_manager_rolls_back_on_cancellation():
    env = {'x': 1}
    with pytest.raises(asyncio.CancelledError):
        with _transactional() as tx:
            tx.snapshot(env, 'x')
            env['x'] = 2
            raise asyncio.CancelledError()
    assert env['x'] == 1
    assert tx.state == 'rolled_back'


def test_unsupported_owner_is_rejected():
    with pytest.raises(TypeError):
        _StateTransaction().snapshot(object(), 'x')


def test_public_api_is_exported():
    from pealang.error_recovery import StateTransaction, transactional

    env = {'x': 1}
    with transactional() as tx:
        tx.snapshot(env, 'x')
        env['x'] = 2
    assert env['x'] == 2
    assert tx.state == 'committed'

    snapshot = public_api_snapshot(__import__('pealang').__path__[0])
    names = {symbol['name'] for symbol in snapshot['symbols']}
    assert 'StateTransaction' in names
    assert 'transactional' in names
