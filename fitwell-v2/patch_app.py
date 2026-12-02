"""Adds CC0 loading to fitwell_app.py in place (makes a backup first). Run from fitwell-v2:  python patch_app.py"""
import shutil, sys
p = "fitwell_app.py"
s = open(p, encoding="utf-8").read()
if "cc0_materials" in s:
    sys.exit("Already patched - fitwell_app.py already loads cc0_materials.xlsx.")
a = '''        df = pd.concat([df, g], ignore_index=True)
    for c in COLS:'''
b = '''        df = pd.concat([df, g], ignore_index=True)
    f0 = DATA / "cc0_materials.xlsx"          # CC0 reference textures (ambientCG)
    if f0.exists():
        g0 = pd.read_excel(f0, sheet_name="materials").rename(columns={v: k for k, v in COLS.items()})
        df = pd.concat([df, g0[g0["name"].notna()]], ignore_index=True)
    for c in COLS:'''
a2 = 'DATA / "generic_materials.xlsx") if p.exists()]'
if s.count(a) != 1 or s.count(a2) != 1:
    sys.exit("Could not find the lines to change - send me your fitwell_app.py.")
shutil.copy(p, "fitwell_app_before_cc0.py")
s = s.replace(a, b).replace(a2, 'DATA / "generic_materials.xlsx", DATA / "cc0_materials.xlsx") if p.exists()]')
open(p, "w", encoding="utf-8").write(s)
print("Patched. Backup saved as fitwell_app_before_cc0.py. Now restart: python fitwell_app.py")
