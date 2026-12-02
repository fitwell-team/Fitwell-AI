"""Makes the catalogue list show every material (not just the first 60). Run from fitwell-v2:  python patch_show_all.py"""
import shutil, sys
p = "fitwell_app.py"
s = open(p, encoding="utf-8").read()
old = "items=clean(df.head(60))"
if "head(60)" not in s:
    sys.exit("Already changed (no head(60) found). Nothing to do.")
if s.count(old) != 1:
    sys.exit("Could not find the line to change - send me your fitwell_app.py.")
shutil.copy(p, "fitwell_app_before_showall.py")
open(p, "w", encoding="utf-8").write(s.replace(old, "items=clean(df.head(2000))"))
print("Done. Backup: fitwell_app_before_showall.py. Restart: python fitwell_app.py")
