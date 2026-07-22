"""
Asset Type Mapping – internal_asset.csv
Columns: kelompok_aset, status_penggunaan, jenis

Two mapping versions:
  Version 1 – Direct jenis → market types (single-column)
  Version 2 – Refined hierarchical: jenis + kelompok_aset + status_penggunaan
               (interactive refinement, not a simple fallback chain)

Five schemas: strict, functional, income_class, physical_form, broad
"""

import pandas as pd

# ============================================================
# 0. NORMALISED MARKET TYPES (all lowercase, for reference)
# ============================================================
MARKET_TYPES = [
    "tanah", "rumah", "gudang", "ruko", "komersial lainnya",
    "kost", "villa", "hotel", "apartemen", "kontrakan",
    "bungalow", "gedung", "ruang usaha", "toko/kios",
    "pabrik", "kantor", "rukost", "rukan",
]

# ============================================================
# 1. VERSION 1 – JENIS‑ONLY MAPPINGS
# ============================================================

# 1a. STRICT (closest literal match)
STRICT_V1 = {
    "rumah tinggal":            ["rumah"],
    "tanah":                    ["tanah"],
    "rumah perusahaan":         ["rumah"],
    "hunian campur":            ["rumah", "apartemen"],
    "mess/wisma":               ["kost", "kontrakan"],
    "rumah singgah":            ["rumah", "kontrakan", "kost"],
    "perkokoan":                ["ruko", "toko/kios", "ruang usaha"],
    "kios stasiun":             ["toko/kios", "ruang usaha"],
    "mayasari":                 ["ruko", "toko/kios", "ruang usaha"],
    "terracota coffee & eatery": ["ruko", "toko/kios", "ruang usaha"],
    "loko cafe":                ["ruko", "toko/kios", "ruang usaha"],
    "warung":                   ["toko/kios", "ruang usaha", "ruko"],
    "kuliner":                  ["ruang usaha", "toko/kios", "ruko"],
    "pasar":                    ["toko/kios", "ruko", "ruang usaha"],
    "bengkel":                  ["ruko", "ruang usaha"],
    "spbu":                     ["komersial lainnya"],
    "kantor":                   ["kantor", "gedung"],
    "hotel":                    ["hotel", "villa", "bungalow"],
    "pabrik":                   ["pabrik", "gudang"],
    "gudang":                   ["gudang", "pabrik"],
    "terminal bongkar muat":    ["gudang"],
    "kebun/lahan":              ["tanah"],
    "parkir":                   ["tanah", "komersial lainnya"],
    "jalan":                    ["tanah"],
    "iklan":                    [],
    "menara":                   [],
    "pipa air/gas/minyak":      [],
    "kabel telekomunikasi/listrik": [],
    "atm":                      [],
    "fasilitas umum":           [],
    "sarana pendidikan":        [],
    "tempat ibadah":            [],
    "sarana kesehatan":         [],
    "sarana olahraga":          [],
    "kereta wisata":            [],
    "kereta makan":             [],
    "mtt/pbr":                  [],
}

# 1b. FUNCTIONAL (economic activity)
FUNCTIONAL_V1 = {
    "rumah tinggal":            ["rumah"],
    "tanah":                    ["tanah"],
    "rumah perusahaan":         ["rumah", "kost", "kontrakan"],
    "hunian campur":            ["rumah", "apartemen", "kost"],
    "mess/wisma":               ["kost", "kontrakan", "rukost"],
    "rumah singgah":            ["rumah", "kost", "kontrakan"],
    "perkokoan":                ["ruko", "toko/kios", "ruang usaha", "komersial lainnya", "rukan"],
    "kios stasiun":             ["toko/kios", "ruang usaha", "komersial lainnya"],
    "mayasari":                 ["ruko", "toko/kios", "ruang usaha", "komersial lainnya"],
    "terracota coffee & eatery": ["ruko", "toko/kios", "ruang usaha", "komersial lainnya"],
    "loko cafe":                ["ruko", "toko/kios", "ruang usaha", "komersial lainnya"],
    "warung":                   ["toko/kios", "ruang usaha", "ruko", "komersial lainnya"],
    "kuliner":                  ["ruang usaha", "toko/kios", "ruko", "komersial lainnya"],
    "pasar":                    ["toko/kios", "ruang usaha", "ruko", "komersial lainnya"],
    "bengkel":                  ["ruang usaha", "ruko", "komersial lainnya"],
    "spbu":                     ["komersial lainnya", "ruang usaha", "tanah"],
    "atm":                      ["ruang usaha", "komersial lainnya"],
    "kantor":                   ["kantor", "gedung"],
    "hotel":                    ["hotel", "villa", "bungalow", "apartemen"],
    "pabrik":                   ["pabrik", "gudang"],
    "gudang":                   ["gudang", "pabrik"],
    "terminal bongkar muat":    ["gudang", "pabrik"],
    "kebun/lahan":              ["tanah"],
    "parkir":                   ["tanah", "komersial lainnya"],
    "jalan":                    ["tanah"],
    "iklan":                    [],
    "menara":                   [],
    "pipa air/gas/minyak":      [],
    "kabel telekomunikasi/listrik": [],
    "fasilitas umum":           [],
    "sarana pendidikan":        [],
    "tempat ibadah":            [],
    "sarana kesehatan":         [],
    "sarana olahraga":          [],
    "kereta wisata":            [],
    "kereta makan":             [],
    "mtt/pbr":                  [],
}

# 1c. INCOME CLASS (jenis -> income class -> market types)
JENIS_TO_INCOME_CLASS_V1 = {
    "rumah tinggal":            "passive_rental",
    "rumah perusahaan":         "passive_rental",
    "hunian campur":            "passive_rental",
    "mess/wisma":               "passive_rental",
    "rumah singgah":            "non_commercial",
    "perkokoan":                "active_commercial",
    "kios stasiun":             "active_commercial",
    "mayasari":                 "active_commercial",
    "terracota coffee & eatery": "active_commercial",
    "loko cafe":                "active_commercial",
    "warung":                   "active_commercial",
    "kuliner":                  "active_commercial",
    "pasar":                    "active_commercial",
    "bengkel":                  "active_commercial",
    "spbu":                     "active_commercial",
    "atm":                      "active_commercial",
    "kantor":                   "active_commercial",
    "hotel":                    "active_commercial",
    "iklan":                    "active_commercial",
    "menara":                   "active_commercial",
    "kereta wisata":            "active_commercial",
    "kereta makan":             "active_commercial",
    "pabrik":                   "active_commercial",
    "gudang":                   "active_commercial",
    "terminal bongkar muat":    "active_commercial",
    "kebun/lahan":              "land_holding",
    "parkir":                   "land_holding",
    "tanah":                    "land_holding",
    "jalan":                    "non_commercial",
    "pipa air/gas/minyak":      "non_commercial",
    "kabel telekomunikasi/listrik": "non_commercial",
    "fasilitas umum":           "non_commercial",
    "sarana pendidikan":        "non_commercial",
    "tempat ibadah":            "non_commercial",
    "sarana kesehatan":         "non_commercial",
    "sarana olahraga":          "non_commercial",
    "mtt/pbr":                  "non_commercial",
}

INCOME_CLASS_TO_MARKET_V1 = {
    "active_commercial": ["ruko", "toko/kios", "ruang usaha", "hotel",
                          "kantor", "gedung", "komersial lainnya", "rukan",
                          "pabrik", "gudang"],
    "passive_rental":    ["rumah", "kost", "kontrakan", "apartemen",
                          "rukost", "tanah dan bangunan"],
    "land_holding":      ["tanah"],
    "non_commercial":    [],
}

# 1d. PHYSICAL FORM (jenis -> physical form -> market types)
JENIS_TO_PHYSICAL_FORM_V1 = {
    "rumah tinggal":            "building",
    "rumah perusahaan":         "building",
    "hunian campur":            "building",
    "mess/wisma":               "building",
    "rumah singgah":            "building",
    "perkokoan":                "building",
    "kios stasiun":             "building",
    "mayasari":                 "building",
    "terracota coffee & eatery": "building",
    "loko cafe":                "building",
    "warung":                   "building",
    "kuliner":                  "building",
    "pasar":                    "building",
    "bengkel":                  "building",
    "spbu":                     "building",
    "kantor":                   "building",
    "hotel":                    "building",
    "pabrik":                   "building",
    "gudang":                   "building",
    "terminal bongkar muat":    "building",
    "sarana pendidikan":        "building",
    "tempat ibadah":            "building",
    "sarana kesehatan":         "building",
    "sarana olahraga":          "building",
    "fasilitas umum":           "building",
    "kebun/lahan":              "land",
    "tanah":                    "land",
    "parkir":                   "land",
    "jalan":                    "land",
    "iklan":                    "infrastructure",
    "menara":                   "infrastructure",
    "pipa air/gas/minyak":      "infrastructure",
    "kabel telekomunikasi/listrik": "infrastructure",
    "atm":                      "infrastructure",
    "kereta wisata":            "vehicle",
    "kereta makan":             "vehicle",
    "mtt/pbr":                  "vehicle",
}

PHYSICAL_FORM_TO_MARKET_V1 = {
    "building":        ["rumah", "ruko", "gudang", "kantor", "toko/kios",
                        "hotel", "gedung", "ruang usaha", "kost", "kontrakan",
                        "apartemen", "villa", "bungalow", "rukost", "rukan",
                        "pabrik", "komersial lainnya"],
    "land":            ["tanah"],
    "infrastructure":  [],
    "vehicle":         [],
}

# 1e. BROAD (five clean categories)
JENIS_TO_BROAD_GROUP_V1 = {
    "rumah tinggal":            "residential",
    "rumah perusahaan":         "residential",
    "hunian campur":            "residential",
    "mess/wisma":               "residential",
    "rumah singgah":            "residential",
    "perkokoan":                "commercial",
    "kios stasiun":             "commercial",
    "mayasari":                 "commercial",
    "terracota coffee & eatery": "commercial",
    "loko cafe":                "commercial",
    "warung":                   "commercial",
    "kuliner":                  "commercial",
    "pasar":                    "commercial",
    "bengkel":                  "commercial",
    "spbu":                     "commercial",
    "atm":                      "commercial",
    "kantor":                   "commercial",
    "hotel":                    "commercial",
    "iklan":                    "commercial",
    "menara":                   "commercial",
    "kereta wisata":            "commercial",
    "kereta makan":             "commercial",
    "pabrik":                   "industrial",
    "gudang":                   "industrial",
    "terminal bongkar muat":    "industrial",
    "kebun/lahan":              "land",
    "tanah":                    "land",
    "parkir":                   "land",
    "jalan":                    "land",
    "pipa air/gas/minyak":      "special_purpose",
    "kabel telekomunikasi/listrik": "special_purpose",
    "fasilitas umum":           "special_purpose",
    "sarana pendidikan":        "special_purpose",
    "tempat ibadah":            "special_purpose",
    "sarana kesehatan":         "special_purpose",
    "sarana olahraga":          "special_purpose",
    "mtt/pbr":                  "special_purpose",
}

BROAD_GROUP_TO_MARKET_V1 = {
    "residential":     ["rumah", "apartemen", "kost", "kontrakan",
                        "villa", "bungalow", "rukost"],
    "commercial":      ["ruko", "toko/kios", "ruang usaha", "rukan",
                        "kantor", "hotel", "gedung", "komersial lainnya"],
    "industrial":      ["pabrik", "gudang"],
    "land":            ["tanah"],
    "special_purpose": [],
}

# ------------------------------------------------------------
# Version 1 lookup function
# ------------------------------------------------------------
def get_market_types_v1(schema: str, jenis: str) -> list:
    """
    schema: "strict", "functional", "income_class", "physical_form", "broad"
    jenis:  raw string from CSV (will be lowercased & stripped)
    """
    key = jenis.strip().lower() if isinstance(jenis, str) else ""
    if schema == "strict":
        return STRICT_V1.get(key, [])
    elif schema == "functional":
        return FUNCTIONAL_V1.get(key, [])
    elif schema == "income_class":
        ic = JENIS_TO_INCOME_CLASS_V1.get(key, "non_commercial")
        return INCOME_CLASS_TO_MARKET_V1.get(ic, [])
    elif schema == "physical_form":
        pf = JENIS_TO_PHYSICAL_FORM_V1.get(key, "building")
        return PHYSICAL_FORM_TO_MARKET_V1.get(pf, [])
    elif schema == "broad":
        bg = JENIS_TO_BROAD_GROUP_V1.get(key, "special_purpose")
        return BROAD_GROUP_TO_MARKET_V1.get(bg, [])
    else:
        raise ValueError(f"Unknown schema: {schema}")


# ============================================================
# 2. VERSION 2 – REFINED HIERARCHICAL
# ============================================================
def _clean(s):
    if isinstance(s, str) and s.strip():
        return s.strip().lower()
    return None


def _apply_group_refinement(base_set, kelompok, group_dict):
    if not kelompok:
        return base_set
    allowed = group_dict.get(kelompok, None)
    if allowed is None:
        return base_set
    refined = [t for t in base_set if t in allowed]
    return refined if refined else allowed


def _apply_usage_refinement(current_set, status, usage_dict):
    if not status:
        return current_set
    allowed = usage_dict.get(status, None)
    if allowed is None:
        return current_set
    refined = [t for t in current_set if t in allowed]
    return refined if refined else allowed


# ---- Refinement tables ----
STRICT_GROUP_ALLOWED = {
    "tanah":             ["tanah"],
    "bangunan dinas":    ["kantor", "gedung", "tanah dan bangunan"],
    "rumah perusahaan":  ["rumah", "kost", "kontrakan"],
}
STRICT_USAGE_ALLOWED = {
    "dinas":         ["kantor", "gedung"],
    "fasilitas":     ["tanah dan bangunan", "komersial lainnya", "gedung"],
    "komersial":     ["ruko", "ruang usaha", "toko/kios", "komersial lainnya", "kontrakan", "hotel", "kost"],
    "sosial & umum": ["tanah", "tanah dan bangunan", "gedung"],
    "partnership":   ["ruko", "ruang usaha", "komersial lainnya"],
}

FUNCTIONAL_GROUP_ALLOWED = {
    "tanah":             ["tanah"],
    "bangunan dinas":    ["kantor", "gedung", "komersial lainnya"],
    "rumah perusahaan":  ["rumah", "kost", "kontrakan"],
}
FUNCTIONAL_USAGE_ALLOWED = {
    "dinas":         ["kantor", "gedung", "komersial lainnya"],
    "fasilitas":     ["tanah", "tanah dan bangunan", "komersial lainnya", "gedung"],
    "komersial":     ["ruko", "toko/kios", "ruang usaha", "komersial lainnya", "hotel", "kost", "kontrakan", "rukan", "apartemen"],
    "sosial & umum": ["tanah", "tanah dan bangunan"],
    "partnership":   ["ruko", "ruang usaha", "komersial lainnya", "hotel"],
}

INCOME_GROUP_ALLOWED = {
    "tanah":             ["tanah"],
    "bangunan dinas":    ["ruko", "toko/kios", "ruang usaha", "hotel", "kantor", "gedung",
                          "komersial lainnya", "rukan", "pabrik", "gudang"],
    "rumah perusahaan":  ["rumah", "kost", "kontrakan", "apartemen", "rukost"],
}
INCOME_USAGE_ALLOWED = {
    "dinas":         ["kantor", "gedung", "komersial lainnya"],
    "fasilitas":     ["tanah", "tanah dan bangunan", "komersial lainnya"],
    "komersial":     ["ruko", "toko/kios", "ruang usaha", "hotel", "kost", "kontrakan",
                      "apartemen", "rukost", "rukan", "pabrik", "gudang"],
    "sosial & umum": [],
    "partnership":   ["ruko", "ruang usaha", "komersial lainnya", "hotel"],
}

PHYSICAL_GROUP_ALLOWED = {
    "tanah":             ["tanah"],
    "bangunan dinas":    ["kantor", "gedung", "komersial lainnya"],
    "rumah perusahaan":  ["rumah", "kost", "kontrakan", "apartemen"],
}
PHYSICAL_USAGE_ALLOWED = {
    "dinas":         ["kantor", "gedung"],
    "fasilitas":     ["tanah", "tanah dan bangunan", "gedung", "komersial lainnya"],
    "komersial":     ["ruko", "toko/kios", "ruang usaha", "hotel", "kost", "kontrakan",
                      "apartemen", "rukan", "gudang", "pabrik", "komersial lainnya"],
    "sosial & umum": ["tanah", "tanah dan bangunan"],
    "partnership":   ["ruko", "ruang usaha", "komersial lainnya"],
}

BROAD_GROUP_ALLOWED = {
    "tanah":             ["tanah"],
    "bangunan dinas":    ["ruko", "toko/kios", "ruang usaha", "rukan", "kantor", "hotel",
                          "gedung", "komersial lainnya"],
    "rumah perusahaan":  ["rumah", "apartemen", "kost", "kontrakan", "villa", "bungalow",
                          "rukost"],
}
BROAD_USAGE_ALLOWED = {
    "dinas":         ["kantor", "gedung"],
    "fasilitas":     ["tanah", "tanah dan bangunan", "gedung", "komersial lainnya"],
    "komersial":     ["ruko", "toko/kios", "ruang usaha", "hotel", "kost", "kontrakan",
                      "apartemen", "rukan", "komersial lainnya"],
    "sosial & umum": [],
    "partnership":   ["ruko", "ruang usaha", "komersial lainnya", "hotel"],
}

def _get_strict_v2(jenis, kelompok, status):
    base = get_market_types_v1("strict", jenis)
    base = _apply_group_refinement(base, kelompok, STRICT_GROUP_ALLOWED)
    base = _apply_usage_refinement(base, status, STRICT_USAGE_ALLOWED)
    return base

def _get_functional_v2(jenis, kelompok, status):
    base = get_market_types_v1("functional", jenis)
    base = _apply_group_refinement(base, kelompok, FUNCTIONAL_GROUP_ALLOWED)
    base = _apply_usage_refinement(base, status, FUNCTIONAL_USAGE_ALLOWED)
    return base

def _get_income_v2(jenis, kelompok, status):
    base = get_market_types_v1("income_class", jenis)
    base = _apply_group_refinement(base, kelompok, INCOME_GROUP_ALLOWED)
    base = _apply_usage_refinement(base, status, INCOME_USAGE_ALLOWED)
    return base

def _get_physical_v2(jenis, kelompok, status):
    base = get_market_types_v1("physical_form", jenis)
    base = _apply_group_refinement(base, kelompok, PHYSICAL_GROUP_ALLOWED)
    base = _apply_usage_refinement(base, status, PHYSICAL_USAGE_ALLOWED)
    return base

def _get_broad_v2(jenis, kelompok, status):
    base = get_market_types_v1("broad", jenis)
    base = _apply_group_refinement(base, kelompok, BROAD_GROUP_ALLOWED)
    base = _apply_usage_refinement(base, status, BROAD_USAGE_ALLOWED)
    return base

def get_market_types_v2(schema: str,
                        kelompok_aset=None,
                        status_penggunaan=None,
                        jenis=None) -> list:
    j = _clean(jenis)
    k = _clean(kelompok_aset)
    s = _clean(status_penggunaan)

    if schema == "strict":
        return _get_strict_v2(j, k, s)
    elif schema == "functional":
        return _get_functional_v2(j, k, s)
    elif schema == "income_class":
        return _get_income_v2(j, k, s)
    elif schema == "physical_form":
        return _get_physical_v2(j, k, s)
    elif schema == "broad":
        return _get_broad_v2(j, k, s)
    else:
        raise ValueError(f"Unknown schema: {schema}")


# ============================================================
# 3. CONVENIENCE: Add all mapping columns to a DataFrame
# ============================================================
def add_market_type_columns(df, version="both"):
    df = df.copy()
    schemas = ["strict", "functional", "income_class", "physical_form", "broad"]

    for schema in schemas:
        if version in ("v1", "both"):
            col = f"market_{schema}_v1"
            df[col] = df["jenis"].apply(lambda x: get_market_types_v1(schema, x))
        if version in ("v2", "both"):
            col = f"market_{schema}_v2"
            df[col] = df.apply(
                lambda row: get_market_types_v2(
                    schema,
                    row.get("kelompok_aset"),
                    row.get("status_penggunaan"),
                    row.get("jenis")
                ), axis=1
            )
    return df


# ============================================================
# 4. UNIFIED WRAPPER FOR PIPELINE (V3)
# ============================================================
def get_market_types(source, peruntukan=None, kelompok=None, jenis=None, strategy='strict', fallback=False):
    if source == 'asset1':
        return get_market_types_v1(strategy, peruntukan)
    elif source == 'asset2':
        return get_market_types_v2(strategy, kelompok, None, jenis)
    else:
        return []

def get_schema_category(source, peruntukan=None, kelompok=None, jenis=None):
    if source == 'asset1':
        return f"Asset1-{str(peruntukan).upper() if peruntukan else 'UNKNOWN'}"
    elif source == 'asset2':
        return f"Asset2-{str(kelompok).upper() if kelompok else 'UNKNOWN'}"
    else:
        return "Unknown"