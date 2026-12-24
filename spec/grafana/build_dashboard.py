#!/usr/bin/env python3
"""
Build the Prdikov Grafana dashboard JSON (v5 redesign).

Loads the existing prdikov.json, keeps meta/templating/annotations,
replaces all panels with the new 7-panel layout, and writes back.

Usage:
    python3 spec/grafana/build_dashboard.py
"""

import json
import copy
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_PATH = os.path.join(SCRIPT_DIR, "prdikov.json")

DS_UID = "ceyru5v6xg3r4b"
DS = {"type": "influxdb", "uid": DS_UID}

# ---------------------------------------------------------------------------
# Helper: Business Text panel
# ---------------------------------------------------------------------------

def business_text_panel(panel_id, grid_pos, targets, content,
                        helpers="", after_render="", styles="", title=""):
    """Create a Business Text (marcusolsson-dynamictext-panel) panel dict."""
    return {
        "datasource": DS,
        "fieldConfig": {
            "defaults": {
                "thresholds": {
                    "mode": "absolute",
                    "steps": [{"color": "green", "value": 0}],
                }
            },
            "overrides": [],
        },
        "gridPos": grid_pos,
        "id": panel_id,
        "options": {
            "afterRender": after_render,
            "content": content,
            "contentPartials": [],
            "defaultContent": "",
            "editor": {"format": "auto", "language": "html"},
            "editors": [],
            "externalStyles": [],
            "helpers": helpers,
            "renderMode": "everyRow",
            "styles": styles,
            "wrap": True,
        },
        "pluginVersion": "6.2.0",
        "targets": targets,
        "title": title,
        "transparent": False,
        "type": "marcusolsson-dynamictext-panel",
    }


# ---------------------------------------------------------------------------
# Helper: Timeseries panel
# ---------------------------------------------------------------------------

def timeseries_panel(panel_id, grid_pos, targets, overrides,
                     title="", line_width=2, fill_opacity=15,
                     legend_mode="list", legend_calcs=None,
                     show_legend=True, max_data_points=None,
                     span_nulls=False):
    """Create a native Grafana timeseries panel dict."""
    if legend_calcs is None:
        legend_calcs = ["lastNotNull"]

    legend = {
        "calcs": legend_calcs,
        "displayMode": legend_mode,
        "placement": "bottom",
    }
    if not show_legend:
        legend["displayMode"] = "hidden"

    panel = {
        "datasource": DS,
        "fieldConfig": {
            "defaults": {
                "color": {"mode": "palette-classic"},
                "custom": {
                    "axisBorderShow": False,
                    "axisCenteredZero": False,
                    "axisColorMode": "text",
                    "axisLabel": "",
                    "axisPlacement": "auto",
                    "barAlignment": 0,
                    "drawStyle": "line",
                    "fillOpacity": fill_opacity,
                    "gradientMode": "none",
                    "hideFrom": {
                        "legend": False,
                        "tooltip": False,
                        "viz": False,
                    },
                    "insertNulls": False,
                    "lineInterpolation": "smooth",
                    "lineWidth": line_width,
                    "pointSize": 5,
                    "scaleDistribution": {"type": "linear"},
                    "showPoints": "never",
                    "spanNulls": span_nulls,
                    "stacking": {"group": "A", "mode": "none"},
                    "thresholdsStyle": {"mode": "off"},
                },
                "thresholds": {
                    "mode": "absolute",
                    "steps": [{"color": "green", "value": None}],
                },
                "unit": "short",
            },
            "overrides": overrides,
        },
        "gridPos": grid_pos,
        "id": panel_id,
        "options": {
            "legend": legend,
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
        "pluginVersion": "12.1.1",
        "targets": targets,
        "title": title,
        "transparent": False,
        "type": "timeseries",
    }
    if max_data_points is not None:
        panel["maxDataPoints"] = max_data_points
    return panel


def flux_target(query, ref_id="A"):
    return {"datasource": DS, "query": query, "refId": ref_id}


# ===================================================================
# PANEL 70 -- Outdoor (reuse existing, just change gridPos)
# ===================================================================

# 030: the outdoor temperature by season (../kb/work/030-outdoor-temp-source-by-season/spec.md, section 2).
PANEL_70_OUTDOOR_OLD = (
    "outdoor_temp = if estia_temp._value < temp._value then estia_temp._value else temp._value"
)
PANEL_70_OUTDOOR_NEW = r"""// 030: winter (October to April, Europe/Prague) = the weather station only;
// summer (May to September) = the lower of the two sensors.
// A sensor with no value in the range falls back to the other one.
month = date.month(t: v.timeRangeStop)
winter = month >= 10 or month <= 4
has_w = exists temp._value
has_e = exists estia_temp._value
outdoor_temp = if has_w and has_e then (if winter or temp._value <= estia_temp._value then temp._value else estia_temp._value)
  else if has_w then temp._value
  else estia_temp._value"""


def patch_panel_70_query(query):
    """Replace the lower-of-two line with the calendar rule. A query that holds the rule stays as it is."""
    if PANEL_70_OUTDOOR_NEW in query:
        return query
    if PANEL_70_OUTDOOR_OLD not in query:
        raise ValueError("Panel 70: the outdoor_temp line is not in the query (030)")
    return query.replace(PANEL_70_OUTDOOR_OLD, PANEL_70_OUTDOOR_NEW)


def build_panel_70(existing_panels):
    p70 = None
    for p in existing_panels:
        if p["id"] == 70:
            p70 = copy.deepcopy(p)
            break
    if p70 is None:
        raise ValueError("Panel 70 not found in existing dashboard")
    p70["targets"][0]["query"] = patch_panel_70_query(p70["targets"][0]["query"])
    p70["gridPos"] = {"x": 0, "y": 0, "w": 14, "h": 8}
    p70["transparent"] = False
    # Patch global CSS: cascade height:100% through all Grafana wrapper divs
    content = p70["options"]["content"]
    # Strip all leading <style>...</style> blocks before the panel's own <style>\n.ww{
    import re
    panel_css_start = content.find('<style>\n.ww{')
    if panel_css_start < 0:
        panel_css_start = content.find("<style>\\n.ww{")
    if panel_css_start > 0:
        content = content[panel_css_start:]
    new_global = (
        '<style>'
        '.react-grid-layout{gap:1px !important}'
        '[class*="panel-content"]{padding:0 !important;height:100% !important}'
        '[class*="panel-content"]>div{height:100% !important}'
        '[class*="panel-content"]>div>div{height:100% !important}'
        '[class*="panel-content"]>div>div>div{height:100% !important}'
        '.markdown-html{margin:0 !important;padding:0 !important;'
        'height:100% !important;display:flex !important;flex-direction:column !important}'
        '</style>'
    )
    content = new_global + content
    # Make .ww fill full height, overflow:hidden to prevent scrollbar
    content = content.replace(
        ".ww{font-family:'Inter','Helvetica Neue',Arial,sans-serif;color:#e8e8e8}",
        ".ww{font-family:'Inter','Helvetica Neue',Arial,sans-serif;color:#e8e8e8;"
        "display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden}"
    )
    # Also handle already-patched version (without overflow:hidden)
    content = content.replace(
        "display:flex;flex-direction:column;flex:1;min-height:0}",
        "display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden}"
    )
    # Make sparkline grow to fill space and overlap ~30% more into hero area
    content = content.replace(
        ".ww-spark{margin:0 -4px 2px;height:80px}",
        ".ww-spark{margin:0 -4px 2px;flex:1;min-height:40px;"
        "margin-top:-3.25vw;position:relative;z-index:1}"
    )
    content = content.replace(
        ".ww-spark{margin:0 -4px 2px;flex:1;min-height:40px}",
        ".ww-spark{margin:0 -4px 2px;flex:1;min-height:40px;"
        "margin-top:-3.25vw;position:relative;z-index:1}"
    )
    # Handle already-patched versions with previous overlap values
    content = content.replace(
        "margin-top:-2.5vw;position:relative;z-index:1}",
        "margin-top:-3.25vw;position:relative;z-index:1}"
    )
    content = content.replace(
        "margin-top:-3.5vw;position:relative;z-index:1}",
        "margin-top:-3.25vw;position:relative;z-index:1}"
    )
    # Hero z-index so text stays above overlapping sparkline; reduce margin to shift up
    content = content.replace(
        ".ww-hero{display:flex;align-items:center;justify-content:space-between;"
        "margin-bottom:2px}",
        ".ww-hero{display:flex;align-items:center;justify-content:space-between;"
        "margin-bottom:1px;position:relative;z-index:2}"
    )
    # Handle already-patched version
    content = content.replace(
        "margin-bottom:2px;position:relative;z-index:2}",
        "margin-bottom:1px;position:relative;z-index:2}"
    )
    # Reduce stats bar padding to shift content up
    content = content.replace(
        ".ww-stats{display:flex;justify-content:space-between;align-items:stretch;"
        "background:#111217;border-radius:6px;padding:4px 12px;gap:0}",
        ".ww-stats{display:flex;justify-content:space-between;align-items:stretch;"
        "background:#111217;border-radius:6px;padding:3px 12px;gap:0}"
    )
    # Center wind + 30m columns (space-between pushes them to edges)
    content = content.replace(
        "flex:1.3;flex-direction:row;gap:6px;justify-content:space-between;padding:2px 8px",
        "flex:1.3;flex-direction:row;gap:2vw;justify-content:center;padding:2px 8px"
    )
    # Wind gradient colors: white(0) → yellow(10) → orange(20) → red(30+)
    def _wind_color(var):
        return (
            '{{#if (gt ' + var + ' 30)}}#f2495c'
            '{{else if (gt ' + var + ' 25)}}#FF6B3B'
            '{{else if (gt ' + var + ' 20)}}#FF9830'
            '{{else if (gt ' + var + ' 15)}}#FFBC30'
            '{{else if (gt ' + var + ' 10)}}#FADE2A'
            '{{else if (gt ' + var + ' 5)}}#ede0a0'
            '{{else}}#d8d9da{{/if}}'
        )
    # Apply gradient to wind sustained/gust
    content = content.replace(
        '<span class="ww-val">{{wind}}<span class="ww-sub"> / {{gust}}</span></span>',
        '<span class="ww-val" style="color:' + _wind_color('wind') + '">{{wind}}'
        '<span class="ww-sub" style="color:' + _wind_color('gust') + '"> / {{gust}}</span></span>'
    )
    # Apply gradient to 30m wind/gust (remove static ww-orange class)
    content = content.replace(
        '<span class="ww-val ww-orange">{{wind_30m}}<span class="ww-sub-orange"> / {{gust_30m}}</span></span>',
        '<span class="ww-val" style="color:' + _wind_color('wind_30m') + '">{{wind_30m}}'
        '<span class="ww-sub" style="color:' + _wind_color('gust_30m') + '"> / {{gust_30m}}</span></span>'
    )
    p70["options"]["content"] = content
    # Increase sparkline SVG height (was 60px)
    js = p70["options"].get("afterRender", "")
    js = js.replace("var H=60;", "var H=135;")
    js = js.replace("var H=128;", "var H=135;")
    js = js.replace("var H=175;", "var H=135;")
    p70["options"]["afterRender"] = js
    return p70


# ===================================================================
# PANEL 67 -- Indoor Climate (reuse query, new template)
# ===================================================================

PANEL_67_CONTENT = r"""<style>
.indoor-wrap{display:flex;flex-direction:column;flex:1;min-height:0;height:100%}
.rooms{display:flex;flex-direction:column;padding:6px 10px 4px;gap:5px;flex:1;min-height:0;font-family:'Inter','Helvetica Neue',Arial,sans-serif}
.room{flex:1;display:grid;grid-template-columns:1fr auto auto auto auto;align-items:center;column-gap:14px;padding:4px 14px;border-radius:8px;background:#1a1d22;border:1px solid rgba(255,255,255,0.06);min-height:0}
.room .name{font-size:18px;font-weight:600;color:#d8d9da}
.room .pill{min-width:72px;justify-content:center;display:inline-flex;align-items:center;gap:6px;padding:3px 8px;border-radius:4px;font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;border:1px solid transparent}
.pill-heat{background:rgba(255,152,48,.14);color:#FF9830;border-color:rgba(255,152,48,.28)}
.pill-idle{background:rgba(142,142,142,.10);color:#8e8e8e;border-color:rgba(142,142,142,.18)}
.pill .dot{width:7px;height:7px;border-radius:50%;background:currentColor}
.room .temp{font-size:28px;font-weight:700;line-height:1;min-width:70px;text-align:right}
.room .target{font-size:16px;color:#8e8e8e;display:flex;align-items:center;gap:3px;min-width:50px;justify-content:flex-end;font-weight:600}
.room .target::before{content:"\25b8";color:#555;margin-right:3px}
.room .hum{font-size:22px;color:#5794F2;min-width:50px;text-align:right;font-weight:700}
.room .hum.none{color:transparent;user-select:none}
.stat-bar{display:flex;background:#111217;border-top:1px solid rgba(255,255,255,0.06);flex-shrink:0}
.stat-bar .s{flex:1;padding:8px 10px;display:flex;align-items:baseline;gap:8px}
.stat-bar .s .lab{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#8e8e8e;font-weight:700}
.stat-bar .s .val{font-size:34px;font-weight:700;line-height:1;white-space:nowrap}
.stat-bar .s .val .unit{font-size:12px;color:#8e8e8e;margin-left:3px;font-weight:400}
</style>
<div class="indoor-wrap">
<div class="rooms">
  <div class="room">
    <span class="name">Obyvacka</span>
    {{#if (gt oby_on 0)}}<span class="pill pill-heat"><span class="dot"></span>Heating</span>{{else}}<span class="pill pill-idle"><span class="dot"></span>Idle</span>{{/if}}
    <span class="temp" style="color:{{#if (gt oby_t 26)}}#f2495c{{else if (gt oby_t 25)}}#dd5d5e{{else if (gt oby_t 24)}}#b38463{{else if (gt oby_t 23)}}#88ab67{{else if (gt oby_t 20)}}#73bf69{{else if (gt oby_t 16)}}#80b368{{else if (gt oby_t 12)}}#999c65{{else if (gt oby_t 8)}}#b38463{{else if (gt oby_t 4)}}#cc6c60{{else}}#f2495c{{/if}};">{{oby_t}}&deg;</span>
    <span class="target">{{oby_set}}&deg;</span>
    <span class="hum">{{oby_h}}<span style="font-size:11px;color:#8e8e8e">%</span></span>
  </div>
  <div class="room">
    <span class="name">Pracovna</span>
    {{#if (gt pra_on 0)}}<span class="pill pill-heat"><span class="dot"></span>Heating</span>{{else}}<span class="pill pill-idle"><span class="dot"></span>Idle</span>{{/if}}
    <span class="temp" style="color:{{#if (gt pra_t 26)}}#f2495c{{else if (gt pra_t 25)}}#dd5d5e{{else if (gt pra_t 24)}}#b38463{{else if (gt pra_t 23)}}#88ab67{{else if (gt pra_t 20)}}#73bf69{{else if (gt pra_t 16)}}#80b368{{else if (gt pra_t 12)}}#999c65{{else if (gt pra_t 8)}}#b38463{{else if (gt pra_t 4)}}#cc6c60{{else}}#f2495c{{/if}};">{{pra_t}}&deg;</span>
    <span class="target">{{pra_set}}&deg;</span>
    <span class="hum">{{pra_h}}<span style="font-size:11px;color:#8e8e8e">%</span></span>
  </div>
  <div class="room">
    <span class="name">Julinka</span>
    {{#if (gt jul_on 0)}}<span class="pill pill-heat"><span class="dot"></span>Heating</span>{{else}}<span class="pill pill-idle"><span class="dot"></span>Idle</span>{{/if}}
    <span class="temp" style="color:{{#if (gt jul_t 26)}}#f2495c{{else if (gt jul_t 25)}}#dd5d5e{{else if (gt jul_t 24)}}#b38463{{else if (gt jul_t 23)}}#88ab67{{else if (gt jul_t 20)}}#73bf69{{else if (gt jul_t 16)}}#80b368{{else if (gt jul_t 12)}}#999c65{{else if (gt jul_t 8)}}#b38463{{else if (gt jul_t 4)}}#cc6c60{{else}}#f2495c{{/if}};">{{jul_t}}&deg;</span>
    <span class="target">{{jul_set}}&deg;</span>
    <span class="hum none">&mdash;</span>
  </div>
  <div class="room">
    <span class="name">Kubo</span>
    {{#if (gt kub_on 0)}}<span class="pill pill-heat"><span class="dot"></span>Heating</span>{{else}}<span class="pill pill-idle"><span class="dot"></span>Idle</span>{{/if}}
    <span class="temp" style="color:{{#if (gt kub_t 26)}}#f2495c{{else if (gt kub_t 25)}}#dd5d5e{{else if (gt kub_t 24)}}#b38463{{else if (gt kub_t 23)}}#88ab67{{else if (gt kub_t 20)}}#73bf69{{else if (gt kub_t 16)}}#80b368{{else if (gt kub_t 12)}}#999c65{{else if (gt kub_t 8)}}#b38463{{else if (gt kub_t 4)}}#cc6c60{{else}}#f2495c{{/if}};">{{kub_t}}&deg;</span>
    <span class="target">{{kub_set}}&deg;</span>
    <span class="hum none">&mdash;</span>
  </div>
  <div class="room">
    <span class="name">Spalna</span>
    {{#if (gt spa_on 0)}}<span class="pill pill-heat"><span class="dot"></span>Heating</span>{{else}}<span class="pill pill-idle"><span class="dot"></span>Idle</span>{{/if}}
    <span class="temp" style="color:{{#if (gt spa_t 26)}}#f2495c{{else if (gt spa_t 25)}}#dd5d5e{{else if (gt spa_t 24)}}#b38463{{else if (gt spa_t 23)}}#88ab67{{else if (gt spa_t 20)}}#73bf69{{else if (gt spa_t 16)}}#80b368{{else if (gt spa_t 12)}}#999c65{{else if (gt spa_t 8)}}#b38463{{else if (gt spa_t 4)}}#cc6c60{{else}}#f2495c{{/if}};">{{spa_t}}&deg;</span>
    <span class="target">{{spa_set}}&deg;</span>
    <span class="hum none">&mdash;</span>
  </div>
</div>
<div class="stat-bar">
  <div class="s"><span class="lab">CO&#8322;</span><span class="val" style="color:{{#if (gt co2 1000)}}#f2495c{{else if (gt co2 800)}}#FF9830{{else}}#73bf69{{/if}};">{{co2}}<span class="unit">ppm</span></span></div>
</div>
</div>"""

PANEL_67_HELPERS = ""  # gt is built-in to Business Text plugin


def build_panel_67(existing_panels):
    # Extract the existing query from panel 67
    p67_orig = None
    for p in existing_panels:
        if p["id"] == 67:
            p67_orig = p
            break
    if p67_orig is None:
        raise ValueError("Panel 67 not found in existing dashboard")

    query = p67_orig["targets"][0]["query"]
    targets = [flux_target(query, "A")]

    return business_text_panel(
        panel_id=67,
        grid_pos={"x": 14, "y": 0, "w": 10, "h": 8},
        targets=targets,
        content=PANEL_67_CONTENT,
        helpers=PANEL_67_HELPERS,
    )


# ===================================================================
# PANEL 80 -- Energy Topology
# ===================================================================

PANEL_80_QUERY_A = r"""import "math"
import "array"
import "date"

// -- Live readings --
prod_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "power" and r.string == "all")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

cons_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "consumption")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

bat_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "battery_load")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

soc_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "soc")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Grid meter power --
meter_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
meter_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "meter_power")
  |> last()
  |> keep(columns: ["_time", "_value"])
meter_rec = union(tables: [meter_default, meter_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Wallbox --
charge_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
charge_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "charging_wallbox_power")
  |> last()
  |> keep(columns: ["_time", "_value"])
charge_rec = union(tables: [charge_default, charge_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Car connected --
conn_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
conn_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "car_connected")
  |> last()
  |> keep(columns: ["_time", "_value"])
conn_rec = union(tables: [conn_default, conn_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Daily stats --
d_cons_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "consumption_day")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

d_gen_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "generation_day")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Monthly stats --
month_start = date.truncate(t: now(), unit: 1mo)

m_cons_raw = from(bucket: "default")
  |> range(start: month_start)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "consumption_day")
  |> aggregateWindow(every: 1d, fn: max)
  |> sum()
  |> findRecord(fn: (key) => true, idx: 0)

m_gen_raw = from(bucket: "default")
  |> range(start: month_start)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "generation_day")
  |> aggregateWindow(every: 1d, fn: max)
  |> sum()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Phase loads --
load_p1_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
load_p1_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "load_p" and r.phase == "1")
  |> last()
  |> keep(columns: ["_time", "_value"])
load_p1_rec = union(tables: [load_p1_default, load_p1_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

load_p2_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
load_p2_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "load_p" and r.phase == "2")
  |> last()
  |> keep(columns: ["_time", "_value"])
load_p2_rec = union(tables: [load_p2_default, load_p2_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

load_p3_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
load_p3_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "load_p" and r.phase == "3")
  |> last()
  |> keep(columns: ["_time", "_value"])
load_p3_rec = union(tables: [load_p3_default, load_p3_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Inverter temperature --
inv_temp_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
inv_temp_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "inverter_temp_air")
  |> last()
  |> keep(columns: ["_time", "_value"])
inv_temp_rec = union(tables: [inv_temp_default, inv_temp_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Extract values --
prod       = if exists prod_raw._value then float(v: prod_raw._value) else 0.0
cons_total = if exists cons_raw._value then float(v: cons_raw._value) else 0.0
bat        = if exists bat_raw._value  then float(v: bat_raw._value)  else 0.0
soc        = if exists soc_raw._value  then float(v: soc_raw._value)  else 0.0
meter      = if exists meter_rec._value then float(v: meter_rec._value) else 0.0
charge     = if exists charge_rec._value then float(v: charge_rec._value) else 0.0
cons       = if cons_total - charge > 0.0 then cons_total - charge else 0.0
car_conn   = if exists conn_rec._value then float(v: conn_rec._value) else 0.0
d_cons     = if exists d_cons_raw._value then float(v: d_cons_raw._value) else 0.0
d_gen      = if exists d_gen_raw._value  then float(v: d_gen_raw._value)  else 0.0
m_cons     = if exists m_cons_raw._value then float(v: m_cons_raw._value) else 0.0
m_gen      = if exists m_gen_raw._value  then float(v: m_gen_raw._value)  else 0.0

self_suf = if d_cons > 0.0 then math.round(x: d_gen / d_cons * 100.0) else 0.0

// -- Command values (from MQTT command/* via Telegraf) --
dod_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 70.0}])
dod_real = from(bucket: "default")
  |> range(start: -1d)
  |> filter(fn: (r) => r._measurement == "command" and r._field == "InverterDepthOfDischarge")
  |> last()
  |> keep(columns: ["_time", "_value"])
dod_rec = union(tables: [dod_default, dod_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

soc_stop_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 90.0}])
soc_stop_real = from(bucket: "default")
  |> range(start: -1d)
  |> filter(fn: (r) => r._measurement == "command" and r._field == "InverterStopChargingAt")
  |> last()
  |> keep(columns: ["_time", "_value"])
soc_stop_rec = union(tables: [soc_stop_default, soc_stop_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// Battery time remaining
dod = if exists dod_rec._value then float(v: dod_rec._value) else 70.0
min_soc = 100.0 - dod
usable_pct = if soc > min_soc then soc - min_soc else 0.0
usable_kwh = usable_pct / 100.0 * 20.0
bat_discharge_kw = if bat > 50.0 then bat / 1000.0 else 0.0
bat_hours_raw = if bat_discharge_kw > 0.0 then usable_kwh / bat_discharge_kw else 0.0
bat_hrs_v = math.floor(x: bat_hours_raw)
bat_mins_v = math.round(x: (bat_hours_raw - math.floor(x: bat_hours_raw)) * 60.0)

soc_stop = if exists soc_stop_rec._value then float(v: soc_stop_rec._value) else 90.0
bat_charge_kw = if bat < -50.0 then math.abs(x: bat) / 1000.0 else 0.0
remaining_pct = if soc_stop > soc then soc_stop - soc else 0.0
remaining_kwh = remaining_pct / 100.0 * 20.0
bat_chg_hours_raw = if bat_charge_kw > 0.0 then remaining_kwh / bat_charge_kw else 0.0
bat_chg_hrs_v = math.floor(x: bat_chg_hours_raw)
bat_chg_mins_v = math.round(x: (bat_chg_hours_raw - math.floor(x: bat_chg_hours_raw)) * 60.0)

array.from(rows: [{
  prod:      math.round(x: prod / 1000.0 * 100.0) / 100.0,
  cons:      math.round(x: cons / 1000.0 * 100.0) / 100.0,
  soc:       math.round(x: soc),
  bat:       math.round(x: bat / 1000.0 * 100.0) / 100.0,
  meter:     math.round(x: meter / 1000.0 * 100.0) / 100.0,
  charge_w:  math.round(x: charge / 1000.0 * 100.0) / 100.0,
  car_conn:  math.round(x: car_conn),
  d_cons:    math.round(x: d_cons * 10.0) / 10.0,
  d_gen:     math.round(x: d_gen * 10.0) / 10.0,
  m_cons:    math.round(x: m_cons),
  m_gen:     math.round(x: m_gen),
  self_suf:  self_suf,
  bat_hrs:   bat_hrs_v,
  bat_mins:  bat_mins_v,
  bat_chg_hrs:  bat_chg_hrs_v,
  bat_chg_mins: bat_chg_mins_v,
  min_soc: math.round(x: min_soc),
  soc_stop: math.round(x: soc_stop),
  load_p1: math.round(x: (if exists load_p1_rec._value then float(v: load_p1_rec._value) else 0.0) / 1000.0 * 100.0) / 100.0,
  load_p2: math.round(x: (if exists load_p2_rec._value then float(v: load_p2_rec._value) else 0.0) / 1000.0 * 100.0) / 100.0,
  load_p3: math.round(x: (if exists load_p3_rec._value then float(v: load_p3_rec._value) else 0.0) / 1000.0 * 100.0) / 100.0,
  inv_temp: math.round(x: if exists inv_temp_rec._value then float(v: inv_temp_rec._value) else 0.0),
}])"""

PANEL_80_QUERY_B = r"""from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "diag")
  |> last()"""

PANEL_80_CONTENT = r"""<style>
.topo-wrap{display:flex;flex-direction:column;height:100%;min-height:0}
.topo{font-family:'Inter','Helvetica Neue',Arial,sans-serif;color:#d8d9da;flex:1;display:flex;align-items:center;justify-content:center;overflow:hidden}
.topo svg{display:block;width:100%;height:100%}
@keyframes flow-march-16{from{stroke-dashoffset:16}to{stroke-dashoffset:0}}
@keyframes flow-march-11{from{stroke-dashoffset:11}to{stroke-dashoffset:0}}
.flow-solar{animation:flow-march-16 0.75s linear infinite}
.flow-house{animation:flow-march-11 1.10s linear infinite}
.flow-wb{animation:flow-march-11 1.10s linear infinite}
</style>
<div class="topo-wrap">
<div class="topo" id="topo-root"
  data-prod="{{prod}}" data-cons="{{cons}}" data-soc="{{soc}}"
  data-bat="{{bat}}" data-meter="{{meter}}" data-charge="{{charge_w}}"
  data-car-conn="{{car_conn}}"
  data-load-p1="{{load_p1}}" data-load-p2="{{load_p2}}" data-load-p3="{{load_p3}}"
  data-inv-temp="{{inv_temp}}"
  data-min-soc="{{min_soc}}" data-soc-stop="{{soc_stop}}"
  data-bat-hrs="{{bat_hrs}}" data-bat-mins="{{bat_mins}}"
  data-bat-chg-hrs="{{bat_chg_hrs}}" data-bat-chg-mins="{{bat_chg_mins}}">
<svg viewBox="0 2 870 237" preserveAspectRatio="xMidYMin meet">
  <defs>
    <marker id="arr-yellow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="#FADE2A"/></marker>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="#5794F2"/></marker>
    <marker id="arr-green" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="#73bf69"/></marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="#f2495c"/></marker>
    <marker id="arr-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="#6a6a6a"/></marker>
  </defs>

  <!-- SOLAR card -->
  <g id="topo-solar">
    <rect x="10" y="20" width="200" height="100" rx="8" fill="#1b1e22" id="topo-solar-border" stroke="#5794F2" stroke-opacity=".8" stroke-width="1.6"/>
    <g id="topo-solar-bars" transform="translate(20, 24)">
      <rect x="0" y="0" width="8" height="90" rx="2" fill="#a6e09e" opacity=".07"/>
      <rect x="9" y="0" width="8" height="90" rx="2" fill="#a6e09e" opacity=".07"/>
      <rect x="18" y="0" width="8" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="27" y="0" width="8" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="36" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="45" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="54" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="63" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="72" y="0" width="8" height="90" rx="2" fill="#73C0F5" opacity=".07"/>
      <rect x="81" y="0" width="8" height="90" rx="2" fill="#73C0F5" opacity=".07"/>
      <rect x="90" y="0" width="8" height="90" rx="2" fill="#73C0F5" opacity=".07"/>
      <rect x="99" y="0" width="8" height="90" rx="2" fill="#73C0F5" opacity=".07"/>
      <rect x="108" y="0" width="8" height="90" rx="2" fill="#5794F2" opacity=".07"/>
      <rect x="117" y="0" width="8" height="90" rx="2" fill="#5794F2" opacity=".07"/>
      <rect x="126" y="0" width="8" height="90" rx="2" fill="#5794F2" opacity=".07"/>
      <rect x="135" y="0" width="8" height="90" rx="2" fill="#5794F2" opacity=".07"/>
      <rect x="144" y="0" width="8" height="90" rx="2" fill="#3d6fd4" opacity=".07"/>
      <rect x="153" y="0" width="8" height="90" rx="2" fill="#3d6fd4" opacity=".07"/>
      <rect x="162" y="0" width="8" height="90" rx="2" fill="#3d6fd4" opacity=".07"/>
      <rect x="171" y="0" width="8" height="90" rx="2" fill="#3d6fd4" opacity=".07"/>
    </g>
    <text x="110" y="47" fill="#a8a9aa" font-size="13" font-weight="700" letter-spacing="1.4" text-anchor="middle">SOLAR</text>
    <text x="110" y="97" id="topo-solar-val" fill="#5794F2" font-size="48" font-weight="800" text-anchor="middle" paint-order="stroke fill" stroke="#0a0c0e" stroke-width="5" stroke-linejoin="round">{{prod}}<tspan fill="#8e8e8e" font-size="15" font-weight="600"> kW</tspan></text>
  </g>

  <!-- GRID card -->
  <g id="topo-grid">
    <rect x="10" y="130" width="200" height="100" rx="8" fill="#1b1e22" id="topo-grid-border" stroke="#a8a9aa" stroke-opacity=".7" stroke-width="1.6"/>
    <g id="topo-grid-bars" transform="translate(20, 134)">
      <rect x="0" y="0" width="8" height="90" rx="2" fill="#a6e09e" opacity=".07"/>
      <rect x="9" y="0" width="8" height="90" rx="2" fill="#a6e09e" opacity=".07"/>
      <rect x="18" y="0" width="8" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="27" y="0" width="8" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="36" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="45" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="54" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="63" y="0" width="8" height="90" rx="2" fill="#4a9e3f" opacity=".07"/>
      <rect x="72" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="81" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="90" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="99" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="108" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="117" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="126" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="135" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="144" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="153" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="162" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
      <rect x="171" y="0" width="8" height="90" rx="2" fill="#37872D" opacity=".07"/>
    </g>
    <text x="110" y="157" fill="#a8a9aa" font-size="13" font-weight="700" letter-spacing="1.4" text-anchor="middle">GRID</text>
    <text x="110" y="207" id="topo-grid-val" fill="#a8a9aa" font-size="48" font-weight="800" text-anchor="middle" paint-order="stroke fill" stroke="#0a0c0e" stroke-width="5" stroke-linejoin="round">{{meter}}<tspan fill="#8e8e8e" font-size="15" font-weight="600"> kW</tspan></text>
  </g>

  <!-- Arrow: Solar -> Inverter -->
  <path id="topo-arr-solar" d="M212,70 L248,70" stroke="#5794F2" stroke-width="2" stroke-linecap="round" fill="none" stroke-dasharray="4 5" marker-end="url(#arr-blue)" stroke-opacity=".45"/>
  <!-- Arrow: Grid -> Inverter -->
  <path id="topo-arr-grid" d="M212,180 L248,180" stroke="#6a6a6a" stroke-width="1.5" stroke-linecap="round" fill="none" stroke-dasharray="4 5" marker-end="url(#arr-muted)" stroke-opacity=".45"/>

  <!-- INVERTER hub -->
  <g id="topo-inverter">
    <rect x="250" y="20" width="350" height="210" rx="10" fill="#15181c" stroke="#a8a9aa" stroke-opacity=".55" stroke-width="1.4"/>
    <text x="268" y="46" fill="#a8a9aa" font-size="13" font-weight="700" letter-spacing="1.6">INVERTER</text>
    <!-- Inverter temp: top-right corner, mirrors INVERTER label. Dynamic color via JS (topo-temp-val). -->
    <text x="582" y="46" fill="#8e8e8e" font-size="11" font-weight="600" letter-spacing="0.3" text-anchor="end">temp <tspan id="topo-temp-val" fill="#73bf69" font-size="14" font-weight="800">{{inv_temp}} &deg;C</tspan></text>
    <!-- Battery SoC: hero content inside inverter hub -->
    <text x="268" y="70" fill="#a8a9aa" font-size="11" font-weight="700" letter-spacing="1.2">BATTERY SOC</text>
    <g id="topo-soc-bars" transform="translate(268, 78)" fill="#73BF69">
      <rect x="0" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="10" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="20" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="30" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="40" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="50" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="60" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="70" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="80" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="90" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="100" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="110" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="120" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="130" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="140" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="150" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="160" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="170" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="180" y="0" width="9" height="28" rx="2" opacity=".07"/>
      <rect x="190" y="0" width="9" height="28" rx="2" opacity=".07"/>
    </g>
    <text x="580" y="104" id="topo-inv-soc" fill="#73BF69" font-size="32" font-weight="800" text-anchor="end" paint-order="stroke fill" stroke="#0a0c0e" stroke-width="5" stroke-linejoin="round">{{soc}}%</text>
    <!-- SoC threshold markers: min (red) / target (yellow) / max (gray) -->
    <line id="topo-soc-min-line" x1="268" y1="73" x2="268" y2="111" stroke="#f2495c" stroke-width="1.5" opacity=".85" stroke-dasharray="2 1.5"/>
    <text id="topo-soc-min-label" x="268" y="121" fill="#f2495c" font-size="9" font-weight="700" text-anchor="middle" letter-spacing="0.3"></text>
    <line id="topo-soc-target-line" x1="268" y1="73" x2="268" y2="111" stroke="#FADE2A" stroke-width="1.5" opacity=".9" stroke-dasharray="2 1.5"/>
    <text id="topo-soc-target-label" x="268" y="121" fill="#FADE2A" font-size="9" font-weight="700" text-anchor="middle" letter-spacing="0.3"></text>
    <line x1="468" y1="73" x2="468" y2="111" stroke="#a8a9aa" stroke-width="1.2" opacity=".6"/>
    <text x="470" y="121" fill="#8e8e8e" font-size="9" font-weight="700" text-anchor="start" letter-spacing="0.3">100%</text>
    <!-- Battery runtime (state-aware, urgency-coloured) -->
    <text id="topo-bat-runtime" x="268" y="155" font-size="26" font-weight="800" paint-order="stroke fill" stroke="#0a0c0e" stroke-width="5" stroke-linejoin="round"><tspan id="topo-rt-arrow" fill="#555"></tspan><tspan id="topo-rt-sep" fill="#555" dx="10">|</tspan><tspan id="topo-rt-batkw" font-size="20" dx="10"></tspan></text>
    <!-- Phase appliance pictograms: above each phase, indicate which loads sit on that line.
         L1 = tractor + kitchen + washing machine; L2 = dishwasher; L3 = air conditioning + oven.
         Strokes only, no fills, dimmed so the kW values stay the dominant readout. -->
    <g transform="translate(263, 182)" stroke="#c4c5c6" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round" fill="none" opacity="0.78">
      <g transform="translate(20, 0)"><title>Tractor (L1)</title><path d="M-7 1 L-2 1 L-2 -3 L3 -3 L3 1 L4 1 L4 4 L-7 4 Z"/><line x1="-4" y1="-3" x2="-4" y2="-6"/><circle cx="3" cy="5.5" r="2.8"/><circle cx="-5.5" cy="6" r="1.7"/></g>
      <g transform="translate(53, 0)"><title>Kitchen (L1)</title><path d="M-5 -1 L-5 5 L5 5 L5 -1"/><line x1="-6" y1="-1" x2="6" y2="-1"/><line x1="-7" y1="0.5" x2="-5" y2="0.5"/><line x1="5" y1="0.5" x2="7" y2="0.5"/><path d="M-2 -3 Q-1 -5 0 -4 Q1 -3 2 -5"/></g>
      <g transform="translate(86, 0)"><title>Washing machine (L1)</title><rect x="-5" y="-7" width="10" height="14" rx="1"/><line x1="-5" y1="-4" x2="5" y2="-4"/><circle cx="0" cy="2" r="3.2"/><circle cx="0" cy="2" r="1.2"/><circle cx="-3" cy="-5.5" r="0.5" fill="currentColor" stroke="none"/><circle cx="3" cy="-5.5" r="0.5" fill="currentColor" stroke="none"/></g>
      <g transform="translate(162, 0)"><title>Dishwasher (L2)</title><rect x="-5" y="-7" width="10" height="14" rx="1"/><line x1="-5" y1="-4" x2="5" y2="-4"/><line x1="-3" y1="-1.5" x2="3" y2="-1.5"/><line x1="-3" y1="1.5" x2="3" y2="1.5"/><line x1="-3" y1="4.5" x2="3" y2="4.5"/><circle cx="-2.5" cy="-5.5" r="0.5" fill="currentColor" stroke="none"/><circle cx="0" cy="-5.5" r="0.5" fill="currentColor" stroke="none"/><circle cx="2.5" cy="-5.5" r="0.5" fill="currentColor" stroke="none"/></g>
      <g transform="translate(250, 0)"><title>Air conditioning (L3)</title><rect x="-8" y="-4" width="16" height="6" rx="1"/><line x1="-6.5" y1="-1.5" x2="6.5" y2="-1.5"/><line x1="-6.5" y1="0.5" x2="6.5" y2="0.5"/><path d="M-4 4 Q-3 6 -2 4"/><path d="M-1 4 Q0 6 1 4"/><path d="M2 4 Q3 6 4 4"/></g>
      <g transform="translate(292, 0)"><title>Oven (L3)</title><rect x="-5" y="-7" width="10" height="14" rx="1"/><line x1="-5" y1="-4" x2="5" y2="-4"/><circle cx="-3" cy="-5.5" r="0.6"/><circle cx="0" cy="-5.5" r="0.6"/><circle cx="3" cy="-5.5" r="0.6"/><rect x="-3.5" y="-2" width="7" height="6.5" rx="0.5"/><line x1="-3.5" y1="6" x2="3.5" y2="6"/></g>
    </g>
    <!-- Phase balance bar -->
    <g transform="translate(263, 197)" id="topo-phases">
      <rect x="0" y="0" width="324" height="30" rx="5" fill="#0f1115" stroke="#2c3035" stroke-width="0.8"/>
      <rect id="topo-phase-l1" x="0" y="0" width="106" height="30" rx="5" fill="#73bf69" opacity=".35"/>
      <text x="53" y="20" fill="#e8e8e8" font-size="10" font-weight="700" text-anchor="middle" letter-spacing="0.4">L1 <tspan font-size="12" font-weight="800">{{load_p1}}</tspan><tspan font-size="9" fill="#a8a9aa" font-weight="600"> kW</tspan></text>
      <rect id="topo-phase-l2" x="109" y="0" width="106" height="30" fill="#73bf69" opacity=".35"/>
      <text x="162" y="20" fill="#e8e8e8" font-size="10" font-weight="700" text-anchor="middle" letter-spacing="0.4">L2 <tspan font-size="12" font-weight="800">{{load_p2}}</tspan><tspan font-size="9" fill="#a8a9aa" font-weight="600"> kW</tspan></text>
      <rect id="topo-phase-l3" x="218" y="0" width="106" height="30" rx="5" fill="#73bf69" opacity=".35"/>
      <text x="271" y="20" fill="#e8e8e8" font-size="10" font-weight="700" text-anchor="middle" letter-spacing="0.4">L3 <tspan font-size="12" font-weight="800">{{load_p3}}</tspan><tspan font-size="9" fill="#a8a9aa" font-weight="600"> kW</tspan></text>
    </g>
  </g>

  <!-- Arrow: Inverter -> House -->
  <path id="topo-arr-house" d="M602,70 L638,70" stroke="#73bf69" stroke-width="2" stroke-linecap="round" fill="none" stroke-dasharray="4 5" marker-end="url(#arr-green)" stroke-opacity=".45"/>
  <!-- Arrow: Inverter -> Wallbox -->
  <path id="topo-arr-wb" d="M602,180 L638,180" stroke="#6a6a6a" stroke-width="1.5" stroke-linecap="round" fill="none" stroke-dasharray="4 5" marker-end="url(#arr-muted)" stroke-opacity=".45"/>

  <!-- HOUSE card (640,20,220,100) — 20-bar consumption ladder -->
  <g id="topo-house">
    <rect x="640" y="20" width="220" height="100" rx="8" fill="#1b1e22" id="topo-house-border" stroke="#73bf69" stroke-opacity=".8" stroke-width="1.6"/>
    <g id="topo-house-bars" transform="translate(645, 24)">
      <rect x="0" y="0" width="9" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="10" y="0" width="9" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="20" y="0" width="9" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="30" y="0" width="9" height="90" rx="2" fill="#73bf69" opacity=".07"/>
      <rect x="40" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="50" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="60" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="70" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="80" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="90" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="100" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="110" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="120" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="130" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="140" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="150" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="160" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="170" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="180" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="190" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
    </g>
    <text x="750" y="47" fill="#a8a9aa" font-size="13" font-weight="700" letter-spacing="1.4" text-anchor="middle">HOUSE</text>
    <text x="750" y="97" id="topo-house-val" fill="#73bf69" font-size="48" font-weight="800" text-anchor="middle" paint-order="stroke fill" stroke="#0a0c0e" stroke-width="5" stroke-linejoin="round">{{cons}}<tspan fill="#8e8e8e" font-size="15" font-weight="600"> kW</tspan></text>
  </g>

  <!-- WALLBOX card (640,130,220,100) — 20-bar charging ladder -->
  <g id="topo-wallbox">
    <rect x="640" y="130" width="220" height="100" rx="8" fill="#1b1e22" id="topo-wb-border" stroke="#6a6a6a" stroke-opacity=".7" stroke-width="1.6"/>
    <g id="topo-wb-bars" transform="translate(645, 134)">
      <rect x="0" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="10" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="20" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="30" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="40" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="50" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="60" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="70" y="0" width="9" height="90" rx="2" fill="#FADE2A" opacity=".07"/>
      <rect x="80" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="90" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="100" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="110" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="120" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="130" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="140" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="150" y="0" width="9" height="90" rx="2" fill="#FF9830" opacity=".07"/>
      <rect x="160" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="170" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="180" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
      <rect x="190" y="0" width="9" height="90" rx="2" fill="#f2495c" opacity=".07"/>
    </g>
    <text x="750" y="157" fill="#a8a9aa" font-size="13" font-weight="700" letter-spacing="1.4" text-anchor="middle">WALLBOX</text>
    <text x="750" y="207" id="topo-wb-val" fill="#8e8e8e" font-size="40" font-weight="800" text-anchor="middle" paint-order="stroke fill" stroke="#0a0c0e" stroke-width="5" stroke-linejoin="round">{{charge_w}}<tspan font-size="13" font-weight="600"> kW</tspan></text>
  </g>
</svg>
</div>
</div>"""

PANEL_80_AFTER_RENDER = r"""var root=document.getElementById("topo-root");
if(!root)return;
var D={
  prod:parseFloat(root.dataset.prod)||0,
  cons:parseFloat(root.dataset.cons)||0,
  soc:parseFloat(root.dataset.soc)||0,
  bat:parseFloat(root.dataset.bat)||0,
  meter:parseFloat(root.dataset.meter)||0,
  charge:parseFloat(root.dataset.charge)||0,
  carConn:parseFloat(root.dataset.carConn)||0,
  lp1:parseFloat(root.dataset.loadP1)||0,
  lp2:parseFloat(root.dataset.loadP2)||0,
  lp3:parseFloat(root.dataset.loadP3)||0,
  invTemp:parseFloat(root.dataset.invTemp)||0,
  minSoc:parseFloat(root.dataset.minSoc)||10,
  socStop:parseFloat(root.dataset.socStop)||90
};

// Dynamic arrow marker
function ensureMarker(c){var id="arr-"+c.replace("#","");if(document.getElementById(id))return"url(#"+id+")";var ns="http://www.w3.org/2000/svg";var defs=root.querySelector("svg defs");var m=document.createElementNS(ns,"marker");m.setAttribute("id",id);m.setAttribute("viewBox","0 0 10 10");m.setAttribute("refX","9");m.setAttribute("refY","5");m.setAttribute("markerWidth","5");m.setAttribute("markerHeight","5");m.setAttribute("orient","auto-start-reverse");var p=document.createElementNS(ns,"path");p.setAttribute("d","M0,0 L10,5 L0,10 Z");p.setAttribute("fill",c);m.appendChild(p);defs.appendChild(m);return"url(#"+id+")";}

// Phase color by kW tier
function phaseColor(kw){
  if(kw>5.7)return"#B877D9";
  if(kw>3)return"#f2495c";
  if(kw>2)return"#FF9830";
  if(kw>1)return"#FADE2A";
  return"#73bf69";
}
var l1=document.getElementById("topo-phase-l1");
var l2=document.getElementById("topo-phase-l2");
var l3=document.getElementById("topo-phase-l3");
if(l1)l1.setAttribute("fill",phaseColor(D.lp1));
if(l2)l2.setAttribute("fill",phaseColor(D.lp2));
if(l3)l3.setAttribute("fill",phaseColor(D.lp3));

// Temperature color
var tEl=document.getElementById("topo-temp-val");
if(tEl){
  var tc=D.invTemp<=40?"#73bf69":D.invTemp<=50?"#FADE2A":D.invTemp<=60?"#FF9830":"#f2495c";
  tEl.setAttribute("fill",tc);
}

// Solar arrow
var arrS=document.getElementById("topo-arr-solar");
if(arrS){
  if(D.prod>0.1){
    var sw=Math.min(2+D.prod*1,7);
    arrS.setAttribute("stroke-width",sw);
    arrS.setAttribute("stroke-opacity","1");
    arrS.setAttribute("stroke-dasharray","10 6");
    arrS.classList.add("flow-solar");
  }
}

// Grid color by bar tier (20 bars, 0.5 kW each)
var gridExpTier=["#a6e09e","#a6e09e","#73bf69","#73bf69","#4a9e3f","#4a9e3f","#4a9e3f","#4a9e3f","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D","#37872D"];
var gridImpTier=["#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FF9830","#FF9830","#FF9830","#FF9830","#FF6B3D","#FF6B3D","#FF6B3D","#FF6B3D","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c"];
var gc;
if(D.meter>0.1){var ng=Math.max(Math.min(Math.floor(D.meter*2),20),1);gc=gridExpTier[ng-1];}
else if(D.meter<-0.1){var ng=Math.max(Math.min(Math.floor(Math.abs(D.meter)*2),20),1);gc=gridImpTier[ng-1];}
else{gc="#a8a9aa";}

// Grid arrow
var arrG=document.getElementById("topo-arr-grid");
if(arrG){
  var mAbs=Math.abs(D.meter);
  if(mAbs>0.1){
    var gw=Math.min(2+mAbs*1,7);
    arrG.setAttribute("stroke-width",gw);
    arrG.setAttribute("stroke-opacity","1");
    arrG.setAttribute("stroke-dasharray","10 6");
    arrG.setAttribute("stroke",gc);
    arrG.setAttribute("marker-end",ensureMarker(gc));
    if(D.meter>0){arrG.setAttribute("d","M248,180 L212,180");}
  }
}

// Grid value + border color
var gridVal=document.getElementById("topo-grid-val");
var gridBorder=document.getElementById("topo-grid-border");
if(gridVal&&gridBorder){
  gridVal.setAttribute("fill",gc);
  gridBorder.setAttribute("stroke",gc);
}

// House color by bar tier
var houseTier=["#73bf69","#73bf69","#73bf69","#73bf69","#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FF9830","#FF9830","#FF9830","#FF9830","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c","#f2495c"];
var nHc=Math.floor(D.cons*2);
var hc=nHc>0?houseTier[Math.min(nHc-1,19)]:"#73bf69";

// House arrow
var arrH=document.getElementById("topo-arr-house");
if(arrH){
  if(D.cons>0.1){
    var hw=Math.min(2+D.cons*1,7);
    arrH.setAttribute("stroke-width",hw);
    arrH.setAttribute("stroke-opacity","1");
    arrH.setAttribute("stroke-dasharray","7 4");
    arrH.setAttribute("stroke",hc);
    arrH.setAttribute("marker-end",ensureMarker(hc));
    arrH.classList.add("flow-house");
  }
}

// House value + border color
var houseVal=document.getElementById("topo-house-val");
var houseBorder=document.getElementById("topo-house-border");
if(houseVal&&houseBorder){
  houseVal.setAttribute("fill",hc);
  houseBorder.setAttribute("stroke",hc);
}

// Wallbox color by bar tier
var wbTier=["#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FADE2A","#FF9830","#FF9830","#FF9830","#FF9830","#FF9830","#FF9830","#FF9830","#FF9830","#f2495c","#f2495c","#f2495c","#f2495c"];
var nWc=Math.floor(D.charge*2);
var wc=nWc>0?wbTier[Math.min(nWc-1,19)]:"#8e8e8e";

// Wallbox arrow
var arrW=document.getElementById("topo-arr-wb");
if(arrW&&D.charge>0.1){
  var ww=Math.min(2+D.charge*1,7);
  arrW.setAttribute("stroke-width",ww);
  arrW.setAttribute("stroke-opacity","1");
  arrW.setAttribute("stroke",wc);
  arrW.setAttribute("marker-end",ensureMarker(wc));
  arrW.setAttribute("stroke-dasharray","7 4");
  arrW.classList.add("flow-wb");
}

// Wallbox value + border color
var wbVal=document.getElementById("topo-wb-val");
var wbBorder=document.getElementById("topo-wb-border");
if(wbVal&&wbBorder){
  wbVal.setAttribute("fill",wc);
  wbBorder.setAttribute("stroke",wc);
}

// Solar ladder bars + color grading
var solarTier=["#a6e09e","#a6e09e","#73bf69","#73bf69","#4a9e3f","#4a9e3f","#4a9e3f","#4a9e3f","#73C0F5","#73C0F5","#73C0F5","#73C0F5","#5794F2","#5794F2","#5794F2","#5794F2","#3d6fd4","#3d6fd4","#3d6fd4","#3d6fd4"];
var solarBars=document.querySelectorAll("#topo-solar-bars rect");
var nLit=Math.floor(D.prod*2);
if(solarBars.length===20){
  for(var i=0;i<20;i++){
    solarBars[i].setAttribute("opacity",i<nLit?"0.85":"0.07");
  }
}
var sc=nLit>0?solarTier[Math.min(nLit-1,19)]:"#5794F2";
var solarBorder=document.getElementById("topo-solar-border");
var solarVal=document.getElementById("topo-solar-val");
if(solarBorder)solarBorder.setAttribute("stroke",sc);
if(solarVal)solarVal.setAttribute("fill",sc);
if(arrS){arrS.setAttribute("stroke",sc);arrS.setAttribute("marker-end",ensureMarker(sc));}

// Battery SoC bars — per-bar tier coloring (inside inverter hub)
var batBars=document.querySelectorAll("#topo-soc-bars rect");
if(batBars.length===20){
  var nBat=Math.floor(D.soc/5);
  var batTier=["#F2495C","#F2495C","#FF6B3D","#FF6B3D","#FF9830","#FF9830","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#73BF69","#5794F2","#5794F2"];
  for(var i=0;i<20;i++){
    batBars[i].setAttribute("fill",batTier[i]);
    batBars[i].setAttribute("opacity",i<nBat?"0.8":"0.07");
  }
}

// House consumption bars
var houseBars=document.querySelectorAll("#topo-house-bars rect");
if(houseBars.length===20){
  var nH=Math.floor(D.cons*2);
  for(var i=0;i<20;i++){
    houseBars[i].setAttribute("opacity",i<nH?"0.85":"0.07");
  }
}

// Wallbox bars
var wbBars=document.querySelectorAll("#topo-wb-bars rect");
if(wbBars.length===20){
  var nW=Math.floor(D.charge*2);
  for(var i=0;i<20;i++){
    wbBars[i].setAttribute("opacity",i<nW?"0.85":"0.07");
  }
}

// Battery SoC text color (inside inverter hub)
var socEl=document.getElementById("topo-inv-soc");
if(socEl){
  var sColor=D.soc>90?"#5794F2":D.soc>=30?"#73BF69":D.soc>=20?"#FF9830":D.soc>=10?"#FF6B3D":"#F2495C";
  socEl.setAttribute("fill",sColor);
}

// Grid bars: fill from left, color tier swaps export (green) vs import (red)
var gridBars=document.querySelectorAll("#topo-grid-bars rect");
if(gridBars.length===20){
  var mKw=D.meter;
  var palette=mKw<-0.1?gridImpTier:gridExpTier;
  var nLitG=Math.min(Math.floor(Math.abs(mKw)*2),20);
  for(var i=0;i<20;i++){
    gridBars[i].setAttribute("fill",palette[i]);
    gridBars[i].setAttribute("opacity",i<nLitG?"0.85":"0.07");
  }
}

// SoC threshold markers (min / target)
var socBarStart=268;
function socX(pct){return socBarStart+pct*2;}
var minLine=document.getElementById("topo-soc-min-line");
var minLabel=document.getElementById("topo-soc-min-label");
if(minLine&&minLabel){
  var mx=socX(D.minSoc);
  minLine.setAttribute("x1",mx);minLine.setAttribute("x2",mx);
  minLabel.setAttribute("x",mx);
  minLabel.textContent=Math.round(D.minSoc)+"%";
}
var targetLine=document.getElementById("topo-soc-target-line");
var targetLabel=document.getElementById("topo-soc-target-label");
if(targetLine&&targetLabel){
  var tx=socX(D.socStop);
  targetLine.setAttribute("x1",tx);targetLine.setAttribute("x2",tx);
  targetLabel.setAttribute("x",tx);
  targetLabel.textContent=Math.round(D.socStop)+"%";
}

// Battery runtime display (state-aware, urgency-coloured) + battery kW
var rtArrow=document.getElementById("topo-rt-arrow");
var rtSep=document.getElementById("topo-rt-sep");
var rtBatKw=document.getElementById("topo-rt-batkw");
if(rtArrow&&rtSep&&rtBatKw){
  var batKwStr=Math.abs(D.bat).toFixed(2)+" kW";
  if(D.bat>0.05){
    var bH=parseFloat(root.dataset.batHrs)||0;
    var bM=parseFloat(root.dataset.batMins)||0;
    var tMins=bH*60+bM;
    var uc=tMins>240?"#FADE2A":tMins>120?"#FF9830":"#F2495C";
    var ts=(bH>0?bH+"h ":"")+(bM<10?"0":"")+Math.round(bM)+"m";
    rtArrow.textContent="\u2193 "+ts;
    rtArrow.setAttribute("fill",uc);
    rtSep.setAttribute("fill",uc);
    rtBatKw.textContent=batKwStr;
    rtBatKw.setAttribute("fill",uc);
  }else if(D.bat<-0.05){
    var cH=parseFloat(root.dataset.batChgHrs)||0;
    var cM=parseFloat(root.dataset.batChgMins)||0;
    var ts=(cH>0?cH+"h ":"")+(cM<10?"0":"")+Math.round(cM)+"m";
    rtArrow.textContent="\u2191 "+ts;
    rtArrow.setAttribute("fill","#73BF69");
    rtSep.setAttribute("fill","#73BF69");
    rtBatKw.textContent=batKwStr;
    rtBatKw.setAttribute("fill","#73BF69");
  }else{
    rtArrow.textContent="\u2014 idle \u2014";
    rtArrow.setAttribute("fill","#555");
    rtSep.textContent="";
    rtBatKw.textContent="";
  }
}"""

PANEL_80_HELPERS = ""  # gt is built-in to Business Text plugin; lt replaced with swapped gt


def build_panel_80():
    targets = [
        flux_target(PANEL_80_QUERY_A, "A"),
    ]
    return business_text_panel(
        panel_id=80,
        grid_pos={"x": 0, "y": 8, "w": 14, "h": 8},
        targets=targets,
        content=PANEL_80_CONTENT,
        helpers=PANEL_80_HELPERS,
        after_render=PANEL_80_AFTER_RENDER,
    )


# ===================================================================
# PANEL 81 -- Energy Chart (Business Text with SVG chart)
# ===================================================================
# Encodes Solar/House/Battery as "minute:kW" strings at 2-min
# aggregation, plus OTE hourly prices as "hour:price" strings.
# afterRender JS draws a dual-axis SVG chart (kW left, Kč right)
# with OTE price bars, data lines/areas, and a NOW marker.

PANEL_81_QUERY = r"""import "math"
import "array"
import "strings"
import "date"
import "timezone"

option location = timezone.location(name: "Europe/Prague")

// -- Encode time-series as "minute:kW" strings (2-min aggregation) --

solar_enc = from(bucket: "default")
  |> range(start: today(), stop: now())
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "power" and r.string == "all")
  |> aggregateWindow(every: 2m, fn: mean, createEmpty: false)
  |> filter(fn: (r) => exists r._value)
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _enc: string(v: (int(v: r._time) - int(v: today())) / 60000000000) + ":" + string(v: math.round(x: r._value / 10.0) / 100.0)}))
  |> findColumn(fn: (key) => true, column: "_enc")
solar_str = strings.joinStr(arr: solar_enc, v: ",")

house_enc = from(bucket: "default")
  |> range(start: today(), stop: now())
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "consumption")
  |> aggregateWindow(every: 2m, fn: mean, createEmpty: false)
  |> filter(fn: (r) => exists r._value)
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _enc: string(v: (int(v: r._time) - int(v: today())) / 60000000000) + ":" + string(v: math.round(x: r._value / 10.0) / 100.0)}))
  |> findColumn(fn: (key) => true, column: "_enc")
house_str = strings.joinStr(arr: house_enc, v: ",")

bat_enc = from(bucket: "default")
  |> range(start: today(), stop: now())
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "battery_load")
  |> aggregateWindow(every: 2m, fn: mean, createEmpty: false)
  |> filter(fn: (r) => exists r._value)
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _enc: string(v: (int(v: r._time) - int(v: today())) / 60000000000) + ":" + string(v: math.round(x: r._value / 10.0) / 100.0)}))
  |> findColumn(fn: (key) => true, column: "_enc")
bat_str = strings.joinStr(arr: bat_enc, v: ",")

// -- Solar forecast (full day, 50th percentile → kW; JS filters to after NOW) --
fc_enc = from(bucket: "default")
  |> range(start: today(), stop: date.add(d: 24h, to: today()))
  |> filter(fn: (r) => r._measurement == "SolarForecast" and r._field == "30m_50p")
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _enc: string(v: (int(v: r._time) - int(v: today())) / 60000000000) + ":" + string(v: math.round(x: r._value * 200.0) / 100.0)}))
  |> findColumn(fn: (key) => true, column: "_enc")
fc_str = strings.joinStr(arr: fc_enc, v: ",")

// -- OTE hourly prices (subtract 1h from end-of-hour timestamp) --
ote_enc = from(bucket: "default")
  |> range(start: today(), stop: date.add(d: 25h, to: today()))
  |> filter(fn: (r) => r._measurement == "OTE" and r._field == "price_czk_kwh" and r.type == "hourly")
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _enc: string(v: date.hour(t: date.sub(d: 1h, from: r._time))) + ":" + string(v: math.round(x: r._value * 100.0) / 100.0)}))
  |> findColumn(fn: (key) => true, column: "_enc")
ote_str = strings.joinStr(arr: ote_enc, v: ",")

// -- Daily stats --
d_cons_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "consumption_day")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

d_gen_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "generation_day")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Monthly stats --
month_start = date.truncate(t: now(), unit: 1mo)

m_cons_raw = from(bucket: "default")
  |> range(start: month_start)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "consumption_day")
  |> aggregateWindow(every: 1d, fn: max)
  |> sum()
  |> findRecord(fn: (key) => true, idx: 0)

m_gen_raw = from(bucket: "default")
  |> range(start: month_start)
  |> filter(fn: (r) => r._measurement == "FVE" and r._field == "generation_day")
  |> aggregateWindow(every: 1d, fn: max)
  |> sum()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Virtual Battery (CEZ) --
vb_prod_raw = from(bucket: "default")
  |> range(start: -3d)
  |> filter(fn: (r) => r._measurement == "cez" and r._field == "aggregated_production")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vb_cons_raw = from(bucket: "default")
  |> range(start: -3d)
  |> filter(fn: (r) => r._measurement == "cez" and r._field == "aggregated_consumption")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

d_cons  = if exists d_cons_raw._value then float(v: d_cons_raw._value) else 0.0
d_gen   = if exists d_gen_raw._value  then float(v: d_gen_raw._value)  else 0.0
m_cons  = if exists m_cons_raw._value then float(v: m_cons_raw._value) else 0.0
m_gen   = if exists m_gen_raw._value  then float(v: m_gen_raw._value)  else 0.0
self_suf = if d_cons > 0.0 then math.round(x: d_gen / d_cons * 100.0) else 0.0
// -1.0 = no value in the last 3 days; the cell then shows a grey dash
vb_prod = if exists vb_prod_raw._value then math.round(x: float(v: vb_prod_raw._value)) else -1.0
vb_cons = if exists vb_cons_raw._value then math.round(x: float(v: vb_cons_raw._value)) else -1.0

// -- Chart time window from dashboard picker --
_rs_ns = int(v: v.timeRangeStart)
_td_ns = int(v: today())
range_start_min = if _rs_ns < _td_ns then 0 else (_rs_ns - _td_ns) / 60000000000

array.from(rows: [{
  solar_str: solar_str,
  house_str: house_str,
  bat_str: bat_str,
  fc_str: fc_str,
  ote_str: ote_str,
  range_start_min: range_start_min,
  d_cons:   math.round(x: d_cons * 10.0) / 10.0,
  d_gen:    math.round(x: d_gen * 10.0) / 10.0,
  m_cons:   math.round(x: m_cons),
  m_gen:    math.round(x: m_gen),
  self_suf: self_suf,
  vb_prod:  vb_prod,
  vb_cons:  vb_cons,
}])"""

PANEL_81_CONTENT = r"""<style>
.ec-wrap{display:flex;flex-direction:column;height:100%;min-height:0}
.ec{font-family:'Inter','Helvetica Neue',Arial,sans-serif;display:flex;flex-direction:column;flex:1;min-height:0}
.ec-svg{flex:1;min-height:0;padding:0 2px}
.estat{font-family:'Inter','Helvetica Neue',Arial,sans-serif;display:flex;background:#111217;overflow:hidden;flex-shrink:0}
.estat .s{flex:1;padding:6px 12px;border-right:1px solid rgba(255,255,255,0.06);display:flex;flex-direction:column;gap:3px;justify-content:center}
.estat .s:last-child{border-right:none}
.estat .lab{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#8e8e8e;font-weight:700}
.estat .val{font-size:24px;font-weight:700;line-height:1}
.estat .val .unit{font-size:12px;color:#8e8e8e;margin-left:3px;font-weight:400}
.estat .s-diverge{flex:2;padding:6px 12px 8px;gap:4px}
.s-diverge .dv-head{display:flex;justify-content:space-between;align-items:baseline}
.s-diverge .dv-delta{font-size:18px;font-weight:800;line-height:1}
.s-diverge .dv-delta .unit{font-size:11px;color:#8e8e8e;font-weight:500;margin-left:2px}
.s-diverge .dv-row{display:grid;grid-template-columns:50px 1fr 50px;align-items:center;column-gap:8px}
.s-diverge .dv-cons,.s-diverge .dv-prod{font-size:20px;font-weight:700;line-height:1}
.s-diverge .dv-cons{text-align:right}
.s-diverge .dv-prod{text-align:left}
.s-diverge .dv-bar{display:grid;grid-template-columns:1fr 1fr;height:8px;position:relative}
.s-diverge .dv-bar::before{content:'';position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:#5a5f66;transform:translateX(-50%);z-index:1}
.s-diverge .dv-half{display:flex;height:100%;overflow:hidden}
.s-diverge .dv-half-l{justify-content:flex-end}
.s-diverge .dv-half-r{justify-content:flex-start}
.s-diverge .dv-fill{height:100%}
.s-diverge .dv-fill-cons{background:#f2495c;border-radius:3px 0 0 3px}
.s-diverge .dv-fill-prod{background:#73bf69;border-radius:0 3px 3px 0}
.estat .val.vb{font-size:20px;white-space:nowrap}
.estat .vb-sep{color:#8e8e8e;font-weight:400}
</style>
<div class="ec-wrap">
<div class="ec" id="ec-root"
  data-range-start="{{range_start_min}}"
  data-solar="{{solar_str}}"
  data-house="{{house_str}}"
  data-bat="{{bat_str}}"
  data-fc="{{fc_str}}"
  data-ote="{{ote_str}}">
  <div id="ec-chart" class="ec-svg"></div>
</div>
<div class="estat" id="estat-root"
  data-d-cons="{{d_cons}}" data-d-gen="{{d_gen}}"
  data-m-cons="{{m_cons}}" data-m-gen="{{m_gen}}"
  data-self-suf="{{self_suf}}" data-vb-prod="{{vb_prod}}" data-vb-cons="{{vb_cons}}">
  <div class="s s-diverge">
    <div class="dv-head">
      <span class="lab">Today</span>
      <span class="dv-delta" id="estat-d-delta"></span>
    </div>
    <div class="dv-row">
      <span class="dv-cons" style="color:#f2495c">{{d_cons}}</span>
      <div class="dv-bar">
        <div class="dv-half dv-half-l"><div class="dv-fill dv-fill-cons" id="estat-d-cons-bar"></div></div>
        <div class="dv-half dv-half-r"><div class="dv-fill dv-fill-prod" id="estat-d-prod-bar"></div></div>
      </div>
      <span class="dv-prod" style="color:#73bf69">{{d_gen}}</span>
    </div>
  </div>
  <div class="s s-diverge">
    <div class="dv-head">
      <span class="lab">Month</span>
      <span class="dv-delta" id="estat-m-delta"></span>
    </div>
    <div class="dv-row">
      <span class="dv-cons" style="color:#f2495c">{{m_cons}}</span>
      <div class="dv-bar">
        <div class="dv-half dv-half-l"><div class="dv-fill dv-fill-cons" id="estat-m-cons-bar"></div></div>
        <div class="dv-half dv-half-r"><div class="dv-fill dv-fill-prod" id="estat-m-prod-bar"></div></div>
      </div>
      <span class="dv-prod" style="color:#73bf69">{{m_gen}}</span>
    </div>
  </div>
  <div class="s"><span class="lab">Self-suff.</span><span class="val" style="color:#73bf69">{{self_suf}}<span class="unit">%</span></span></div>
  <div class="s"><span class="lab">Virt. batt.</span><span class="val vb" id="estat-vb">&mdash;</span></div>
</div>
</div>"""

# Virtual battery cell: sold / bought kWh, coloured by the ratio sold / bought.
# p or c below 0 (or not a number) means no value in the last 3 days.
VB_JS = r"""function vbCell(p,c){
  if(!(p>=0)||!(c>=0))return{html:"\u2014",color:"#8e8e8e"};
  var r=c>0?p/c*100:Infinity;
  var col=r>=100?"#73BF69":r>=75?"#FADE2A":r>50?"#FF9830":"#F2495C";
  return{html:p+'<span class="vb-sep"> / </span>'+c+'<span class="unit">kWh</span>',color:col};
}
"""

PANEL_81_AFTER_RENDER = VB_JS + r"""var root=document.getElementById("ec-root");
if(!root)return;
var chartEl=document.getElementById("ec-chart");
if(!chartEl)return;

// Parse "minute:value,..." into [{m,v}]
function pd(str){
  if(!str)return[];
  var r=[],p=str.split(",");
  for(var i=0;i<p.length;i++){
    var j=p[i].indexOf(":");
    if(j>0){var m=parseInt(p[i].substring(0,j),10),v=parseFloat(p[i].substring(j+1));
      if(!isNaN(m)&&!isNaN(v))r.push({m:m,v:v});}
  }return r;
}
var sol=pd(root.dataset.solar),hou=pd(root.dataset.house);
var bat=pd(root.dataset.bat);
var fc=pd(root.dataset.fc);

// OTE prices: "hour:price,..."
var ote=[];
var os=root.dataset.ote;
if(os){var op=os.split(",");for(var i=0;i<op.length;i++){
  var j=op[i].indexOf(":");
  if(j>0){var h=parseInt(op[i].substring(0,j),10),v=parseFloat(op[i].substring(j+1));
    if(!isNaN(h)&&!isNaN(v))ote.push({h:h,v:v});}
}}

if(sol.length<2&&hou.length<2){
  chartEl.innerHTML='<div style="color:#5a5e72;font-size:13px;text-align:center;padding:40px">Energy data loading\u2026</div>';return;
}

var now=new Date(),nowM=now.getHours()*60+now.getMinutes(),nowHr=now.getHours();
var cO=0;
for(var i=0;i<ote.length;i++){if(ote[i].h===nowHr){cO=ote[i].v;break;}}

// Compute chart time window: 75% historical, 25% compressed forecast (2x hist duration)
var wS=parseInt(root.dataset.rangeStart)||0;
var histDur=nowM-wS;var fcDur=histDur*2;
var wE=Math.min(nowM+fcDur,1440);

// Split forecast into past (within window, before NOW) and future (after NOW, within window)
var fcPast=[],fcFut=[];
for(var i=0;i<fc.length;i++){
  if(fc[i].m>=wS&&fc[i].m<nowM)fcPast.push(fc[i]);
  else if(fc[i].m>=nowM&&fc[i].m<=wE)fcFut.push(fc[i]);
}

// Chart dimensions (fixed viewBox)
var VW=1160,VH=400,PL=48,PR=52,PT=10,PB=16;
var CW=VW-PL-PR,CH=VH-PT-PB;

// Chart split: 75% historical, 25% compressed forecast
var HF=0.75,splitX=PL+CW*HF;

// Y-axis range from visible points only
function fv(pts){var r=[];for(var i=0;i<pts.length;i++){if(pts[i].m>=wS&&pts[i].m<=wE)r.push(pts[i]);}return r;}
var allV=[3,-1];
function aV(pts){for(var i=0;i<pts.length;i++)allV.push(pts[i].v);}
aV(fv(sol));aV(fv(hou));aV(fv(bat));aV(fcPast);aV(fcFut);
for(var i=0;i<ote.length;i++){if(ote[i].h*60>=wS&&ote[i].h*60<wE)allV.push(ote[i].v);}
var yMax=Math.ceil(Math.max.apply(null,allV));
var yMin=Math.floor(Math.min.apply(null,allV));
var yR=yMax-yMin;

// Piecewise x: linear in historical zone, compressed in forecast zone
function xP(m){
  if(m<=nowM){if(histDur<=0)return PL;return PL+((m-wS)/histDur)*CW*HF;}
  var fcR=wE-nowM;if(fcR<=0)return splitX;
  return splitX+((m-nowM)/fcR)*CW*(1-HF);
}
function yP(v){return PT+((yMax-v)/yR)*CH;}
var y0=yP(0);

// OTE bar color by price tier
function oc(v){return v>=3?"#F2495C":v>=2?"#FF9830":v>=1?"#FADE2A":"#73BF69";}

// Grid step based on historical window; wider step in forecast zone
var wHrs=histDur/60;
var gStep=wHrs<=4?1:wHrs<=8?2:3;
var gStartH=Math.ceil(wS/(gStep*60))*gStep;
var fcStepH=Math.max(gStep,Math.ceil((wE-nowM)/60/3));
var fcGS=Math.ceil((nowHr+1)/fcStepH)*fcStepH;

var s='<svg viewBox="0 0 '+VW+' '+VH+'" width="100%" height="100%" preserveAspectRatio="none" style="display:block">';

// Defs: clip path + gradients
s+='<defs>';
s+='<clipPath id="ec81clip"><rect x="'+PL+'" y="'+(PT-1)+'" width="'+CW+'" height="'+(CH+2)+'"/></clipPath>';
s+='<linearGradient id="ec81sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#5794F2" stop-opacity=".28"/><stop offset="100%" stop-color="#5794F2" stop-opacity="0"/></linearGradient>';
s+='<linearGradient id="ec81bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#FADE2A" stop-opacity="0"/><stop offset="100%" stop-color="#FADE2A" stop-opacity=".22"/></linearGradient>';
s+='<linearGradient id="ec81fg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#5794F2" stop-opacity=".16"/><stop offset="100%" stop-color="#5794F2" stop-opacity="0"/></linearGradient>';
s+='<linearGradient id="ec81hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#73bf69" stop-opacity=".25"/><stop offset="100%" stop-color="#73bf69" stop-opacity="0"/></linearGradient>';
s+='</defs>';

// Horizontal grid: guiding lines from Y-axis labels (every 2 kW)
s+='<g stroke="#3a4048" stroke-width="0.7" stroke-dasharray="4 3">';
for(var g=yMin;g<=yMax;g+=2){if(g!==0)s+='<line x1="'+PL+'" y1="'+yP(g).toFixed(1)+'" x2="'+(VW-PR)+'" y2="'+yP(g).toFixed(1)+'"/>';}
s+='</g>';
// Zero line
s+='<line x1="'+PL+'" y1="'+y0.toFixed(1)+'" x2="'+(VW-PR)+'" y2="'+y0.toFixed(1)+'" stroke="#5a5f66" stroke-width="1.3"/>';

// Vertical grid: normal step in history, wider step in forecast
s+='<g stroke="#24272c" stroke-width="0.5">';
for(var h=gStartH;h*60<=nowM;h+=gStep){if(h*60>wS)s+='<line x1="'+xP(h*60).toFixed(1)+'" y1="'+PT+'" x2="'+xP(h*60).toFixed(1)+'" y2="'+(VH-PB)+'"/>';}
for(var h=fcGS;h*60<=wE;h+=fcStepH){s+='<line x1="'+xP(h*60).toFixed(1)+'" y1="'+PT+'" x2="'+xP(h*60).toFixed(1)+'" y2="'+(VH-PB)+'"/>';}
s+='</g>';
// Forecast zone tint
if(wE>nowM){s+='<rect x="'+splitX.toFixed(1)+'" y="'+PT+'" width="'+(PL+CW-splitX).toFixed(1)+'" height="'+CH+'" fill="#ffffff" opacity=".025" rx="2"/>';}

// Left Y-axis labels (kW)
s+='<g font-size="13" fill="#b8b9ba" text-anchor="end" font-weight="500" font-family="Inter,sans-serif">';
for(var g=yMin;g<=yMax;g+=2){
  var lbl=(g>0?"+":"")+g,fw=g===0?"700":"500",fcc=g===0?"#d8d9da":"#b8b9ba";
  s+='<text x="'+(PL-5)+'" y="'+(yP(g)+4).toFixed(1)+'" fill="'+fcc+'" font-weight="'+fw+'">'+lbl+'</text>';
}
s+='<text x="'+(PL-5)+'" y="'+(PT-2)+'" fill="#d8d9da" font-size="10" font-weight="800" letter-spacing=".05em">kW</text>';
s+='</g>';

// Right Y-axis labels (Kc/kWh)
s+='<g font-size="13" text-anchor="start" font-weight="600" font-family="Inter,sans-serif">';
for(var g=yMin;g<=yMax;g+=2){
  var lbl=(g>0?"+":"")+g,fw=g===0?"700":"600";
  s+='<text x="'+(VW-PR+5)+'" y="'+(yP(g)+4).toFixed(1)+'" fill="'+oc(g)+'" font-weight="'+fw+'">'+lbl+'</text>';
}
s+='<text x="'+(VW-PR+5)+'" y="'+(PT-2)+'" fill="#d8d9da" font-size="10" font-weight="800" letter-spacing=".05em">K\u010d</text>';
s+='</g>';

// X-axis labels: normal step in history, wider step in compressed forecast
var nearH=Math.round(nowHr/gStep)*gStep;
s+='<g font-size="13" fill="#b8b9ba" text-anchor="middle" font-weight="500" font-family="Inter,sans-serif">';
for(var h=gStartH;h*60<=nowM;h+=gStep){
  if(h===nearH)continue;
  if(h*60<wS)continue;
  s+='<text x="'+xP(h*60).toFixed(1)+'" y="'+(VH-4)+'">'+String(h).padStart(2,"0")+':00</text>';
}
for(var h=fcGS;h*60<=wE;h+=fcStepH){
  var lbl=h>=24?String(h-24).padStart(2,"0")+":00":String(h).padStart(2,"0")+":00";
  s+='<text x="'+xP(h*60).toFixed(1)+'" y="'+(VH-4)+'" opacity=".6">'+lbl+'</text>';
}
s+='<text x="'+xP(nowM).toFixed(1)+'" y="'+(VH-4)+'" fill="#FADE2A" font-weight="800">NOW '+String(nowHr).padStart(2,"0")+':'+String(now.getMinutes()).padStart(2,"0")+'</text>';
s+='</g>';

// All series clipped to chart area
s+='<g clip-path="url(#ec81clip)">';

// OTE price bars (low opacity background)
if(ote.length>0){
  s+='<g opacity=".15">';
  for(var i=0;i<ote.length;i++){
    if(ote[i].h*60+60<=wS||ote[i].h*60>=wE)continue;
    var bW=(xP(ote[i].h*60+60)-xP(ote[i].h*60))*0.45;
    var bx=xP(ote[i].h*60+30)-bW/2,bv=ote[i].v,by,bh;
    if(bv>=0){by=yP(bv);bh=y0-by;}else{by=y0;bh=yP(bv)-y0;}
    if(bh>0.5)s+='<rect x="'+bx.toFixed(1)+'" y="'+by.toFixed(1)+'" width="'+bW.toFixed(1)+'" height="'+bh.toFixed(1)+'" fill="'+oc(bv)+'"/>';
  }
  s+='</g>';
}

// Build SVG path from [{m,v}]
function bp(pts){
  if(pts.length<2)return"";
  var d="M"+xP(pts[0].m).toFixed(1)+","+yP(pts[0].v).toFixed(1);
  for(var i=1;i<pts.length;i++){d+=" L"+xP(pts[i].m).toFixed(1)+","+yP(pts[i].v).toFixed(1);}
  return d;
}

// Solar: area fill + line
if(sol.length>=2){
  var sl=bp(sol);
  s+='<path d="'+sl+" L"+xP(sol[sol.length-1].m).toFixed(1)+","+y0.toFixed(1)+" L"+xP(sol[0].m).toFixed(1)+","+y0.toFixed(1)+' Z" fill="url(#ec81sg)"/>';
  s+='<path d="'+sl+'" fill="none" stroke="#5794F2" stroke-width="2" stroke-linejoin="round"/>';
}

// Solar forecast (past): dashed line only, lower opacity (compare to actual)
if(fcPast.length>=2){
  s+='<path d="'+bp(fcPast)+'" fill="none" stroke="#5794F2" stroke-width="1.5" stroke-dasharray="4 4" stroke-linejoin="round" opacity=".55"/>';
}

// Solar forecast (future): dashed line + lighter fill
if(fcFut.length>=1){
  var fcPts=[];
  if(fcPast.length>0){fcPts.push(fcPast[fcPast.length-1]);}
  else if(sol.length>0){fcPts.push({m:sol[sol.length-1].m,v:sol[sol.length-1].v});}
  for(var i=0;i<fcFut.length;i++){fcPts.push(fcFut[i]);}
  if(fcPts.length>=2){
    var fl=bp(fcPts);
    s+='<path d="'+fl+" L"+xP(fcPts[fcPts.length-1].m).toFixed(1)+","+y0.toFixed(1)+" L"+xP(fcPts[0].m).toFixed(1)+","+y0.toFixed(1)+' Z" fill="url(#ec81fg)"/>';
    s+='<path d="'+fl+'" fill="none" stroke="#5794F2" stroke-width="2" stroke-dasharray="6 5" stroke-linejoin="round" opacity=".9"/>';
  }
}

// House: area fill + line
if(hou.length>=2){
  var hl=bp(hou);
  s+='<path d="'+hl+" L"+xP(hou[hou.length-1].m).toFixed(1)+","+y0.toFixed(1)+" L"+xP(hou[0].m).toFixed(1)+","+y0.toFixed(1)+' Z" fill="url(#ec81hg)"/>';
  s+='<path d="'+hl+'" fill="none" stroke="#73bf69" stroke-width="2" stroke-linejoin="round"/>';
}

// Battery: area fill toward zero + line
if(bat.length>=2){
  var bl=bp(bat);
  s+='<path d="'+bl+" L"+xP(bat[bat.length-1].m).toFixed(1)+","+y0.toFixed(1)+" L"+xP(bat[0].m).toFixed(1)+","+y0.toFixed(1)+' Z" fill="url(#ec81bg)"/>';
  s+='<path d="'+bl+'" fill="none" stroke="#FADE2A" stroke-width="2" stroke-linejoin="round"/>';
}

s+='</g>'; // close clip group

// NOW marker
var nx=xP(nowM);
s+='<line x1="'+nx.toFixed(1)+'" y1="'+PT+'" x2="'+nx.toFixed(1)+'" y2="'+(VH-PB)+'" stroke="#FADE2A" stroke-width="1" stroke-dasharray="3 4" opacity=".55"/>';

// NOW dots on each active series
function lv(pts,m){for(var i=pts.length-1;i>=0;i--){if(pts[i].m<=m)return pts[i].v;}return pts.length?pts[0].v:null;}
var nS=lv(sol,nowM),nH=lv(hou,nowM),nB=lv(bat,nowM);
if(nS!==null)s+='<circle cx="'+nx.toFixed(1)+'" cy="'+yP(nS).toFixed(1)+'" r="4.5" fill="#5794F2" stroke="#0f1013" stroke-width="1.5"/>';
if(nH!==null)s+='<circle cx="'+nx.toFixed(1)+'" cy="'+yP(nH).toFixed(1)+'" r="4.5" fill="#73bf69" stroke="#0f1013" stroke-width="1.5"/>';
if(nB!==null)s+='<circle cx="'+nx.toFixed(1)+'" cy="'+yP(nB).toFixed(1)+'" r="4.5" fill="#FADE2A" stroke="#0f1013" stroke-width="1.5"/>';

// OTE NOW chip
if(cO!==0){
  var occ=oc(cO);
  s+='<g transform="translate('+(nx-45).toFixed(0)+','+(VH-PB-22).toFixed(0)+')">';
  s+='<rect x="0" y="0" width="90" height="18" rx="3" fill="#0f1013" stroke="'+occ+'" stroke-width="0.8"/>';
  s+='<text x="45" y="13" fill="'+occ+'" font-size="11" font-weight="800" text-anchor="middle" font-family="Inter,sans-serif">'+cO.toFixed(2)+' K\u010d NOW</text></g>';
}

// OTE min/max annotations (visible bars only)
if(ote.length>1){
  var visOte=[];
  for(var i=0;i<ote.length;i++){if(ote[i].h*60>=wS&&ote[i].h*60<wE)visOte.push(ote[i]);}
  if(visOte.length>1){
    var oMin=visOte[0],oMax=visOte[0];
    for(var i=1;i<visOte.length;i++){if(visOte[i].v<oMin.v)oMin=visOte[i];if(visOte[i].v>oMax.v)oMax=visOte[i];}
    if(oMax.v>0.1){
      s+='<text x="'+xP(oMax.h*60+30).toFixed(1)+'" y="'+(yP(oMax.v)-6).toFixed(1)+'" text-anchor="middle" fill="'+oc(oMax.v)+'" font-size="10" font-weight="700" font-family="Inter,sans-serif">max '+oMax.v.toFixed(2)+' K\u010d @'+String(oMax.h).padStart(2,"0")+':00</text>';
    }
    s+='<text x="'+xP(oMin.h*60+30).toFixed(1)+'" y="'+(yP(oMin.v)+16).toFixed(1)+'" text-anchor="middle" fill="'+oc(oMin.v)+'" font-size="10" font-weight="700" font-family="Inter,sans-serif">min '+oMin.v.toFixed(2)+' K\u010d @'+String(oMin.h).padStart(2,"0")+':00</text>';
  }
}

s+='</svg>';
chartEl.innerHTML=s;

// -- Energy Stats --
var eRoot=document.getElementById("estat-root");
if(eRoot){
var dc=parseFloat(eRoot.dataset.dCons)||0,dg=parseFloat(eRoot.dataset.dGen)||0;
var mc=parseFloat(eRoot.dataset.mCons)||0,mg=parseFloat(eRoot.dataset.mGen)||0;

function setBars(consId,prodId,deltaId,c,g){
  var mx=Math.max(c,g,0.1);
  var cb=document.getElementById(consId),gb=document.getElementById(prodId);
  if(cb)cb.style.width=(c/mx*100)+"%";
  if(gb)gb.style.width=(g/mx*100)+"%";
  var dd=document.getElementById(deltaId);
  if(dd){
    var delta=g-c;
    var sign=delta>=0?"+":"";
    var color=delta>=0?"#73bf69":"#f2495c";
    dd.innerHTML='<span style="color:'+color+'">'+sign+delta.toFixed(1)+'<span class="unit"> kWh</span></span>';
  }
}
setBars("estat-d-cons-bar","estat-d-prod-bar","estat-d-delta",dc,dg);
setBars("estat-m-cons-bar","estat-m-prod-bar","estat-m-delta",mc,mg);

var vbEl=document.getElementById("estat-vb");
if(vbEl){
  var vb=vbCell(parseFloat(eRoot.dataset.vbProd),parseFloat(eRoot.dataset.vbCons));
  vbEl.innerHTML=vb.html;
  vbEl.style.color=vb.color;
}
}"""


def build_panel_81():
    targets = [flux_target(PANEL_81_QUERY, "A")]
    panel = business_text_panel(
        panel_id=81,
        grid_pos={"x": 0, "y": 16, "w": 14, "h": 10},
        targets=targets,
        content=PANEL_81_CONTENT,
        after_render=PANEL_81_AFTER_RENDER,
    )
    return panel


# ===================================================================
# PANEL 83 -- Heat Tiles
# ===================================================================

PANEL_83_QUERY = r"""import "math"
import "array"
import "strings"
import "date"
import "timezone"

option location = timezone.location(name: "Europe/Prague")

// -- Krb (fireplace) --
krb_w_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "krb" and r._field == "apower")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

krb_t_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "krb" and r._field == "tC")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// Krb trend (delta over 1h)
krb_now = from(bucket: "default")
  |> range(start: -2h)
  |> filter(fn: (r) => r._measurement == "krb" and r._field == "tC")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

krb_1h = from(bucket: "default")
  |> range(start: -2h, stop: -50m)
  |> filter(fn: (r) => r._measurement == "krb" and r._field == "tC")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

krb_trend_val = if exists krb_now._value and exists krb_1h._value
  then math.round(x: (krb_now._value - krb_1h._value) * 10.0) / 10.0
  else 0.0

// -- COP --
cop_now = from(bucket: "default")
  |> range(start: -24h)
  |> filter(fn: (r) => r._measurement == "Estia" and r._field == "cop_24h")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

cop_3h_ago = from(bucket: "default")
  |> range(start: -6h, stop: -2h)
  |> filter(fn: (r) => r._measurement == "Estia" and r._field == "cop_24h")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

cop_delta = if exists cop_now._value and exists cop_3h_ago._value
  then math.round(x: (cop_now._value - cop_3h_ago._value) * 100.0) / 100.0
  else 0.0

// -- Compressor on (float 0/1) --
comp_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
comp_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "compressor_on")
  |> last()
  |> keep(columns: ["_time", "_value"])
comp_rec = union(tables: [comp_default, comp_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Coil on (float 0/1) --
coil_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
coil_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "coil_on")
  |> last()
  |> keep(columns: ["_time", "_value"])
coil_rec = union(tables: [coil_default, coil_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Water pump on (float 0/1; change 047) --
pump_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
pump_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "pump_on")
  |> last()
  |> keep(columns: ["_time", "_value"])
pump_rec = union(tables: [pump_default, pump_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Estia temps --
out_temp_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
out_temp_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "out_temp")
  |> last()
  |> keep(columns: ["_time", "_value"])
out_temp_rec = union(tables: [out_temp_default, out_temp_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

in_temp_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
in_temp_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "in_temp")
  |> last()
  |> keep(columns: ["_time", "_value"])
in_temp_rec = union(tables: [in_temp_default, in_temp_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Target temp --
target_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "target_temp")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Water (becka) temp --
water_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "becka" and r._field == "tC")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Water trend (1h) --
water_now = from(bucket: "default")
  |> range(start: -2h)
  |> filter(fn: (r) => r._measurement == "becka" and r._field == "tC")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

water_1h = from(bucket: "default")
  |> range(start: -2h, stop: -50m)
  |> filter(fn: (r) => r._measurement == "becka" and r._field == "tC")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

water_trend_val = if exists water_now._value and exists water_1h._value
  then math.round(x: (water_now._value - water_1h._value) * 10.0) / 10.0
  else 0.0

target_t = if exists target_raw._value then math.round(x: float(v: target_raw._value) * 10.0) / 10.0 else 0.0
water_t = if exists water_raw._value then math.round(x: float(v: water_raw._value) * 10.0) / 10.0 else 0.0
delta_t = math.round(x: (target_t - water_t) * 10.0) / 10.0

// -- TC time-series (dashboard timeframe, 5-min windows) --
target_ts = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "estia" and r._field == "target_temp")
  |> aggregateWindow(every: 5m, fn: last)
  |> filter(fn: (r) => exists r._value)
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _encoded: string(v: date.hour(t: r._time) * 60 + date.minute(t: r._time)) + ":" + string(v: math.round(x: r._value * 10.0) / 10.0)}))
  |> findColumn(fn: (key) => true, column: "_encoded")

target_ts_str = strings.joinStr(arr: target_ts, v: ",")

water_ts = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "becka" and r._field == "tC")
  |> aggregateWindow(every: 5m, fn: last)
  |> filter(fn: (r) => exists r._value)
  |> sort(columns: ["_time"])
  |> map(fn: (r) => ({r with _encoded: string(v: date.hour(t: r._time) * 60 + date.minute(t: r._time)) + ":" + string(v: math.round(x: r._value * 10.0) / 10.0)}))
  |> findColumn(fn: (key) => true, column: "_encoded")

water_ts_str = strings.joinStr(arr: water_ts, v: ",")

out_temp_val = if exists out_temp_rec._value then math.round(x: float(v: out_temp_rec._value) * 10.0) / 10.0 else 0.0
in_temp_val = if exists in_temp_rec._value then math.round(x: float(v: in_temp_rec._value) * 10.0) / 10.0 else 0.0
out_delta = math.round(x: (out_temp_val - target_t) * 10.0) / 10.0
in_delta = math.round(x: (in_temp_val - target_t) * 10.0) / 10.0
water_delta = math.round(x: (water_t - target_t) * 10.0) / 10.0

array.from(rows: [{
  krb_w: if exists krb_w_raw._value then math.round(x: float(v: krb_w_raw._value)) else 0.0,
  krb_t: if exists krb_t_raw._value then math.round(x: float(v: krb_t_raw._value) * 10.0) / 10.0 else 0.0,
  krb_trend: krb_trend_val,
  cop: if exists cop_now._value then math.round(x: float(v: cop_now._value) * 100.0) / 100.0 else 0.0,
  cop_3h: cop_delta,
  compressor: if exists comp_rec._value then comp_rec._value else 0.0,
  coil: if exists coil_rec._value then coil_rec._value else 0.0,
  pump: if exists pump_rec._value then pump_rec._value else 0.0,
  out_temp: out_temp_val,
  in_temp: in_temp_val,
  out_delta: out_delta,
  in_delta: in_delta,
  target_t: target_t,
  water_t: water_t,
  delta_t: delta_t,
  water_delta: water_delta,
  water_trend: water_trend_val,
  target_ts: target_ts_str,
  water_ts: water_ts_str,
}])"""

PANEL_83_CONTENT = r"""<style>
.htiles-wrap{display:flex;flex-direction:column;height:100%;min-height:0}
.htiles{font-family:'Inter','Helvetica Neue',Arial,sans-serif;display:grid;grid-template-columns:1fr 1fr 1.3fr;gap:4px;padding:4px 8px;flex:0 0 auto}
.htile{background:#1a1d22;border:1px solid rgba(255,255,255,0.06);border-radius:6px;padding:4px 10px;display:flex;flex-direction:column;gap:1px}
.htile .lab{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#8e8e8e;font-weight:700}
.htile .big{font-size:28px;font-weight:700;line-height:1}
.htile .sub{font-size:12px;color:#8e8e8e}
.htile .sub b{color:#d8d9da;font-weight:700}
.htile-head{display:flex;align-items:center;justify-content:space-between}
.pill-sm{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;border:1px solid transparent}
.pill-sm-comp{background:rgba(115,191,105,.14);color:#73bf69;border-color:rgba(115,191,105,.28)}
.pill-sm-coil{background:rgba(242,73,92,.14);color:#f2495c;border-color:rgba(242,73,92,.28)}
.pill-sm-off{background:rgba(142,142,142,.10);color:#6a6a6a;border-color:rgba(142,142,142,.18)}
.pill-sm-on{background:rgba(115,191,105,.14);color:#73bf69;border-color:rgba(115,191,105,.28)}
.pill-sm .dot{width:6px;height:6px;border-radius:50%;background:currentColor}
.htile-head-hp{flex-wrap:wrap;gap:2px 4px}
.htile-head-hp .lab,.htile-head-hp .pill-sm{white-space:nowrap}
.pill-group{display:inline-flex;gap:4px}
.htile-row{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.tc-chart{flex:1;min-height:80px;margin:0 -4px}
.hstats{font-family:'Inter','Helvetica Neue',Arial,sans-serif;display:flex;background:#111217;overflow:hidden;flex-shrink:0}
.hstats .s{flex:1;padding:6px 12px;border-right:1px solid rgba(255,255,255,0.06);display:flex;flex-direction:column;gap:3px;justify-content:center}
.hstats .s:last-child{border-right:none}
.hstats .lab{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#8e8e8e;font-weight:700}
.hstats .val{font-size:28px;font-weight:700;line-height:1}
.hstats .val .unit{font-size:12px;color:#8e8e8e;margin-left:3px;font-weight:400}
</style>
<div class="htiles-wrap">
<div class="htiles">
  <div class="htile">
    <div class="htile-head">
      <span class="lab">Krb</span>
      {{#if (gt krb_w 20)}}<span class="pill-sm pill-sm-on"><span class="dot"></span>On</span>{{else}}<span class="pill-sm pill-sm-off"><span class="dot"></span>Off</span>{{/if}}
    </div>
    <div class="htile-row">
      <span class="big" style="color:{{#if (gt krb_t 70)}}#f2495c{{else if (gt krb_t 65)}}#c87060{{else if (gt krb_t 60)}}#9d9865{{else if (gt krb_t 15)}}#73bf69{{else if (gt krb_t 10)}}#9d9865{{else if (gt krb_t 5)}}#c87060{{else}}#f2495c{{/if}}">{{krb_t}}&deg;</span>
      <span style="font-size:16px;font-weight:700;line-height:1;color:#5794F2">{{#if (gt krb_trend 0)}}&uarr;{{else if (gt 0 krb_trend)}}&darr;{{else}}&mdash;{{/if}} {{krb_trend}}<span style="font-size:12px;font-weight:600;color:#8e8e8e"> &deg;/h</span></span>
    </div>
  </div>
  <div class="htile">
    <span class="lab">COP &middot; 24h</span>
    <div class="htile-row">
      <span class="big" style="color:{{#if (gt cop 3.5)}}#73bf69{{else if (gt cop 2.5)}}#FADE2A{{else}}#f2495c{{/if}}">{{cop}}</span>
      <span style="font-size:16px;font-weight:700;line-height:1;color:{{#if (gt cop_3h 0)}}#73bf69{{else if (gt 0 cop_3h)}}#f2495c{{else}}#8e8e8e{{/if}}">{{#if (gt cop_3h 0)}}&uarr;{{else if (gt 0 cop_3h)}}&darr;{{else}}&mdash;{{/if}} {{cop_3h}}<span style="font-size:11px;font-weight:600;color:#8e8e8e;margin-left:3px">3h</span></span>
    </div>
  </div>
  <div class="htile">
    <div class="htile-head htile-head-hp">
      <span class="lab">Heat Pump</span>
      <span class="pill-group">
        {{#if (gt compressor 0)}}<span class="pill-sm pill-sm-comp"><span class="dot"></span>Compressor</span>{{else if (gt coil 0)}}<span class="pill-sm pill-sm-coil"><span class="dot"></span>Heat coil</span>{{else}}<span class="pill-sm pill-sm-off"><span class="dot"></span>Off</span>{{/if}}
        {{#if (gt pump 0)}}<span class="pill-sm pill-sm-on"><span class="dot"></span>Pump</span>{{else}}<span class="pill-sm pill-sm-off"><span class="dot"></span>Pump</span>{{/if}}
      </span>
    </div>
    <div class="htile-row">
      <span style="font-size:28px;font-weight:700;line-height:1;color:{{#if (gt out_delta 1)}}#FF9830{{else if (gt out_delta 0.5)}}#FDBA2D{{else if (gt out_delta 0)}}#FADE2A{{else if (gt out_delta -1)}}#D0E64B{{else if (gt out_delta -2)}}#A5D87D{{else if (gt out_delta -3)}}#7EC4C3{{else if (gt out_delta -4)}}#6AACE2{{else}}#5794F2{{/if}}">{{out_temp}}&deg;<span style="font-size:11px;font-weight:600;color:#8e8e8e;margin-left:3px">out</span></span>
      <span style="font-size:14px;color:#555;font-weight:500">/</span>
      <span style="font-size:28px;font-weight:700;line-height:1;color:{{#if (gt in_delta 1)}}#FF9830{{else if (gt in_delta 0.5)}}#FDBA2D{{else if (gt in_delta 0)}}#FADE2A{{else if (gt in_delta -1)}}#D0E64B{{else if (gt in_delta -2)}}#A5D87D{{else if (gt in_delta -3)}}#7EC4C3{{else if (gt in_delta -4)}}#6AACE2{{else}}#5794F2{{/if}}">{{in_temp}}&deg;<span style="font-size:11px;font-weight:600;color:#8e8e8e;margin-left:3px">in</span></span>
    </div>
  </div>
</div>
<div id="tc-chart" class="tc-chart" data-target="{{target_ts}}" data-water="{{water_ts}}"></div>
<div class="hstats">
  <div class="s"><span class="lab">Target</span><span class="val" style="color:#73bf69">{{target_t}}<span class="unit">&deg;C</span></span></div>
  <div class="s"><span class="lab">Water</span><span class="val" style="color:{{#if (gt water_delta 1)}}#FF9830{{else if (gt water_delta 0.5)}}#FDBA2D{{else if (gt water_delta 0)}}#FADE2A{{else if (gt water_delta -1)}}#D0E64B{{else if (gt water_delta -2)}}#A5D87D{{else if (gt water_delta -3)}}#7EC4C3{{else if (gt water_delta -4)}}#6AACE2{{else}}#5794F2{{/if}}">{{water_t}}<span class="unit">&deg;C</span></span></div>
  <div class="s"><span class="lab">&Delta;</span><span class="val" style="color:{{#if (gt water_delta 1)}}#FF9830{{else if (gt water_delta 0.5)}}#FDBA2D{{else if (gt water_delta 0)}}#FADE2A{{else if (gt water_delta -1)}}#D0E64B{{else if (gt water_delta -2)}}#A5D87D{{else if (gt water_delta -3)}}#7EC4C3{{else if (gt water_delta -4)}}#6AACE2{{else}}#5794F2{{/if}}">{{delta_t}}<span class="unit">K</span></span></div>
  <div class="s"><span class="lab">Trend 1h</span><span class="val" style="color:{{#if (gt water_trend 0)}}#73bf69{{else if (gt 0 water_trend)}}#f2495c{{else}}#8e8e8e{{/if}}">{{#if (gt water_trend 0)}}&uarr;{{else if (gt 0 water_trend)}}&darr;{{else}}&mdash;{{/if}} {{water_trend}}<span class="unit">K/h</span></span></div>
</div>
</div>"""


PANEL_83_AFTER_RENDER = r"""
var el=document.getElementById("tc-chart");
if(!el)return;
var tStr=el.dataset.target||"";
var wStr=el.dataset.water||"";

function parse(s){
  if(!s)return[];
  var pts=[];var seen={};
  var pairs=s.split(",");
  for(var i=0;i<pairs.length;i++){
    var idx=pairs[i].indexOf(":");
    if(idx>0){
      var m=parseInt(pairs[i].substring(0,idx),10);
      var v=parseFloat(pairs[i].substring(idx+1));
      if(!isNaN(m)&&!isNaN(v)&&!seen[m]){seen[m]=true;pts.push({m:m,v:v})}
    }
  }
  pts.sort(function(a,b){return a.m-b.m});
  return pts;
}

var tPts=parse(tStr);
var wPts=parse(wStr);
var all=tPts.concat(wPts);
if(all.length<2){
  el.innerHTML='<div style="color:#5a5e72;font-size:11px;text-align:center;padding:16px">No TC data</div>';
  return;
}

var allM=all.map(function(p){return p.m});
var allV=all.map(function(p){return p.v});
var mMin=Math.min.apply(null,allM);
var mMax=Math.max.apply(null,allM);
var vMin=Math.min.apply(null,allV)-3;
var vMax=Math.max.apply(null,allV)+3;
if(vMax-vMin<8){var mid=(vMax+vMin)/2;vMin=mid-4;vMax=mid+4}
if(mMax===mMin)mMax=mMin+1;

var W=el.offsetWidth||400;
var H=el.offsetHeight||100;
var padL=30,padR=8,padT=8,padB=16;

function xS(m){return padL+((m-mMin)/(mMax-mMin))*(W-padL-padR)}
function yS(v){return padT+((vMax-v)/(vMax-vMin))*(H-padT-padB)}

function crPath(P){
  if(P.length<2)return"";
  var d="M"+xS(P[0].m)+","+yS(P[0].v);
  for(var i=0;i<P.length-1;i++){
    var i0=i>0?i-1:0,i1=i,i2=i+1,i3=i+2<P.length?i+2:P.length-1;
    var x1=xS(P[i1].m),y1=yS(P[i1].v);
    var x2=xS(P[i2].m),y2=yS(P[i2].v);
    d+=" C"+(x1+(xS(P[i2].m)-xS(P[i0].m))/6)+","+(y1+(yS(P[i2].v)-yS(P[i0].v))/6)+" "+(x2-(xS(P[i3].m)-xS(P[i1].m))/6)+","+(y2-(yS(P[i3].v)-yS(P[i1].v))/6)+" "+x2+","+y2;
  }
  return d;
}

// Grid lines
var gridY="";
var step=Math.ceil((vMax-vMin)/4);
if(step<1)step=1;
var gStart=Math.ceil(vMin/step)*step;
for(var g=gStart;g<=vMax;g+=step){
  var gy=yS(g);
  gridY+='<line x1="'+padL+'" y1="'+gy+'" x2="'+(W-padR)+'" y2="'+gy+'" stroke="#3a4048" stroke-width="0.5" stroke-dasharray="4 3"/>';
  gridY+='<text x="'+(padL-4)+'" y="'+(gy+3)+'" text-anchor="end" fill="#b8b9ba" font-size="11" font-family="Inter,sans-serif">'+g+'</text>';
}

// Time labels
var tLabels="";
var span=mMax-mMin;
var tStep=span>120?60:span>60?30:15;
var tStart=Math.ceil(mMin/tStep)*tStep;
for(var t=tStart;t<=mMax;t+=tStep){
  var tx=xS(t);
  var hh=Math.floor(t/60);
  var mm=t%60;
  var label=String(hh).padStart(2,"0")+":"+String(mm).padStart(2,"0");
  tLabels+='<text x="'+tx+'" y="'+(H-2)+'" text-anchor="middle" fill="#b8b9ba" font-size="11" font-family="Inter,sans-serif">'+label+'</text>';
}

// Draw lines
var svg='<svg width="'+W+'" height="'+H+'" style="display:block">';
svg+='<defs><linearGradient id="tg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#73bf69" stop-opacity="0.2"/><stop offset="100%" stop-color="#73bf69" stop-opacity="0"/></linearGradient></defs>';
svg+=gridY+tLabels;

if(tPts.length>=2){
  var tLine=crPath(tPts);
  var tArea=tLine+" L"+xS(tPts[tPts.length-1].m)+","+yS(vMin)+" L"+xS(tPts[0].m)+","+yS(vMin)+" Z";
  svg+='<path d="'+tArea+'" fill="url(#tg)"/>';
  svg+='<path d="'+tLine+'" fill="none" stroke="#73bf69" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>';
}

if(wPts.length>=2){
  var wLine=crPath(wPts);
  svg+='<path d="'+wLine+'" fill="none" stroke="#FADE2A" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>';
}

svg+='</svg>';
el.innerHTML=svg;
"""


def build_panel_83():
    targets = [flux_target(PANEL_83_QUERY, "A")]
    return business_text_panel(
        panel_id=83,
        grid_pos={"x": 14, "y": 16, "w": 10, "h": 10},
        targets=targets,
        content=PANEL_83_CONTENT,
        helpers=PANEL_80_HELPERS,  # same lt/gt/gte/abs helpers
        after_render=PANEL_83_AFTER_RENDER,
    )


# ===================================================================
# PANEL 86 -- Vehicles
# ===================================================================

PANEL_86_QUERY = r"""import "math"
import "array"

// -- Enyaq --
enyaq_soc_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "battery_level_enyaq")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

enyaq_range_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "electric_range_enyaq")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

enyaq_time_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
enyaq_time_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "charging_time_left_enyaq")
  |> last()
  |> keep(columns: ["_time", "_value"])
enyaq_time_rec = union(tables: [enyaq_time_default, enyaq_time_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- ID.3 --
vw_soc_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "battery_level_vw")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_range_raw = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "electric_range_vw")
  |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_time_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
vw_time_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "charging_time_left_vw")
  |> last()
  |> keep(columns: ["_time", "_value"])
vw_time_rec = union(tables: [vw_time_default, vw_time_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Per-car plug state --
enyaq_plug_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
enyaq_plug_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "plug_connected_enyaq")
  |> last()
  |> keep(columns: ["_time", "_value"])
enyaq_plug_rec = union(tables: [enyaq_plug_default, enyaq_plug_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_plug_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
vw_plug_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "plug_connected_vw")
  |> last()
  |> keep(columns: ["_time", "_value"])
vw_plug_rec = union(tables: [vw_plug_default, vw_plug_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Driving: the last 10 min only, whatever the dashboard range (change 021) --
enyaq_driving_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
enyaq_driving_real = from(bucket: "default")
  |> range(start: -10m)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "driving_enyaq")
  |> last()
  |> keep(columns: ["_time", "_value"])
enyaq_driving_rec = union(tables: [enyaq_driving_default, enyaq_driving_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_driving_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
vw_driving_real = from(bucket: "default")
  |> range(start: -10m)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "driving_vw")
  |> last()
  |> keep(columns: ["_time", "_value"])
vw_driving_rec = union(tables: [vw_driving_default, vw_driving_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Target SoC --
enyaq_target_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
enyaq_target_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "target_soc_enyaq")
  |> last()
  |> keep(columns: ["_time", "_value"])
enyaq_target_rec = union(tables: [enyaq_target_default, enyaq_target_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_target_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
vw_target_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "target_soc_vw")
  |> last()
  |> keep(columns: ["_time", "_value"])
vw_target_rec = union(tables: [vw_target_default, vw_target_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Address (string field from diag/ topic) --
enyaq_addr_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: ""}])
enyaq_addr_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "address_enyaq")
  |> last()
  |> keep(columns: ["_time", "_value"])
enyaq_addr_rec = union(tables: [enyaq_addr_default, enyaq_addr_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_addr_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: ""}])
vw_addr_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "address_vw")
  |> last()
  |> keep(columns: ["_time", "_value"])
vw_addr_rec = union(tables: [vw_addr_default, vw_addr_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Capture time (epoch seconds; the car's own reading time, not fetch time) --
enyaq_cap_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
enyaq_cap_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "captured_enyaq")
  |> last()
  |> keep(columns: ["_time", "_value"])
enyaq_cap_rec = union(tables: [enyaq_cap_default, enyaq_cap_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

vw_cap_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
vw_cap_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "captured_vw")
  |> last()
  |> keep(columns: ["_time", "_value"])
vw_cap_rec = union(tables: [vw_cap_default, vw_cap_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

// -- Shared wallbox --
charge_default = array.from(rows: [{_time: 2000-01-01T00:00:00Z, _value: 0.0}])
charge_real = from(bucket: "default")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "Car" and r._field == "charging_wallbox_power")
  |> last()
  |> keep(columns: ["_time", "_value"])
charge_rec = union(tables: [charge_default, charge_real])
  |> sort(columns: ["_time"]) |> last()
  |> findRecord(fn: (key) => true, idx: 0)

enyaq_soc = if exists enyaq_soc_raw._value then math.round(x: float(v: enyaq_soc_raw._value)) else 0.0
enyaq_range = if exists enyaq_range_raw._value then math.round(x: float(v: enyaq_range_raw._value)) else 0.0
enyaq_max = if enyaq_soc > 0.0 then math.round(x: enyaq_range / enyaq_soc * 100.0) else 0.0
enyaq_time = if exists enyaq_time_rec._value then math.round(x: float(v: enyaq_time_rec._value)) else 0.0

vw_soc = if exists vw_soc_raw._value then math.round(x: float(v: vw_soc_raw._value)) else 0.0
vw_range = if exists vw_range_raw._value then math.round(x: float(v: vw_range_raw._value)) else 0.0
vw_max = if vw_soc > 0.0 then math.round(x: vw_range / vw_soc * 100.0) else 0.0
vw_time = if exists vw_time_rec._value then math.round(x: float(v: vw_time_rec._value)) else 0.0

charge_w = if exists charge_rec._value then float(v: charge_rec._value) else 0.0
enyaq_plug = if exists enyaq_plug_rec._value then float(v: enyaq_plug_rec._value) else 0.0
vw_plug = if exists vw_plug_rec._value then float(v: vw_plug_rec._value) else 0.0
enyaq_driving = if exists enyaq_driving_rec._value then float(v: enyaq_driving_rec._value) else 0.0
vw_driving = if exists vw_driving_rec._value then float(v: vw_driving_rec._value) else 0.0
enyaq_target = if exists enyaq_target_rec._value then math.round(x: float(v: enyaq_target_rec._value)) else 0.0
vw_target = if exists vw_target_rec._value then math.round(x: float(v: vw_target_rec._value)) else 0.0
enyaq_addr = if exists enyaq_addr_rec._value then string(v: enyaq_addr_rec._value) else ""
vw_addr = if exists vw_addr_rec._value then string(v: vw_addr_rec._value) else ""
enyaq_cap = if exists enyaq_cap_rec._value then float(v: enyaq_cap_rec._value) else 0.0
vw_cap = if exists vw_cap_rec._value then float(v: vw_cap_rec._value) else 0.0

array.from(rows: [{
  enyaq_soc: enyaq_soc, enyaq_range: enyaq_range, enyaq_max: enyaq_max, enyaq_time: enyaq_time, enyaq_target: enyaq_target,
  vw_soc: vw_soc, vw_range: vw_range, vw_max: vw_max, vw_time: vw_time, vw_target: vw_target,
  charge_w: charge_w, enyaq_plug: enyaq_plug, vw_plug: vw_plug,
  enyaq_driving: enyaq_driving, vw_driving: vw_driving,
  enyaq_addr: enyaq_addr, vw_addr: vw_addr, enyaq_cap: enyaq_cap, vw_cap: vw_cap,
}])"""

PANEL_86_CONTENT = r"""<style>
.cars{font-family:'Inter','Helvetica Neue',Arial,sans-serif;display:grid;grid-template-columns:1fr;grid-auto-rows:1fr;gap:6px;padding:6px 12px 0;height:100%;min-height:0}
.car-card{background:#1a1d22;border:1px solid rgba(255,255,255,0.06);border-radius:8px;padding:8px 14px;display:flex;flex-direction:column;gap:4px;justify-content:center}
.car-row1{display:flex;align-items:center;gap:10px}
.car-name{font-size:24px;font-weight:700;flex-shrink:0;white-space:nowrap;line-height:1;letter-spacing:-0.01em;color:#d8d9da}
.car-soc-bar{flex:1;height:20px;background:#0e1013;border-radius:10px;overflow:visible;position:relative}
.car-soc-bar .gradient{position:absolute;inset:0;border-radius:10px;background:linear-gradient(90deg,#f2495c 0%,#f2495c 10%,#FF6B3D 10%,#FF6B3D 20%,#FF9830 20%,#FF9830 30%,#73bf69 30%,#73bf69 90%,#5794F2 90%,#5794F2 100%)}
.car-soc-bar .cover{position:absolute;top:0;right:0;height:100%;background:#0e1013;border-radius:0 10px 10px 0}
.car-soc-bar .target-marker{position:absolute;top:-4px;width:3px;height:28px;background:#FADE2A;opacity:0.9;border-radius:1.5px;transform:translateX(-50%);display:none}
.car-soc-bar .target-label{position:absolute;top:-20px;font-size:9px;font-weight:700;color:#FADE2A;letter-spacing:.05em;transform:translateX(-50%);white-space:nowrap;display:none}
.car-soc-bar .full-marker{position:absolute;top:-4px;left:100%;width:3px;height:28px;background:#666;opacity:0.7;border-radius:1.5px;transform:translateX(-50%)}
.car-soc-bar .full-label{position:absolute;top:-20px;left:100%;font-size:9px;font-weight:700;color:#666;letter-spacing:.05em;transform:translateX(-50%);white-space:nowrap}
.car-soc{font-size:20px;font-weight:700;min-width:60px;text-align:right;line-height:1;white-space:nowrap}
.car-row2{display:flex;align-items:baseline;gap:14px;font-size:22px}
.car-row2 .car-range{color:#d8d9da;font-weight:700;font-size:22px}
.car-row2 .car-maxrange{color:#8e8e8e}
.car-row2 .car-timeleft{color:#FF9830;font-weight:600}
.car-row2 .car-status{margin-left:auto}
.pill-car{display:inline-flex;align-items:center;gap:5px;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;border:1px solid transparent}
.pill-car-disc{background:rgba(142,142,142,.10);color:#8e8e8e;border-color:rgba(142,142,142,.18)}
.pill-car-chg{background:rgba(255,152,48,.14);color:#FF9830;border-color:rgba(255,152,48,.28)}
.pill-car-conn{background:rgba(115,191,105,.14);color:#73bf69;border-color:rgba(115,191,105,.28)}
.pill-car-drv{background:rgba(87,148,242,.14);color:#5794F2;border-color:rgba(87,148,242,.28)}
.pill-car .dot{width:6px;height:6px;border-radius:50%;background:currentColor}
@keyframes car-pulse{0%,100%{opacity:1}50%{opacity:.4}}
.car-card.charging .car-soc-bar .gradient{animation:car-pulse 2s ease-in-out infinite}
.car-row3{font-size:18px;color:#8e8e8e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.2}
.car-row3 .car-age{color:#6e6e6e}
</style>
<div class="cars" id="cars-root"
  data-enyaq-soc="{{enyaq_soc}}" data-enyaq-range="{{enyaq_range}}" data-enyaq-max="{{enyaq_max}}" data-enyaq-time="{{enyaq_time}}" data-enyaq-target="{{enyaq_target}}"
  data-vw-soc="{{vw_soc}}" data-vw-range="{{vw_range}}" data-vw-max="{{vw_max}}" data-vw-time="{{vw_time}}" data-vw-target="{{vw_target}}"
  data-charge-w="{{charge_w}}" data-enyaq-plug="{{enyaq_plug}}" data-vw-plug="{{vw_plug}}"
  data-enyaq-cap="{{enyaq_cap}}" data-vw-cap="{{vw_cap}}"
  data-enyaq-driving="{{enyaq_driving}}" data-vw-driving="{{vw_driving}}">

  <div class="car-card" id="car-enyaq">
    <div class="car-row1">
      <div class="car-soc-bar">
        <div class="gradient"></div>
        <div class="cover" id="enyaq-cover"></div>
        <div class="full-marker"></div>
        <div class="full-label">100%</div>
        <div class="target-marker" id="enyaq-target-marker"></div>
        <div class="target-label" id="enyaq-target-label"></div>
      </div>
      <div class="car-soc" id="enyaq-soc-text">{{enyaq_soc}}%</div>
    </div>
    <div class="car-row2">
      <span class="car-name">Enyaq</span>
      <span class="car-range">{{enyaq_range}} km</span>
      <span class="car-maxrange">max {{enyaq_max}} km</span>
      <span class="car-timeleft" id="enyaq-time"></span>
      <span class="car-status" id="enyaq-status"></span>
    </div>
    <div class="car-row3" id="enyaq-row3"><span class="car-addr">{{enyaq_addr}}</span><span class="car-age" id="enyaq-age"></span></div>
  </div>

  <div class="car-card" id="car-vw">
    <div class="car-row1">
      <div class="car-soc-bar">
        <div class="gradient"></div>
        <div class="cover" id="vw-cover"></div>
        <div class="full-marker"></div>
        <div class="full-label">100%</div>
        <div class="target-marker" id="vw-target-marker"></div>
        <div class="target-label" id="vw-target-label"></div>
      </div>
      <div class="car-soc" id="vw-soc-text">{{vw_soc}}%</div>
    </div>
    <div class="car-row2">
      <span class="car-name">ID.3</span>
      <span class="car-range">{{vw_range}} km</span>
      <span class="car-maxrange">max {{vw_max}} km</span>
      <span class="car-timeleft" id="vw-time"></span>
      <span class="car-status" id="vw-status"></span>
    </div>
    <div class="car-row3" id="vw-row3"><span class="car-addr">{{vw_addr}}</span><span class="car-age" id="vw-age"></span></div>
  </div>
</div>"""

# Change 021: one status rule for both car cards. Charging comes from the wallbox
# power and the plug flag; there is one wallbox, so only one card can win it.
CAR_STATUS_JS = r"""function carStatus(car,other,chargeW){
  var wins=true;
  if(other.plug>0){
    var a=car.timeLeft>0,b=other.timeLeft>0;
    if(a!==b)wins=a;
    else if(car.cap!==other.cap)wins=car.cap>other.cap;
    else wins=car.id==="enyaq";
  }
  if(chargeW>0.1&&car.plug>0&&wins)return{cls:"pill-car-chg",label:"Charging"};
  if(car.driving>0)return{cls:"pill-car-drv",label:"Driving"};
  if(car.plug>0)return{cls:"pill-car-conn",label:"Connected"};
  return{cls:"pill-car-disc",label:"Disconnected"};
}
"""

PANEL_86_AFTER_RENDER = CAR_STATUS_JS + r"""var root=document.getElementById("cars-root");
if(!root)return;
var eSoc=parseFloat(root.dataset.enyaqSoc)||0;
var eTime=parseFloat(root.dataset.enyaqTime)||0;
var eTarget=parseFloat(root.dataset.enyaqTarget)||0;
var vSoc=parseFloat(root.dataset.vwSoc)||0;
var vTime=parseFloat(root.dataset.vwTime)||0;
var vTarget=parseFloat(root.dataset.vwTarget)||0;
var chargeW=parseFloat(root.dataset.chargeW)||0;
var ePlug=parseFloat(root.dataset.enyaqPlug)||0;
var vPlug=parseFloat(root.dataset.vwPlug)||0;
var eCap=parseFloat(root.dataset.enyaqCap)||0;
var vCap=parseFloat(root.dataset.vwCap)||0;

// Data-capture age — the car's own reading time, not our fetch time.
function ageStr(cap){
  if(!cap||cap<=0)return "";
  var s=Math.floor(Date.now()/1000-cap);
  if(s<0)s=0;
  if(s<60)return "just now";
  var m=Math.floor(s/60);
  if(m<60)return m+" min ago";
  var h=Math.floor(m/60);
  if(h<24)return h+" h ago";
  return Math.floor(h/24)+" d ago";
}
function setRow3(rowId,ageId,cap){
  var row=document.getElementById(rowId);
  if(!row)return;
  var addrSpan=row.querySelector(".car-addr");
  var hasAddr=addrSpan&&addrSpan.textContent.trim().length>0;
  var age=ageStr(cap);
  var ageEl=document.getElementById(ageId);
  if(ageEl)ageEl.textContent=age?(hasAddr?" · "+age:age):"";
  row.style.display=(hasAddr||age)?"":"none";
}
setRow3("enyaq-row3","enyaq-age",eCap);
setRow3("vw-row3","vw-age",vCap);

// SoC bar cover
var ec=document.getElementById("enyaq-cover");
if(ec)ec.style.width=(100-eSoc)+"%";
var vc=document.getElementById("vw-cover");
if(vc)vc.style.width=(100-vSoc)+"%";

// SoC text color
function socColor(s){return s>90?"#5794F2":s>=30?"#73bf69":s>=20?"#FF9830":s>=10?"#FF6B3D":"#f2495c";}
var esTxt=document.getElementById("enyaq-soc-text");
if(esTxt)esTxt.style.color=socColor(eSoc);
var vsTxt=document.getElementById("vw-soc-text");
if(vsTxt)vsTxt.style.color=socColor(vSoc);

// Status pills — one rule for both cards (change 021)
var eStat=document.getElementById("enyaq-status");
var vStat=document.getElementById("vw-status");
var eDrv=parseFloat(root.dataset.enyaqDriving)||0;
var vDrv=parseFloat(root.dataset.vwDriving)||0;
var eCar={id:"enyaq",plug:ePlug,timeLeft:eTime,driving:eDrv,cap:eCap};
var vCar={id:"vw",plug:vPlug,timeLeft:vTime,driving:vDrv,cap:vCap};

function pill(cls,label){return '<span class="pill-car '+cls+'"><span class="dot"></span>'+label+'</span>';}
function showStatus(el,cardId,st){
  if(!el)return;
  el.innerHTML=pill(st.cls,st.label);
  if(st.label==="Charging"){
    var card=document.getElementById(cardId);
    if(card)card.classList.add("charging");
  }
}
showStatus(eStat,"car-enyaq",carStatus(eCar,vCar,chargeW));
showStatus(vStat,"car-vw",carStatus(vCar,eCar,chargeW));

// Time left
var eTimeEl=document.getElementById("enyaq-time");
if(eTimeEl&&eTime>0)eTimeEl.textContent="~"+Math.round(eTime)+" min";
var vTimeEl=document.getElementById("vw-time");
if(vTimeEl&&vTime>0)vTimeEl.textContent="~"+Math.round(vTime)+" min";

// Target SoC markers
function showTarget(markerId,labelId,targetSoc){
  if(targetSoc<=0)return;
  var marker=document.getElementById(markerId);
  var label=document.getElementById(labelId);
  if(marker){marker.style.left=targetSoc+"%";marker.style.display="block";}
  if(label){label.style.left=targetSoc+"%";label.textContent="TARGET "+Math.round(targetSoc)+"%";label.style.display="block";}
}
showTarget("enyaq-target-marker","enyaq-target-label",eTarget);
showTarget("vw-target-marker","vw-target-label",vTarget);"""


def build_panel_86():
    targets = [flux_target(PANEL_86_QUERY, "A")]
    return business_text_panel(
        panel_id=86,
        grid_pos={"x": 14, "y": 8, "w": 10, "h": 8},
        targets=targets,
        content=PANEL_86_CONTENT,
        after_render=PANEL_86_AFTER_RENDER,
        helpers=PANEL_80_HELPERS,
    )


# ===================================================================
# Main: load, replace panels, write
# ===================================================================

def main():
    with open(DASHBOARD_PATH, "r") as f:
        data = json.load(f)

    existing_panels = data["dashboard"]["panels"]

    # Build new panels (7 panels -- 82 merged into 80, 85 merged into 83)
    panels = [
        build_panel_70(existing_panels),   # Outdoor
        build_panel_67(existing_panels),   # Indoor
        build_panel_80(),                   # Energy Topology + Stats
        build_panel_81(),                   # Energy Chart
        build_panel_83(),                   # Heat Tiles + Stats
        build_panel_86(),                   # Vehicles
    ]

    # Replace panels
    data["dashboard"]["panels"] = panels

    # Ensure dashboard metadata is correct
    data["dashboard"]["uid"] = "q50mEhf7k"
    data["dashboard"]["title"] = "Prdikov"
    data["dashboard"]["refresh"] = "10s"
    data["dashboard"]["time"] = {"from": "now-3h", "to": "now"}

    # Write back
    with open(DASHBOARD_PATH, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Dashboard written to {DASHBOARD_PATH}")
    print(f"  Panels: {len(panels)}")
    for p in panels:
        gp = p["gridPos"]
        print(f"    ID {p['id']:3d}  {p['type'][:30]:30s}  "
              f"({gp['x']},{gp['y']}) {gp['w']}x{gp['h']}")


if __name__ == "__main__":
    main()
