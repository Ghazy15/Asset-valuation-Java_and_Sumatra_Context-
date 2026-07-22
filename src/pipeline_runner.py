"""
Pipeline orchestrator: loads and cleans the internal/market CSVs, runs every
internal asset through asset_processor, aggregates the results, and writes
the Excel + CSV reports. This is the extracted `if __name__ == "__main__":`
body of the old main.py.
"""
import sys
import time
import pandas as pd
from datetime import datetime

from config import (
    INTERNAL_CSV, MARKET_CSV, SEARCH_MODE,
    BATAS_TOLERANSI_HARGA, TOLERANSI_LUAS,
    MAPPING_MODE, DETECT_PRIORITY, FALLBACK_ORDER,
    RENT_TO_SALE_RATIO, OUTPUT_TRANSACTION_TYPE,
    DEFAULT_MARKET_TRANS, SHORTLIST_TOP_K
)
from utils import clean_jumlah_lantai, clean_luas_to_numeric
from search import precompute_admin_clean_columns
from asset_processor import process_single_asset
from report_metadata import COLUMN_UNIT_RENAME
from excel_report import generate_excel_report, export_csv
from logging_setup import setup_logging, teardown_logging

FAILURE_STAGES = [
    'Validasi Data Awal', 'Filter Tipe Properti', 'Filter Harga (IQR)',
    'Pencarian Geografis / Filter Luas', 'Ranking Matrix', 'Outlier Removal', 'Error'
]


def _load_internal_assets():
    internal_raw = pd.read_csv(INTERNAL_CSV)
    if 'jenis_transaksi' not in internal_raw.columns:
        internal_raw['jenis_transaksi'] = 'jual'
    internal_raw['jenis_transaksi'] = internal_raw['jenis_transaksi'].astype(str).str.lower().str.strip()
    if 'jenis_properti' in internal_raw.columns:
        internal_raw['jenis_properti'] = internal_raw['jenis_properti'].astype(str).str.lower().str.strip()
    return internal_raw


def _load_market_data():
    market_raw = pd.read_csv(MARKET_CSV, low_memory=False)
    if 'TIPE_3' not in market_raw.columns:
        market_raw['TIPE_3'] = DEFAULT_MARKET_TRANS
    market_raw['TIPE_3'] = market_raw['TIPE_3'].astype(str).str.upper().str.strip()

    market_raw['JUMLAH LANTAI'] = market_raw['JUMLAH LANTAI'].apply(clean_jumlah_lantai)
    market_raw['LUAS BANGUNAN (M2)'] = market_raw['LUAS BANGUNAN (M2)'].apply(clean_luas_to_numeric)
    market_raw['LUAS TANAH (M2)'] = market_raw['LUAS TANAH (M2)'].apply(clean_luas_to_numeric)
    for col in ['HARGA (Rp)', 'LATITUDE', 'LONGITUDE']:
        market_raw[col] = pd.to_numeric(market_raw[col], errors='coerce')
    market_raw = market_raw.dropna(subset=['HARGA (Rp)', 'LATITUDE', 'LONGITUDE'])

    # Pre-normalize columns that get matched against on every asset
    # iteration, so we don't redo the same string cleaning N times.
    market_raw['TIPE_2_clean'] = market_raw['TIPE_2'].astype(str).str.lower().str.strip()
    admin_clean_cols = precompute_admin_clean_columns(market_raw)
    return market_raw, admin_clean_cols


def run_pipeline():
    log_filename, log_file_handle = setup_logging(output_dir="output")

    try:
        global_start = time.time()
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        print("\n" + "="*80)
        print("LOG DATABASE PENILAIAN ASET")
        print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Mapping Mode: {MAPPING_MODE}")
        print(f"Detect Priority: {DETECT_PRIORITY}")
        print(f"Search Mode: {SEARCH_MODE.upper()}")
        if MAPPING_MODE == 'fallback':
            print(f"Fallback Order: {' -> '.join(FALLBACK_ORDER)}")
        print("="*80 + "\n")

        print("[1] Loading data...")
        internal_raw = _load_internal_assets()
        market_raw, admin_clean_cols = _load_market_data()

        print(f"   -> Internal assets: {len(internal_raw)}")
        print(f"   -> Market comparables: {len(market_raw)}\n")

        results = []
        detail_records = []
        convergence_records = []
        failure_tracking = {stage: [] for stage in FAILURE_STAGES}
        processed = 0
        success = 0
        skipped = 0

        for idx, do_row in internal_raw.iterrows():
            processed += 1
            outcome = process_single_asset(idx, do_row, market_raw, admin_clean_cols)

            results.append(outcome['summary_record'])
            detail_records.extend(outcome['detail_dfs'])
            convergence_records.extend(outcome['convergence_rows'])

            if outcome['status'] == 'SUCCESS':
                success += 1
            else:
                skipped += 1
                if outcome['failure_stage'] in failure_tracking:
                    failure_tracking[outcome['failure_stage']].append(outcome['id_aset'])

        # =========================================================
        # END OF LOOP - GENERATE REPORTS
        # =========================================================
        print("\n" + "="*70)
        print(" PROCESSING COMPLETE")
        print(f"   Processed: {processed} | Success: {success} | Skipped: {skipped}")
        print(f"   Time: {time.time() - global_start:.2f}s")
        print("="*70)

        print("\n FAILURE DISTRIBUTION:")
        for stage, assets in failure_tracking.items():
            if assets:
                print(f"   {stage}: {len(assets)}")

        # =========================================================
        # EXPORT COMPREHENSIVE EXCEL REPORT
        # =========================================================
        print("\n" + "="*70)
        print(" GENERATING COMPREHENSIVE EXCEL REPORT...")
        print("="*70)

        excel_filename = f'output/valuation_report_{timestamp}.xlsx'
        csv_filename = f'output/valuation_results_{timestamp}.csv'

        df_summary = pd.DataFrame(results)
        df_summary = df_summary.rename(columns=COLUMN_UNIT_RENAME)

        if detail_records:
            df_details = pd.concat(detail_records, ignore_index=True)
        else:
            df_details = pd.DataFrame()
            print("  [WARNING] No detail records captured!")

        df_convergence = pd.DataFrame(convergence_records)

        params_data = {
            'Parameter': [
                'Search Mode', 'Mapping Mode', 'Detect Priority', 'Fallback Order',
                'Price Tolerance (BATAS)', 'Size Tolerance (TOLERANSI_LUAS)',
                'Output Transaction Type', 'Rent-to-Sale Ratio', 'Shortlist Top K',
                'Total Assets Processed', 'Successful Valuations', 'Skipped Assets'
            ],
            'Value': [
                SEARCH_MODE.upper(), MAPPING_MODE, DETECT_PRIORITY, ' -> '.join(FALLBACK_ORDER),
                f"{BATAS_TOLERANSI_HARGA*100:.0f}%", f"+/-{TOLERANSI_LUAS*100:.0f}%",
                OUTPUT_TRANSACTION_TYPE.upper(), f"1:{RENT_TO_SALE_RATIO}", SHORTLIST_TOP_K,
                processed, success, skipped
            ]
        }
        df_params = pd.DataFrame(params_data)

        generate_excel_report(df_summary, df_details, df_convergence, df_params, excel_filename)
        print(f"\n[OK] Excel Report: {excel_filename}")

        export_csv(df_summary, csv_filename)
        print(f"[OK] CSV Analysis: {csv_filename}")

        print("\n" + "="*70)
        print(" ALL EXPORTS COMPLETE")
        print("="*70)
        print(f"   1. Markdown Log: {log_filename}")
        print(f"   2. Excel Report: {excel_filename}")
        print(f"   3. Analysis CSV: {csv_filename}")
        print("="*70)

    except Exception as e:
        print(f"\n FATAL PIPELINE ERROR: {e}")
        import traceback
        traceback.print_exc()

    finally:
        teardown_logging(log_filename, log_file_handle)