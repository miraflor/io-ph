"""Standard vocabulary for rows and columns that are not sectors.

The question this module answers
--------------------------------
Every PSA table has, besides its sectors, rows such as "CE", "COE" or "Compensation" and
columns such as "PCE", "HFCE" or "Household Final Consumption Expenditure". Different years
use different codes and names for the same thing, and sometimes split a thing into parts
(2006 splits capital formation by type of asset; 2018 has gross operating surplus where
older years have depreciation and operating surplus). Which native items mean the same
thing, and how should they be added up when years are compared?

Three levels of answer are stored for each native item:

* ``concept``         the most detailed standard meaning (for example ``gfcf_construction``);
* ``series_concept``  the coarse meaning that every year can provide, used by time series
                      (for example ``gfcf``). Empty for totals and indicators, because time
                      series recompute totals from their parts instead of trusting them;
* ``item_role``       ``component`` (a part that can be added), ``total`` (a sum of other
                      items), ``indicator`` (a ratio, multiplier, rank or check) or ``other``.

``sign`` converts the published sign to the standard sign. Imports are standardised as
positive numbers: the 1994 and 2000 tables print them as negative entries, so their sign is
-1; from 2006 on they are printed as positive numbers that are subtracted, so the sign is 1.

Case where the rules work: 2012's column "74 Exports" and 2018's column "Exports of Goods
and Services" both become ``exports``. Case where they need a person: the 1994 domestic
tables have a row "OVA Other Value Added" in the position where other tables have operating
surplus; the rules map it to ``operating_surplus`` and the note says this is an assumption.

The rules below produce a first vocabulary. The build writes it to
``concordance/vocabulary.csv`` when that file does not exist; after that the file is the
source of truth and can be edited by hand.
"""
from __future__ import annotations

import re

import pandas as pd

# Ordered rules: (axis, regular expression on "code label" in lower case, concept, item_role).
# The first matching rule wins, so specific rules come before general ones.
ROW_RULES = [
    (r"intermediate consumption ratio|\bicr\b", "intermediate_ratio", "indicator"),
    (r"gross value added ratio|\bgvar\b", "value_added_ratio", "indicator"),
    (r"output multiplier|^om\b|^omtlplr", "output_multiplier", "indicator"),
    (r"backward linkage|^bl\b", "backward_linkage", "indicator"),
    (r"^rank", "rank", "indicator"),
    (r"^(k-ct|k-rt|diff)", "check", "indicator"),
    (r"^(tii|ic)\b|total intermediate (inputs|consumption)|total use of industries", "intermediate_inputs_total", "total"),
    (r"^(c|ce|coe)\b|compensation", "compensation", "component"),
    (r"^(d|depn|cfc)\b|depreciation|consumption of fixed capital", "cfc", "component"),
    (r"^(it-s|t-s)\b|taxes", "net_taxes", "component"),
    (r"^gos\b|gross operating surplus", "gos", "component"),
    (r"^ova\b.*other value added", "operating_surplus", "component"),
    (r"^(os|ova)\b|operating surplus", "operating_surplus", "component"),
    (r"^gva\b|^gross value added$", "value_added_total", "total"),
    (r"^tpi\b|total primary inputs", "primary_inputs_total", "total"),
    (r"total industry output", "industry_output", "total"),
    (r"^ti\b|total\s+inputs|^gross output", "total_input", "total"),
    (r"^m\b|^imports", "imported_inputs", "component"),
    (r"^total\b", "total", "total"),
]
COL_RULES = [
    (r"forward", "forward_linkage", "indicator"),
    (r"rank", "rank", "indicator"),
    (r"^(k-ct|k-rt)", "check", "indicator"),
    (r"^tid\b|total intermediate demand", "intermediate_demand_total", "total"),
    (r"^pce\b|personal consumption|household final consumption", "household_consumption", "component"),
    (r"^(gce|ggce|gfce)\b|government.*consumption", "government_consumption", "component"),
    (r"^gfcf\b|gross fixed capital formation", "gfcf", "component"),
    (r"^construction$|^\d+ construction$", "gfcf_construction", "component"),
    (r"durable equipment", "gfcf_durable_equipment", "component"),
    (r"breeding stock", "gfcf_breeding_stock", "component"),
    (r"intellectual property", "gfcf_ipp", "component"),
    (r"^cs\b|changes? in (stocks|inventories)", "inventories", "component"),
    (r"valuables", "valuables", "component"),
    (r"exports? of goods and services", "exports", "component"),
    (r"exports? of goods", "exports_goods", "component"),
    (r"exports? of services", "exports_services", "component"),
    (r"^(e|exp)\b|exports", "exports", "component"),
    (r"total imports", "imports", "total"),
    (r"imports? of goods and services", "imports", "component"),
    (r"imports? of goods", "imports_goods", "component"),
    (r"imports? of services", "imports_services", "component"),
    (r"^\(?m\)?( |$)|^imports\b|^\d+ imports$", "imports", "component"),
    (r"^total imports$|^total$|^total imports", "total", "total"),
    (r"^tfd\b|total final demand|^\d* ?final demand", "final_demand_total", "total"),
    (r"total domestic production", "domestic_production", "total"),
    (r"total supply", "total_supply", "total"),
    (r"total use at purchasers' prices", "total_use", "total"),
    (r"^to\b|total output|total use at purchasers price", "total_output", "total"),
    (r"^total\b", "total", "total"),
]

#: Coarse concept that every year can provide (used to stitch time series).
SERIES_CONCEPT = {
    "compensation": "compensation",
    "cfc": "gos", "operating_surplus": "gos", "gos": "gos",
    "net_taxes": "net_taxes",
    "household_consumption": "household_consumption",
    "government_consumption": "government_consumption",
    "gfcf": "gfcf", "gfcf_construction": "gfcf", "gfcf_durable_equipment": "gfcf",
    "gfcf_breeding_stock": "gfcf", "gfcf_ipp": "gfcf",
    "inventories": "inventories_valuables", "valuables": "inventories_valuables",
    "exports": "exports", "exports_goods": "exports", "exports_services": "exports",
    "imports": "imports", "imports_goods": "imports", "imports_services": "imports",
}

#: Order in which time series show final demand columns and value added rows.
SERIES_FINAL_DEMAND = ["household_consumption", "government_consumption", "gfcf",
                       "inventories_valuables", "exports", "imports"]
SERIES_VALUE_ADDED = ["compensation", "gos", "net_taxes"]

NOTES = {
    ("row", "OVA", "Other Value Added"): "1994 domestic tables: 'Other Value Added' sits where operating surplus sits in other tables; mapped to operating surplus (assumption).",
    ("row", "OVA", "Operating Surplus"): "2000: code OVA is labelled Operating Surplus.",
    ("col", "77", "Total Use at Purchasers Price"): "2012: equals total input of each sector, so it is treated as total output.",
}


def classify(axis: str, code: str, label: str) -> tuple[str, str]:
    """Return ``(concept, item_role)`` for a native item, using the ordered rules."""
    key = f"{code} {label}".strip().lower()
    key = re.sub(r"\s+", " ", key)
    for pat, concept, role in (ROW_RULES if axis == "row" else COL_RULES):
        if re.search(pat, key):
            return concept, role
    return "other", "other"


def default_vocabulary(items: pd.DataFrame, tables: pd.DataFrame, values: pd.DataFrame) -> pd.DataFrame:
    """Build the first vocabulary from the native items found in the parsed tables.

    ``items`` holds every row and column item of every table; only items whose ``role`` is
    ``other`` (not sectors) are classified. The sign of imports is read from the data: a
    column whose values add up to a negative number is printed with negative entries.
    """
    other = items[items.role == "other"].merge(tables[["table_id", "year", "kind"]], on="table_id")
    # Sum of each non-sector column over sector rows, used to detect negative imports.
    sums = (values.merge(items[(items.axis == "row") & (items.role == "sector")][["table_id", "position"]]
                         .rename(columns={"position": "row_pos"}), on=["table_id", "row_pos"])
            .groupby(["table_id", "col_pos"]).value.sum())
    rows = []
    for (year, kind, axis, code, label), g in other.groupby(["year", "kind", "axis", "code", "label"], sort=False):
        concept, role = classify(axis, code, label)
        sign = 1
        if concept.startswith("imports") and axis == "col" and kind == "transactions":
            s = sum(sums.get((t, p), 0.0) for t, p in zip(g.table_id, g.position))
            sign = -1 if s < 0 else 1
        rows.append({
            "year": int(year), "kind": kind, "axis": axis, "code": code, "label": label,
            "concept": concept, "series_concept": SERIES_CONCEPT.get(concept, "") if role == "component" else "",
            "item_role": role, "sign": sign,
            "note": NOTES.get((axis, code, label), ""),
        })
    return pd.DataFrame(rows).sort_values(["year", "kind", "axis"], kind="stable").reset_index(drop=True)
