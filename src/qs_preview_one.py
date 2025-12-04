import re
import pandas as pd
from datetime import datetime
from src.reconcile_wikidata import find_item_by_label

# --- reference settings ---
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
        f"{line}"
        f"|S248|{DATASET_QID}"
        f'|S854|"{REFERENCE_URL}"'
        f"|S813|{RETRIEVED_TIME}"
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
                mapping.append(
                    {"col": header, "role": "qualifier", "qualifier_for": last_prop}
                )
            else:
                mapping.append({"col": header, "role": "ignore"})
        else:
            mapping.append({"col": header, "role": "ignore"})
    return mapping


# --- tiny helpers ---
LANG_MAP = {
    "english": "en",
    "hebrew": "he",
    "arabic": "ar",
    "german": "de",
    "french": "fr",
    "italian": "it",
    "spanish": "es",
    "russian": "ru",
}


def guess_lang_code(s):
    if not s:
        return None
    key = str(s).strip().lower()
    return LANG_MAP.get(key)


LANG_QID_MAP = {
    "en": "Q1860",  # English
    "he": "Q9288",  # Hebrew
    "ar": "Q13955",  # Arabic
    "de": "Q188",  # German
    "fr": "Q150",  # French
    "it": "Q652",  # Italian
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

def looks_like_qid(s: str) -> bool:
    if not s:
        return False
    s = str(s).strip()
    return s.startswith("Q") and s[1:].isdigit()


def looks_like_qid(s: str) -> bool:
    if not s:
        return False
    s = str(s).strip()
    return s.startswith("Q") and s[1:].isdigit()

def escape_qs_string(s):
    return str(s).replace('"', '\\"')

# --- build QS preview for one row ---
def build_qs_for_row(row, mapping):
    lines = []
    lines.append("CREATE")
    lines.append("LAST|P31|Q13442814")  # default to scholarly article for now

    # --- collect language code from P407 (if given) ---
    lang_val = None
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P407":
            lang_val = row.get(m["col"])
            break
    lang_code = guess_lang_code(lang_val) or "en"  # e.g. "he", "en", ...

    # --- get title value from P1476 to use as label ---
    title_val = None
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P1476":
            title_val = row.get(m["col"])
            break

    # --- find the column that is the qualifier for P179 (Series Editors) ---
    series_editors_col = None
    for m in mapping:
        if m.get("role") == "qualifier" and m.get("qualifier_for") == "P179":
            series_editors_col = m["col"]
            break

    if title_val and str(title_val).strip():
        title = escape_qs_string(str(title_val).strip())

        # LABEL: Lxx|"Title..."
        lines.append(f'LAST|L{lang_code}|"{title}"')

        # DESCRIPTION: a simple generic one, in the same language when possible
        desc_texts = {
            "he": "פרסום ביבליוגרפי הקשור לפרויקט עמק תמנע",
            "en": "Scholarly work related to the Timna Valley project",
        }
        desc_lang = lang_code if lang_code in desc_texts else "en"
        desc = escape_qs_string(desc_texts[desc_lang])
        lines.append(f'LAST|D{desc_lang}|"{desc}"')
    
    # --- collect qualifiers for specific base properties ---
    qualifiers = {}  # e.g. {"P31": [(qprop, qvalue_str), ...], "P179": [...]}

    for m in mapping:
        if m["role"] != "qualifier":
            continue

        base_prop = m.get("qualifier_for")
        col = m["col"]
        raw_val = row.get(col)

        if raw_val is None or pd.isna(raw_val) or str(raw_val).strip() == "":
            continue

        text = str(raw_val).strip()
        qprop = None
        qvalue = None

        # 1) Type descriptive → qualifier on P31, property P3831 (object has role)
        if base_prop == "P31" and "Type descriptive" in col:
            # for now we only create this if the cell contains a QID
            # (e.g. Q12345 = "conference paper" item)
            if looks_like_qid(text):
                qprop = "P3831"
                qvalue = text

        # 2) Topic Secondary → qualifier on P921, property P1269 (facet of)
        elif base_prop == "P921" and "Topic Secondary" in col:
            if looks_like_qid(text):
                qprop = "P1269"
                qvalue = text

        # 3) Series Editors → qualifier on P179, property P2093 (name string)
        elif base_prop == "P179" and "Series Editors" in col:
            # here we WANT strings
            qprop = "P2093"
            qvalue = f'"{escape_qs_string(text)}"'

        # 4) Publisher/University Location → qualifier on P4101, property P159
        elif base_prop == "P4101" and "Publisher/University Location" in col:
            if looks_like_qid(text):
                qprop = "P159"
                qvalue = text

        if qprop and qvalue:
            qualifiers.setdefault(base_prop, []).append((qprop, qvalue))

    for m in mapping:
        col = m["col"]
        role = m["role"]
        if role != "statement":
            continue
        prop = m["property"]
        val = row.get(col)
        if val is None or pd.isna(val) or str(val).strip() == "":
            continue

        # --- SERIES (P179) WITH SERIES EDITORS AS QUALIFIERS ---
        if prop == "P179":
            text = str(val).strip()
            # we only create a statement if the cell looks like a QID (e.g. Q12345)
            if not looks_like_qid(text):
                continue

            line = f"LAST|P179|{text}"

            # if we have a Series Editors column, add each editor as P2093 qualifier
            if series_editors_col is not None:
                se_val = row.get(series_editors_col)
                if se_val is not None and not pd.isna(se_val) and str(se_val).strip() != "":
                    for editor in split_authors(se_val):
                        editor_esc = escape_qs_string(editor)
                        line += f'|P2093|"{editor_esc}"'

            lines.append(line)
            continue  # P179 handled, go to next mapping

    # --- main statements from mapping ---
    for m in mapping:
        col = m["col"]
        role = m["role"]
        if role != "statement":
            continue
        prop = m["property"]
        val = row.get(col)
        if val is None or pd.isna(val) or str(val).strip() == "":
            continue

        line = None  # we'll fill this per property

        if prop == "P1476":  # title (monolingual)
            title_val = escape_qs_string(val)
            line = f'LAST|P1476|{lang_code}:"{title_val}"'

        elif prop == "P577":  # publication date
            t = parse_date_to_qs(val)
            if t:
                line = f"LAST|P577|{t}"

        elif prop == "P2093":  # author name string
            # NOTE: qualifiers do not apply to P2093; we keep this as before
            for a in split_authors(val):
                a_esc = escape_qs_string(a)
                lines.append(f'LAST|P2093|"{a_esc}"')
            continue  # skip the general line handling

        elif prop in {"P356","P212","P957","P236","P243","P888"}:  # identifiers
            line = f'LAST|{prop}|"{escape_qs_string(val)}"'

        elif prop in {"P304","P433","P478"}:  # pages / issue / volume
            line = f'LAST|{prop}|"{escape_qs_string(val)}"'

        elif prop == "P854":  # reference URL as statement (rare; you may remove this altogether)
            line = f'LAST|P854|"{escape_qs_string(val)}"'

        # NEW: series (P179) – only if the cell contains a QID
        elif prop == "P179":
            text = str(val).strip()
            if looks_like_qid(text):
                line = f"LAST|P179|{text}"

        # NEW: thesis submitted to (P4101) – only if value is QID
        elif prop == "P4101":
            text = str(val).strip()
            if looks_like_qid(text):
                line = f"LAST|P4101|{text}"

        # NEW: main subject (P921) – only if value is QID
        elif prop == "P921":
            text = str(val).strip()
            if looks_like_qid(text):
                line = f"LAST|P921|{text}"

        # you may have other props; keep them as before...

        # now, if we built a line, attach qualifiers for this property (if any)
        if line:
            if prop in qualifiers:
                for qprop, qval in qualifiers[prop]:
                    line += f'|{qprop}|{qval}'
            lines.append(line)


    # --- add "published in" (P1433) by label if present ---
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P1433":
            raw = row.get(m["col"])
            if raw and str(raw).strip():
                text = str(raw).strip()
                qid = find_item_by_label(text, lang_code)
                if not qid and lang_code != "en":
                    qid = find_item_by_label(text, "en")
                if qid:
                    lines.append(f"LAST|P1433|{qid}")
            break

    # --- add "publisher" (P123) by label if present ---
    for m in mapping:
        if m["role"] == "statement" and m.get("property") == "P123":
            raw = row.get(m["col"])
            if raw and str(raw).strip():
                text = str(raw).strip()
                qid = find_item_by_label(text, lang_code)
                if not qid and lang_code != "en":
                    qid = find_item_by_label(text, "en")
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

    # pick the FIRST real data row for preview
    if len(df) < 2:
        raise SystemExit("No data rows found (remember your second row is the mapping).")

    row = df.iloc[1].to_dict()
    qs_lines = build_qs_for_row(row, mapping)

    print("\nQuickStatements preview for the first data row:\n")
    for ln in qs_lines:
        print(ln)

    with open("data/preview_one.qs", "w", encoding="utf-8") as f:
        f.write("\n".join(qs_lines) + "\n")

    print("\nSaved to data/preview_one.qs")


if __name__ == "__main__":
    main()
