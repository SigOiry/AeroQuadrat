# AeroQuadrat UI Redesign Audit

## Repository And UI Engine

- Correction after inspecting `Template_gui`: the intended template pattern is not a plain Tk-only UI. It uses a Tk/ttk desktop control shell plus a browser-based Leaflet HTML map helper served by a local `ThreadingHTTPServer`.
- AeroQuadrat now follows that pattern by adding a Leaflet route preview helper while keeping the embedded `tkintermapview` map as a fallback/secondary preview.

- GUI shell: Python Tkinter with ttk.
- Primary map preview pattern: Leaflet HTML opened in the browser from a local temporary HTTP server, matching `Template_gui/app/leaflet_crop_window.py`.
- Embedded map fallback: `tkintermapview`, when installed.
- Startup: `launch_aeroquadrat.py` changes to the repo root, runs the updater, then runs `app/gui_aeroquadrat.py`.
- Main window and UI state: `app/gui_aeroquadrat.py`.
- Mission settings: `app/gui_aeroquadrat.py` stores Tk variables and creates `MissionSettings`.
- Waypoint actions: `app/gui_aeroquadrat.py` exposes action selection, action configuration, action list, removal, and clearing; action definitions live in `build_instruction_kmz.py`.
- Map and route visualization: `app/leaflet_route_preview.py` provides the Leaflet preview; `app/gui_aeroquadrat.py` still supports embedded `tkintermapview` markers, paths, and buffer polygons as fallback/secondary preview.
- File import: `app/gui_aeroquadrat.py` opens KML, KMZ, and SHP; `build_instruction_kmz.py` parses the files.
- Project saving/loading: not implemented as a separate project feature in the current application.
- Mission validation: `app/gui_aeroquadrat.py` shows blocking message boxes for load/export/action input errors.
- KMZ generation/export: `build_instruction_kmz.py` creates DJI WPML and KMZ files.

## Current Functional Inventory

| Feature | Current interface location | Input accepted | Action performed | Data modified | Affects KMZ | Redesigned location | Verification |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Select waypoint file | Top file bar | `.kml`, `.kmz`, `.shp` path | Opens file picker and loads selected path | `input_path`, `loaded_points`, `source_points` | Yes | Top mission bar | Smoke and syntax tested |
| Manual waypoint file path | Top file bar entry | Path text | Auto-loads after delay when valid | `input_path`, loaded mission points | Yes | Top mission bar | Smoke and syntax tested |
| Map background | Map controls | OpenStreetMap, Satellite | Changes tile server | `map_background` | No | Map toolbar | Smoke and syntax tested |
| Leaflet route preview | Map controls | Button | Opens browser route preview with OSM/Satellite layers, markers, path, and buffer polygons | Visual state only | No | Map toolbar | Smoke and syntax tested |
| Embedded map preview | Central map | Mouse map interactions from tkintermapview | Displays map, markers, route path, buffer polygons | Visual state only | No | Central workspace fallback | Smoke and syntax tested |
| Select waypoint marker | Map marker click | Click marker | Stores selected index and updates status | `selected_index`, `status_text` | No | Central workspace | Smoke and syntax tested |
| Drone model | Drone panel | Mavic 3E RGB | Stores selected drone label | `drone_model` | Currently no, DJI enum fixed in settings | Mission sidebar | Smoke and syntax tested |
| Travel height | Trajectory options | Numeric meters | Sets travel altitude | `flight_height` | Yes | Mission sidebar | KMZ regression tested |
| Flight speed | Trajectory options | Numeric m/s | Sets waypoint speed | `flight_speed` | Yes | Mission sidebar | KMZ regression tested |
| Return to travel height | Trajectory options | Boolean | Toggles altitude profile | `return_to_travel_height` | Yes | Mission sidebar | KMZ regression tested |
| Photo height | Waypoint options | Numeric meters | Sets action/photo altitude | `photo_height` | Yes | Mission sidebar | KMZ regression tested |
| Action type | Waypoint options | Supported action labels | Selects action to configure | `selected_action_type` | Yes after add | Actions sidebar | Smoke and syntax tested |
| Configure and add action | Waypoint options | Button | Opens action configuration dialog | Dialog state, then `mission_actions` | Yes | Actions sidebar | Smoke and syntax tested |
| Action configuration dialog | Modal | Camera angle, drone orientation, zoom | Converts display values to action params | `mission_actions` | Yes | Restyled modal | Smoke and syntax tested |
| Action list | Waypoint options | List selection | Displays action order and summaries | Selection state | Yes indirectly | Actions sidebar | Smoke and syntax tested |
| Remove selected action | Waypoint options | Button | Deletes selected action | `mission_actions` | Yes | Actions sidebar | Smoke and syntax tested |
| Clear actions | Waypoint options | Button | Deletes all actions | `mission_actions` | Yes | Actions sidebar | Smoke and syntax tested |
| Point-source buffer path | Point Path panel | Point-only KML/KMZ/SHP plus radius, X spacing, Y spacing | Creates circular buffer polygons and grid waypoints | `source_points`, `buffer_polygons`, `path_mode` | Yes | Flight path sidebar | Backend regression tested |
| Point-source direct path | Point Path panel | Point-only KML/KMZ/SHP plus button | Uses loaded points directly as mission path | `source_points`, `buffer_polygons`, `path_mode` | Yes | Flight path sidebar | Backend regression tested |
| Polygon-source grid path | Load workflow spacing popup | Polygon KML/KMZ/SHP plus X spacing and Y spacing | Creates grid waypoints inside each polygon and connects them as the mission path | `source_points`, `path_mode` | Yes | Load workflow spacing popup | Backend and GUI-load regression tested |
| Output path | Export panel | File path | Stores target KMZ path | `output_path` | Yes | Export sidebar | Smoke and syntax tested |
| Save as | Export panel | `.kmz` path | Opens save picker | `output_path` | Yes | Export sidebar | Smoke and syntax tested |
| Create KMZ | Export panel | Button | Builds altitude profile and exports KMZ | Output file | Yes | Top bar and export sidebar | Backend regression tested |
| Status message | Bottom status bar | App generated text | Shows current mission state and errors/success summaries | `status_text` | No | Bottom status bar | Smoke and syntax tested |
| Updater prompt | Startup | Yes/no message box | Optionally runs git/conda update | Local files/environment | No | Unchanged startup flow | Not modified |

## Screens And Dialogs

- Main window: file import bar, central map/fallback preview, right settings/export sidebar, bottom status.
- Leaflet preview window: browser route/map preview served from a temporary local HTTP server.
- Action configuration dialog: modal action parameter editor with Cancel and Add action.
- Buffer radius dialog: simple numeric prompt for radius in meters.
- Grid spacing dialog: modal X/Y spacing editor with Cancel and Create grid.
- File dialogs: input open picker and KMZ save picker.
- Message boxes: load errors, action parameter errors, export errors, KMZ success.
- Updater windows: startup update prompt and update progress window.

## Compatibility Notes

- No keyboard shortcuts or context menus were found in the current GUI.
- No waypoint list/table editing, waypoint reordering, project save/load, undo, redo, duplicate waypoint, or per-waypoint action assignment controls were found in the current GUI.
- Current actions are mission-wide and applied to all exported points.
- Current supported waypoint action catalog contains `orientedShoot` displayed as `Take a picture`.
- Baseline screenshot saved at `Output/ui_audit/baseline_main_window.png`.

## Redesign Plan

- Keep Tkinter/ttk for the control shell and the existing domain module.
- Use the `Template_gui` Leaflet helper pattern for the main route/map preview.
- Add a small design system in the GUI module: colors, spacing, typography, and reusable style names.
- Reorganize the main window into a top mission bar, central map workspace, right inspector, and bottom status strip.
- Preserve every existing control and callback.
- Restyle existing dialogs without changing accepted values or side effects.
- Add no new dependencies and no new mission/KMZ behavior.

## Completed Visual Changes

- Added reusable Tkinter/ttk style constants for application background, surfaces, borders, accent color, muted text, status area, button states, and section panels.
- Reworked the main window into a clearer visual hierarchy:
  - Top mission/file bar with application title and waypoint file controls.
  - Central mission preview surface with map background selector.
  - Right scrollable inspector containing the same Drone, Trajectory Options, Waypoint Options, Point Path, and Export controls.
  - Bottom status strip.
- Added `Open Leaflet preview` using a local HTTP server and Leaflet, matching the template UI pattern.
- Restyled action and grid-spacing dialogs with consistent spacing, section headings, and field labels.
- Restyled the action list for clearer selection and readability.
- Reduced the default window width cap so the inspector remains reachable on smaller desktops.

## Final Verification

- Application smoke launch: passed by instantiating `AeroQuadratApp` with Tkinter.
- Syntax checks: passed with `python -m py_compile app\gui_aeroquadrat.py build_instruction_kmz.py launch_aeroquadrat.py updater.py`.
- KMZ backend regression smoke: passed direct path export, point-source buffer-grid export, and polygon-source grid generation.
- Direct-path regression result: 2 source points, 6 DJI waypoints.
- Buffer-grid regression result: 13 generated grid points, 1 source point, 39 DJI waypoints.
- Baseline screenshot: `Output/ui_audit/baseline_main_window.png`.
- Redesigned screenshot attempt: `Output/ui_audit/redesigned_main_window.png`.
- Screenshot limitation: Windows display scaling and foreground-window behavior in this automation session made the screenshot capture partial; runtime widget sizing confirmed the sidebar is present.

## Modified Files

- `app/gui_aeroquadrat.py`
- `app/leaflet_route_preview.py`
- `build_instruction_kmz.py`
- `docs/ui_redesign_audit.md`

## New Dependencies

- None.
