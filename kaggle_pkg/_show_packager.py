import json, re, sys

nb = json.load(open(sys.argv[1], encoding="utf-8"))
c = "".join(nb["cells"][1]["source"])
c = re.sub(r'FILES = json\.loads\(".*?"\)\n', "FILES = <...>\n", c, flags=re.S)
print(c[:4000])
