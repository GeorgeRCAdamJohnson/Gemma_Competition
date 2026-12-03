"""Print the facts block and step-1 line of an arm's system.md embedded in a built 31B A/B notebook.
usage: python kaggle_pkg/_show_31b_arm_prompt.py <notebook> <arm>"""
import base64, hashlib, json, re, sys

nb = json.load(open(sys.argv[1], encoding="utf-8"))
arm = sys.argv[2]
code = "".join(nb["cells"][2]["source"])
blocks = re.findall(r'_d = Path\("/kaggle/working/agent_(\w+)"\).*?json\.loads\((".*?")\)\.items\(\)', code, re.S)
for name, lit in blocks:
    files = json.loads(json.loads(lit))
    print(name, sorted(files))
    if name == arm and "prompts/system.md" in files:
        s = base64.b64decode(files["prompts/system.md"]).decode("utf-8")
        print("sha1", hashlib.sha1(s.encode()).hexdigest()[:12], "len", len(s))
        i = s.find("## HOW")
        print(s[i:s.find("## Workflow")])
        print([l for l in s.splitlines() if l.startswith("1. ")])
