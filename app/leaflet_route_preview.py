from __future__ import annotations

import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _point_payload(point) -> dict[str, object]:
    return {
        "lat": float(point.lat),
        "lon": float(point.lon),
        "name": getattr(point, "name", "") or "",
        "source_index": getattr(point, "source_index", None),
    }


def open_leaflet_route_preview(
    *,
    mission_points,
    loaded_points=None,
    buffer_polygons=None,
    title: str = "AeroQuadrat mission preview",
) -> None:
    payload = {
        "title": title,
        "mission_points": [_point_payload(point) for point in mission_points],
        "loaded_points": [_point_payload(point) for point in (loaded_points or [])],
        "buffer_polygons": buffer_polygons or [],
    }
    _open_payload(payload)


def _build_html(payload: dict[str, object]) -> str:
    payload_json = json.dumps(payload)
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{payload.get("title", "AeroQuadrat mission preview")}</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <style>
    html, body {{
      margin: 0;
      width: 100%;
      height: 100%;
      overflow: hidden;
      font-family: "Segoe UI", Arial, sans-serif;
      background: #f4f6f8;
      color: #172033;
    }}
    #app {{
      display: flex;
      flex-direction: column;
      width: 100%;
      height: 100%;
    }}
    header {{
      background: #ffffff;
      border-bottom: 1px solid #d9dee7;
      padding: 12px 16px;
      display: flex;
      align-items: center;
      gap: 14px;
    }}
    h1 {{
      font-size: 16px;
      line-height: 1.2;
      margin: 0;
      font-weight: 650;
    }}
    #summary {{
      font-size: 12px;
      color: #667085;
    }}
    #map {{
      flex: 1 1 auto;
      min-height: 0;
    }}
    .leaflet-container {{
      background: #e7ebf0;
    }}
    .mission-marker {{
      width: 12px;
      height: 12px;
      margin-left: -6px;
      margin-top: -6px;
      border-radius: 50%;
      background: #2563eb;
      border: 2px solid white;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.28);
    }}
    .loaded-marker {{
      width: 10px;
      height: 10px;
      margin-left: -5px;
      margin-top: -5px;
      border-radius: 50%;
      background: #e84d2a;
      border: 2px solid white;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.22);
    }}
  </style>
</head>
<body>
  <div id="app">
    <header>
      <h1>{payload.get("title", "AeroQuadrat mission preview")}</h1>
      <div id="summary"></div>
    </header>
    <div id="map"></div>
  </div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const payload = {payload_json};
    const missionPoints = Array.isArray(payload.mission_points) ? payload.mission_points : [];
    const loadedPoints = Array.isArray(payload.loaded_points) ? payload.loaded_points : [];
    const bufferPolygons = Array.isArray(payload.buffer_polygons) ? payload.buffer_polygons : [];
    const displayPoints = missionPoints.length ? missionPoints : loadedPoints;

    const map = L.map('map', {{
      zoomSnap: 0,
      preferCanvas: true
    }});
    const osm = L.tileLayer('https://a.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
      maxZoom: 22,
      attribution: '&copy; OpenStreetMap contributors'
    }}).addTo(map);
    const satellite = L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}',
      {{ maxZoom: 22, attribution: 'Tiles &copy; Esri' }}
    );
    L.control.layers({{ OpenStreetMap: osm, Satellite: satellite }}).addTo(map);
    L.control.scale({{ metric: true, imperial: false }}).addTo(map);

    const bounds = [];
    function addBounds(lat, lon) {{
      if (Number.isFinite(lat) && Number.isFinite(lon)) {{
        bounds.push([lat, lon]);
      }}
    }}

    const loadedIcon = L.divIcon({{ className: 'loaded-marker', iconSize: [10, 10] }});
    loadedPoints.forEach((point, index) => {{
      addBounds(Number(point.lat), Number(point.lon));
      L.marker([point.lat, point.lon], {{ icon: loadedIcon }}).addTo(map).bindTooltip(`Input ${{index + 1}}`);
    }});

    bufferPolygons.forEach((polygon) => {{
      if (!Array.isArray(polygon)) return;
      polygon.forEach((coord) => addBounds(Number(coord[0]), Number(coord[1])));
      L.polygon(polygon, {{
        color: '#14532d',
        weight: 2,
        fillOpacity: 0.06,
        fillColor: '#16a34a'
      }}).addTo(map);
    }});

    if (missionPoints.length > 1) {{
      const route = missionPoints.map((point) => [point.lat, point.lon]);
      route.forEach((coord) => addBounds(Number(coord[0]), Number(coord[1])));
      L.polyline(route, {{ color: '#2563eb', weight: 3, opacity: 0.92 }}).addTo(map);
    }}

    const missionIcon = L.divIcon({{ className: 'mission-marker', iconSize: [12, 12] }});
    missionPoints.forEach((point, index) => {{
      addBounds(Number(point.lat), Number(point.lon));
      const label = index === 0 ? 'Start' : (index === missionPoints.length - 1 ? 'End' : `Waypoint ${{index + 1}}`);
      L.marker([point.lat, point.lon], {{ icon: missionIcon }}).addTo(map).bindTooltip(label);
    }});

    document.getElementById('summary').textContent =
      `${{loadedPoints.length}} input point(s), ${{missionPoints.length}} mission waypoint(s)`;

    if (bounds.length) {{
      map.fitBounds(bounds, {{ padding: [28, 28] }});
    }} else {{
      map.setView([46.2276, 2.2137], 5);
    }}
  </script>
</body>
</html>"""


class _PreviewServer(ThreadingHTTPServer):
    daemon_threads = True


def _open_payload(payload: dict[str, object]) -> None:
    html = _build_html(payload).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format, *_args) -> None:
            return

        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

    server = _PreviewServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    webbrowser.open(url, new=1, autoraise=True)

    def shutdown_later() -> None:
        time.sleep(90)
        server.shutdown()
        server.server_close()

    threading.Thread(target=shutdown_later, daemon=True).start()
