import hashlib, importlib.util, io, contextlib, sys

spec = importlib.util.spec_from_file_location("c", "kaggle_pkg/_check_stack_vnone.py")
m = importlib.util.module_from_spec(spec)
argv, sys.argv = sys.argv, ["x", "Outputs/e4b-stack-vnone-r10-package"]
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(m)
for pkg in argv[1:]:
    f = m.bundle_files(pkg)
    h = lambda n: hashlib.sha256(f[n]).hexdigest()[:12]
    print(pkg)
    print("  runner has control_no_lora:", b"control_no_lora" in f["support/kaggle_pkg/tool_lora_runner.py"])
    for arm in ("C_control", "G_startup_lora"):
        p = f"arms/{arm}/sub_agents/"
        print(f"  {arm}: fixer.yaml adapter line {b'adapter: repair_decisions_v1' in f[p + 'fixer.yaml']} | fixer.md {h(p + 'prompts/fixer.md')}"
              f" | check.py {h(f'arms/{arm}/skills/submit-gate/scripts/check.py')}")
