import re
import pandas as pd
from datetime import datetime
from src.reconcile_wikidata import find_item_by_label

# --- reference settings (PLACEHOLDERS, you will change later) ---
DATASET_QID = "Q136825349"
REFERENCE_URL = "https://docs.google.com/spreadsheets/d/1LdkckCPEy4QGWn1vItIWZ48Uxggrmj0_S5Nx5A8aBtU/edit?usp=sharing"

# compute today's date for S813 (retrieved)
_today = datetime.utcnow().strftime("%Y-%m-%d")
RETRIEVED_TIME = f"+{_today}T00:00:00Z/11"

def add_reference(line: str) -> str:
    """
    Take a QuickStatements line like 'LAST|P1476|en:"Title"' and
    add a standard reference chunk.
    """
    return (
        f'{line}'
        f'|S248|{DATASET_QID}'
        f'|S854|"{REFERENCE_URL}"'
        f'|S813|{RETRIEVED_TIME}'
    )

# --- reuse the same mapping logic ---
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

# --- tiny helpers ---
LANG_MAP = {
    "english": "en", "hebrew": "he", "arabic": "ar", "german": "de",
    "french": "fr", "italian": "it", "spanish": "es", "russian": "ru"
}

def guess_lang_code(s):
    if not s: return None
    key = str(s).strip().lower()
    return LANG_MAP.get(key)

LANG_QID_MAP = {
    "en": "Q1860",  # English
    "he": "Q9288",  # Hebrew
    "ar": "Q13955", # Arabic
    "de": "Q188",   # German
    "fr": "Q150",   # French
    "it": "Q652",   # Italian
    "es": "Q1321",  # Spanish
    "ru": "Q7737",  # Russian
}

def parse_date_to_qs(s):
    """Return QuickStatements time value with precision:
       - full date -> /11
       - year-month -> /10
       - year only -> /9
    """
    if not s or str(s).strip() == "":
        return None
    t = str(s).strip()
    # Try full date like "03 March 1957" or "1957-03-03"
    for fmt, prec in [("%d %B %Y", 11), ("%Y-%m-%d", 11), ("%Y/%m/%d", 11)]:
        try:
            dt = datetime.strptime(t, fmt)
            return f"+{dt.strftime('%Y-%m-%d')}T00:00:00Z/{prec}"
        except ValueError:
            pass
    # Try year-month
    m = re.match(r"^(\d{4})[-/](\d{1,2})$", t)
    if m:
        y, mm = m.groups()
        mm = f"{int(mm):02d}"
        return f"+{y}-{mm}-00T00:00:00Z/10"
    # Year only
    m = re.match(r"^(\d{4})$", t)
    if m:
        y = m.group(1)
        return f"+{y}-00-00T00:00:00Z/9"
    # If nothing matched, skip
    return None

def split_authors(s):
    """Split authors on common separators: ; | newline."""
    if not s:
        return []
    parts = re.split(r"[;|\n\r]+", str(s))
    return [p.strip() for p in parts if p.strip()]

def escape_qs_string(s):
    return str(s).replace('"', '\\"')

# --- build a minimal QS preview for one row (strings/IDs only) ---
def build_qs_for_row(row, mapping):
    lines = []
    lines.append("CREATE")
    lines.append("LAST|P31|Q13442814")  # default to scholarly article for preview; we’ll refine later

    # collect language if provided
    lang_val = None
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P407":
            lang_val = row.get(m["col"])
            break
    lang_code = guess_lang_code(lang_val) or "en"  # fallback to en for preview

    for m in mapping:
        col = m["col"]
        role = m["role"]
        if role != "statement":
            continue
        prop = m["property"]
        val = row.get(col)

        # treat empty, NaN, or blank strings as "no value" → skip
        if val is None or pd.isna(val) or str(val).strip() == "":
            continue

        if prop == "P1476":  # title (monolingual)
            title = escape_qs_string(val)
            lines.append(f'LAST|P1476|{lang_code}:"{title}"')
        elif prop == "P577":  # publication date
            t = parse_date_to_qs(val)
            if t:
                lines.append(f"LAST|P577|{t}")
        elif prop == "P407":  # language
            lang_code2 = guess_lang_code(val)
            if lang_code2:
                lang_qid = LANG_QID_MAP.get(lang_code2)
                if lang_qid:
                    lines.append(f"LAST|P407|{lang_qid}")
        elif prop == "P2093":  # author name string
            for a in split_authors(val):
                a = escape_qs_string(a)
                lines.append(f'LAST|P2093|"{a}"')
        elif prop == "P585":  # date (for newspaper/online entries)
            t = parse_date_to_qs(val)
            if t:
                lines.append(f"LAST|P585|{t}")
        elif prop == "P9047":  # Sites (TVDB) external ID
            lines.append(f'LAST|P9047|"{escape_qs_string(val)}"')
        elif prop in {"P356","P212","P957","P236","P243","P888"}:  # identifiers (DOI/ISBN/ISSN/OCLC/JSTOR)
            lines.append(f'LAST|{prop}|"{escape_qs_string(val)}"')
        elif prop in {"P304","P433","P478"}:  # pages / issue / volume (stringy)
            lines.append(f'LAST|{prop}|"{escape_qs_string(val)}"')
        elif prop in {"P854"}:  # reference URL (for preview treat as URL claim; later we’ll add proper references)
            lines.append(f'LAST|P854|"{escape_qs_string(val)}"')
        elif prop == "P953":  # full work available at (if your sheet ever uses it)
            lines.append(f'LAST|P953|"{escape_qs_string(val)}"')
        # NOTE: props that require linking to other items (e.g., P1433 published in, P123 publisher)
        # will be added after reconciliation; we skip them in this minimal preview

    # Try to add "published in" (P1433) and "publisher" (P123) by label if present
    # 1) P1433 (Journal/Book Title)
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P1433":
            raw = row.get(m["col"])
            if raw and str(raw).strip():
                qid = find_item_by_label(str(raw).strip(), lang_code)
                if not qid and lang_code != "en":
                    qid = find_item_by_label(str(raw).strip(), "en")
                if qid:
                    lines.append(f"LAST|P1433|{qid}")
            break

    # 2) P123 (Publisher)
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P123":
            raw = row.get(m["col"])
            if raw and str(raw).strip():
                qid = find_item_by_label(str(raw).strip(), lang_code)
                if not qid and lang_code != "en":
                    qid = find_item_by_label(str(raw).strip(), "en")
                if qid:
                    lines.append(f"LAST|P123|{qid}")
            break

    # add the reference **only** to the P31 (instance of) line
    ref_lines = []
    for ln in lines:
        # we want reference only on the instance-of statement
        if ln.startswith("LAST|P31|"):
            ref_lines.append(add_reference(ln))
        else:
            ref_lines.append(ln)

    return ref_lines


def main():
    df = pd.read_csv("data/sample_biblio.csv")
    headers = df.columns.tolist()
    second_row = df.iloc[0].tolist()
    mapping = parse_mapping_from_second_row(headers, second_row)

    # take only the first 5 data rows (you can change 5 → any number later)
    data_rows = df.iloc[1:6].to_dict(orient="records")

    all_lines = []

    for idx, row in enumerate(data_rows, start=1):
        qs_lines = build_qs_for_row(row, mapping)
        if not qs_lines:
            continue
        # comment to show which spreadsheet row this came from
        all_lines.append(f"# --- Item from data row {idx} ---")
        all_lines.extend(qs_lines)

    out_path = "data/preview_5.qs"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(all_lines) + "\n")

    print(f"Wrote {len(all_lines)} lines for {len(data_rows)} rows to {out_path}")


if __name__ == "__main__":
    main()
