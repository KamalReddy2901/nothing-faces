#!/usr/bin/env python3
"""Validates each generated watchface.xml against the official WFF XSD (version given as argv[1])."""
import glob, os, sys
import xmlschema
xsd_root = sys.argv[1]
schema = xmlschema.XMLSchema11(os.path.join(xsd_root, "watchface.xsd"))
ok = True
for f in sorted(glob.glob("faces/*/src/main/res/raw/watchface.xml")):
    errs = list(schema.iter_errors(f))
    print(("OK   " if not errs else "FAIL ") + f)
    for e in errs[:5]:
        ok = False
        print("   ", e.reason, "at", e.path)
sys.exit(0 if ok else 1)
