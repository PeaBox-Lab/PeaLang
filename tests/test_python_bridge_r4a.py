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
