# AeroQuadrat

AeroQuadrat creates DJI Pilot 2 waypoint mission KMZ files from a KML, KMZ, or Shapefile containing points or paths.

## Install

1. Install Anaconda or Miniconda.
2. Open an Anaconda Prompt.
3. Go to the AeroQuadrat folder.
4. Create the app environment:

```bash
conda env create -f environment.yml
```

## Start the App

Open an Anaconda Prompt in the AeroQuadrat folder and run:

```bash
conda activate AeroQuadrat
python launch_aeroquadrat.py
```

## Basic Use

1. Click **Browse** and select a `.kml`, `.kmz`, or `.shp` file containing the waypoints.
2. Click **Load** to show the points on the map.
3. Choose **OpenStreetMap** or **Satellite** as the map background.
4. Set the mission height, photo height, speed, and camera action values.
5. Use **Apply to selected** or **Apply to all** to choose where photo actions are created.
6. Choose an output path and click **Create KMZ**.

The KMZ can then be imported into DJI Pilot 2 as a waypoint mission.
