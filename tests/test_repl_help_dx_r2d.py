import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
VERSION = '5.44.0'
FROZEN_DIGEST = ('2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d245'
                 '8327d461d')


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def repl_session(lines):
    script = '\n'.join(lines) + '\n'
    return subprocess.run([sys.executable, '-m', 'pealang.cli'],
                          input=script, capture_output=True, text=True,
                          cwd=str(ROOT))


def test_meta_parser_accepts_natural_help_forms():
    from pealang.cli import _repl_meta, _repl_help_text

    for text in ('help', ':help', '?', ':?'):
        assert _repl_meta(text) == ('help', None), text
    for text, expected in (
        ('help variables', ('topic', 'variables')),
        (':help match', ('topic', 'match')),
        ('?match', ('topic', 'match')),
        ('help "match"', ('topic', 'match')),
    ):
        assert _repl_meta(text) == expected, text
    assert _repl_meta(':vars') == ('vars', None)
    assert _repl_meta(':clear') == ('clear', None)

    # Language calls and normal programs must stay in the interpreter.
    for text in ('help()', 'help("match")', 'let x = 5',
                 'print 1 + 2', 'cd help'):
        assert _repl_meta(text) is None, text

    help_text = _repl_help_text()
    for marker in ('help, ?, :help', 'help <topic>', ':vars', ':clear',
                   'pea run FILE.pea', 'pea quickstart'):
        assert marker in help_text, marker
    assert 'available topics:' not in help_text


def test_repl_help_and_expression_echo_end_to_end():
    result = repl_session(['help', '?', 'help variables', 'print 1 + 2',
                           'let x = 5', 'x * 2', 'exit'])
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert 'interactive REPL' in out
    assert 'type help or ? for commands' in out
    assert out.count('PeaLang REPL') == 2
    assert 'Variables & bindings' in out
    assert 'pea> 3' in out
    assert 'pea> 10' in out
    assert 'Error:' not in out and 'Error:' not in result.stderr


def test_topic_and_builtin_help_both_work_in_repl():
    for command in ('help match', '?match', 'help("match")'):
        result = repl_session([command, 'exit'])
        assert result.returncode == 0, result.stderr
        assert 'Pattern matching' in result.stdout, command


def test_short_pe_alias_is_registered():
    pyproject = read('pyproject.toml')
    assert 'pea="pealang.cli:main"' in pyproject
    assert 'pe="pealang.cli:main"' in pyproject
    assert 'pealang="pealang.cli:main"' in pyproject


def test_docs_and_roadmap_describe_r2d():
    roadmap = read('docs/ONE_LANGUAGE_ROADMAP.md')
    assert 'R2d - First-contact help UX (done here)' in roadmap
    assert ('This changes presentation only, not language or public API.'
            in roadmap)
    assert 'docs/REPL_GUIDE.md' in roadmap

    guide = read('docs/REPL_GUIDE.md')
    for marker in ('help <topic>', 'pe --help', 'help()` / `help("topic")`',
                   'Expression statements echo their value',
                   'GA is still `NO-GO`'):
        assert marker in guide, marker

    assert '`pe` is a short alias' in read('README.md')
    assert 'docs/REPL_GUIDE.md' in read('README.md')
    assert 'docs/REPL_GUIDE.md' in read('docs/GETTING_STARTED.md')


def test_clean_install_harness_checks_the_alias():
    source = read('scripts/verify_clean_install.py')
    assert "'Scripts/pe.exe' if os.name == 'nt' else 'bin/pe'" in source
    assert "'pe_alias': check_help(alias_record)" in source


def test_frozen_core_and_release_metadata_unchanged():
    from pealang.core_freeze import verify_core_freeze

    freeze = verify_core_freeze()
    assert freeze['gate'] == 'PASS'
    assert freeze['digest'] == FROZEN_DIGEST
    manifest = json.loads(read('RELEASE_MANIFEST.json'))
    assert manifest['version'] == VERSION
    assert manifest['status'] == 'PASS'
