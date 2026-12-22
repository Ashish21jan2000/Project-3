"""Interactive Plotly charts. Provided for you - no TODOs (but feel free to improve them!).

    episode_timeline(episodes)                          when did each station have an anomaly? (west at the top)
    station_dashboard(flagged, replay, alerts, ...)     all readings of one station; choose the station in the menu
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .config import ALERT_THRESHOLD, STATIONS

KIND_COLOURS = {"storm (rain/wind)": "#d62728", "high pressure": "#1f77b4", "temperature": "#ff7f0e", "other": "#7f7f7f"}


def episode_kind(reasons: str) -> str:
    """A short label for the chart colour, from the episode's reasons."""
    if "rain_mm" in reasons or ("wind_kmh" in reasons and "pressure_hpa" not in reasons):
        return "storm (rain/wind)"
    if "pressure_hpa" in reasons:
        return "high pressure"
    if "temp_c" in reasons or "humidity_pct" in reasons:
        return "temperature"
    return "other"


def episode_timeline(episodes: pd.DataFrame, title: str = "Anomaly episodes by station (west at the top)") -> go.Figure:
    """Gantt-style chart: one row per station from west (top) to east, one bar per episode.
    Squall lines show up as a staircase: the west is hit first."""
    data = episodes.copy()
    data["kind"] = data["reasons"].map(episode_kind)
    data["finish"] = data["end"] + pd.Timedelta(minutes=10)
    fig = px.timeline(data, x_start="start", x_end="finish", y="station", color="kind", color_discrete_map=KIND_COLOURS,
                      category_orders={"station": STATIONS}, hover_data={"episode_id": True, "reasons": True,
                      "max_abs_z": ":.1f", "readings": True, "finish": False}, title=title)
    fig.update_layout(template="plotly_white", height=380, legend_title_text="", xaxis_title="", yaxis_title="")
    return fig


def station_dashboard(flagged: pd.DataFrame, replay: pd.DataFrame | None = None, alerts: pd.DataFrame | None = None,
                      threshold: float = ALERT_THRESHOLD, stations: list[str] | None = None) -> go.Figure:
    """Five stacked panels for one station; the menu at the top left switches the station.

      1 rain (bars) and wind     2 temperature     3 pressure     4 cloud top and lightning (satellite)
      5 probability of an anomaly in the next 30 minutes (test days) with the alert threshold
    Red circles = anomalous readings (z-score); orange triangles = early-warning alerts; black stars = ANOMALY alerts.
    """
    stations = stations or [name for name in STATIONS if name in set(flagged["station"])]
    fig = make_subplots(rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.24, 0.17, 0.17, 0.22, 0.2],
                        subplot_titles=("Rain (mm / 10 min) and wind (km/h)", "Temperature (C)", "Pressure (hPa)",
                                        "Satellite: cloud-top temperature (C) and lightning strikes",
                                        "Model: probability of an anomaly within 30 minutes"))
    traces_per_station = []
    for position, station in enumerate(stations):
        rows = flagged[flagged["station"] == station].sort_values("timestamp")
        visible = position == 0
        before = len(fig.data)
        fig.add_trace(go.Bar(x=rows["timestamp"], y=rows["rain_mm"], name="rain", marker_color="#4a90d9", visible=visible), row=1, col=1)
        fig.add_trace(go.Scatter(x=rows["timestamp"], y=rows["wind_kmh"], name="wind", line={"color": "#555", "width": 1}, visible=visible), row=1, col=1)
        anomalous = rows[rows["is_anomaly"]]
        fig.add_trace(go.Scatter(x=anomalous["timestamp"], y=anomalous["wind_kmh"], mode="markers", name="anomaly (z-score)",
                                 marker={"color": "red", "size": 8, "symbol": "circle-open", "line": {"width": 2}},
                                 customdata=anomalous[["anomaly_reason", "max_abs_z"]].to_numpy(),
                                 hovertemplate="%{x|%d %b %H:%M}<br>%{customdata[0]}<br>max |z| %{customdata[1]:.1f}<extra>anomaly</extra>",
                                 visible=visible), row=1, col=1)
        fig.add_trace(go.Scatter(x=rows["timestamp"], y=rows["temp_c"], name="temperature", line={"color": "#e4572e", "width": 1}, visible=visible), row=2, col=1)
        fig.add_trace(go.Scatter(x=rows["timestamp"], y=rows["pressure_hpa"], name="pressure", line={"color": "#2b6cb0", "width": 1}, visible=visible), row=3, col=1)
        fig.add_trace(go.Scatter(x=rows["timestamp"], y=rows["cloud_top_c"], name="cloud top", line={"color": "#6b46c1", "width": 1}, visible=visible), row=4, col=1)
        fig.add_trace(go.Bar(x=rows["timestamp"], y=rows["lightning"], name="lightning", marker_color="#f6ad55", visible=visible), row=4, col=1)
        if replay is not None:
            scored = replay[replay["station"] == station].sort_values("timestamp")
            fig.add_trace(go.Scatter(x=scored["timestamp"], y=scored["probability"], name="probability", line={"color": "#2f855a", "width": 1.5},
                                     visible=visible), row=5, col=1)
        if alerts is not None and len(alerts):
            own = alerts[alerts["station"] == station]
            early, now = own[own["kind"] == "EARLY WARNING"], own[own["kind"] == "ANOMALY"]
            fig.add_trace(go.Scatter(x=early["time"], y=early["probability"], mode="markers", name="early warning sent",
                                     marker={"color": "orange", "size": 11, "symbol": "triangle-up", "line": {"color": "black", "width": 1}},
                                     text=early["detail"], hovertemplate="%{x|%d %b %H:%M}<br>%{text}<extra>EARLY WARNING</extra>",
                                     visible=visible), row=5, col=1)
            fig.add_trace(go.Scatter(x=now["time"], y=[1.02] * len(now), mode="markers", name="anomaly alert sent",
                                     marker={"color": "black", "size": 10, "symbol": "star"}, text=now["detail"],
                                     hovertemplate="%{x|%d %b %H:%M}<br>%{text}<extra>ANOMALY</extra>", visible=visible), row=5, col=1)
        traces_per_station.append((before, len(fig.data)))

    buttons = []
    for position, station in enumerate(stations):
        start, end = traces_per_station[position]
        mask = [start <= index < end for index in range(len(fig.data))]
        buttons.append({"label": station, "method": "update", "args": [{"visible": mask}, {"title.text": f"Station dashboard - {station}"}]})
    fig.add_hline(y=threshold, line_dash="dot", line_color="orange", row=5, col=1)
    fig.update_yaxes(range=[0, 1.08], row=5, col=1)
    fig.update_layout(template="plotly_white", height=900, barmode="overlay", showlegend=True, hovermode="x unified",
                      title={"text": f"Station dashboard - {stations[0]}"},
                      updatemenus=[{"buttons": buttons, "direction": "down", "x": 0.0, "xanchor": "left", "y": 1.08, "yanchor": "bottom"}],
                      legend={"orientation": "h", "y": -0.06})
    return fig
