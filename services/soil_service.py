import time
import requests
from concurrent.futures import ThreadPoolExecutor

_SOIL_CACHE = {}

session = requests.Session()
adapter = requests.adapters.HTTPAdapter(pool_connections=15, pool_maxsize=15, max_retries=1)
session.mount('https://', adapter)


def calculate_usda_texture(sand, silt, clay):
    if sand is None or silt is None or clay is None:
        return "N/A"
    try:
        sand, silt, clay = float(sand), float(silt), float(clay)
    except (ValueError, TypeError):
        return "N/A"

    if clay >= 40:
        return "Silty Clay" if silt >= 40 else ("Sandy Clay" if sand >= 45 else "Clayey Soil")
    elif clay >= 27:
        if sand < 20 and silt >= 40:
            return "Silty Clay Loam"
        elif sand >= 45:
            return "Sandy Clay Loam"
        else:
            return "Clay Loam"
    elif silt >= 80:
        return "Silty Soil"
    elif silt >= 50:
        return "Silty Loam Soil"
    elif sand >= 85:
        return "Sandy Soil"
    elif sand >= 70:
        return "Loamy Sand"
    elif sand >= 52:
        return "Sandy Loam"
    else:
        return "Loamy Soil"


def fetch_wrb_classification(lat, lon):
    url = f"https://rest.isric.org/soilgrids/v2.0/classification/query?lon={lon}&lat={lat}&number_classes=1"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        res = session.get(url, headers=headers, timeout=15)
        if res.status_code == 200:
            data = res.json()
            return data.get("wrb_class_name") or data.get("properties", {}).get("wrb_class_name") or "Cambisols"
    except Exception:
        pass
    return "Cambisols"


def _fetch_sub_query(url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'application/json'
    }
    try:
        res = session.get(url, headers=headers, timeout=25)
        if res.status_code == 200:
            return res.json().get("properties", {}).get("layers", [])
    except Exception as e:
        print(f"⚠️ Chunk query error: {e}")
    return []


def _query_isric_full_profile(lat_val, lon_val):
    depth_query = "depth=0-5cm&depth=5-15cm&depth=15-30cm&depth=30-60cm&depth=60-100cm&depth=100-200cm"
    
    # Split into 2 small concurrent requests to avoid server-side computing timeouts
    prop_query_1 = "property=phh2o&property=soc&property=nitrogen&property=cec&property=bdod"
    prop_query_2 = "property=sand&property=silt&property=clay&property=cfvo&property=ocd"

    url_1 = f"https://rest.isric.org/soilgrids/v2.0/properties/query?lon={lon_val}&lat={lat_val}&{prop_query_1}&{depth_query}&value=mean"
    url_2 = f"https://rest.isric.org/soilgrids/v2.0/properties/query?lon={lon_val}&lat={lat_val}&{prop_query_2}&{depth_query}&value=mean"

    layers = []
    wrb_class = "Cambisols"

    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            fut_1 = executor.submit(_fetch_sub_query, url_1)
            fut_2 = executor.submit(_fetch_sub_query, url_2)
            fut_wrb = executor.submit(fetch_wrb_classification, lat_val, lon_val)

            layers_1 = fut_1.result()
            layers_2 = fut_2.result()
            wrb_class = fut_wrb.result()

            layers = (layers_1 or []) + (layers_2 or [])
    except Exception as e:
        print(f"❌ ISRIC Network error: {e}")
        return None

    if not layers:
        return None

    all_depths = ["0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm"]
    depth_map = {d: {} for d in all_depths}
    topsoil_accum = {}

    for l in layers:
        name = l.get("name")
        topsoil_accum[name] = []
        for d in l.get("depths", []):
            label = d.get("label")
            val = d.get("values", {}).get("mean")
            if label in depth_map and val is not None:
                depth_map[label][name] = val
                if label in ["0-5cm", "5-15cm", "15-30cm"]:
                    topsoil_accum[name].append(val)

    top_means = {}
    for prop, vals in topsoil_accum.items():
        top_means[prop] = sum(vals) / len(vals) if vals else None

    if not top_means.get("phh2o"):
        return None

    ph = round(top_means["phh2o"] / 10.0, 2) if top_means.get("phh2o") is not None else None
    soc = round(top_means["soc"] / 10.0, 2) if top_means.get("soc") is not None else None
    nitrogen = round(top_means["nitrogen"] / 100.0, 2) if top_means.get("nitrogen") is not None else None
    cec = round(top_means["cec"] / 10.0, 2) if top_means.get("cec") is not None else None
    sand = round(top_means["sand"] / 10.0, 1) if top_means.get("sand") is not None else None
    silt = round(top_means["silt"] / 10.0, 1) if top_means.get("silt") is not None else None
    clay = round(top_means["clay"] / 10.0, 1) if top_means.get("clay") is not None else None
    coarse = round(top_means["cfvo"] / 10.0, 1) if top_means.get("cfvo") is not None else None
    bulk_density = round(top_means["bdod"] / 100.0, 2) if top_means.get("bdod") is not None else None
    ocd = round(top_means["ocd"] / 10.0, 2) if top_means.get("ocd") is not None else None

    cn_ratio = round(soc / nitrogen, 1) if (soc and nitrogen and nitrogen > 0) else None
    carbon_stocks = round(ocd * 0.3 * (1.0 - ((coarse or 0) / 100.0)) * 10.0, 2) if ocd else None
    texture = calculate_usda_texture(sand, silt, clay)

    depth_breakdown = []
    for d in all_depths:
        dm = depth_map.get(d, {})
        d_sand = round(dm.get("sand") / 10.0, 1) if dm.get("sand") is not None else "N/A"
        d_silt = round(dm.get("silt") / 10.0, 1) if dm.get("silt") is not None else "N/A"
        d_clay = round(dm.get("clay") / 10.0, 1) if dm.get("clay") is not None else "N/A"

        depth_breakdown.append({
            "depth": d,
            "ph": round(dm.get("phh2o") / 10.0, 2) if dm.get("phh2o") is not None else "N/A",
            "organic_carbon": round(dm.get("soc") / 10.0, 2) if dm.get("soc") is not None else "N/A",
            "nitrogen": round(dm.get("nitrogen") / 100.0, 2) if dm.get("nitrogen") is not None else "N/A",
            "cec": round(dm.get("cec") / 10.0, 2) if dm.get("cec") is not None else "N/A",
            "sand": d_sand,
            "silt": d_silt,
            "clay": d_clay,
            "texture": calculate_usda_texture(d_sand if d_sand != "N/A" else None, d_silt if d_silt != "N/A" else None, d_clay if d_clay != "N/A" else None),
            "bulk_density": round(dm.get("bdod") / 100.0, 2) if dm.get("bdod") is not None else "N/A",
            "coarse_frag": round(dm.get("cfvo") / 10.0, 1) if dm.get("cfvo") is not None else "N/A",
            "ocd": round(dm.get("ocd") / 10.0, 2) if dm.get("ocd") is not None else "N/A"
        })

    return {
        "summary": {
            "ph": ph,
            "organic_carbon_g_kg": soc,
            "nitrogen_g_kg": nitrogen,
            "cn_ratio": cn_ratio,
            "cec_cmol_kg": cec,
            "texture_class": texture,
            "wrb_class": wrb_class,
            "sand_percent": sand,
            "silt_percent": silt,
            "clay_percent": clay,
            "coarse_fragments_pct": coarse,
            "bulk_density_g_cm3": bulk_density,
            "organic_carbon_density_kg_m3": ocd,
            "organic_carbon_stocks_t_ha": carbon_stocks
        },
        "depth_profiles": depth_breakdown
    }


def get_live_soil_data(lat, lon):
    start_time = time.time()
    lat_val = round(float(lat), 4)
    lon_val = round(float(lon), 4)

    cache_key = f"full_{lat_val}_{lon_val}"
    if cache_key in _SOIL_CACHE:
        return _SOIL_CACHE[cache_key]

    print(f"🌐 [ISRIC FETCH CHUNKED] Lat: {lat_val}, Lon: {lon_val}...")

    offsets = [(0.0, 0.0)]
    soil_result = None
    successful_coord = (lat_val, lon_val)

    for d_lat, d_lon in offsets:
        target_lat = round(lat_val + d_lat, 4)
        target_lon = round(lon_val + d_lon, 4)
        try:
            soil_result = _query_isric_full_profile(target_lat, target_lon)
            if soil_result:
                successful_coord = (target_lat, target_lon)
                break
        except Exception:
            continue

    elapsed = round(time.time() - start_time, 2)

    if soil_result:
        print(f"✅ [ISRIC SUCCESS] Resolved at {successful_coord} | Took: ⏱️ {elapsed}s")
        res_payload = {
            "status": "success",
            "source": "ISRIC SoilGrids v2.0",
            "sampled_coordinates": {"lat": successful_coord[0], "lon": successful_coord[1]},
            "data": soil_result["summary"],
            "depth_profiles": soil_result["depth_profiles"]
        }
        _SOIL_CACHE[cache_key] = res_payload
        return res_payload

    return {
        "status": "error",
        "message": "Selected coordinate query timed out or falls outside terrestrial soil mask.",
        "source": "ISRIC SoilGrids v2.0",
        "data": None,
        "depth_profiles": []
    }