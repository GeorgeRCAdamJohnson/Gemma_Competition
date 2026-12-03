import importlib.util, io, contextlib, sys

spec = importlib.util.spec_from_file_location("c", "kaggle_pkg/_check_stack_vnone.py")
m = importlib.util.module_from_spec(spec)
argv, sys.argv = sys.argv, ["x", sys.argv[1]]
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(m)
b = m.bundle_files(argv[1])
for k, v in b.items():
    if k.endswith(".py"):
        print(k, len(v), b"cohort_lora" in v)
