"""Unpack every wheel in a directory into this interpreter's site-packages (test helper; no pip needed)."""
import glob, site, sys, zipfile
target = site.getsitepackages()[0]
for w in glob.glob(sys.argv[1] + "/*.whl"):
    zipfile.ZipFile(w).extractall(target)
    print("unpacked", w.rsplit("/", 1)[-1])
