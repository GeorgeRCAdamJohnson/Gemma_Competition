import sys
from pathlib import Path

for name in sys.argv[1:]:
    p = Path(name)
    b = p.read_bytes()
    if b.startswith(b"\xef\xbb\xbf"):
        p.write_bytes(b[3:])
        print("stripped", name)
    compile(p.read_text(encoding="utf-8"), name, "exec")
    print("syntax ok", name)
