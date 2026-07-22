"""
Report export: builds the multi-sheet Excel workbook (Executive Summary,
Valuation Details, Convergence History, Parameters, Column Glossary) and the
flat CSV, from the aggregated results of a pipeline run.

Extracted from the old main.py's end-of-run export block.
"""
import pandas as pd

from report_metadata import COLUMN_UNIT_RENAME, COLUMN_GLOSSARY


def generate_excel_report(df_summary, df_details, df_convergence, df_params, excel_filename):
    """Writes the full 5-sheet Excel workbook. df_summary is expected to
    already have COLUMN_UNIT_RENAME applied by the caller."""
    with pd.ExcelWriter(excel_filename, engine='xlsxwriter') as writer:
        workbook = writer.book

        header_fmt = workbook.add_format({
            'bold': True, 'text_wrap': True, 'valign': 'vcenter',
            'fg_color': '#1F4E79', 'font_color': 'white', 'border': 1, 'align': 'center'
        })

        final_used_fmt = workbook.add_format({'bg_color': '#E2EFDA', 'bold': True, 'border': 1})

        # --- SHEET 1: EXECUTIVE SUMMARY (VERTICAL LAYOUT) ---
        sheet_name = 'Executive Summary'

        # 1. Transpose the DataFrame to reverse rows and columns
        df_summary_vertical = df_summary.T
        df_summary_vertical.columns = [f"Asset {i+1}" for i in range(len(df_summary))]

        # Export with index=True because parameters are now row headers
        df_summary_vertical.to_excel(writer, sheet_name=sheet_name, index=True, startrow=1)
        ws1 = writer.sheets[sheet_name]

        # 2. Create specialized centered formats
        center_fmt = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True})
        rupiah_center_fmt = workbook.add_format({'num_format': 'Rp #,##0', 'align': 'center', 'valign': 'vcenter'})

        # NOTE: Since the pipeline already multiplied deviations by 100
        # (e.g., median_dev * 100), we use '0.00"%"' as a literal suffix so
        # Excel doesn't multiply it by 100 again.
        pct_center_fmt = workbook.add_format({'num_format': '0.00"%"', 'align': 'center', 'valign': 'vcenter'})
        decimal_center_fmt = workbook.add_format({'num_format': '#,##0.00', 'align': 'center', 'valign': 'vcenter'})

        # Add center alignment to conditional formats so highlights stay centered
        green_center_fmt = workbook.add_format({'bg_color': '#C6EFCE', 'font_color': '#006100', 'bold': True, 'align': 'center'})
        yellow_center_fmt = workbook.add_format({'bg_color': '#FFEB9C', 'font_color': '#9C5700', 'bold': True, 'align': 'center'})
        red_center_fmt = workbook.add_format({'bg_color': '#FFC7CE', 'font_color': '#9C0006', 'bold': True, 'align': 'center'})

        # Target lists for formatting
        rupiah_rows = ['rentang_nilai_min', 'rentang_nilai_max', 'rentang_total_min', 'rentang_total_max', 'nilai_final_per_m2', 'total_nilai_pasar']
        pct_rows = ['deviasi_median_akhir', 'deviasi_max_akhir', 'iaao_cod', 'deviasi_range_akhir']

        # 3. Format Header Row & Column A Labels
        ws1.write(1, 0, "Parameter", header_fmt)
        for col_num, col_name in enumerate(df_summary_vertical.columns):
            ws1.write(1, col_num + 1, col_name, header_fmt)

        for row_num, row_name in enumerate(df_summary_vertical.index):
            ws1.write(row_num + 2, 0, row_name, header_fmt)

        # 4. Apply explicit formatting and centering cell-by-cell
        for row_idx, param_name in enumerate(df_summary_vertical.index):
            excel_row = row_idx + 2
            for col_idx, col_name in enumerate(df_summary_vertical.columns):
                excel_col = col_idx + 1
                cell_value = df_summary_vertical.loc[param_name, col_name]

                # Skip empty/null values to avoid formatting glitches
                if pd.isna(cell_value):
                    continue

                # Assign formatting rule based on row name or data type
                if param_name in rupiah_rows:
                    current_fmt = rupiah_center_fmt
                elif param_name in pct_rows:
                    current_fmt = pct_center_fmt
                elif isinstance(cell_value, float):
                    current_fmt = decimal_center_fmt
                else:
                    current_fmt = center_fmt

                ws1.write(excel_row, excel_col, cell_value, current_fmt)

        # 5. Narrow down column sizes cleanly
        max_idx_len = max([len(str(x)) for x in df_summary_vertical.index] + [len("Parameter")])
        ws1.set_column(0, 0, max_idx_len + 3)  # Parameter Label column width

        # Force all asset columns to be narrow (width 25)
        start_asset_col = 1
        end_asset_col = len(df_summary_vertical.columns)
        ws1.set_column(start_asset_col, end_asset_col, 25)

        # 6. Horizontal Conditional Formatting for the 'confidence' Row
        if 'confidence' in df_summary_vertical.index:
            conf_row_idx = list(df_summary_vertical.index).index('confidence') + 2
            start_col = 1
            end_col = len(df_summary)

            ws1.conditional_format(conf_row_idx, start_col, conf_row_idx, end_col, {
                'type': 'cell', 'criteria': 'equal to', 'value': '"High"', 'format': green_center_fmt
            })
            ws1.conditional_format(conf_row_idx, start_col, conf_row_idx, end_col, {
                'type': 'cell', 'criteria': 'equal to', 'value': '"Medium"', 'format': yellow_center_fmt
            })
            ws1.conditional_format(conf_row_idx, start_col, conf_row_idx, end_col, {
                'type': 'cell', 'criteria': 'equal to', 'value': '"Low"', 'format': red_center_fmt
            })

        ws1.freeze_panes(2, 1)

        # --- SHEET 2: VALUATION DETAILS ---
        sheet_name = 'Valuation Details'
        if not df_details.empty:
            # Reorder: id_aset + stage first, then original market cols, then calculated
            id_stage_cols = ['id_aset', 'stage']
            calculated_detail_cols = ['indikasi_nilai', 'bobot', 'total_adj_pct', 'total_adj_abs', 'inverse']
            adj_cols_in_df = [c for c in df_details.columns if c.endswith('_adj_pct') and c != 'total_adj_pct']
            calculated_detail_cols = calculated_detail_cols + adj_cols_in_df

            original_market_cols = [c for c in df_details.columns if c not in id_stage_cols and c not in calculated_detail_cols]
            final_col_order = id_stage_cols + original_market_cols + [c for c in calculated_detail_cols if c in df_details.columns]
            df_details = df_details[final_col_order]
            df_details = df_details.rename(columns=COLUMN_UNIT_RENAME)

            df_details.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
            ws2 = writer.sheets[sheet_name]

            for col_num, value in enumerate(df_details.columns.values):
                ws2.write(1, col_num, value, header_fmt)

            for i, col in enumerate(df_details.columns):
                try:
                    max_length = df_details[col].astype(str).str.len().max()
                    col_width = max(int(max_length) + 2, 12)
                except Exception:
                    col_width = 15
                ws2.set_column(i, i, col_width)

            if 'stage' in df_details.columns:
                stage_col_idx = list(df_details.columns).index('stage') + 1
                if stage_col_idx <= 26:
                    stage_letter = chr(64 + stage_col_idx)
                else:
                    stage_letter = 'A' + chr(64 + (stage_col_idx - 26))

                ws2.conditional_format(f'A2:{stage_letter}{len(df_details)+2}', {
                    'type': 'formula',
                    'criteria': f'=ISNUMBER(SEARCH("Final", ${stage_letter}2))',
                    'format': final_used_fmt
                })
            ws2.freeze_panes(2, 0)

        # --- SHEET 3: CONVERGENCE HISTORY ---
        sheet_name = 'Convergence History'
        if not df_convergence.empty:
            df_convergence.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
            ws3 = writer.sheets[sheet_name]

            for col_num, value in enumerate(df_convergence.columns.values):
                ws3.write(1, col_num, value, header_fmt)

            pct_fmt = workbook.add_format({'num_format': '0.00%', 'align': 'right'})
            ws3.set_column('A:A', 15)
            ws3.set_column('B:B', 12)
            ws3.set_column('C:C', 16, pct_fmt)
            ws3.set_column('D:D', 16, pct_fmt)
            ws3.freeze_panes(2, 0)

        # --- SHEET 4: PARAMETERS ---
        sheet_name = 'Parameters'
        df_params.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        ws4 = writer.sheets[sheet_name]

        param_header_fmt = workbook.add_format({
            'bold': True, 'fg_color': '#D9E1F2', 'border': 1, 'align': 'left'
        })
        for col_num, value in enumerate(df_params.columns.values):
            ws4.write(1, col_num, value, param_header_fmt)

        ws4.set_column('A:A', 35)
        ws4.set_column('B:B', 45)

        # --- SHEET 5: COLUMN GLOSSARY ---
        sheet_name = 'Column Glossary'
        df_glossary = pd.DataFrame(
            COLUMN_GLOSSARY,
            columns=['Column', 'Unit', 'Deskripsi (ID)', 'Description (EN)']
        )
        df_glossary.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        ws5 = writer.sheets[sheet_name]

        glossary_header_fmt = workbook.add_format({
            'bold': True, 'fg_color': '#D9E1F2', 'border': 1, 'align': 'left'
        })
        for col_num, value in enumerate(df_glossary.columns.values):
            ws5.write(1, col_num, value, glossary_header_fmt)

        ws5.set_column('A:A', 22)
        ws5.set_column('B:B', 14)
        ws5.set_column('C:C', 48)
        ws5.set_column('D:D', 48)
        ws5.freeze_panes(2, 0)


def export_csv(df_summary, csv_filename):
    df_summary.to_csv(csv_filename, index=False, encoding='utf-8')