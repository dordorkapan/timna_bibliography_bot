import pandas as pd

def parse_mapping_from_second_row(headers, second_row):
    mapping = []
    last_prop = None
    for header, key in zip(headers, second_row):
        k = (str(key) if key is not None else "").strip()
        if k.startswith("Property:P"):
            prop = k.split(":", 1)[1].strip()
            mapping.append({"col": header, "role": "statement", "property": prop})
            last_prop = prop
        elif k.lower().startswith("wikidata qualifier"):
            if last_prop:
                mapping.append({"col": header, "role": "qualifier", "qualifier_for": last_prop})
            else:
                mapping.append({"col": header, "role": "ignore"})
        else:
            mapping.append({"col": header, "role": "ignore"})
    return mapping

# --- run ---
df = pd.read_csv("data/sample_biblio.csv")
headers = df.columns.tolist()
second_row = df.iloc[0].tolist()    # your mapping row
mapping = parse_mapping_from_second_row(headers, second_row)

print("Derived mapping (first 10 shown):")
for m in mapping[:10]:
    print(m)

# build simple payloads for the remaining data rows
data_rows = df.iloc[1:].to_dict(orient="records")
payloads = []
for row in data_rows:
    statements = {}
    qualifiers = {}
    for m in mapping:
        col = m["col"]; val = row.get(col, "")
        if pd.isna(val) or str(val).strip() == "": 
            continue
        if m["role"] == "statement":
            statements.setdefault(m["property"], []).append(str(val).strip())
        elif m["role"] == "qualifier":
            qualifiers.setdefault(m["qualifier_for"], []).append({col: str(val).strip()})
    payloads.append({"statements": statements, "qualifiers": qualifiers})

print(f"\nOK. Built {len(payloads)} rows.")
