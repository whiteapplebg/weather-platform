# Weather Platform

**English** · [简体中文](README.zh-CN.md) · [Try the demo](#run-the-demo) · [Source walkthrough](#source-walkthrough) · [Releases](https://github.com/whiteapplebg/weather-platform/releases)

An interactive weather map that runs on a laptop or a private network. Explore global forecasts, inspect conditions at a point, and replay satellite observations. Once the data is on the machine, the core map works without internet access.

![Global wind speed shown in color, with animated wind paths, city temperatures and a forecast timeline](docs/forecast.jpg)

**Python · NumPy · Rasterio · Pillow · JavaScript · Leaflet · HTML Canvas**

The project covers the path from raw meteorological files to a browser map. A Python server reads NOAA forecast grids and renders only the tiles the browser requests. The browser animates wind from the underlying vectors. A separate pipeline turns EUMETSAT observations into a cloud overlay for daylight, twilight and night.

## Run the demo

The repository includes two forecast times and two satellite images. You can try both without downloading a full forecast, installing a GIS server or creating an API account.

On Windows x64 with [Python 3.14](https://www.python.org/downloads/windows/), open PowerShell in the extracted project folder and run these commands.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.demo
```

Open [localhost:8890](http://127.0.0.1:8890/). Keep the terminal open while exploring. Press Ctrl+C to stop the server.

**The interface is in Simplified Chinese.** Times on the map use Beijing time (UTC+8). The demo uses a fixed recording, so an age warning is expected.

1. Start on **风场** (Wind). Click the map to inspect a location, then move the bottom slider between the two forecast times, 24 and 27 hours after the model run began.
2. Switch to **温度** (Temperature). The colors now show temperature. The moving lines still follow the 10 m wind at the selected time. This lets you compare the flow of air with the temperature pattern.
3. Select **卫星** (Satellite). The timeline switches to observation times and the wind particles disappear. Use the play button to compare the two images.

| Satellite observations | Historical forecast selection in the full app |
| --- | --- |
| ![Day and night satellite composite](docs/satellite.jpg) | ![Date and time controls for retrieving archived forecasts](docs/history.jpg) |

## Source walkthrough

### From forecast files to map tiles

[The downloader](scripts/gfs_downloader.py) retrieves NOAA GFS data on a 0.25° grid. A full run provides up to 72 hours of forecasts across six layers — wind speed, temperature, accumulated precipitation, surface pressure, relative humidity and cloud cover.

[The tile renderer](frontend/forecast.py) checks the model run and valid time in each GRIB2 file against the requested frame. It converts units, caches decoded grids on disk and keeps frequently used grids and tiles in memory. For each 256 × 256 Web Mercator tile, it maps pixel centers back to geographic coordinates, samples the grid and applies a color scale. Missing values stay transparent.

### Why wind direction matters

Two adjacent grid cells can have equally strong winds blowing in opposite directions. Averaging their speeds would show strong wind halfway between them. Instead, the renderer interpolates the eastward and northward components separately before calculating speed. At the midpoint of this example, the components cancel.

In [the browser](frontend/index.html), `interpolateWind` samples these components at each particle's position. `animateWindParticles` blends successive wind fields during frame changes and draws the trails on Canvas. The trails illustrate the model's wind field. Their playback speed is a visual choice.

### Day and night satellite imagery

[The satellite processor](scripts/update_satellite.py) estimates the Sun's elevation at each pixel. It gives natural-color imagery more weight during daylight and infrared imagery more weight at night, with a gradual transition at twilight. It stores the resulting cloud overlay as lossless WebP. This is a visualization of satellite observations, separate from the GFS cloud-cover forecast.

### Updates on restricted networks

[Update jobs](frontend/updates.py) and [package transfers](scripts/transfer.py) let the same map run with different levels of network access. A connected server can fetch new data directly. An isolated server can validate an imported weather ZIP before switching the active dataset. Operators can refresh the weather without reinstalling the application.

## Deployment options

| | Connected desktop | Private network |
| --- | --- | --- |
| [Release download](https://github.com/whiteapplebg/weather-platform/releases) | `weather-platform.zip` | `weather-platform-offline.zip` |
| Windows launcher | `联网版/启动联网版.bat` | `内网版/启动内网版.bat` |
| Local address | [localhost:8888](http://127.0.0.1:8888/) | [localhost:8891](http://127.0.0.1:8891/) |
| Weather updates | Download forecasts and satellite imagery on demand | Opt in to scheduled downloads where permitted, or import ZIP files |
| Map details | Optional OpenStreetMap tiles and Photon search | Optional internal tile and search services |

**Connected desktop.** Use the same Python setup as the demo, then run the desktop launcher. Choose **更新** (Update) → **下载并加载最新预报** (Download latest forecast). Switch to **卫星** (Satellite) to update imagery separately.

**Private network.** On a connected Windows machine, run `内网版/准备离线依赖.bat` from the offline release. Transfer the extracted package, including the generated `wheelhouse` folder, and the Python installer to the target machine. Install Python, run the private network launcher and select **更新 / 导入** (Update / Import) to load a weather ZIP. See the [deployment guide in Chinese](docs/OFFLINE.md) for reverse proxy configuration and offline checks.

Both editions include terrain, major roads, city search and coordinate lookup. Detailed streets and address search require additional services. The local HTTP server does not provide user authentication. Keep it private and use an access-controlled gateway for shared deployments.

## Reading the data

- **Historical playback** shows what a model predicted for a past time. It cannot establish what a weather station actually measured. [History selection](frontend/history.py) checks local data first and can retrieve missing forecasts from the archive when access is available.
- **Accumulated precipitation** covers the interval shown in the legend. Check its start and end times before comparing frames.
- **Spatial resolution** stays at the source grid spacing as you zoom in. Street-level map detail does not imply street-level forecast accuracy. The default forecast map extends from 85°S to 85°N.

## Tests and releases

From a source checkout with the environment above, run the test suite and build both distribution packages.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.package_release
```

[GitHub Actions](https://github.com/whiteapplebg/weather-platform/actions) runs the Windows tests and checks JavaScript syntax on pushes and pull requests. Tests cover incomplete forecast runs, local-only history queries, update retries and ZIP contents. The release build writes both archives and their SHA-256 checksums to `dist/`.

## License and data credits

The project's own code is available under the [MIT License](LICENSE). NOAA GFS, EUMETSAT imagery, map data and third-party libraries have their own terms. See [NOTICE.md](NOTICE.md) for sources and attribution.
