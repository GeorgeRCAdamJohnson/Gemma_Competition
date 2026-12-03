"""Compare every file in a submission.zip against the registered policy hashes and adapter hash; print diffs."""
import hashlib, json, sys, zipfile

zp, regp = sys.argv[1], sys.argv[2]
reg = json.load(open(regp, encoding="utf-8"))
with zipfile.ZipFile(zp) as z:
    names = z.namelist()
    got = {n: hashlib.sha256(z.read(n)).hexdigest() for n in names if not n.endswith("/")}
print("files:", len(got))
bad = 0
for rel, h in reg["policy_hashes"].items():
    hits = [n for n in got if n.endswith(rel)]
    ok = bool(hits) and all(got[n] == h for n in hits)
    bad += not ok
    print(f"  {'OK ' if ok else 'BAD'} {rel} {h[:12]} {[got[n][:12] for n in hits]}")
ad = [n for n in got if n.endswith(".safetensors")]
print("adapter:", [(n, got[n][:12], got[n] == reg["adapter_sha256"]) for n in ad])
bad += (not (ad and all(got[n] == reg["adapter_sha256"] for n in ad))) if reg.get("adapter_sha256") else bool(ad)
extra = [n for n in got if not any(n.endswith(r) for r in reg["policy_hashes"]) and n not in ad]
print("other files:", extra)
print("RESULT:", "ALL MATCH" if not bad else f"{bad} MISMATCH")
