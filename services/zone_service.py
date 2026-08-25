import requests
from config import Config

def get_zone_by_country_and_coords(country_name: str, lat: float = None, lon: float = None) -> dict:
    """
    Queries Supabase REST API directly using Publishable Key.
    """
    headers = {
        "apikey": Config.SUPABASE_KEY,
        "Authorization": f"Bearer {Config.SUPABASE_KEY}",
        "Content-Type": "application/json"
    }

    # REST Endpoint for agroclimatic_zones table
    url = f"{Config.SUPABASE_URL}/rest/v1/agroclimatic_zones"

    params = {
        "select": "*"
    }

    if country_name:
        params["country"] = f"ilike.{country_name}"

    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        if data and len(data) > 0:
            return {
                "count": len(data),
                "primary_zone": data[0].get("Zone_Name"),
                "all_country_zones": [z.get("Zone_Name") for z in data],
                "details": data
            }

        return {
            "count": 0,
            "primary_zone": f"General {country_name or 'Regional'} Zone",
            "all_country_zones": [],
            "details": []
        }

    except Exception as e:
        print(f"⚠️ Supabase REST Query Error: {e}")
        return {
            "error": f"Supabase Query Failed: {str(e)}",
            "primary_zone": "Unknown Zone",
            "all_country_zones": []
        }