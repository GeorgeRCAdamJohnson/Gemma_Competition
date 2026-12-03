"""Print the setup lines of the 31B ca5 kernel that matter for a search-rule test (short output)."""
import json, re

nb = json.load(open("kaggle_pkg/push_129_off31/ca5-31b-full129.ipynb", encoding="utf-8"))
for i, c in enumerate(nb["cells"][:4]):
    src = "".join(c["source"])
    for line in src.splitlines():
        if len(line) > 400:
            continue
        if re.search(r"pip install|__version__|--sandbox|TMPDIR|tempfile|max.model.len|gpu.memory|max.num.seqs|enable.lora|"
                     r"tensor_parallel|AGENT =|TASKS =|SNAPS =|whl", line):
            print(i, line.strip()[:200])
