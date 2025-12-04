# Wikidata QuickStatements Bibliography Automatisation Pipeline

This repository contains scripts and configuration for turning bibliographic spreadsheets into fully structured Wikidata items via QuickStatements.

The goal of the project is:
- To map each column in our bibliography spreadsheet to the correct Wikidata property.
- To automatically generate complete QuickStatements batches from those rows.
- To ensure every created Wikidata item is consistent, well-structured, and fully referenced back to the original spreadsheet row.

> Note: This project currently uses QuickStatements output only. The next step will be to use API.

---

## Overview

We start from a spreadsheet (e.g. Google Sheets) containing bibliographic records.  
The pipeline:

1. **Reads the spreadsheet export** (CSV).
2. **Filters relevant rows** (for example, only rows that are ready for upload).
3. **Maps columns to Wikidata properties** using a configurable data model.
4. **Builds a Python object** for each potential Wikidata item.
5. **Generates QuickStatements** for:
   - `P31` – instance of (what type of item it is),
   - `P1476` – title,
   - authors via `P2093` (name strings),
   - topics and other bibliographic metadata,
   - a *single* complete reference pointing back to the exact spreadsheet row.
6. **Outputs a .txt file** ready to paste/upload into QuickStatements.

---

## Data Model

The data model is defined by mapping each spreadsheet column to:

- A **Wikidata property** (e.g. `P31`, `P1476`, `P2093`, etc.).
- A **role** (`statement`, `qualifier`, etc.).
- Optional **special handling** (e.g. splitting multiple authors).

Examples of mappings (simplified):

- **Type of item**
  - Column: `type`
  - Property: `P31` (instance of)
- **Title**
  - Column: `title`
  - Property: `P1476` (title)
- **Authors (as strings)**
  - Column: `authors`
  - Property: `P2093` (author name string)
  - Special handling: split “Last, First; Last2, First2” into separate authors
- **Topics / keywords**
  - Column: `topic`
  - Property: `P921` (main subject)
  - Column: `topic_secondary`
  - Property: `P921` with a qualifier to mark it as secondary (e.g. “secondary topic”)

A more detailed description of the data model lives in [`docs/data_model.md`](docs/data_model.md).

---

## References Strategy

Only the **`instance of` (`P31`) statement** carries the **full reference**.

The reference includes:
  - a `stated in` / source item (representing the spreadsheet or project),
  - an identifier for the **exact row** (e.g. row number, or an internal record ID),
  - optionally: URL to the shared spreadsheet, access date, etc.

This means every item can be traced back to exactly one row in the original spreadsheet, without having duplicate references on every property.

---

## Code Structure
```text
src/
  run_demo.py          # Main entry point: loads the CSV, runs the workflow, and writes QS previews
  qs_preview_one.py    # Generate QuickStatements for a single row (useful for debugging)
  qs_preview_all.py    # Generate QuickStatements for multiple/all rows in the dataset
  reconcile_wikidata.py# Optional reconciliation helpers for matching names or strings to Wikidata items
  __init__.py          # Marks the directory as a Python package
  __pycache__/         # Auto-generated Python cache files (ignored in Git)

data/
  sample_biblio.csv    # Example input CSV used for testing the workflow
  preview_one.qs       # QuickStatements preview for a single record
  preview_5.qs         # QuickStatements preview for the first five records
  preview_all.qs       # QuickStatements preview for the full dataset

venv/                  # Local Python virtual environment (ignored by Git; not part of the project code)
