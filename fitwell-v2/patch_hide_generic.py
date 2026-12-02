"""Hides the OEKOBAUDAT 'generic dataset' rows from the catalogue list (they stay in the data and in the CO2 matching).
Run from fitwell-v2:  python patch_hide_generic.py
To see them again, open http://127.0.0.1:5000/api/materials?show_generic=1 or delete the line this adds."""
import shutil, sys
p = "fitwell_app.py"
s = open(p, encoding="utf-8").read()
if "show_generic" in s:
    sys.exit("Already patched.")
old = "    df = CAT\n    q, cat = request.args.get"
if s.count(old) != 1:
    sys.exit("Could not find the line to change - send me your fitwell_app.py.")
new = ('    df = CAT\n'
       '    if not request.args.get("show_generic"):   # hide OEKOBAUDAT generic-dataset rows from the browse list\n'
       '        df = df[~df.vendor.fillna("").astype(str).str.lower().str.contains("generic dataset")]\n'
       '    q, cat = request.args.get')
shutil.copy(p, "fitwell_app_before_hide.py")
open(p, "w", encoding="utf-8").write(s.replace(old, new))
print("Done. Backup: fitwell_app_before_hide.py. Restart: python fitwell_app.py")
