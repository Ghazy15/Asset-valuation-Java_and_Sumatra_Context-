"""
Geospatial mapping: cached polygon parsing, POI distance calculations, and risk scoring.
OPTIMIZED: Uses scipy.spatial.BallTree for POIs and Vectorized NumPy for Polygons.
"""
import json
import os
import pickle
import pandas as pd
import numpy as np
from shapely.geometry import Point, Polygon
from sklearn.neighbors import BallTree
from config import (
    POI_FILES, RISK_MAP, ADMIN_ALIASES, POI_GROUPS,
    HEALTH_FILTER_TYPE, CACHE_DIR, FORCE_REBUILD_CACHE
)
from utils import (
    extract_admin_region_from_data_daerah,
    normalize_region_name, downcast_dtypes
)

CACHE_DIR = ".cache"
POLYGON_CACHE = os.path.join(CACHE_DIR, "polygons.pkl")
POI_CACHE = os.path.join(CACHE_DIR, "poi_points.pkl")

_PARSED_POLYGONS = {'banjir': [], 'longsor': []}
_POI_POINTS = {}
_POI_TREES = {}       # NEW: BallTree for fast POI queries
_POLYGON_BOUNDS = {}  # NEW: NumPy arrays for vectorized polygon bounds

def parse_json_polygon(coord_str):
    try:
        coords = json.loads(coord_str)
        while isinstance(coords[0][0], list): coords = coords[0]
        return Polygon(coords)
    except Exception: return None

def _get_source_mtime():
    latest = 0
    for path in POI_FILES.values():
        if path and os.path.exists(path):
            mtime = os.path.getmtime(path)
            if mtime > latest: latest = mtime
    return latest

def _is_cache_valid(cache_path, source_mtime):
    if FORCE_REBUILD_CACHE or not os.path.exists(cache_path): return False
    return os.path.getmtime(cache_path) > source_mtime

def _save_to_cache(data, cache_path):
    os.makedirs(CACHE_DIR, exist_ok=True)
    temp_path = cache_path + ".tmp"
    with open(temp_path, 'wb') as f: pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(temp_path, cache_path)

def _load_from_cache(cache_path):
    with open(cache_path, 'rb') as f: return pickle.load(f)

def load_and_cache_polygons():
    global _PARSED_POLYGONS, _POLYGON_BOUNDS
    source_mtime = _get_source_mtime()
    if _is_cache_valid(POLYGON_CACHE, source_mtime):
        try:
            _PARSED_POLYGONS = _load_from_cache(POLYGON_CACHE)
            print(f"  ✓ Loaded cached polygons from disk.")
        except Exception as e: print(f"  [WARNING] Cache load failed: {e}")
    else:
        print("  Rebuilding polygon cache...")
        _PARSED_POLYGONS = {'banjir': [], 'longsor': []}
        for key in ['banjir', 'longsor']:
            path = POI_FILES.get(key)
            if not path or not os.path.exists(path): continue
            try:
                df = pd.read_csv(path)
                for _, row in df.iterrows():
                    poly = parse_json_polygon(row.get('geometry_coordinates', ''))
                    if poly:
                        admin_region = None
                        if 'data_daerah' in row:
                            admin_region = extract_admin_region_from_data_daerah(row['data_daerah'])
                            if admin_region: admin_region = normalize_region_name(admin_region)
                        _PARSED_POLYGONS[key].append({
                            'polygon': poly, 'kelas': str(row.get('kelas', '')).lower(),
                            'bounds': poly.bounds, 'admin_region': admin_region
                        })
            except Exception as e: print(f"    [WARNING] Could not load {key}: {e}")
        _save_to_cache(_PARSED_POLYGONS, POLYGON_CACHE)

    # NEW: Pre-compute bounding boxes into NumPy arrays for vectorized querying
    print("  Building vectorized polygon bounds...")
    for key in ['banjir', 'longsor']:
        if _PARSED_POLYGONS[key]:
            _POLYGON_BOUNDS[key] = np.array([p['bounds'] for p in _PARSED_POLYGONS[key]], dtype=np.float32)

def load_and_cache_poi_points():
    global _POI_POINTS, _POI_TREES
    source_mtime = _get_source_mtime()
    if _is_cache_valid(POI_CACHE, source_mtime):
        try:
            _POI_POINTS = _load_from_cache(POI_CACHE)
            print(f"  ✓ Loaded cached POI records from disk.")
        except Exception as e: print(f"  [WARNING] Cache load failed: {e}")
    else:
        print("  Rebuilding POI cache...")
        for poi_key in POI_GROUPS.keys(): _POI_POINTS[poi_key] = pd.DataFrame()
        for poi_key, path in POI_FILES.items():
            if not path or not os.path.exists(path): continue
            try:
                df = pd.read_csv(path, low_memory=False)
                if df.empty or 'LATITUDE' not in df.columns: continue
                df = df.dropna(subset=['LATITUDE', 'LONGITUDE'])
                _POI_POINTS[poi_key] = downcast_dtypes(df)
            except Exception as e: print(f"    [WARNING] Could not load {poi_key}: {e}")
        _save_to_cache(_POI_POINTS, POI_CACHE)

    # NEW: Build BallTree for O(log N) nearest neighbor queries
    print("  Building BallTree spatial indexes for POIs...")
    R = 6371.0
    for key, df in _POI_POINTS.items():
        if not df.empty and 'LATITUDE' in df.columns:
            coords = np.radians(df[['LATITUDE', 'LONGITUDE']].astype(np.float32).values)
            _POI_TREES[key] = BallTree(coords, metric='haversine')

def get_environmental_risk_point(lat, lon):
    """Vectorized bounding box check + Shapely contains. Extremely fast."""
    point_x, point_y = float(lon), float(lat)
    max_score = 0
    risk_label = "Aman (Bukan Aset Dalam Bahaya)"
    
    for hazard_key in ['banjir', 'longsor']:
        bounds = _POLYGON_BOUNDS.get(hazard_key)
        if bounds is None: continue
        
        # 1. Vectorized Bounding Box Filter (NumPy)
        mask = (bounds[:, 0] <= point_x) & (point_x <= bounds[:, 2]) & \
               (bounds[:, 1] <= point_y) & (point_y <= bounds[:, 3])
        
        # 2. Exact Polygon Check (Only on matches)
        if np.any(mask):
            matching_indices = np.where(mask)[0]
            for idx in matching_indices:
                poly_data = _PARSED_POLYGONS[hazard_key][idx]
                if poly_data['polygon'].contains(Point(point_x, point_y)):
                    score = RISK_MAP.get(poly_data['kelas'], 0)
                    if score > max_score:
                        max_score = score
                        inv_risk_map = {v: k.title() for k, v in RISK_MAP.items() if v > 0}
                        risk_label = f"Bahaya ({inv_risk_map.get(score, 'Sedang')})"
                    break # Highest score for this hazard type
                    
    if max_score == 0: return 0, "Aman (Bukan Aset Dalam Bahaya)"
    return max_score, risk_label

def get_min_poi_distance(lat, lon, poi_key, filter_type=None):
    """Uses BallTree for O(log N) distance calculation."""
    if poi_key in POI_GROUPS:
        return min(get_min_poi_distance(lat, lon, k, filter_type) for k in POI_GROUPS[poi_key])
    
    tree = _POI_TREES.get(poi_key)
    if tree is None: return 999.0
    
    df = _POI_POINTS[poi_key]
    if filter_type and 'tipe' in df.columns:
        # Note: For batched queries, filter_type is handled differently, 
        # but for single point queries, this is fine.
        mask = df['tipe'].str.upper() == filter_type.upper()
        if not mask.any(): return 999.0
        # Rebuild tree for filtered subset on the fly (rarely happens)
        coords = np.radians(df.loc[mask, ['LATITUDE', 'LONGITUDE']].astype(np.float32).values)
        temp_tree = BallTree(coords, metric='haversine')
        dist, _ = temp_tree.query([[np.radians(lat), np.radians(lon)]], k=1)
        return float(dist[0][0] * 6371.0)

    # Query main tree
    dist, _ = tree.query([[np.radians(lat), np.radians(lon)]], k=1)
    return float(dist[0][0] * 6371.0)

def get_poi_distances_batch(lats, lons, poi_key, filter_type=None, chunk_size=5000):
    """Batch BallTree query. Replaces massive numpy broadcasting."""
    if poi_key in POI_GROUPS:
        all_dists = [get_poi_distances_batch(lats, lons, k, filter_type, chunk_size) for k in POI_GROUPS[poi_key]]
        return np.min(all_dists, axis=0) if all_dists else np.full(len(lats), 999.0)

    tree = _POI_TREES.get(poi_key)
    if tree is None: return np.full(len(lats), 999.0)
    
    df = _POI_POINTS[poi_key]
    if filter_type and 'tipe' in df.columns:
        mask = df['tipe'].str.upper() == filter_type.upper()
        if not mask.any(): return np.full(len(lats), 999.0)
        coords = np.radians(df.loc[mask, ['LATITUDE', 'LONGITUDE']].astype(np.float32).values)
        tree = BallTree(coords, metric='haversine')

    query_coords = np.radians(np.column_stack([lats, lons]).astype(np.float32))
    dists, _ = tree.query(query_coords, k=1)
    return (dists * 6371.0).flatten()

def filter_candidates_by_admin(asset_admin_data, candidates_df):
    if candidates_df.empty: return candidates_df, None
    for level in ['DESA', 'KECAMATAN', 'KABKOT']:
        col_candidates = next((c for c in candidates_df.columns if c.lower() in ADMIN_ALIASES.get(level, []) or c.upper() == level), None)
        if col_candidates:
            asset_val = None
            if level in asset_admin_data and pd.notna(asset_admin_data[level]):
                asset_val = str(asset_admin_data[level]).lower().strip()
            else:
                for alias in ADMIN_ALIASES.get(level, []):
                    if alias in asset_admin_data and pd.notna(asset_admin_data[alias]):
                        asset_val = str(asset_admin_data[alias]).lower().strip()
                        break
            if asset_val:
                mask = candidates_df[col_candidates].astype(str).str.lower().str.strip() == asset_val
                filtered = candidates_df[mask]
                if len(filtered) >= 3: return filtered, level
    return candidates_df, None

print("-> Loading and caching geospatial data (Spatial Indexes enabled)...")
load_and_cache_polygons()
load_and_cache_poi_points()
print("   ✓ Geospatial cache & BallTrees ready.\n")