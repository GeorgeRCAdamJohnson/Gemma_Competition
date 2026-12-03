"""Compile both bok arms with the real adk_submission compiler (same call as kaggle_pkg/tool_lora_runner.py) and print
the compiled agent tree: class, name, model, tools, include_contents. Run with the inspection venv and
PYTHONPATH=harness_src/x."""
import sys
from pathlib import Path
from adk_submission import compile_submission, discover_adapters
from swegemma.cli import _build_cli_model_registry

TOOLS = ("run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch", "get_code_neighbors",
         "search_similar_code", "get_code_subgraph")


def stub(name):
    def f():
        raise RuntimeError("stub")
    f.__name__ = name
    return f


def show(a, depth=0):
    model = getattr(getattr(a, "model", None), "model", getattr(a, "model", None))
    tools = []
    for t in getattr(a, "tools", []) or []:
        tools.append(getattr(t, "__name__", None) or getattr(t, "name", None) or type(t).__name__)
    print("  " * depth + f"{type(a).__name__} {a.name} model={model} include={getattr(a, 'include_contents', '-')} "
          f"tools={tools}" + (f" max_iter={a.max_iterations}" if hasattr(a, "max_iterations") else ""))
    for s in getattr(a, "sub_agents", []) or []:
        show(s, depth + 1)


for arm in sys.argv[1:]:
    p = Path(arm)
    reg = _build_cli_model_registry(p)
    man = discover_adapters(str(p))
    agent = compile_submission(p, {n: stub(n) for n in TOOLS}, reg, adapter_manifest=man)
    print("==", p.name)
    show(agent)
