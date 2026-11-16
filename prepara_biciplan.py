#!/usr/bin/env python3
"""
Dati della lente "Ciclabili": il Biciplan di Roma Servizi per la Mobilita' (RSM) con lo stato
aggiornato da OpenStreetMap, piu' le piste datate dello strato 2023 e la serie ISTAT.

Uso:
    python3 prepara_biciplan.py <cartella-grezzi> [--scarica]

La cartella dei grezzi arriva solo da riga di comando. Deve contenere (o, con --scarica,
riceve) i due strati RSM in GeoJSON:
- rsm_biciplan_gen2025.geojson          (BICIPLAN_GEN2025_2, 1.847 tratte, campo ATT_2025)
- rsm_piste_ciclabili_rc_gen2023.geojson (Piste_ciclabili_RC___gen_2023, campo Anno)
e, facoltativa, storico-osm/ con le istantanee Overpass piste-AAAA-01-01.json del 1 gennaio 2023, 2024, 2025 e 2026
(query "attic" con [date:...], out tags geom): danno i passi 2023-2025 della timeline. Senza,
la timeline si ferma al 2022.

Scrive data/ciclabili/biciplan.json (forma in test_biciplan.py) e, nella cartella dei
grezzi, promosse.txt: l'elenco delle tratte che la regola 2 mostra come fatte, da guardare a
mano prima del rilascio.

Regola 2: una tratta che il Biciplan di febbraio 2025 da' come appaltata, in realizzazione,
finanziata, programmata o pianificata (non quelle "ESISTENTE/...", che esistono gia' e vanno
rifatte) ma che OpenStreetMap copre per oltre l'80% (punti ogni 10 m entro 15 m da una
ciclabile OSM) si mostra fatta (g = 0, p = 1); il codice RSM resta in s.
"""

import json
import math
import re
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # anche con python3 -I

from importa_servizi import carica_poligoni, trova_area

try:  # le due funzioni vivono negli script OSM, che hanno bisogno di pyosmium
    from prepara_rete_bici import comprimi
    from prepara_rete_pedonale import semplifica
except ImportError:  # senza pyosmium: stesse due funzioni, copiate
    def comprimi(punti):
        q = [(round(lat * 1e5), round(lon * 1e5)) for lat, lon in punti]
        flat = [q[0][0], q[0][1]]
        for i in range(1, len(q)):
            flat += [q[i][0] - q[i - 1][0], q[i][1] - q[i - 1][1]]
        return flat

    def semplifica(punti, tolleranza_m=2.5):
        if len(punti) < 3:
            return punti
        kx = 111320 * math.cos(math.radians(punti[0][0]))
        ky = 110540
        xy = [(p[1] * kx, p[0] * ky) for p in punti]
        tenere = [False] * len(punti)
        tenere[0] = tenere[-1] = True
        pila = [(0, len(punti) - 1)]
        while pila:
            i, j = pila.pop()
            ax, ay = xy[i]
            dx, dy = xy[j][0] - ax, xy[j][1] - ay
            l2 = dx * dx + dy * dy
            dmax, kmax = -1, -1
            for k in range(i + 1, j):
                px, py = xy[k]
                if l2 == 0:
                    d = math.hypot(px - ax, py - ay)
                else:
                    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / l2))
                    d = math.hypot(px - ax - t * dx, py - ay - t * dy)
                if d > dmax:
                    dmax, kmax = d, k
            if dmax > tolleranza_m:
                tenere[kmax] = True
                pila.append((i, kmax))
                pila.append((kmax, j))
        return [p for p, t in zip(punti, tenere) if t]

SCRIPT_DIR = Path(__file__).resolve().parent
DATI = SCRIPT_DIR / "data"
CICLABILI_PATH = DATI / "ciclabili" / "ciclabili.json"
BICIPLAN_PATH = DATI / "ciclabili" / "biciplan.json"
INAUGURAZIONI_PATH = DATI / "ciclabili" / "inaugurazioni.json"
MUNICIPI_PATH = DATI / "municipi-roma.geojson"

BASE_ARCGIS = "https://services2.arcgis.com/NZMqCJwY3kMjFOqf/arcgis/rest/services/"
STRATI = {
    "rsm_biciplan_gen2025.geojson": "BICIPLAN_GEN2025_2",
    "rsm_piste_ciclabili_rc_gen2023.geojson": "Piste_ciclabili_RC___gen_2023",
}

STATI = ["ESISTENTE", "ESISTENTE/APPALTATA", "ESISTENTE/FINANZIATA", "APPALTATA",
         "IN REALIZZAZIONE", "FINANZIATA", "PROGRAMMATA", "PIANIFICATA"]
FONTE = ("Biciplan di Roma Servizi per la Mobilità, stato a febbraio 2025; piste datate: "
         "Roma Servizi per la Mobilità, Piste ciclabili gennaio 2023 (CC BY 4.0); "
         "serie dei km: ISTAT, Dati ambientali nelle città (CC BY 4.0); stato aggiornato e "
         "piste 2023-2025 (istantanee del 1 gennaio): OpenStreetMap (ODbL)")
DATA_BICIPLAN = "2025-02-27"
GRAB_AGGIORNATO = "2026-11"

SOGLIA_PROMOZIONE = 0.8
# Tratte che la regola 2 non promuove anche sopra soglia, dopo il controllo a mano sulla foto
# aerea (OBJECTID: motivo).
NON_PROMUOVERE = {
    620: "circa 480 m su via Monte Cervialto verso la metro Jonio senza alcuna ciclabile OSM "
         "(controllo del 2026-11-08)",
}
BUFFER_M = 15.0
PASSO_CAMPIONE_M = 10.0
CELLA_M = 50.0
TOLLERANZA_SEMPLIFICA_M = 3.0

# Correzioni dei nomi rotti di RSM (il punto interrogativo sostituisce una lettera accentata).
NOMI_CORRETTI = {
    "Verit?": "Verità",
}

# Km di rete ciclabile al 31/12 per ISTAT, Dati ambientali nelle citta' (serie rivista).
ISTAT = [[2008, 230.0], [2009, 225.0], [2010, 225.0], [2011, 254.7], [2012, 254.7],
         [2013, 258.0], [2014, 240.0], [2015, 240.0], [2016, 241.0], [2017, 243.0],
         [2018, 242.0], [2019, 248.1], [2020, 284.9], [2021, 317.1], [2022, 320.0],
         [2023, 321.0], [2024, 328.1]]

# Stato dei lotti GRAB al 7 novembre 2026, scritto a mano in grab_lotti.json.
ANNO_SENZA_DATA = 2016
# Timeline 2023-2025 da OpenStreetMap: istantanee Overpass "attic" al 1 gennaio (cartella
# storico-osm/ dei grezzi, piste-AAAA-01-01.json). Le piste nuove di un anno sono i pezzi
# presenti al 1 gennaio dell'anno dopo e non a quello dell'anno (ne' nello strato RSM fino al
# 2022), in corse continue di almeno 80 m dentro Roma. Approssimato: OSM misura anche la
# mappatura, non solo il costruito (ricerca osm.md, par. 2).
ANNI_OSM = (2023, 2024, 2025)
STORICO_OSM = "storico-osm"
NUOVA_MIN_M = 80.0
STRADE_PISTA = {"residential", "living_street", "unclassified", "service", "road", "tertiary",
                "tertiary_link", "secondary", "secondary_link", "primary", "primary_link", "trunk",
                "trunk_link"}


# --- funzioni pure ---------------------------------------------------------------------

def gruppo(codice):
    """0 fatta (ESISTENTE), 1 in corso (codici 1-5), 2 prevista (6, 7)."""
    if codice == 0:
        return 0
    return 1 if codice <= 5 else 2


def pulisci_nome(nome):
    if nome is None:
        return ""
    nome = re.sub(r"\s+", " ", nome).strip()
    if nome in ("", "-"):
        return ""
    for rotto, giusto in NOMI_CORRETTI.items():
        nome = nome.replace(rotto, giusto)
    return nome


def lotto_grab(campo):
    m = re.match(r"\s*LOTTO\s+(\d+)", campo or "", re.IGNORECASE)
    return int(m.group(1)) if m else 0


def anno_timeline(anno):
    """Anno 0 (senza data) nel blocco 'fino al 2016'; il 2030 e' un progetto, si scarta."""
    if not anno:
        return ANNO_SENZA_DATA
    return None if anno > 2026 else int(anno)


def metri(a, b):
    lat1, lon1 = a
    lat2, lon2 = b
    p = math.pi / 180
    x = (lon2 - lon1) * p * math.cos((lat1 + lat2) / 2 * p)
    y = (lat2 - lat1) * p
    return 6371000 * math.hypot(x, y)


def km_linee(linee):
    return sum(metri(l[i], l[i + 1]) for l in linee for i in range(len(l) - 1)) / 1000


def _proiezione(lat0):
    return 111320 * math.cos(math.radians(lat0)), 110540


def indice_osm(linee):
    """Griglia di celle da 50 m sui segmenti delle ciclabili OSM (lista di linee di
    (lat, lon))."""
    kx, ky = _proiezione(41.9)
    celle = defaultdict(list)
    for l in linee:
        xy = [(p[1] * kx, p[0] * ky) for p in l]
        for i in range(len(xy) - 1):
            a, b = xy[i], xy[i + 1]
            for cx in range(int(min(a[0], b[0]) // CELLA_M), int(max(a[0], b[0]) // CELLA_M) + 1):
                for cy in range(int(min(a[1], b[1]) // CELLA_M),
                                int(max(a[1], b[1]) // CELLA_M) + 1):
                    celle[(cx, cy)].append((a, b))
    return {"kx": kx, "ky": ky, "celle": celle}


def _dist_segmento(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def campiona(linee, passo_m):
    """Punti (lat, lon) ogni passo_m lungo le linee, estremi compresi."""
    punti = []
    for l in linee:
        for i in range(len(l) - 1):
            lun = metri(l[i], l[i + 1])
            n = max(1, int(math.ceil(lun / passo_m)))
            for k in range(n):
                f = k / n
                punti.append((l[i][0] + (l[i + 1][0] - l[i][0]) * f,
                              l[i][1] + (l[i + 1][1] - l[i][1]) * f))
        if l:
            punti.append(l[-1])
    return punti


def copertura_osm(linee, indice, buffer_m=BUFFER_M):
    """Quota 0-1 dei punti campionati ogni 10 m che stanno entro buffer_m da una ciclabile OSM."""
    punti = campiona(linee, PASSO_CAMPIONE_M)
    if not punti:
        return 0.0
    kx, ky, celle = indice["kx"], indice["ky"], indice["celle"]
    coperti = 0
    for lat, lon in punti:
        p = (lon * kx, lat * ky)
        cx, cy = int(p[0] // CELLA_M), int(p[1] // CELLA_M)
        trovato = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for a, b in celle.get((cx + dx, cy + dy), ()):
                    if _dist_segmento(p, a, b) <= buffer_m:
                        trovato = True
                        break
                if trovato:
                    break
            if trovato:
                break
        coperti += trovato
    return coperti / len(punti)


ROMANI = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9,
          "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15}


def _numero_municipio(valore):
    if isinstance(valore, int):
        return valore
    s = str(valore).strip()
    return ROMANI[s] if s in ROMANI else int(s)


def pista_osm(tag):
    """Le piste del progetto (tipo 0 di prepara_rete_bici.py, stesso filtro della ricerca
    ohsome): cycleway, percorsi con bicycle=designated, strade con cycleway*=track."""
    if tag.get("bicycle") == "no":
        return False
    if any(k in tag for k in ("construction", "proposed", "disused", "abandoned")):
        return False
    if tag.get("access") in ("no", "private") and tag.get("bicycle") not in ("yes", "designated", "permissive"):
        return False
    h = tag.get("highway")
    if h == "cycleway":
        return True
    if h in ("path", "footway", "pedestrian", "corridor", "track", "bridleway"):
        return tag.get("bicycle") == "designated"
    lati = ("cycleway", "cycleway:left", "cycleway:right", "cycleway:both")
    return h in STRADE_PISTA and any(tag.get(k) in ("track", "opposite_track") for k in lati)


def _vicino(indice, lat, lon, buffer_m=BUFFER_M):
    kx, ky, celle = indice["kx"], indice["ky"], indice["celle"]
    p = (lon * kx, lat * ky)
    cx, cy = int(p[0] // CELLA_M), int(p[1] // CELLA_M)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for a, b in celle.get((cx + dx, cy + dy), ()):
                if _dist_segmento(p, a, b) <= buffer_m:
                    return True
    return False


def piste_nuove(prima, dopo, gia, dentro):
    """Pezzi delle linee `dopo` lontani piu' di BUFFER_M da `prima` e da `gia`, dentro Roma
    (dentro(lat, lon)), in corse continue di almeno NUOVA_MIN_M; punti ogni 10 m."""
    indice = indice_osm(list(prima) + list(gia))
    out = []
    for linea in dopo:
        corsa = []
        for q in campiona([linea], PASSO_CAMPIONE_M) + [None]:
            if q is not None and dentro(q[0], q[1]) and not _vicino(indice, q[0], q[1]):
                corsa.append(q)
                continue
            if len(corsa) >= 2 and km_linee([corsa]) * 1000 >= NUOVA_MIN_M:
                out.append(corsa)
            corsa = []
    return out


def km_dentro(linee, dentro):
    """Km delle linee coi segmenti che partono dentro Roma."""
    return sum(metri(a, b) for l in linee for a, b in zip(l, l[1:]) if dentro(a[0], a[1])) / 1000


def linee_istantanea(path):
    d = json.loads(Path(path).read_text())
    return [[(p["lat"], p["lon"]) for p in e["geometry"]] for e in d.get("elements", [])
            if e.get("type") == "way" and e.get("geometry") and pista_osm(e.get("tags", {}))]


def voci_osm(cartella, gia, dentro):
    """Voci "osm": 1 della timeline, una per anno di ANNI_OSM: le piste nuove dell'anno (k, c)
    e i km di piste presenti in OSM a fine anno dentro Roma (km_osm, in centesimi). Se manca
    un'istantanea non ne esce nessuna: i passi si fermano al 2022."""
    date = ["%d-01-01" % y for y in ANNI_OSM] + ["%d-01-01" % (ANNI_OSM[-1] + 1)]
    file = [Path(cartella) / ("piste-%s.json" % x) for x in date]
    if not all(f.exists() for f in file):
        return []
    ist = [linee_istantanea(f) for f in file]
    voci = []
    for i, y in enumerate(ANNI_OSM):
        nuove = piste_nuove(ist[i], ist[i + 1], gia, dentro)
        voci.append({"y": y, "n": "", "da": "", "a": "", "k": round(km_linee(nuove) * 100),
                     "c": [comprimi(semplifica(l, TOLLERANZA_SEMPLIFICA_M)) for l in nuove],
                     "osm": 1, "km_osm": round(km_dentro(ist[i + 1], dentro) * 100)})
    return voci


def municipi_di(linee, poligoni, passo_m=25.0, quota_minima=0.1):
    """Numeri dei municipi che la geometria attraversa davvero: quelli con almeno il 10% dei
    punti campionati (un tratto che sfiora un confine non conta). Poligoni come
    importa_servizi.carica_poligoni(path, ("municipio",))."""
    conta = defaultdict(int)
    punti = campiona(linee, passo_m)
    for lat, lon in punti:
        area = trova_area(lon, lat, poligoni)
        if area:
            conta[_numero_municipio(area["municipio"])] += 1
    if not conta:
        return []
    massimo = max(conta.values())
    return sorted(m for m, n in conta.items() if n / len(punti) >= quota_minima or n == massimo)


def promossa(codice, copertura, oid=None):
    """Regola 2: si promuove solo da APPALTATA in poi (codici 3-7); ESISTENTE e le voci
    ESISTENTE/... (codici 0-2) mai, anche coperte al 100%; le tratte di NON_PROMUOVERE mai."""
    return oid not in NON_PROMUOVERE and codice >= 3 and copertura >= SOGLIA_PROMOZIONE


def serie_stima(istat, inaugurazioni):
    """Barre di stima 2025 e 2026: ISTAT 2024 piu' i km delle inaugurazioni verificate fino
    a quell'anno compreso. Vuota finche' l'elenco non e' approvato."""
    if not inaugurazioni.get("approvato"):
        return []
    base = dict((int(a), k) for a, k in istat)[2024]
    voci = inaugurazioni.get("voci", [])
    out = []
    for anno in (2025, 2026):
        km = sum(v["km"] for v in voci if int(v["data"][:4]) <= anno)
        out.append([anno, round(base + km, 1)])
    return out


# --- lettura e scrittura ----------------------------------------------------------------

def linee_geojson(geom):
    """Lista di linee [(lat, lon), ...] da una LineString o MultiLineString GeoJSON."""
    if geom["type"] == "LineString":
        parti = [geom["coordinates"]]
    else:
        parti = geom["coordinates"]
    return [[(c[1], c[0]) for c in p] for p in parti if len(p) >= 2]


def decomprimi(flat):
    lat, lon = flat[0], flat[1]
    out = [(lat / 1e5, lon / 1e5)]
    for i in range(2, len(flat), 2):
        lat += flat[i]
        lon += flat[i + 1]
        out.append((lat / 1e5, lon / 1e5))
    return out


def carica_osm(path=CICLABILI_PATH):
    """Linee OSM per tipo: (piste, corsie)."""
    l = json.loads(path.read_text())["l"]
    return ([decomprimi(f) for t, f in l if t == 0], [decomprimi(f) for t, f in l if t == 1])


def osm_km(piste, corsie):
    return {"pista": round(km_linee(piste) * 100), "corsia": round(km_linee(corsie) * 100)}


def scarica(cartella):
    for nome_file, strato in STRATI.items():
        feature = []
        offset = 0
        while True:
            q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "f": "geojson",
                                        "resultOffset": offset, "resultRecordCount": 1000})
            url = "%s%s/FeatureServer/0/query?%s" % (BASE_ARCGIS, strato, q)
            with urllib.request.urlopen(url, timeout=120) as r:
                pagina = json.load(r)["features"]
            if not pagina:
                break
            feature += pagina
            offset += len(pagina)
        (cartella / nome_file).write_text(json.dumps(
            {"type": "FeatureCollection", "features": feature}, separators=(",", ":")))
        print("Scaricato %s: %d elementi" % (nome_file, len(feature)))


def costruisci(cartella):
    piano = json.loads((cartella / "rsm_biciplan_gen2025.geojson").read_text())["features"]
    storico = json.loads((cartella / "rsm_piste_ciclabili_rc_gen2023.geojson").read_text())["features"]
    piste, corsie = carica_osm()
    indice = indice_osm(piste + corsie)
    poligoni = carica_poligoni(MUNICIPI_PATH, ("municipio",))
    grab = json.loads((DATI / "ciclabili" / "grab_lotti.json").read_text())
    inaug = json.loads(INAUGURAZIONI_PATH.read_text())

    tratte = []
    km_prima = [0.0, 0.0, 0.0]
    km_dopo = [0.0, 0.0, 0.0]
    promosse = []
    for f in sorted(piano, key=lambda f: f["properties"]["OBJECTID"]):
        p = f["properties"]
        codice = STATI.index(p["ATT_2025"])
        linee = linee_geojson(f["geometry"])
        km = km_linee(linee)
        g = gruppo(codice)
        promossa_ = 1 if promossa(codice, copertura_osm(linee, indice), p["OBJECTID"]) else 0
        gm = 0 if promossa_ else g
        km_prima[g] += km
        km_dopo[gm] += km
        t = {"i": p["OBJECTID"], "n": pulisci_nome(p["Nome"]), "s": codice, "g": gm,
             "p": promossa_, "k": round(km * 100), "m": municipi_di(linee, poligoni),
             "l": lotto_grab(p["GRAB"]), "v": 1 if p.get("Dentro_Parco") == "SI" else 0,
             "c": [comprimi(semplifica(l, TOLLERANZA_SEMPLIFICA_M)) for l in linee]}
        tratte.append(t)
        if promossa_:
            promosse.append(t)

    anni = []
    for f in sorted(storico, key=lambda f: f["properties"]["OBJECTID"]):
        p = f["properties"]
        if p["Attuazione"] != "ESISTENTE":
            continue  # prossima cantierizzazione e cantieri: non ancora fatte nel 2023
        y = anno_timeline(p["Anno"])
        if y is None:
            continue
        linee = linee_geojson(f["geometry"])
        anni.append({"y": y, "n": pulisci_nome(p["NOME"]), "da": pulisci_nome(p["DA"]),
                     "a": pulisci_nome(p["A"]), "k": round(km_linee(linee) * 100),
                     "c": [comprimi(semplifica(l, TOLLERANZA_SEMPLIFICA_M)) for l in linee]})
    anni.sort(key=lambda a: (a["y"], a["n"]))
    # 2023-2025 da OpenStreetMap, se ci sono le istantanee (una voce per anno, "osm": 1)
    gia = [l for a in anni for f in a["c"] for l in [decomprimi(f)]]
    osm = voci_osm(cartella / STORICO_OSM, gia,
                   lambda lat, lon: trova_area(lon, lat, poligoni) is not None)
    anni += osm

    out = {"fonte": FONTE, "data_biciplan": DATA_BICIPLAN, "stati": STATI, "t": tratte,
           "a": anni, "istat": ISTAT, "stima": serie_stima(ISTAT, inaug),
           "osm_km": osm_km(piste, corsie),
           "grab": {"aggiornato": grab["aggiornato"], "lotti": grab["lotti"]}}
    testo = json.dumps(out, separators=(",", ":"), ensure_ascii=False)
    BICIPLAN_PATH.write_text(testo, encoding="utf-8")

    print("Tratte: %d; strato 2023: %d tratte con anno" % (len(tratte), len(anni) - len(osm)))
    if osm:
        for v in osm:
            print("  OSM %d: %.1f km nuovi in %d pezzi, %.1f km presenti a fine anno"
                  % (v["y"], v["k"] / 100, len(v["c"]), v["km_osm"] / 100))
    else:
        print("  OSM 2023-2025: istantanee assenti in %s, la timeline si ferma al 2022"
              % (cartella / STORICO_OSM))
    for nome, i in (("fatte", 0), ("in corso", 1), ("previste", 2)):
        print("  %-9s prima della regola 2: %7.1f km, dopo: %7.1f km" % (nome, km_prima[i], km_dopo[i]))
    print("Tratte promosse dalla regola 2: %d (%.1f km)"
          % (len(promosse), sum(t["k"] for t in promosse) / 100))
    righe = ["%d\t%s\t%.2f km\t%s" % (t["i"], t["n"] or "(senza nome)", t["k"] / 100,
                                      STATI[t["s"]]) for t in promosse]
    for r in righe:
        print("  " + r)
    (cartella / "promosse.txt").write_text("\n".join(righe) + "\n", encoding="utf-8")
    print("biciplan.json: %.0f KB" % (len(testo.encode("utf-8")) / 1000))
    print("OSM: piste %.1f km, corsie %.1f km"
          % (out["osm_km"]["pista"] / 100, out["osm_km"]["corsia"] / 100))


def main():
    args = [a for a in sys.argv[1:] if a != "--scarica"]
    if len(args) != 1:
        raise SystemExit("Uso: python3 prepara_biciplan.py <cartella-grezzi> [--scarica]")
    cartella = Path(args[0]).expanduser()
    if "--scarica" in sys.argv:
        cartella.mkdir(parents=True, exist_ok=True)
        scarica(cartella)
    costruisci(cartella)


if __name__ == "__main__":
    main()
