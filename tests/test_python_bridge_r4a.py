"""R4a: minimal Python interop bridge."""
from pealang.compiler import compile_source_to_bytecode
from pealang.vm import VirtualMachine


def _run(src):
    out = []
    result = VirtualMachine(out.append).run(compile_source_to_bytecode(src))
    return out, result


def test_pyimport_module_attr_and_call():
    out, _ = _run("""
let m = pyimport("math")
print m.sqrt(9)
print m.pi > 3
""")
    assert out == [3.0, True]


def test_pyimport_builtin_function():
    out, _ = _run("""
let js = pyimport("json")
print js.dumps({"a": 1})
""")
    # json.dumps returns string
    assert out[0] == '{"a": 1}'


def test_python_exception_maps_to_pealang_error():
    out, _ = _run("""
let m = pyimport("json")
try { m.loads("bad") } catch e { print e["kind"] }
""")
    assert out == ['Exception']


def test_pyimport_stdlib_roundtrip_and_iter():
    out, _ = _run("""
let b = pyimport("builtins")
let total = 0
for x in b.range(4) { total = total + x }
print total
let p = pyimport("os.path")
print p.basename("/a/b/c.txt")
""")
    assert out == [6, 'c.txt']


def test_pyimport_works_in_interpreter():
    from pealang.interpreter import Interpreter
    from pealang.parser import parse_source
    out = []
    i = Interpreter(output=out.append)
    i.run(parse_source('let m = pyimport("math")\nprint m.sqrt(9)\n'))
    assert float(out[0]) == 3.0
