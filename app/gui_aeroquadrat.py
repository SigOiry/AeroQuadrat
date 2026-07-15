from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import messagebox, ttk
from tkinter.filedialog import asksaveasfilename, askopenfilename

try:
    import tkintermapview
except ImportError:  # pragma: no cover - handled in UI startup
    tkintermapview = None

from build_instruction_kmz import (
    ACTION_CATALOG,
    ACTION_LABELS,
    MissionAction,
    MissionSettings,
    build_altitude_profile,
    build_kmz_from_waypoints,
    read_source_points,
)


OSM_TILE = "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png"
ESRI_SATELLITE_TILE = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
MAP_MAX_ZOOM = 22
LOADED_POINTS_ZOOM = 20
ACTION_UI_FIELDS = {
    "orientedShoot": (
        ("gimbalPitchRotateAngle", "Camera angle", "-90"),
        ("aircraftHeading", "Drone orientation", "0"),
        ("focalLength", "Zoom", "1"),
    ),
}
ZOOM_BASE_FOCAL_LENGTH = 24.0


class AeroQuadratApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("AeroQuadrat - DJI Pilot 2 KMZ Builder")
        self.repo_root = Path(__file__).resolve().parents[1]

        self.source_points = []
        self.map_markers = []
        self.map_path = None
        self.point_icon = None
        self.selected_index = None
        self.mission_actions: list[MissionAction] = []
        self._input_load_after_id = None
        self._loaded_input_path = ""

        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar(value=str(self.repo_root / "Output" / "mission.kmz"))
        self.status_text = tk.StringVar(value="Load a KML, KMZ, or SHP file to begin.")
        self.map_background = tk.StringVar(value="OpenStreetMap")
        self.drone_model = tk.StringVar(value="Mavic 3E RGB")
        self.return_to_travel_height = tk.BooleanVar(value=True)
        self.trajectory_expanded = tk.BooleanVar(value=False)
        self.waypoint_options_expanded = tk.BooleanVar(value=False)

        self.flight_height = tk.DoubleVar(value=5.0)
        self.photo_height = tk.DoubleVar(value=2.0)
        self.flight_speed = tk.DoubleVar(value=5.0)
        self.action_label_to_key = {ACTION_LABELS.get(key, key): key for key in ACTION_CATALOG}
        self.selected_action_type = tk.StringVar(value=next(iter(self.action_label_to_key)))

        self._configure_style()
        self._build_layout()
        self._bind_validation()
        self._apply_window_size()
        self.center_window()

    def _configure_style(self) -> None:
        try:
            style = ttk.Style()
            style.theme_use("vista" if sys.platform.startswith("win") else "clam")
            style.configure("TLabel", padding=4)
            style.configure("TEntry", padding=2)
            style.configure("TButton", padding=6)
            style.configure("TLabelframe", padding=10)
            style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))
            style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"))
        except Exception:
            pass

    def _get_screen_info(self):
        if sys.platform.startswith("win"):
            try:
                self.root.update_idletasks()

                class _RECT(ctypes.Structure):
                    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

                class _MONITORINFO(ctypes.Structure):
                    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]

                monitor = ctypes.windll.user32.MonitorFromWindow(self.root.winfo_id(), 0x00000002)
                info = _MONITORINFO()
                info.cbSize = ctypes.sizeof(_MONITORINFO)
                ctypes.windll.user32.GetMonitorInfoW(monitor, ctypes.byref(info))
                return info.rcWork.left, info.rcWork.top, info.rcWork.right - info.rcWork.left, info.rcWork.bottom - info.rcWork.top
            except Exception:
                pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _apply_window_size(self) -> None:
        _, _, screen_width, screen_height = self._get_screen_info()
        width = min(max(1180, int(screen_width * 0.86)), int(screen_width * 0.94))
        height = min(max(760, int(screen_height * 0.82)), int(screen_height * 0.90))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(980, 680)

    def center_window(self) -> None:
        self.root.update_idletasks()
        left, top, screen_width, screen_height = self._get_screen_info()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        self.root.geometry(f"{width}x{height}+{left + (screen_width - width) // 2}+{top + (screen_height - height) // 3}")

    def _build_layout(self) -> None:
        main = ttk.Frame(self.root, padding=10)
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=0)
        main.rowconfigure(1, weight=1)

        file_bar = ttk.Frame(main)
        file_bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        file_bar.columnconfigure(1, weight=1)
        ttk.Label(file_bar, text="Waypoint file").grid(row=0, column=0, sticky="w")
        ttk.Entry(file_bar, textvariable=self.input_path).grid(row=0, column=1, sticky="ew", padx=(4, 8))
        ttk.Button(file_bar, text="Browse", command=self.browse_input).grid(row=0, column=2)

        map_frame = ttk.Frame(main)
        map_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        map_frame.columnconfigure(0, weight=1)
        map_frame.rowconfigure(1, weight=1)
        map_controls = ttk.Frame(map_frame)
        map_controls.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(map_controls, text="Map").pack(side="left")
        self.map_background_combo = ttk.Combobox(
            map_controls,
            textvariable=self.map_background,
            values=("OpenStreetMap", "Satellite"),
            state="readonly",
            width=18,
        )
        self.map_background_combo.pack(side="left", padx=(6, 0))

        if tkintermapview is None:
            self.map_widget = ttk.Label(map_frame, text="Install tkintermapview to display the map.", anchor="center")
        else:
            self.map_widget = tkintermapview.TkinterMapView(map_frame, corner_radius=0)
            self.point_icon = self._create_point_icon()
            self.map_widget.set_tile_server(OSM_TILE, max_zoom=MAP_MAX_ZOOM)
            self.map_widget.set_position(46.2276, 2.2137)
            self.map_widget.set_zoom(5)
        self.map_widget.grid(row=1, column=0, sticky="nsew")

        side = ttk.Frame(main)
        side.grid(row=1, column=1, sticky="nsew")
        side.columnconfigure(0, weight=1)
        self._build_drone_panel(side)
        self._build_trajectory_panel(side)
        self._build_waypoint_panel(side)
        self._build_export_panel(side)

        ttk.Label(main, textvariable=self.status_text, anchor="w").grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def _build_drone_panel(self, parent: ttk.Frame) -> None:
        panel = ttk.LabelFrame(parent, text="Drone")
        panel.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        panel.columnconfigure(1, weight=1)
        ttk.Label(panel, text="Model").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            panel,
            textvariable=self.drone_model,
            values=("Mavic 3E RGB",),
            state="readonly",
            width=18,
        ).grid(row=0, column=1, sticky="ew")

    def _make_collapsible_section(self, parent: ttk.Frame, row: int, title: str, expanded_var: tk.BooleanVar) -> ttk.LabelFrame:
        outer = ttk.Frame(parent)
        outer.grid(row=row, column=0, sticky="ew", pady=(0, 8))
        outer.columnconfigure(0, weight=1)
        body = ttk.LabelFrame(outer, text=title)
        body.columnconfigure(1, weight=1)
        header = ttk.Button(outer, command=lambda: self._toggle_collapsible(expanded_var, body, header, title))
        header.grid(row=0, column=0, sticky="ew")
        self._sync_collapsible(expanded_var, body, header, title)
        return body

    def _toggle_collapsible(self, expanded_var: tk.BooleanVar, body: ttk.LabelFrame, header: ttk.Button, title: str) -> None:
        expanded_var.set(not expanded_var.get())
        self._sync_collapsible(expanded_var, body, header, title)

    def _sync_collapsible(self, expanded_var: tk.BooleanVar, body: ttk.LabelFrame, header: ttk.Button, title: str) -> None:
        if expanded_var.get():
            header.configure(text=f"v  {title}")
            body.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        else:
            header.configure(text=f">  {title}")
            body.grid_remove()

    def _build_trajectory_panel(self, parent: ttk.Frame) -> None:
        panel = self._make_collapsible_section(parent, 1, "Trajectory Options", self.trajectory_expanded)
        fields = (
            ("Travel height (m)", self.flight_height),
            ("Flight speed (m/s)", self.flight_speed),
        )
        for row, (label, var) in enumerate(fields):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w")
            ttk.Entry(panel, textvariable=var, width=12).grid(row=row, column=1, sticky="ew")
        ttk.Checkbutton(panel, text="Return to travel height after each point", variable=self.return_to_travel_height).grid(
            row=len(fields), column=0, columnspan=2, sticky="w", pady=(4, 0)
        )

    def _build_waypoint_panel(self, parent: ttk.Frame) -> None:
        panel = self._make_collapsible_section(parent, 2, "Waypoint Options", self.waypoint_options_expanded)
        panel.columnconfigure(0, weight=1)
        panel.columnconfigure(1, weight=1)

        ttk.Label(panel, text="Photo height (m)").grid(row=0, column=0, sticky="w")
        ttk.Entry(panel, textvariable=self.photo_height, width=12).grid(row=0, column=1, sticky="ew")

        ttk.Label(panel, text="Add action").grid(row=1, column=0, sticky="w", pady=(8, 0))
        action_menu = ttk.Combobox(
            panel,
            textvariable=self.selected_action_type,
            values=tuple(self.action_label_to_key.keys()),
            state="readonly",
            width=18,
        )
        action_menu.grid(row=1, column=1, sticky="ew", pady=(8, 0))
        ttk.Button(panel, text="Configure and add", command=self.configure_selected_action).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )

        list_frame = ttk.Frame(panel)
        list_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        list_frame.columnconfigure(0, weight=1)
        self.action_list = tk.Listbox(list_frame, height=7, exportselection=False)
        self.action_list.grid(row=0, column=0, sticky="ew")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.action_list.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.action_list.configure(yscrollcommand=scroll.set)

        buttons = ttk.Frame(panel)
        buttons.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        ttk.Button(buttons, text="Remove selected", command=self.remove_selected_action).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        ttk.Button(buttons, text="Clear actions", command=self.clear_actions).grid(row=0, column=1, sticky="ew", padx=(4, 0))

    def _build_export_panel(self, parent: ttk.Frame) -> None:
        panel = ttk.LabelFrame(parent, text="Export")
        panel.grid(row=3, column=0, sticky="ew")
        panel.columnconfigure(0, weight=1)
        ttk.Entry(panel, textvariable=self.output_path).grid(row=0, column=0, sticky="ew")
        ttk.Button(panel, text="Save as", command=self.browse_output).grid(row=0, column=1, padx=(6, 0))
        ttk.Button(panel, text="Create KMZ", command=self.create_kmz, style="Primary.TButton").grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def _bind_validation(self) -> None:
        self.map_background.trace_add("write", lambda *_: self.apply_map_background())
        self.input_path.trace_add("write", lambda *_: self.schedule_input_load())
        for var in (
            self.flight_height,
            self.photo_height,
            self.flight_speed,
            self.return_to_travel_height,
        ):
            var.trace_add("write", lambda *_: self._update_status_counts())

    def browse_input(self) -> None:
        path = askopenfilename(
            title="Select waypoint file",
            filetypes=(("Waypoint files", "*.kml *.kmz *.shp"), ("KML", "*.kml"), ("KMZ", "*.kmz"), ("Shapefile", "*.shp"), ("All files", "*.*")),
        )
        if path:
            self.input_path.set(path)
            self.load_waypoints()

    def schedule_input_load(self) -> None:
        if self._input_load_after_id is not None:
            self.root.after_cancel(self._input_load_after_id)
        self._input_load_after_id = self.root.after(500, self.load_waypoints_if_ready)

    def load_waypoints_if_ready(self) -> None:
        self._input_load_after_id = None
        raw_path = self.input_path.get().strip()
        if not raw_path or raw_path == self._loaded_input_path:
            return
        path = Path(raw_path)
        if path.suffix.lower() not in {".kml", ".kmz", ".shp"} or not path.exists():
            return
        self.load_waypoints()

    def browse_output(self) -> None:
        path = asksaveasfilename(
            title="Save DJI KMZ",
            defaultextension=".kmz",
            filetypes=(("KMZ files", "*.kmz"), ("All files", "*.*")),
            initialfile="mission.kmz",
        )
        if path:
            self.output_path.set(path)

    def load_waypoints(self) -> None:
        try:
            path = Path(self.input_path.get())
            if not path.exists():
                raise FileNotFoundError("Select an existing waypoint file.")
            self.source_points = read_source_points(path)
            self._loaded_input_path = str(path)
        except Exception as exc:
            messagebox.showerror("Cannot load waypoints", str(exc), parent=self.root)
            return

        self._refresh_map()
        self._update_status_counts()

    def _refresh_map(self) -> None:
        if tkintermapview is None:
            return
        if self.map_path is not None:
            self.map_path.delete()
            self.map_path = None
        for marker in self.map_markers:
            marker.delete()
        self.map_markers.clear()
        if len(self.source_points) > 1:
            self.map_path = self.map_widget.set_path(
                [(point.lat, point.lon) for point in self.source_points],
                color="#1f6feb",
                width=3,
            )
        for index, point in enumerate(self.source_points):
            marker = self.map_widget.set_marker(
                point.lat,
                point.lon,
                text=None,
                icon=self.point_icon,
                icon_anchor="center",
                command=lambda _m, i=index: self.select_waypoint(i),
            )
            self.map_markers.append(marker)
        if self.source_points:
            avg_lat = sum(point.lat for point in self.source_points) / len(self.source_points)
            avg_lon = sum(point.lon for point in self.source_points) / len(self.source_points)
            self.map_widget.set_position(avg_lat, avg_lon)
            self.map_widget.set_zoom(LOADED_POINTS_ZOOM)

    def apply_map_background(self) -> None:
        if tkintermapview is None:
            return
        if self.map_background.get() == "Satellite":
            self.map_widget.set_tile_server(ESRI_SATELLITE_TILE, max_zoom=MAP_MAX_ZOOM)
        else:
            self.map_widget.set_tile_server(OSM_TILE, max_zoom=MAP_MAX_ZOOM)

    def _create_point_icon(self) -> tk.PhotoImage:
        size = 9
        icon = tk.PhotoImage(width=size, height=size)
        center = size // 2
        for y in range(size):
            for x in range(size):
                distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5
                if distance <= 2.8:
                    icon.put("#e84d2a", (x, y))
                elif 2.8 < distance <= 3.8:
                    icon.put("#572016", (x, y))
        return icon

    def select_waypoint(self, index: int) -> None:
        self.selected_index = index
        self.status_text.set(f"Point {index + 1} selected on map. Actions are applied to all points.")

    def configure_selected_action(self) -> None:
        action_key = self.action_label_to_key.get(self.selected_action_type.get(), self.selected_action_type.get())
        base_action = ACTION_CATALOG.get(action_key)
        if base_action is None:
            return
        configured = self._open_action_popup(base_action)
        if configured is None:
            return
        self.mission_actions.append(configured)
        self._refresh_action_list()
        self._update_status_counts()

    def _open_action_popup(self, action: MissionAction) -> MissionAction | None:
        popup = tk.Toplevel(self.root)
        popup.title(ACTION_LABELS.get(action.actuator_func, action.actuator_func))
        popup.transient(self.root)
        popup.grab_set()
        popup.resizable(False, True)

        container = ttk.Frame(popup, padding=12)
        container.grid(row=0, column=0, sticky="nsew")
        container.columnconfigure(1, weight=1)
        ttk.Label(
            container,
            text=ACTION_LABELS.get(action.actuator_func, action.actuator_func),
            font=("Segoe UI", 10, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        value_vars: dict[str, tk.StringVar] = {}
        params_by_key = dict(action.params)
        visible_fields = ACTION_UI_FIELDS.get(
            action.actuator_func,
            tuple((key, key, "" if value is None else str(value)) for key, value in action.params),
        )
        for row, (key, label, default) in enumerate(visible_fields, start=1):
            ttk.Label(container, text=label).grid(row=row, column=0, sticky="w")
            display_value = self._action_param_to_display_value(key, params_by_key.get(key, default), default)
            var = tk.StringVar(value=display_value)
            value_vars[key] = var
            ttk.Entry(container, textvariable=var, width=26).grid(row=row, column=1, sticky="ew", padx=(8, 0))

        result: dict[str, MissionAction | None] = {"action": None}

        def on_ok() -> None:
            try:
                params = dict(action.params)
                for key, var in value_vars.items():
                    params[key] = self._display_value_to_action_param(key, var.get())
            except ValueError as exc:
                messagebox.showerror("Invalid action parameter", str(exc), parent=popup)
                return
            result["action"] = action.with_params(params)
            popup.destroy()

        actions = ttk.Frame(container)
        actions.grid(row=len(visible_fields) + 1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        actions.columnconfigure(0, weight=1)
        ttk.Button(actions, text="Cancel", command=popup.destroy).grid(row=0, column=0, sticky="w")
        ttk.Button(actions, text="Add action", command=on_ok, style="Primary.TButton").grid(row=0, column=1, sticky="e")

        popup.update_idletasks()
        x_pos = self.root.winfo_x() + max(40, (self.root.winfo_width() - popup.winfo_width()) // 2)
        y_pos = self.root.winfo_y() + max(40, (self.root.winfo_height() - popup.winfo_height()) // 3)
        popup.geometry(f"+{x_pos}+{y_pos}")
        popup.wait_window()
        return result["action"]

    def _action_param_to_display_value(self, key: str, value: object, default: str) -> str:
        if key != "focalLength":
            return str(value if value not in (None, "") else default)
        try:
            zoom = float(value) / ZOOM_BASE_FOCAL_LENGTH
        except (TypeError, ValueError):
            return str(default)
        return str(int(zoom)) if zoom.is_integer() else f"{zoom:g}"

    def _display_value_to_action_param(self, key: str, value: str) -> str:
        if key != "focalLength":
            return str(value)
        zoom = float(value)
        if zoom <= 0:
            raise ValueError("Zoom must be greater than 0.")
        focal_length = zoom * ZOOM_BASE_FOCAL_LENGTH
        return str(int(focal_length)) if focal_length.is_integer() else f"{focal_length:g}"

    def _refresh_action_list(self) -> None:
        self.action_list.delete(0, tk.END)
        for index, action in enumerate(self.mission_actions, start=1):
            label = ACTION_LABELS.get(action.actuator_func, action.actuator_func)
            params = dict(action.params)
            summary_parts = []
            for key, field_label, _default in ACTION_UI_FIELDS.get(action.actuator_func, ()):
                value = params.get(key)
                if value not in (None, ""):
                    value = self._action_param_to_display_value(key, value, "")
                    summary_parts.append(f"{field_label}={value}")
            summary = ", ".join(summary_parts[:3])
            self.action_list.insert(tk.END, f"{index:02d}. {label}" + (f" ({summary})" if summary else ""))

    def remove_selected_action(self) -> None:
        selection = self.action_list.curselection()
        if not selection:
            return
        del self.mission_actions[int(selection[0])]
        self._refresh_action_list()
        self._update_status_counts()

    def clear_actions(self) -> None:
        self.mission_actions.clear()
        self._refresh_action_list()
        self._update_status_counts()

    def _settings(self) -> MissionSettings:
        return MissionSettings(
            flight_height=float(self.flight_height.get()),
            photo_height=float(self.photo_height.get()),
            flight_speed=float(self.flight_speed.get()),
            altitude_profile=bool(self.return_to_travel_height.get()),
        )

    def create_kmz(self) -> None:
        try:
            if not self.source_points:
                raise ValueError("Load waypoints before creating the KMZ.")
            output = Path(self.output_path.get())
            if output.suffix.lower() != ".kmz":
                output = output.with_suffix(".kmz")
                self.output_path.set(str(output))
            settings = self._settings()
            waypoints = []
            for index, point in enumerate(self.source_points):
                waypoints.extend(
                    replace(waypoint, source_index=index + 1)
                    for waypoint in build_altitude_profile([point], settings, self.mission_actions)
                )
            source_count, waypoint_count = build_kmz_from_waypoints(waypoints, output, settings)
        except Exception as exc:
            messagebox.showerror("Cannot create KMZ", str(exc), parent=self.root)
            return
        self.status_text.set(f"Created {output} with {waypoint_count} DJI waypoints from {source_count} source points.")
        messagebox.showinfo("KMZ created", f"Created:\n{output}", parent=self.root)

    def _update_status_counts(self) -> None:
        if not self.source_points:
            if self.mission_actions:
                self.status_text.set(f"{len(self.mission_actions)} action(s) configured. Load a waypoint file to create a mission.")
            return
        profile = "returning to travel height after each point" if self.return_to_travel_height.get() else "staying at action height between points"
        self.status_text.set(f"{len(self.source_points)} source points loaded. {len(self.mission_actions)} action(s) applied to all points. {profile}.")


def run() -> None:
    root = tk.Tk()
    app = AeroQuadratApp(root)
    root.mainloop()


if __name__ == "__main__":
    run()
