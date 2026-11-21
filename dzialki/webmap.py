"""Self-contained interactive map (Leaflet) of the terrain/retention analysis of one parcel.

All layers are embedded as GeoJSON (WGS84) in a single HTML file, so it opens from disk,
from any static host, or inside the future web app. Basemaps: OpenStreetMap and the
Geoportal orthophoto / shaded-relief WMS (GUGiK).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import mapping
from shapely.ops import transform

TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)


def _wgs(g):
    return transform(TO_WGS.transform, g)


def _round(obj, nd=6):
    if isinstance(obj, float):
        return round(obj, nd)
    if isinstance(obj, (list, tuple)):
        return [_round(o, nd) for o in obj]
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    return obj


def _fc(items):
    """items: iterable of (geometry EPSG:2180, properties)."""
    feats = []
    for g, props in items:
        if g is None or g.is_empty:
            continue
        feats.append({"type": "Feature", "geometry": _round(mapping(_wgs(g))), "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def _pt(x, y):
    lon, lat = TO_WGS.transform(x, y)
    return [round(lat, 6), round(lon, 6)]


def write(path: Path, *, stats, parcel, view, search, feats, exclusion, flow, depressions, basins,
          neighbours, windbreak, shelter, rose):
    clip = lambda g: g.intersection(view) if g is not None else None
    layers = {
        "parcel": _fc([(parcel, {"id": stats["parcel_id"]})]),
        "search": _fc([(search.boundary, {})]),
        "neighbours": _fc([(g, {"id": pid}) for pid, g in neighbours.items()]),
        "exclusion": _fc([(clip(exclusion).simplify(0.5) if exclusion is not None else None, {})]),
        "flow": _fc([(ls, {"cls": k, "ha": round(a / 1e4, 2)}) for ls, k, a in flow]),
        "depressions": _fc([(clip(depressions).simplify(0.5) if depressions is not None else None, {})]),
        "basins": _fc([(g.simplify(0.5), {"id": pid}) for pid, g in basins if g is not None]),
        "windbreak": _fc([(windbreak, {})]),
        "shelter": _fc([(shelter, {})]),
    }
    for kind in ("road", "rail", "ditch", "stream", "canal", "building", "builtup", "forest", "water"):
        layers[kind] = _fc([(clip(f["geom"]), {"label": f["label"], "name": f["name"], **f["attrs"]})
                            for f in feats if f["kind"] == kind])
    ponds = [{**p, "latlng": _pt(p["x"], p["y"])} for p in stats["pond_candidates"]]
    weirs = [{**w, "latlng": _pt(w["x"], w["y"])} for w in stats["weir_candidates"]]
    c = parcel.centroid
    rose_d = [{"deg": i * 22.5, "freq": round(float(r.freq), 4), "power": round(float(r.power), 4)}
              for i, r in rose.iterrows()]
    data = {"stats": stats, "layers": layers, "ponds": ponds, "weirs": weirs,
            "center": _pt(c.x, c.y), "rose": rose_d,
            "bounds": [_pt(*view.bounds[:2]), _pt(*view.bounds[2:])]}
    html = TEMPLATE.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False, default=str))
    html = html.replace("__TITLE__", f"Woda na działce {stats['parcel_id']}")
    Path(path).write_text(html, encoding="utf-8")


TEMPLATE = r"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
:root{--bg:#f6f7f5;--panel:#ffffff;--ink:#1d2321;--muted:#5d6a65;--line:#dfe4e1;
  --water:#1565c0;--pond:#e0a800;--weir:#00838f;--green:#2e7d32;--red:#c62828;--chip:#eef2f0}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#121615;--panel:#1a201e;--ink:#e6ebe8;
  --muted:#9aa8a2;--line:#2c3532;--chip:#232b28}}
:root[data-theme="dark"]{--bg:#121615;--panel:#1a201e;--ink:#e6ebe8;--muted:#9aa8a2;--line:#2c3532;--chip:#232b28}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);
  font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
#app{display:grid;grid-template-columns:380px 1fr;height:100%}
#side{overflow:auto;background:var(--panel);border-right:1px solid var(--line);padding:16px 18px 28px}
#map{height:100%}
h1{font-size:17px;margin:0 0 2px}h2{font-size:13px;text-transform:uppercase;letter-spacing:.06em;
  color:var(--muted);margin:22px 0 8px}
.sub{color:var(--muted);font-size:12.5px}
.kpis{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
.kpi{background:var(--chip);border-radius:8px;padding:8px 10px}.kpi b{display:block;font-size:18px}
.kpi span{font-size:12px;color:var(--muted)}
.card{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:8px 0;cursor:pointer}
.card:hover{border-color:var(--water)}
.card .t{display:flex;align-items:center;gap:8px;font-weight:600}
.badge{display:inline-grid;place-items:center;min-width:28px;height:22px;border-radius:6px;color:#fff;
  font-size:12px;font-weight:700;padding:0 6px}
.b-pond{background:var(--pond);color:#222}.b-weir{background:var(--weir)}
.card .m{font-size:12.5px;color:var(--muted);margin-top:4px}
.tags{margin-top:6px;display:flex;flex-wrap:wrap;gap:4px}
.tag{font-size:11px;background:var(--chip);border-radius:4px;padding:1px 6px}
.tag.warn{background:#fdecea;color:#8a1c1c}
table{width:100%;border-collapse:collapse;font-size:12.5px}td{padding:3px 0;border-bottom:1px solid var(--line)}
td:last-child{text-align:right;font-variant-numeric:tabular-nums}
.legend i{display:inline-block;width:18px;height:4px;margin-right:6px;vertical-align:middle;border-radius:2px}
.legend div{margin:3px 0;font-size:12.5px}
.note{font-size:12px;color:var(--muted);margin-top:14px}
.leaflet-popup-content{font-size:13px;line-height:1.4}
#rose{display:block;margin:4px auto 0}
@media (max-width:820px){#app{grid-template-columns:1fr;grid-template-rows:55vh 1fr}
  #map{order:1}#side{order:2;border-right:0;border-top:1px solid var(--line);padding:14px 16px}}
</style>
</head>
<body>
<div id="app">
  <aside id="side"></aside>
  <div id="map"></div>
</div>
<script>
const D = /*__DATA__*/null;
const S = D.stats;
const fmt = (v, d=0) => v==null ? "–" : Number(v).toLocaleString("pl-PL",{maximumFractionDigits:d,minimumFractionDigits:d});

const map = L.map("map", {zoomControl:true, preferCanvas:true});
const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
  {maxZoom:20, maxNativeZoom:19, attribution:"© OpenStreetMap"});
const orto = L.tileLayer.wms("https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution",
  {layers:"Raster", format:"image/jpeg", maxZoom:20, attribution:"Ortofotomapa © GUGiK"});
const relief = L.tileLayer.wms("https://mapy.geoportal.gov.pl/wss/service/PZGIK/NMT/GRID1/WMS/ShadedRelief",
  {layers:"Raster", format:"image/png", transparent:true, opacity:.55, maxZoom:20, attribution:"NMT © GUGiK"});
orto.addTo(map);

const Ly = D.layers;
const gj = (data, style, extra={}) => L.geoJSON(data, {style, ...extra});
const popupProps = f => {
  const p = f.properties||{}; const rows = Object.entries(p).filter(([k,v])=>v!=null&&v!=="");
  return rows.map(([k,v])=>`<b>${k}</b>: ${v}`).join("<br>");
};
const flowW = [1.5, 2.5, 3.5, 5], flowC = ["#64b5f6","#2196f3","#1565c0","#0d2f6b"];
const overlays = {
  "Działka": gj(Ly.parcel, {color:"#e53935", weight:3, fill:false}),
  "Promień poszukiwań": gj(Ly.search, {color:"#e53935", weight:1.5, dashArray:"6 6", fill:false}),
  "Działki sąsiednie z kandydatami": gj(Ly.neighbours, {color:"#ff9800", weight:2, dashArray:"4 4", fillOpacity:.05},
     {onEachFeature:(f,l)=>l.bindPopup(`Działka sąsiednia<br><b>${f.properties.id}</b>`)}),
  "Spływ wody (linie)": gj(Ly.flow, f=>({color:flowC[f.properties.cls], weight:flowW[f.properties.cls], opacity:.9}),
     {onEachFeature:(f,l)=>l.bindTooltip(`zlewnia ${fmt(f.properties.ha,2)} ha`, {sticky:true})}),
  "Zagłębienia bezodpływowe": gj(Ly.depressions, {color:"#00bcd4", weight:0, fillColor:"#00e5ff", fillOpacity:.6}),
  "Niecki stawów (grobla 1,5 m)": gj(Ly.basins, {color:"#e0a800", weight:1.5, fillColor:"#ffd54f", fillOpacity:.45},
     {onEachFeature:(f,l)=>l.bindPopup(`Niecka stawu ${f.properties.id} przy grobli 1,5 m`)}),
  "Strefa wykluczona (BDOT10k)": gj(Ly.exclusion, {color:"#616161", weight:0, fillColor:"#616161", fillOpacity:.28}),
  "Drogi": gj(Ly.road, {color:"#424242", weight:3}, {onEachFeature:(f,l)=>l.bindPopup(popupProps(f))}),
  "Kolej": gj(Ly.rail, {color:"#000", weight:3, dashArray:"8 4"}),
  "Rowy melioracyjne": gj(Ly.ditch, {color:"#0277bd", weight:2.5, dashArray:"5 4"}, {onEachFeature:(f,l)=>l.bindPopup(popupProps(f))}),
  "Cieki i kanały": gj({type:"FeatureCollection",features:[...Ly.stream.features,...Ly.canal.features]},
     {color:"#01579b", weight:3.5}, {onEachFeature:(f,l)=>l.bindPopup(popupProps(f))}),
  "Wody powierzchniowe": gj(Ly.water, {color:"#1e88e5", weight:1, fillColor:"#64b5f6", fillOpacity:.7}),
  "Budynki": gj(Ly.building, {color:"#8d1c1c", weight:1, fillColor:"#c62828", fillOpacity:.7}),
  "Zabudowa": gj(Ly.builtup, {color:"#9e9e9e", weight:0, fillColor:"#9e9e9e", fillOpacity:.2}),
  "Lasy": gj(Ly.forest, {color:"#2e7d32", weight:0, fillColor:"#43a047", fillOpacity:.35}),
  "Pas wiatrochronny (propozycja)": L.layerGroup([
     gj(Ly.shelter, {color:"#2e7d32", weight:0, fillColor:"#66bb6a", fillOpacity:.15}),
     gj(Ly.windbreak, {color:"#2e7d32", weight:7, opacity:.85, lineCap:"round"})]),
};
const icon = (txt, cls) => L.divIcon({className:"", iconSize:[34,24], iconAnchor:[17,12],
  html:`<span class="badge ${cls}" style="box-shadow:0 1px 4px rgba(0,0,0,.4)">${txt}</span>`});
const markers = {};
const pondG = L.layerGroup(D.ponds.map(p => {
  const b = p.basin;
  const m = L.marker(p.latlng, {icon:icon(p.id,"b-pond")}).bindPopup(
    `<b>Staw ${p.id}</b> ${p.in_parcel ? "(na działce)" : `(działka ${p.on_parcel || "nieustalona"}, ${fmt(p.distance_to_parcel_m)} m od granicy)`}<br>
     Zlewnia: <b>${fmt(p.contributing_area_ha,2)} ha</b>, spadek ${fmt(p.local_slope_deg,1)}°<br>
     Spływ po deszczu 20 / 35 / 50 mm: ${fmt(p.storm_runoff_m3["20mm"])} / ${fmt(p.storm_runoff_m3["35mm"])} / ${fmt(p.storm_runoff_m3["50mm"])} m³<br>
     Pojemność niecki (grobla 1 / 1,5 / 2 m): ${b.map(x=>fmt(x.volume_m3)).join(" / ")} m³<br>
     Powierzchnia zalewu przy 1,5 m: ${fmt(b[1].area_m2)} m²
     ${p.near.length ? `<br>W pobliżu (30 m): ${p.near.join(", ")}` : ""}`);
  markers[p.id] = m; return m;
}));
const weirG = L.layerGroup(D.weirs.map(w => {
  const m = L.marker(w.latlng, {icon:icon(w.id,"b-weir")}).bindPopup(
    `<b>Zastawka ${w.id}</b> na: ${w.watercourse}${w.name ? " „"+w.name+"”" : ""}<br>
     Zlewnia powyżej: <b>${fmt(w.contributing_area_ha,2)} ha</b><br>
     Spadek dna ≈ ${fmt(w.bed_slope_pct,2)}%, cofka ≈ ${fmt(w.backwater_m)} m<br>
     Zatrzymana woda ≈ <b>${fmt(w.storage_m3)} m³</b> (piętrzenie 0,6 m, szacunek)${w.watercourse !== "rów melioracyjny" ? "<br><i>Ciek naturalny: piętrzenie wymaga pozwolenia wodnoprawnego.</i>" : ""}`);
  markers[w.id] = m; return m;
}));
overlays["Kandydaci: stawy"] = pondG;
overlays["Kandydaci: zastawki na rowach"] = weirG;

const on = ["Działka","Promień poszukiwań","Działki sąsiednie z kandydatami","Spływ wody (linie)",
  "Zagłębienia bezodpływowe","Niecki stawów (grobla 1,5 m)","Strefa wykluczona (BDOT10k)","Drogi","Kolej",
  "Rowy melioracyjne","Cieki i kanały","Wody powierzchniowe","Budynki","Lasy","Pas wiatrochronny (propozycja)",
  "Kandydaci: stawy","Kandydaci: zastawki na rowach"];
on.forEach(k => overlays[k] && overlays[k].addTo(map));
L.control.layers({"Ortofotomapa (Geoportal)":orto, "OpenStreetMap":osm},
  {"Cieniowanie rzeźby (NMT)":relief, ...overlays}, {collapsed:true}).addTo(map);
L.control.scale({imperial:false}).addTo(map);
map.fitBounds(L.geoJSON(Ly.search).getBounds(), {padding:[10,10]});

// ---------- side panel
const dep = S.closed_depressions_in_parcel, bd = S.bdot10k;
const touchRows = Object.entries(bd.within_radius).sort((a,b)=>a[1].nearest_m-b[1].nearest_m)
  .map(([k,v])=>`<tr><td>${k} (${v.count})</td><td>${fmt(v.nearest_m)} m</td></tr>`).join("");
const pondCards = D.ponds.map(p => {
  const tags = [p.in_parcel ? "na działce" : "działka sąsiednia", ...p.near.map(n=>"przy: "+n)];
  return `<div class="card" data-id="${p.id}"><div class="t"><span class="badge b-pond">${p.id}</span>
   Staw / zbiornik śródpolny</div>
   <div class="m">Zlewnia ${fmt(p.contributing_area_ha,2)} ha · po deszczu 35 mm dopływa ${fmt(p.storm_runoff_m3["35mm"])} m³ ·
   niecka przy grobli 1,5 m mieści ${fmt(p.basin[1].volume_m3)} m³</div>
   <div class="tags">${tags.map(t=>`<span class="tag ${t.startsWith("przy: droga")||t.startsWith("przy: budynek")?"warn":""}">${t}</span>`).join("")}</div></div>`;
}).join("") || `<div class="note">Brak miejsc na staw w promieniu ${fmt(S.search_radius_m)} m poza strefą wykluczoną.</div>`;
const weirCards = D.weirs.map(w => `<div class="card" data-id="${w.id}"><div class="t"><span class="badge b-weir">${w.id}</span>
   Zastawka na: ${w.watercourse}</div>
   <div class="m">Zlewnia ${fmt(w.contributing_area_ha,2)} ha · spadek ${fmt(w.bed_slope_pct,2)}% · zatrzyma ≈ ${fmt(w.storage_m3)} m³</div>
   <div class="tags">${w.storage_m3 < 50 ? '<span class="tag warn">mała pojemność: za duży spadek cieku</span>' : ''}${w.watercourse !== "rów melioracyjny" ? '<span class="tag">ciek naturalny: pozwolenie wodnoprawne</span>' : ''}</div></div>`).join("")
  || `<div class="note">W promieniu ${fmt(S.search_radius_m)} m nie ma rowów ani cieków z BDOT10k.</div>`;

document.getElementById("side").innerHTML = `
  <h1>Woda na działce ${S.parcel_id}</h1>
  <div class="sub">${fmt(S.area_ha,2)} ha · wysokość ${fmt(S.elev_min_max_m[0],1)}–${fmt(S.elev_min_max_m[1],1)} m n.p.m. ·
    średni spadek ${fmt(S.mean_slope_deg,1)}°</div>
  <div class="kpis">
    <div class="kpi"><b>${fmt(S.inflow_from_upslope_ha,1)} ha</b><span>spływa NA działkę z wyżej położonych terenów</span></div>
    <div class="kpi"><b>${fmt(S.storm_runoff_mm_CN78["35mm"],1)} mm</b><span>odpływa powierzchniowo po deszczu 35 mm</span></div>
    <div class="kpi"><b>${fmt(dep.volume_m3)} m³</b><span>mieszczą naturalne zagłębienia na działce</span></div>
    <div class="kpi"><b>${fmt(100*bd.excluded_share_of_search_zone)}%</b><span>promienia wykluczone (drogi, budynki, las, woda)</span></div>
  </div>
  <h2>Gdzie zatrzymać wodę</h2>
  ${pondCards}${weirCards}
  <h2>Wiatr wysuszający (IV–VII)</h2>
  <svg id="rose" width="180" height="180" viewBox="-100 -100 200 200" aria-label="Róża wiatrów"></svg>
  <div class="sub" style="text-align:center">Najsilniej wysusza wiatr z ${fmt(S.wind_growing_season.prevailing_from_deg)}°;
   pas drzew na zielono chroni ok. 150 m za sobą.</div>
  <h2>Obiekty w promieniu ${fmt(S.search_radius_m)} m (BDOT10k)</h2>
  <table>${touchRows || "<tr><td>brak</td><td></td></tr>"}</table>
  <h2>Legenda</h2>
  <div class="legend">
    <div><i style="background:#1565c0;height:5px"></i>spływ wody (grubsza = większa zlewnia)</div>
    <div><i style="background:#00e5ff;height:10px"></i>zagłębienia bezodpływowe</div>
    <div><i style="background:#ffd54f;height:10px"></i>niecka stawu przy grobli 1,5 m</div>
    <div><i style="background:#616161;opacity:.5;height:10px"></i>strefa wykluczona (BDOT10k + bufory)</div>
    <div><i style="background:#0277bd"></i>rów melioracyjny</div>
    <div><i style="background:#2e7d32;height:6px"></i>proponowany pas wiatrochronny</div>
  </div>
  <div class="note">Dane: NMT 1 m LiDAR i ortofotomapa (GUGiK), BDOT10k, ULDK, IMGW.
   Spływ: wypełnianie zagłębień + D8, rowy i cieki „wypalone” w modelu terenu (−1 m).
   Odpływ: metoda SCS-CN (CN ${78}). Objętości to szacunki do wstępnego przesiewu, nie projekt.</div>`;

document.querySelectorAll(".card[data-id]").forEach(el => el.addEventListener("click", () => {
  const m = markers[el.dataset.id]; if (!m) return;
  map.flyTo(m.getLatLng(), 18, {duration:.6}); setTimeout(()=>m.openPopup(), 650);
}));

// wind rose (svg)
(() => {
  const svg = document.getElementById("rose"); const ns = "http://www.w3.org/2000/svg";
  const maxF = Math.max(...D.rose.map(r=>r.freq)), maxP = Math.max(...D.rose.map(r=>r.power));
  const css = getComputedStyle(document.documentElement);
  const el = (n, a) => { const e = document.createElementNS(ns, n); for (const k in a) e.setAttribute(k, a[k]); svg.appendChild(e); return e; };
  [30,60,90].forEach(r => el("circle", {r, fill:"none", stroke:css.getPropertyValue("--line")}));
  const wedge = (deg, r, w, fill, op) => {
    const a0 = (deg - w/2 - 90) * Math.PI/180, a1 = (deg + w/2 - 90) * Math.PI/180;
    el("path", {d:`M0 0 L${r*Math.cos(a0)} ${r*Math.sin(a0)} A${r} ${r} 0 0 1 ${r*Math.cos(a1)} ${r*Math.sin(a1)} Z`, fill, opacity:op});
  };
  D.rose.forEach(r => wedge(r.deg, 90*r.freq/maxF, 20, "#4c78a8", .75));
  D.rose.forEach(r => wedge(r.deg, 90*r.power/maxP, 8, "#e45756", .95));
  [["N",0,-92],["E",94,4],["S",0,99],["W",-94,4]].forEach(([t,x,y]) => {
    const e = el("text", {x, y, "text-anchor":"middle", "font-size":11, fill:css.getPropertyValue("--muted")}); e.textContent = t; });
})();
</script>
</body>
</html>
"""
