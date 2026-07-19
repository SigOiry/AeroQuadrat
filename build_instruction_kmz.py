#!/usr/bin/env python3
"""Create DJI Pilot 2 compatible waypoint KMZ files.

The module can be used from the GUI or from the command line.  It generates the
DJI WPML mission files directly instead of cloning action instructions from an
example KMZ.
"""

from __future__ import annotations

import argparse
import math
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from xml.etree import ElementTree as ET


KML_NS = "http://www.opengis.net/kml/2.2"
WPML_NS = "http://www.dji.com/wpmz/1.0.6"
NS = {"kml": KML_NS, "wpml": WPML_NS}

ET.register_namespace("", KML_NS)
ET.register_namespace("wpml", WPML_NS)


@dataclass(frozen=True)
class MissionAction:
    enabled: bool = True
    actuator_func: str = "orientedShoot"
    params: tuple[tuple[str, str | None], ...] = ()

    def with_params(self, params: dict[str, object]) -> "MissionAction":
        return replace_params(self, params)


def replace_params(action: MissionAction, params: dict[str, object]) -> MissionAction:
    return MissionAction(
        enabled=action.enabled,
        actuator_func=action.actuator_func,
        params=tuple((str(key), None if value is None else str(value)) for key, value in params.items()),
    )


WaypointAction = MissionAction


ACTION_CATALOG: dict[str, MissionAction] = {
    "orientedShoot": MissionAction(
        actuator_func="orientedShoot",
        params=(
            ("gimbalPitchRotateAngle", "-90"),
            ("gimbalRollRotateAngle", "0"),
            ("gimbalYawRotateAngle", "0"),
            ("focusX", "0"),
            ("focusY", "0"),
            ("focusRegionWidth", "0"),
            ("focusRegionHeight", "0"),
            ("focalLength", "24"),
            ("aircraftHeading", "0"),
            ("accurateFrameValid", "0"),
            ("payloadPositionIndex", "0"),
            ("useGlobalPayloadLensIndex", "0"),
            ("targetAngle", "0"),
            ("actionUUID", ""),
            ("imageWidth", "0"),
            ("imageHeight", "0"),
            ("AFPos", "0"),
            ("gimbalPort", "0"),
            ("orientedCameraType", "66"),
            ("orientedFilePath", ""),
            ("orientedFileMD5", None),
            ("orientedFileSize", "0"),
            ("orientedFileSuffix", "Balise1"),
            ("orientedPhotoMode", "normalPhoto"),
        ),
    ),
}


ACTION_LABELS = {
    "orientedShoot": "Take a picture",
}


@dataclass(frozen=True)
class MissionPoint:
    lon: float
    lat: float
    source_altitude: float | None = None
    name: str = ""
    source_index: int | None = None


@dataclass(frozen=True)
class MissionWaypoint:
    lon: float
    lat: float
    height: float
    actions: tuple[MissionAction, ...] = ()
    source_index: int | None = None
    label: str = ""

    @property
    def take_photo(self) -> bool:
        return any(action.enabled and action.actuator_func == "orientedShoot" for action in self.actions)


@dataclass(frozen=True)
class MissionSettings:
    flight_height: float = 5.0
    photo_height: float = 2.0
    flight_speed: float = 5.0
    transitional_speed: float = 15.0
    takeoff_security_height: float = 20.0
    finish_action: str = "goHome"
    drone_enum_value: int = 77
    payload_enum_value: int = 66
    altitude_profile: bool = True


def _kml(tag: str) -> str:
    return f"{{{KML_NS}}}{tag}"


def _wpml(tag: str) -> str:
    return f"{{{WPML_NS}}}{tag}"


def _sub(parent: ET.Element, tag: str, text: object | None = None, *, ns: str = WPML_NS) -> ET.Element:
    element = ET.SubElement(parent, f"{{{ns}}}{tag}")
    if text is not None:
        element.text = str(text)
    return element


def format_number(value: float | int) -> str:
    value = float(value)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def parse_coordinates(text: str | None) -> list[tuple[float, float, float | None]]:
    coordinates: list[tuple[float, float, float | None]] = []
    for raw_coord in (text or "").replace("\n", " ").split():
        parts = [part.strip() for part in raw_coord.split(",")]
        if len(parts) < 2:
            continue
        try:
            lon = float(parts[0])
            lat = float(parts[1])
            alt = float(parts[2]) if len(parts) > 2 and parts[2] else None
        except ValueError:
            continue
        coordinates.append((lon, lat, alt))
    return coordinates


def read_source_points(source_path: Path) -> list[MissionPoint]:
    """Read point-like coordinates from KML, KMZ, or SHP."""
    source_path = Path(source_path)
    suffix = source_path.suffix.lower()
    if suffix == ".kmz":
        with zipfile.ZipFile(source_path, "r") as kmz:
            kml_names = [name for name in kmz.namelist() if name.lower().endswith(".kml")]
            if not kml_names:
                raise ValueError(f"No KML file found inside {source_path}")
            with tempfile.TemporaryDirectory() as tmp_name:
                tmp_path = Path(tmp_name) / "source.kml"
                tmp_path.write_bytes(kmz.read(kml_names[0]))
                return read_source_points(tmp_path)
    if suffix == ".kml":
        return _read_kml_points(source_path)
    if suffix == ".shp":
        return _read_shp_points(source_path)
    raise ValueError("Unsupported input. Choose a KML, KMZ, or SHP file.")


def source_has_point_only_geometry(source_path: Path) -> bool:
    """Return True when the source is made from point geometries, not an existing path."""
    source_path = Path(source_path)
    suffix = source_path.suffix.lower()
    if suffix == ".kmz":
        with zipfile.ZipFile(source_path, "r") as kmz:
            kml_names = [name for name in kmz.namelist() if name.lower().endswith(".kml")]
            if not kml_names:
                raise ValueError(f"No KML file found inside {source_path}")
            with tempfile.TemporaryDirectory() as tmp_name:
                tmp_path = Path(tmp_name) / "source.kml"
                tmp_path.write_bytes(kmz.read(kml_names[0]))
                return source_has_point_only_geometry(tmp_path)
    if suffix == ".kml":
        tree = ET.parse(source_path)
        root = tree.getroot()
        has_line = any(parse_coordinates(node.text) for node in root.findall(".//kml:LineString/kml:coordinates", NS))
        has_point = any(parse_coordinates(node.text) for node in root.findall(".//kml:Point/kml:coordinates", NS))
        return has_point and not has_line
    if suffix == ".shp":
        try:
            import geopandas as gpd
        except ImportError as exc:
            raise RuntimeError("Reading SHP files requires geopandas. Install the conda environment from environment.yml.") from exc

        frame = gpd.read_file(source_path)
        geometry_types = {
            geometry.geom_type
            for geometry in frame.geometry
            if geometry is not None and not geometry.is_empty
        }
        return bool(geometry_types) and geometry_types.issubset({"Point", "MultiPoint"})
    return False


def source_has_polygon_geometry(source_path: Path) -> bool:
    """Return True when the source contains polygon geometries."""
    source_path = Path(source_path)
    suffix = source_path.suffix.lower()
    if suffix == ".kmz":
        with zipfile.ZipFile(source_path, "r") as kmz:
            kml_names = [name for name in kmz.namelist() if name.lower().endswith(".kml")]
            if not kml_names:
                raise ValueError(f"No KML file found inside {source_path}")
            with tempfile.TemporaryDirectory() as tmp_name:
                tmp_path = Path(tmp_name) / "source.kml"
                tmp_path.write_bytes(kmz.read(kml_names[0]))
                return source_has_polygon_geometry(tmp_path)
    if suffix == ".kml":
        tree = ET.parse(source_path)
        root = tree.getroot()
        return any(parse_coordinates(node.text) for node in root.findall(".//kml:Polygon//kml:outerBoundaryIs/kml:LinearRing/kml:coordinates", NS))
    if suffix == ".shp":
        try:
            import geopandas as gpd
        except ImportError as exc:
            raise RuntimeError("Reading SHP files requires geopandas. Install the conda environment from environment.yml.") from exc

        frame = gpd.read_file(source_path)
        return any(
            geometry is not None and not geometry.is_empty and geometry.geom_type in {"Polygon", "MultiPolygon"}
            for geometry in frame.geometry
        )
    return False


def generate_polygon_grid_points(source_path: Path, x_spacing_meters: float, y_spacing_meters: float) -> list[MissionPoint]:
    """Create snake-ordered waypoint grids inside every polygon in a KML, KMZ, or SHP source."""
    if x_spacing_meters <= 0 or y_spacing_meters <= 0:
        raise ValueError("Waypoint spacing must be greater than 0 meters.")

    try:
        import geopandas as gpd
        from shapely.geometry import Point, Polygon
    except ImportError as exc:
        raise RuntimeError("Polygon grids require geopandas and shapely. Install the conda environment from environment.yml.") from exc

    source_path = Path(source_path)
    suffix = source_path.suffix.lower()
    if suffix == ".kmz":
        with zipfile.ZipFile(source_path, "r") as kmz:
            kml_names = [name for name in kmz.namelist() if name.lower().endswith(".kml")]
            if not kml_names:
                raise ValueError(f"No KML file found inside {source_path}")
            with tempfile.TemporaryDirectory() as tmp_name:
                tmp_path = Path(tmp_name) / "source.kml"
                tmp_path.write_bytes(kmz.read(kml_names[0]))
                return generate_polygon_grid_points(tmp_path, x_spacing_meters, y_spacing_meters)

    if suffix == ".kml":
        polygons = _read_kml_polygons(source_path)
        frame = gpd.GeoDataFrame({"name": [name for name, _polygon in polygons]}, geometry=[polygon for _name, polygon in polygons], crs="EPSG:4326")
    elif suffix == ".shp":
        frame = gpd.read_file(source_path)
        if frame.empty:
            raise ValueError(f"No features found in {source_path}")
        if frame.crs is None:
            raise ValueError("The polygon shapefile has no CRS information.")
        frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty]
        frame = frame[frame.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
        if frame.empty:
            raise ValueError(f"No polygon geometries found in {source_path}")
        frame = frame.to_crs("EPSG:4326")
    else:
        raise ValueError("Unsupported polygon input. Choose a KML, KMZ, or SHP file.")

    metric_crs = frame.estimate_utm_crs()
    if metric_crs is None:
        metric_crs = "EPSG:3857"
    metric_frame = frame.to_crs(metric_crs)
    grid_records: list[tuple[str, int, object]] = []
    for source_index, row in enumerate(metric_frame.itertuples(), start=1):
        geometry = row.geometry
        name = str(getattr(row, "name", "") or source_index)
        for polygon in _iter_polygons(geometry):
            min_x, min_y, max_x, max_y = polygon.bounds
            rows: list[list[object]] = []
            y = min_y
            while y <= max_y + 1e-9:
                row_points = []
                x = min_x
                while x <= max_x + 1e-9:
                    point = Point(x, y)
                    if polygon.covers(point):
                        row_points.append(point)
                    x += x_spacing_meters
                if len(rows) % 2:
                    row_points.reverse()
                rows.append(row_points)
                y += y_spacing_meters
            for point in (point for row_points in rows for point in row_points):
                grid_records.append((name, source_index, point))

    if not grid_records:
        raise ValueError("No grid waypoints were created. Use a smaller spacing or larger polygon.")

    grid_frame = gpd.GeoDataFrame(
        {"name": [name for name, _source_index, _point in grid_records], "source_index": [source_index for _name, source_index, _point in grid_records]},
        geometry=[point for _name, _source_index, point in grid_records],
        crs=metric_crs,
    ).to_crs("EPSG:4326")
    return [
        MissionPoint(lon=float(row.geometry.x), lat=float(row.geometry.y), name=str(row.name), source_index=int(row.source_index))
        for row in grid_frame.itertuples()
    ]


def _read_kml_polygons(source_kml: Path):
    try:
        from shapely.geometry import Polygon
    except ImportError as exc:
        raise RuntimeError("Reading KML polygons requires shapely. Install the conda environment from environment.yml.") from exc

    tree = ET.parse(source_kml)
    root = tree.getroot()
    polygons = []
    for placemark_index, placemark in enumerate(root.findall(".//kml:Placemark", NS), start=1):
        name_element = placemark.find("kml:name", NS)
        name = (name_element.text or "").strip() if name_element is not None else str(placemark_index)
        for coordinates_node in placemark.findall(".//kml:Polygon//kml:outerBoundaryIs/kml:LinearRing/kml:coordinates", NS):
            coords = parse_coordinates(coordinates_node.text)
            if len(coords) < 4:
                continue
            polygon = Polygon([(lon, lat) for lon, lat, _alt in coords])
            if polygon.is_valid and not polygon.is_empty:
                polygons.append((name, polygon))
    if not polygons:
        raise ValueError(f"No Polygon coordinates found in {source_kml}")
    return polygons


def _iter_polygons(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif geometry.geom_type == "MultiPolygon":
        yield from geometry.geoms


def _read_kml_points(source_kml: Path) -> list[MissionPoint]:
    tree = ET.parse(source_kml)
    root = tree.getroot()
    path_points: list[MissionPoint] = []

    for line_coordinates in root.findall(".//kml:LineString/kml:coordinates", NS):
        for lon, lat, alt in parse_coordinates(line_coordinates.text):
            path_points.append(MissionPoint(lon=lon, lat=lat, source_altitude=alt))

    if path_points:
        return path_points

    points: list[MissionPoint] = []

    for placemark in root.findall(".//kml:Placemark", NS):
        name_element = placemark.find("kml:name", NS)
        name = (name_element.text or "").strip() if name_element is not None else ""
        for point_coordinates in placemark.findall(".//kml:Point/kml:coordinates", NS):
            for lon, lat, alt in parse_coordinates(point_coordinates.text):
                points.append(MissionPoint(lon=lon, lat=lat, source_altitude=alt, name=name))

    if points:
        return order_points_logically(points)

    if not points:
        raise ValueError(f"No Point or LineString coordinates found in {source_kml}")
    return points


def _read_shp_points(source_shp: Path) -> list[MissionPoint]:
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise RuntimeError("Reading SHP files requires geopandas. Install the conda environment from environment.yml.") from exc

    frame = gpd.read_file(source_shp)
    if frame.empty:
        raise ValueError(f"No features found in {source_shp}")
    if frame.crs is not None and str(frame.crs).upper() not in {"EPSG:4326", "WGS84"}:
        frame = frame.to_crs("EPSG:4326")

    points: list[MissionPoint] = []
    has_path_geometry = False
    for row_index, row in frame.iterrows():
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            continue
        if geometry.geom_type in {"LineString", "MultiLineString", "Polygon", "MultiPolygon"}:
            has_path_geometry = True
        name = str(row.get("name", row.get("Name", row_index)))
        for lon, lat in _iter_geometry_lon_lat(geometry):
            points.append(MissionPoint(lon=float(lon), lat=float(lat), name=name))
    if not points:
        raise ValueError(f"No point coordinates could be read from {source_shp}")
    return points if has_path_geometry else order_points_logically(points)


def order_points_logically(points: list[MissionPoint]) -> list[MissionPoint]:
    """Order point-only inputs with a nearest-neighbor path starting from the first point."""
    if len(points) < 3:
        return points

    ordered = [points[0]]
    remaining = list(points[1:])
    while remaining:
        current = ordered[-1]
        next_index = min(
            range(len(remaining)),
            key=lambda index: _point_distance_meters(current, remaining[index]),
        )
        ordered.append(remaining.pop(next_index))
    return ordered


def generate_buffer_grid_points(
    points: list[MissionPoint],
    radius_meters: float,
    x_spacing_meters: float,
    y_spacing_meters: float,
) -> list[MissionPoint]:
    """Create a snake-ordered grid of points inside a circular buffer around each source point."""
    if radius_meters <= 0:
        raise ValueError("Buffer radius must be greater than 0 meters.")
    if x_spacing_meters <= 0 or y_spacing_meters <= 0:
        raise ValueError("Waypoint spacing must be greater than 0 meters.")

    grid_points: list[MissionPoint] = []
    for source_index, center in enumerate(points, start=1):
        meters_per_degree_lat = 111_320.0
        meters_per_degree_lon = max(1e-9, meters_per_degree_lat * math.cos(math.radians(center.lat)))
        y_steps = max(0, math.floor(radius_meters / y_spacing_meters))

        rows: list[list[MissionPoint]] = []
        for y_step in range(-y_steps, y_steps + 1):
            dy = y_step * y_spacing_meters
            max_dx = math.sqrt(max(0.0, radius_meters**2 - dy**2))
            x_steps = max(0, math.floor(max_dx / x_spacing_meters))
            row: list[MissionPoint] = []
            for x_step in range(-x_steps, x_steps + 1):
                dx = x_step * x_spacing_meters
                if math.hypot(dx, dy) > radius_meters + 1e-9:
                    continue
                row.append(
                    MissionPoint(
                        lon=center.lon + dx / meters_per_degree_lon,
                        lat=center.lat + dy / meters_per_degree_lat,
                        source_altitude=center.source_altitude,
                        name=center.name,
                        source_index=source_index,
                    )
                )
            if (y_step + y_steps) % 2:
                row.reverse()
            rows.append(row)
        grid_points.extend(point for row in rows for point in row)

    if not grid_points:
        raise ValueError("No grid waypoints were created. Use a smaller spacing or larger radius.")
    return grid_points


def _point_distance_meters(a: MissionPoint, b: MissionPoint) -> float:
    lon1, lat1 = math.radians(a.lon), math.radians(a.lat)
    lon2, lat2 = math.radians(b.lon), math.radians(b.lat)
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6_371_000 * 2 * math.asin(math.sqrt(h))


def _iter_geometry_lon_lat(geometry):
    geom_type = geometry.geom_type
    if geom_type == "Point":
        yield geometry.x, geometry.y
    elif geom_type == "MultiPoint":
        for point in geometry.geoms:
            yield point.x, point.y
    elif geom_type == "LineString":
        yield from geometry.coords
    elif geom_type == "MultiLineString":
        for line in geometry.geoms:
            yield from line.coords
    elif geom_type == "Polygon":
        yield from geometry.exterior.coords
    elif geom_type == "MultiPolygon":
        for polygon in geometry.geoms:
            yield from polygon.exterior.coords


def build_altitude_profile(
    points: list[MissionPoint],
    settings: MissionSettings,
    actions: list[MissionAction] | tuple[MissionAction, ...],
) -> list[MissionWaypoint]:
    waypoints: list[MissionWaypoint] = []
    waypoint_actions = tuple(action for action in actions if action.enabled)
    for source_index, point in enumerate(points, start=1):
        point_source_index = point.source_index or source_index
        if settings.altitude_profile:
            waypoints.extend(
                [
                    MissionWaypoint(point.lon, point.lat, settings.flight_height, (), point_source_index, point.name),
                    MissionWaypoint(point.lon, point.lat, settings.photo_height, waypoint_actions, point_source_index, point.name),
                    MissionWaypoint(point.lon, point.lat, settings.flight_height, (), point_source_index, point.name),
                ]
            )
        else:
            waypoints.append(MissionWaypoint(point.lon, point.lat, settings.photo_height, waypoint_actions, point_source_index, point.name))
    return waypoints


def haversine_meters(a: MissionWaypoint, b: MissionWaypoint) -> float:
    lon1, lat1 = math.radians(a.lon), math.radians(a.lat)
    lon2, lat2 = math.radians(b.lon), math.radians(b.lat)
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    horizontal = 6_371_000 * 2 * math.asin(math.sqrt(h))
    vertical = b.height - a.height
    return math.hypot(horizontal, vertical)


def total_distance_meters(waypoints: list[MissionWaypoint]) -> float:
    return sum(haversine_meters(a, b) for a, b in zip(waypoints, waypoints[1:]))


def _document_root() -> tuple[ET.Element, ET.Element]:
    root = ET.Element(_kml("kml"))
    document = ET.SubElement(root, _kml("Document"))
    return root, document


def _add_mission_config(document: ET.Element, settings: MissionSettings) -> None:
    mission = _sub(document, "missionConfig")
    _sub(mission, "flyToWaylineMode", "safely")
    _sub(mission, "finishAction", settings.finish_action)
    _sub(mission, "exitOnRCLost", "executeLostAction")
    _sub(mission, "executeRCLostAction", "goBack")
    _sub(mission, "takeOffSecurityHeight", format_number(settings.takeoff_security_height))
    _sub(mission, "globalTransitionalSpeed", format_number(settings.transitional_speed))
    drone = _sub(mission, "droneInfo")
    _sub(drone, "droneEnumValue", settings.drone_enum_value)
    _sub(drone, "droneSubEnumValue", 0)
    payload = _sub(mission, "payloadInfo")
    _sub(payload, "payloadEnumValue", settings.payload_enum_value)
    _sub(payload, "payloadSubEnumValue", 0)
    _sub(payload, "payloadPositionIndex", 0)


def _add_action_group(placemark: ET.Element, index: int, actions: tuple[MissionAction, ...]) -> None:
    enabled_actions = [action for action in actions if action.enabled]
    if not enabled_actions:
        return
    group = _sub(placemark, "actionGroup")
    _sub(group, "actionGroupId", index)
    _sub(group, "actionGroupStartIndex", index)
    _sub(group, "actionGroupEndIndex", index)
    _sub(group, "actionGroupMode", "sequence")
    trigger = _sub(group, "actionTrigger")
    _sub(trigger, "actionTriggerType", "reachPoint")
    for action_id, action in enumerate(enabled_actions):
        _add_action_node(group, action_id, action)


def _add_action_node(group: ET.Element, action_id: int, action: MissionAction) -> None:
    action_node = _sub(group, "action")
    _sub(action_node, "actionId", action_id)
    _sub(action_node, "actionActuatorFunc", action.actuator_func)
    params = _sub(action_node, "actionActuatorFuncParam")
    action_uuid = str(uuid.uuid4()) if action.actuator_func == "orientedShoot" else ""
    for key, value in action.params:
        if action.actuator_func == "orientedShoot" and key in {"actionUUID", "orientedFilePath"}:
            value = action_uuid
        _sub(params, key, value)


def _add_template_placemark(folder: ET.Element, index: int, waypoint: MissionWaypoint) -> None:
    placemark = ET.SubElement(folder, _kml("Placemark"))
    point = ET.SubElement(placemark, _kml("Point"))
    ET.SubElement(point, _kml("coordinates")).text = f"\n            {waypoint.lon:.14f},{waypoint.lat:.14f}\n          "
    _sub(placemark, "index", index)
    _sub(placemark, "ellipsoidHeight", format_number(waypoint.height))
    _sub(placemark, "height", format_number(waypoint.height))
    _sub(placemark, "useGlobalSpeed", 1)
    _sub(placemark, "useGlobalHeadingParam", 1)
    _sub(placemark, "useGlobalTurnParam", 1)
    _sub(placemark, "useStraightLine", 0)
    _add_action_group(placemark, index, waypoint.actions)
    _sub(placemark, "isRisky", 0)


def _add_wayline_placemark(folder: ET.Element, index: int, waypoint: MissionWaypoint, settings: MissionSettings) -> None:
    placemark = ET.SubElement(folder, _kml("Placemark"))
    point = ET.SubElement(placemark, _kml("Point"))
    ET.SubElement(point, _kml("coordinates")).text = f"\n            {waypoint.lon:.14f},{waypoint.lat:.14f}\n          "
    _sub(placemark, "index", index)
    _sub(placemark, "executeHeight", format_number(waypoint.height))
    _sub(placemark, "waypointSpeed", format_number(settings.flight_speed))
    heading = _sub(placemark, "waypointHeadingParam")
    _sub(heading, "waypointHeadingMode", "followWayline")
    _sub(heading, "waypointHeadingAngle", 0)
    _sub(heading, "waypointPoiPoint", "0.000000,0.000000,0.000000")
    _sub(heading, "waypointHeadingAngleEnable", 0)
    _sub(heading, "waypointHeadingPoiIndex", 0)
    turn = _sub(placemark, "waypointTurnParam")
    _sub(turn, "waypointTurnMode", "toPointAndStopWithDiscontinuityCurvature")
    _sub(turn, "waypointTurnDampingDist", 0)
    _sub(placemark, "useStraightLine", 1)
    _add_action_group(placemark, index, waypoint.actions)
    gimbal = _sub(placemark, "waypointGimbalHeadingParam")
    _sub(gimbal, "waypointGimbalPitchAngle", 0)
    _sub(gimbal, "waypointGimbalYawAngle", 0)
    _sub(placemark, "isRisky", 0)
    _sub(placemark, "waypointWorkType", 0)


def build_template_tree(waypoints: list[MissionWaypoint], settings: MissionSettings) -> ET.ElementTree:
    root, document = _document_root()
    now_ms = int(time.time() * 1000)
    _sub(document, "createTime", now_ms)
    _sub(document, "updateTime", now_ms)
    _add_mission_config(document, settings)
    folder = ET.SubElement(document, _kml("Folder"))
    _sub(folder, "templateType", "waypoint")
    _sub(folder, "templateId", 0)
    coords = _sub(folder, "waylineCoordinateSysParam")
    _sub(coords, "coordinateMode", "WGS84")
    _sub(coords, "heightMode", "relativeToStartPoint")
    _sub(coords, "positioningType", "GPS")
    _sub(folder, "autoFlightSpeed", format_number(settings.flight_speed))
    _sub(folder, "globalHeight", format_number(settings.flight_height))
    _sub(folder, "caliFlightEnable", 0)
    _sub(folder, "gimbalPitchMode", "manual")
    heading = _sub(folder, "globalWaypointHeadingParam")
    _sub(heading, "waypointHeadingMode", "followWayline")
    _sub(heading, "waypointHeadingAngle", 0)
    _sub(heading, "waypointPoiPoint", "0.000000,0.000000,0.000000")
    _sub(heading, "waypointHeadingPoiIndex", 0)
    _sub(folder, "globalWaypointTurnMode", "toPointAndStopWithDiscontinuityCurvature")
    _sub(folder, "globalUseStraightLine", 1)
    for index, waypoint in enumerate(waypoints):
        _add_template_placemark(folder, index, waypoint)
    payload = _sub(folder, "payloadParam")
    _sub(payload, "payloadPositionIndex", 0)
    _sub(payload, "meteringMode", "average")
    _sub(payload, "dewarpingEnable", 0)
    _sub(payload, "returnMode", "singleReturnStrongest")
    _sub(payload, "samplingRate", 240000)
    _sub(payload, "scanningMode", "nonRepetitive")
    _sub(payload, "modelColoringEnable", 0)
    return ET.ElementTree(root)


def build_waylines_tree(waypoints: list[MissionWaypoint], settings: MissionSettings) -> ET.ElementTree:
    root, document = _document_root()
    _add_mission_config(document, settings)
    folder = ET.SubElement(document, _kml("Folder"))
    distance = total_distance_meters(waypoints)
    _sub(folder, "templateId", 0)
    _sub(folder, "executeHeightMode", "relativeToStartPoint")
    _sub(folder, "waylineId", 0)
    _sub(folder, "distance", f"{distance:.2f}")
    _sub(folder, "duration", f"{distance / settings.flight_speed:.2f}" if settings.flight_speed > 0 else "0")
    _sub(folder, "autoFlightSpeed", format_number(settings.flight_speed))
    for index, waypoint in enumerate(waypoints):
        _add_wayline_placemark(folder, index, waypoint, settings)
    return ET.ElementTree(root)


def write_xml(tree: ET.ElementTree, path: Path) -> None:
    ET.indent(tree, space="  ")
    tree.write(path, encoding="UTF-8", xml_declaration=True)


def build_kmz_from_waypoints(
    waypoints: list[MissionWaypoint],
    output_kmz: Path,
    settings: MissionSettings | None = None,
) -> tuple[int, int]:
    settings = settings or MissionSettings()
    if not waypoints:
        raise ValueError("No waypoints to export.")

    with tempfile.TemporaryDirectory() as tmp_name:
        tmp_dir = Path(tmp_name)
        wpmz_dir = tmp_dir / "wpmz"
        wpmz_dir.mkdir(parents=True, exist_ok=True)
        write_xml(build_template_tree(waypoints, settings), wpmz_dir / "template.kml")
        write_xml(build_waylines_tree(waypoints, settings), wpmz_dir / "waylines.wpml")

        output_kmz = Path(output_kmz)
        output_kmz.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_kmz, "w", compression=zipfile.ZIP_DEFLATED) as kmz:
            for file_path in sorted(tmp_dir.rglob("*")):
                if file_path.is_file():
                    kmz.write(file_path, file_path.relative_to(tmp_dir).as_posix())

    source_count = len({wp.source_index for wp in waypoints if wp.source_index is not None}) or len(waypoints)
    return source_count, len(waypoints)


def build_kmz(
    source_path: Path,
    output_kmz: Path,
    flight_height: float = 5.0,
    photo_height: float = 2.0,
    *,
    flight_speed: float = 5.0,
    action: WaypointAction | None = None,
    altitude_profile: bool = True,
) -> tuple[int, int]:
    settings = MissionSettings(
        flight_height=flight_height,
        photo_height=photo_height,
        flight_speed=flight_speed,
        altitude_profile=altitude_profile,
    )
    actions = [action or ACTION_CATALOG["orientedShoot"]]
    points = read_source_points(source_path)
    waypoints = build_altitude_profile(points, settings, actions)
    return build_kmz_from_waypoints(waypoints, output_kmz, settings)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a DJI Pilot 2 waypoint KMZ from KML, KMZ, or SHP points.")
    parser.add_argument("--source", default=Path("Data/KillalaExpeirment_POI_path.kml"), type=Path, help="Source KML, KMZ, or SHP.")
    parser.add_argument("--output", default=Path("Output/mission.kmz"), type=Path, help="Output KMZ path.")
    parser.add_argument("--flight-height", default=5.0, type=float, help="Height in meters used between points.")
    parser.add_argument("--photo-height", default=2.0, type=float, help="Height in meters used for photo actions.")
    parser.add_argument("--flight-speed", default=5.0, type=float, help="Waypoint flight speed in m/s.")
    parser.add_argument("--no-altitude-profile", action="store_true", help="Use one photo waypoint per source point.")
    args = parser.parse_args()

    source_count, waypoint_count = build_kmz(
        args.source,
        args.output,
        args.flight_height,
        args.photo_height,
        flight_speed=args.flight_speed,
        action=ACTION_CATALOG["orientedShoot"],
        altitude_profile=not args.no_altitude_profile,
    )
    print(f"Created {args.output} with {waypoint_count} DJI waypoints from {source_count} source points.")


if __name__ == "__main__":
    main()
