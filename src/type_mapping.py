"""
Resolves a subject asset's property type into a list of comparable market
types, trying asset_mapping's two source schemas (asset1/asset2) in a
configurable priority order with strategy fallback. Extracted from the old
main.py.
"""
import asset_mapping
from config import FALLBACK_ORDER


def get_market_types_with_priority(jenis_properti, mapping_mode, detect_priority, do_data):
    jenis_value = do_data.get('jenis', jenis_properti).strip() if do_data else jenis_properti

    strategies = FALLBACK_ORDER if mapping_mode == 'fallback' else [mapping_mode]

    if detect_priority == 2:
        for strategy in strategies:
            result = asset_mapping.get_market_types(source='asset2', kelompok=jenis_properti, jenis=jenis_value, strategy=strategy, fallback=False)
            if result:
                cat = asset_mapping.get_schema_category(source='asset2', kelompok=jenis_properti, jenis=jenis_value)
                return result, f'asset2_{strategy}', cat
        for strategy in strategies:
            result = asset_mapping.get_market_types(source='asset1', peruntukan=jenis_properti.upper().strip(), strategy=strategy, fallback=False)
            if result:
                cat = asset_mapping.get_schema_category(source='asset1', peruntukan=jenis_properti.upper().strip())
                return result, f'asset1_{strategy}', cat
    else:
        for strategy in strategies:
            result = asset_mapping.get_market_types(source='asset1', peruntukan=jenis_properti.upper().strip(), strategy=strategy, fallback=False)
            if result:
                cat = asset_mapping.get_schema_category(source='asset1', peruntukan=jenis_properti.upper().strip())
                return result, f'asset1_{strategy}', cat
        for strategy in strategies:
            result = asset_mapping.get_market_types(source='asset2', kelompok=jenis_properti, jenis=jenis_value, strategy=strategy, fallback=False)
            if result:
                cat = asset_mapping.get_schema_category(source='asset2', kelompok=jenis_properti, jenis=jenis_value)
                return result, f'asset2_{strategy}', cat

    return [], 'no_mapping_found', 'Unknown'