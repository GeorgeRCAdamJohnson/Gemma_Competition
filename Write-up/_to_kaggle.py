"""Convert Write-up/WRITEUP.md into a paste-ready Kaggle writeup (Write-up/WRITEUP_KAGGLE.md).

Same conventions as our Kaggle comments (Outputs/AMBROSM_REPLY.md): each paragraph and list item on one line (no hard
wraps), section headings as bold lines, plain pipe tables, a blank line between blocks. Images become placeholder
lines naming the PNG to upload at that spot. Run: python Write-up/_to_kaggle.py  (also copies to the clipboard)."""
import re
import subprocess
from pathlib import Path

W = Path(__file__).resolve().parent
src = (W / "WRITEUP.md").read_text(encoding="utf-8")
src = src[src.index("## Summary"):]          # title goes in Kaggle's title field; drop the provenance note

HEAD = ("**Code:** our best private-scoring agent (31B, 0.18 private and public, version 2) is public at "
        "https://www.kaggle.com/code/comfyops/gemma-sibling-conform-31b-a3-hard")

blocks, cur = [], []
for line in src.splitlines():
    if line.strip() == "":
        if cur:
            blocks.append(cur); cur = []
    else:
        cur.append(line.rstrip())
if cur:
    blocks.append(cur)

LIST = re.compile(r"^(\s*)([-*]|\d+\.)\s+")
out = [HEAD]
for b in blocks:
    first = b[0]
    if first.startswith("#"):
        out.append("**" + first.lstrip("#").strip() + "**")
        rest = b[1:]
        if not rest:
            continue
        b, first = rest, rest[0]
    if first.startswith("|"):
        out.append("\n".join(l.strip() for l in b))
        continue
    if all(l.startswith("![") for l in b):
        for l in b:
            m = re.match(r"!\[(.*?)\]\((.*?)\)", l)
            out.append(f"**[Figure: {m.group(1)}. Upload {m.group(2)} here.]**")
        continue
    if LIST.match(first):
        items = []
        for l in b:
            if LIST.match(l):
                items.append(l.rstrip())
            else:                                      # continuation of the previous item
                items[-1] += " " + l.strip()
        out.append("\n".join(items))
        continue
    out.append(" ".join(l.strip() for l in b))         # plain paragraph: unwrap

text = "\n\n".join(out) + "\n"
(W / "WRITEUP_KAGGLE.md").write_text(text, encoding="utf-8")
subprocess.run(["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"],
               input=text.replace("\n", "\r\n"), text=True, encoding="utf-8")
print(f"{len(text.split())} words, {len(out)} blocks -> {W / 'WRITEUP_KAGGLE.md'} (on clipboard)")
