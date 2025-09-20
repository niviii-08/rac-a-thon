import os
from math import radians, sin, cos, sqrt, atan2
from supabase import create_client, Client
from dotenv import load_dotenv
import json
import webbrowser
import sys

# ---------- Load environment ----------
load_dotenv() 
url = os.environ.get("SUPABASE_URL")
key = os.environ.get("SUPABASE_SERVICE_KEY")

if not url or not key:
    raise EnvironmentError("Missing SUPABASE_URL or SUPABASE_SERVICE_KEY in environment.")

supabase: Client = create_client(url, key)

# ---------- Utility: Haversine Formula ----------
def haversine(lat1, lon1, lat2, lon2):
    R = 6371  # Radius of the Earth in km
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = (sin(dlat / 2) ** 2) + cos(radians(lat1)) * cos(radians(lat2)) * (sin(dlon / 2) ** 2)

    # Debug print
    print(f"DEBUG Haversine: lat1={lat1}, lon1={lon1}, lat2={lat2}, lon2={lon2}, a={a}")

    # Clamp "a" to [0, 1] to avoid floating-point math domain errors
    a = min(1, max(0, a))

    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c

# ---------- Core logic to find nearby donors and banks ----------
def nearest_donors_and_banks(request_lat, request_lon, max_km=2.0):
    donors_resp = supabase.table("donors").select("id, name, blood_type, lat, lon").execute()
    banks_resp = supabase.table("blood_banks").select("id, name, lat, lon").execute()

    # Error handling
    if donors_resp.data is None:
        raise RuntimeError("Error fetching donors: No data returned")
    if isinstance(donors_resp.data, dict) and donors_resp.data.get("message"):
        raise RuntimeError(f"Error fetching donors: {donors_resp.data['message']}")

    if banks_resp.data is None:
        raise RuntimeError("Error fetching blood banks: No data returned")
    if isinstance(banks_resp.data, dict) and banks_resp.data.get("message"):
        raise RuntimeError(f"Error fetching blood banks: {banks_resp.data['message']}")

    nearby_donors = []
    for d in donors_resp.data:
        dist = haversine(request_lat, request_lon, d["lat"], d["lon"])
        print(f"DEBUG Donor {d['name']} -> {dist:.2f} km")
        if dist <= max_km:
            nearby_donors.append({**d, "distance_km": round(dist, 2)})

    nearby_banks = []
    for b in banks_resp.data:
        dist = haversine(request_lat, request_lon, b["lat"], b["lon"])
        print(f"DEBUG Bank {b['name']} -> {dist:.2f} km")
        if dist <= max_km:
            nearby_banks.append({**b, "distance_km": round(dist, 2)})

    return nearby_donors, nearby_banks

# ---------- Generate map.html ----------
def generate_map_html(patient_lat, patient_lon, donors, banks, filename="map.html"):
    donors_js = json.dumps(donors)
    banks_js = json.dumps(banks)

    html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Nearby Donors and Blood Banks Map</title>

    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.3/dist/leaflet.css" crossorigin=""/>
    <style>
      #map {{ height: 90vh; width: 100%; }}
      body {{ margin: 0; font-family: Arial, sans-serif; }}
      h2 {{ text-align: center; margin: 10px 0; }}
    </style>
</head>
<body>

<h2>Nearby Donors and Blood Banks</h2>
<div id="map"></div>

<script src="https://unpkg.com/leaflet@1.9.3/dist/leaflet.js" crossorigin=""></script>
<script>
  const patientLat = {patient_lat};
  const patientLon = {patient_lon};

  const donors = {donors_js};
  const bloodBanks = {banks_js};

  const map = L.map("map").setView([patientLat, patientLon], 14);

  L.tileLayer("https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
    maxZoom: 19,
    attribution: "© OpenStreetMap contributors",
  }}).addTo(map);

  L.circleMarker([patientLat, patientLon], {{
    radius: 10, color: "red", fillColor: "#f03", fillOpacity: 0.7,
  }}).addTo(map).bindPopup("<b>Patient Location</b>").openPopup();

  const donorIcon = L.icon({{
    iconUrl: "https://cdn-icons-png.flaticon.com/512/2965/2965567.png",
    iconSize: [25, 25], iconAnchor: [12, 24], popupAnchor: [0, -20],
  }});

  const bankIcon = L.icon({{
    iconUrl: "https://cdn-icons-png.flaticon.com/512/235/235861.png",
    iconSize: [25, 25], iconAnchor: [12, 24], popupAnchor: [0, -20],
  }});

  donors.forEach(d => {{
    L.marker([d.lat, d.lon], {{ icon: donorIcon }})
      .addTo(map)
      .bindPopup(`<b>${{d.name}}</b><br>Blood type: ${{d.blood_type}}<br>${{d.distance_km}} km away`);
  }});

  bloodBanks.forEach(b => {{
    L.marker([b.lat, b.lon], {{ icon: bankIcon }})
      .addTo(map)
      .bindPopup(`<b>${{b.name}}</b><br>${{b.distance_km}} km away`);
  }});
</script>
</body>
</html>"""

    with open(filename, "w", encoding="utf-8") as f:
        f.write(html_template)
    print(f"\n✅ Map saved to {filename}")

# ---------- Example usage ----------
if __name__ == "__main__":
    patient_lat = 11.0168
    patient_lon = 76.9558

    try:
        donors, banks = nearest_donors_and_banks(patient_lat, patient_lon)

        print("🩸 Nearby Donors within 2 km:")
        if donors:
            for d in donors:
                print(f"- {d['name']} ({d['blood_type']}): {d['distance_km']} km")
        else:
            print("No nearby donors found.")

        print("\n🏥 Nearby Blood Banks within 2 km:")
        if banks:
            for b in banks:
                print(f"- {b['name']}: {b['distance_km']} km")
        else:
            print("No nearby blood banks found.")

        # Generate map.html
        generate_map_html(patient_lat, patient_lon, donors, banks)

        # Open in default browser
        map_path = os.path.abspath("map.html")
        webbrowser.open(f"file://{map_path}")

    except Exception as e:
        print("❌ Error:", e)
        sys.exit(1)
