"""Adds a 'material' column to your vendor catalogue (guessed from Notes/Product/Category)
and joins the properties from data/material_properties.xlsx.
Reads data/vendor_catalogue.xlsx, writes data/vendor_catalogue_enriched.xlsx (original untouched)."""
import pandas as pd

SRC, PROPS, OUT = "data/vendor_catalogue.xlsx", "data/material_properties.xlsx", "data/vendor_catalogue_enriched.xlsx"

sheets = pd.read_excel(SRC, sheet_name=None)
cat = pd.concat(sheets.values(), ignore_index=True)

def guess(row):
    text = " ".join(str(row.get(c, "")) for c in ("Product", "Notes", "Category", "Collection")).lower()
    rules = [("wallcovering", ["wallcovering", "wallpaper", "papyrus", "raffia", "raphia"]),
             ("leather", ["leather", "cuir"]), ("marble", ["marble", "marbre"]),
             ("lacquer", ["lacquer", "laque"]), ("paint", ["paint", "peinture"]),
             ("wood", ["wood", "oak", "walnut", "veneer", "bois"]),
             ("metal", ["metal", "brass", "steel", "bronze", "aluminium"]),
             ("fabric", ["fabric", "upholstery", "curtain", "textile"])]
    for mat, words in rules:
        if any(w in text for w in words): return mat
    return ""

if "material" not in cat.columns or cat["material"].isna().all():
    cat["material"] = cat.apply(guess, axis=1)
cat["material"] = cat["material"].fillna("").astype(str).str.strip().str.lower()

props = pd.read_excel(PROPS, sheet_name="material_properties").drop(columns=["search_terms", "notes"], errors="ignore")
props["material"] = props["material"].astype(str).str.strip().str.lower()
out = cat.merge(props, on="material", how="left")
out.to_excel(OUT, index=False)

print("Rows:", len(out))
print("Materials guessed:\n", out["material"].replace("", "(none)").value_counts().to_string())
print("Rows with no density yet:", int(out["density_kg_m3"].isna().sum()), "(fill the yellow cells in material_properties.xlsx)")
print("Wrote", OUT)
