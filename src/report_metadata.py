"""
Column metadata used only for report/export clarity — never applied to the
working dataframes used during valuation, only to the final export copies.
Extracted from the old main.py.
"""

COLUMN_UNIT_RENAME = {
    'primary_area': 'primary_area_m2',
    'luas_tanah': 'luas_tanah_m2',
    'luas_bangunan': 'luas_bangunan_m2',
    'frontage': 'frontage_m',
    'row': 'row_m',
    'akses_komuter': 'akses_komuter_km',
    'pusat_keramaian': 'pusat_keramaian_km',
    'kesehatan': 'kesehatan_km',
}

# (Column name as it appears AFTER the rename above, Unit, Indonesian description, English description)
COLUMN_GLOSSARY = [
    ('id_aset', '-', 'ID unik aset internal', 'Unique internal asset ID'),
    ('jenis_properti', '-', 'Jenis/kategori properti aset', 'Property type/category of the asset'),
    ('primary_area_m2', 'm2', 'Luas utama yang dipakai untuk penilaian (tanah, atau bangunan jika tanah=0)', 'Primary area used for valuation (land, or building if land=0)'),
    ('luas_tanah_m2', 'm2', 'Luas tanah aset', 'Land area of the asset'),
    ('luas_bangunan_m2', 'm2', 'Luas bangunan aset', 'Building area of the asset'),
    ('frontage_m', 'm', 'Lebar depan/frontage aset', 'Frontage width of the asset'),
    ('row_m', 'm', 'Lebar jalan (right-of-way) di depan aset', 'Road width (right-of-way) in front of the asset'),
    ('akses_komuter_km', 'km', 'Jarak ke akses komuter terdekat (stasiun/pintu tol)', 'Distance to nearest commuter access (station/toll gate)'),
    ('pusat_keramaian_km', 'km', 'Jarak ke pusat keramaian terdekat (mall/pasar/hiburan)', 'Distance to nearest crowd center (mall/market/entertainment)'),
    ('kesehatan_km', 'km', 'Jarak ke fasilitas kesehatan terdekat (rumah sakit)', 'Distance to nearest health facility (hospital)'),
    ('env_risk', '0-7 scale', 'Skor risiko lingkungan (banjir/longsor), 0=aman', 'Environmental risk score (flood/landslide), 0=safe'),
    ('nilai_final_per_m2', 'Rp / m2', 'Indikasi nilai pasar final per meter persegi', 'Final indicated market value per square meter'),
    ('total_nilai_pasar', 'Rp', 'Indikasi nilai pasar total (nilai per m2 x luas utama)', 'Total indicated market value (value per m2 x primary area)'),
    ('confidence', 'High/Medium/Low', 'Tingkat keyakinan hasil penilaian', 'Confidence level of the valuation result'),
    ('deviasi_median_akhir', '%', 'Deviasi median antar harga pembanding setelah penyesuaian', 'Median deviation across comparable prices after adjustment'),
    ('iaao_cod', '%', 'Coefficient of Dispersion (standar IAAO) — konsistensi penilaian', 'Coefficient of Dispersion (IAAO standard) — valuation consistency'),
    ('below_njop_flag', 'True/False', 'Apakah nilai indikasi di bawah NJOP', 'Whether the indicated value is below the government tax value (NJOP)'),
    ('status', 'SUCCESS/SKIPPED', 'Status pemrosesan aset', 'Asset processing status'),
]