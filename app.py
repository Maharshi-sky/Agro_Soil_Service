import os
import requests
from flask import Flask, render_template, request, jsonify
from geopy.geocoders import Nominatim
from config import Config
from services.soil_service import get_live_soil_data
from services.zone_service import get_zone_by_country_and_coords

template_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'templates'))
app = Flask(__name__, template_folder=template_dir)

geolocator = Nominatim(user_agent="agro_soil_hierarchy_finder_v2")

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "healthy", "service": "agro-soil-microservice"}), 200

@app.route('/api/v1/geocode', methods=['GET'])
def geocode_location():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({"status": "error", "message": "Search query 'q' is required"}), 400

    try:
        locations = geolocator.geocode(query, exactly_one=False, limit=6, addressdetails=True)
        if not locations:
            return jsonify({"status": "success", "results": []}), 200

        results = []
        for loc in locations:
            raw = loc.raw.get('address', {})
            results.append({
                "display_name": loc.address,
                "lat": float(loc.latitude),
                "lon": float(loc.longitude),
                "country": raw.get('country', ''),
                "state": raw.get('state', ''),
                "district": raw.get('state_district', raw.get('county', '')),
                "city": raw.get('city', raw.get('town', raw.get('suburb', ''))),
            })
        return jsonify({"status": "success", "results": results}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/v1/soil-data', methods=['GET'])
def soil_data_endpoint():
    try:
        lat_raw = request.args.get('lat')
        lon_raw = request.args.get('lon')

        if not lat_raw or not lon_raw:
            return jsonify({"status": "error", "message": "Both 'lat' and 'lon' query parameters are required"}), 400

        lat = float(lat_raw)
        lon = float(lon_raw)

        result = get_live_soil_data(lat, lon)
        return jsonify(result), 200

    except Exception as e:
        print(f"❌ [SOIL ENDPOINT ERROR]: {e}")
        return jsonify({
            "status": "error",
            "message": f"Microservice error: {str(e)}",
            "data": None,
            "depth_profiles": []
        }), 200

if __name__ == '__main__':
    print(f"🚀 Starting Agro-Soil Microservice on port {Config.PORT}...")
    app.run(host='0.0.0.0', port=Config.PORT, debug=Config.DEBUG)