#!/usr/bin/env python3
"""
Parchi e ville di Roma misurati dal bordo, per la "citta' dei 15 minuti".

Un parco grande si raggiunge da tutto il suo perimetro, non da un solo punto: qui ogni
area del layer GeoRoma GABSIN:parchi (parchi, ville storiche) diventa una linea di punti,
uno ogni 40 metri lungo il bordo esterno di ogni poligono, partendo dal primo vertice.

Quali aree entrano: tutte quelle del layer, tranne le cinque non aperte al pubblico
(NON_APERTE_AL_PUBBLICO) e le aree protette (nome con "regional",
"riserva" o "naturale": riserve, parchi regionali, monumenti naturali), che sono grandi
spazi naturali lontani dalla citta' abitata. Restano le quattro aree protette che sono
parchi urbani aperti: Pineto, Aguzzano, Cellulosa, Monte Mario.

Uso:
    python3 prepara_parchi_bordo.py [GABSIN_parchi.json] [--scaricato AAAA-MM-GG] [--out file]

Senza file scarica lo strato dal WFS di GeoRoma (stesso server di importa_servizi.py);
con un file locale lo legge e rifa' gli stessi numeri. Solo libreria standard.
Scrive data/servizi/parchi-bordo.json:
    {"fonte", "licenza", "scaricato", "passo_m": 40,
     "p": [[nome, lat0, lon0, dlat1, dlon1, ...], ...]}
con le coordinate in interi da 1e-5 gradi e delta dopo la prima coppia, come la rete
pedonale (vedi prepara_rete_pedonale.py). Un elemento per area; i poligoni di una stessa
area (e i loro anelli esterni) sono di seguito. Ordine stabile: per nome, poi per primo punto.
"""

import argparse
import datetime
import json
import math
import re
import sys
import urllib.parse
from pathlib import Path

from importa_servizi import scarica_wfs
from prepara_farmacie import senza_mojibake

SCRIPT_DIR = Path(__file__).resolve().parent
OUT_PATH = SCRIPT_DIR / "data" / "servizi" / "parchi-bordo.json"

WFS_BASE = "https://geoportale.comune.roma.it/geoserver/ows"
WFS_URL = (
    WFS_BASE + "?service=WFS&version=2.0.0&request=GetFeature"
    "&typeName=" + urllib.parse.quote("GABSIN:parchi", safe=":")
    + "&srsName=EPSG:4326&outputFormat=application/json"
)

FONTE = "Roma Capitale, geoportale GeoRoma, strato GABSIN:parchi"
LICENZA = (
    "Dati aperti ai sensi dell'art. 52, comma 2, del d.lgs. 82/2005, con fonte Roma Capitale. "
    "Nessuna licenza dichiarata sul geoportale per questo strato"
)

PASSO_M = 40

# Piano locale in metri, come in prepara_copertura_15_minuti.py.
LAT0 = 41.9
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110540.0
LON0 = 12.5

# Aree protette: fuori, a meno che il nome contenga una di queste quattro parole.
PAROLE_PROTETTE = ("regional", "riserva", "naturale")
APERTE = ("pineto", "aguzzano", "cellulosa", "monte mario")

# Aree verdi private o non aperte al pubblico: fuori, per nome esatto dopo la pulizia
# (se la fonte ne cambia uno, lo script si ferma). Casali e comprensori aperti restano.
NON_APERTE_AL_PUBBLICO = (
    "Ericsson Campus",
    "Giardini del Quirinale",
    "Giradino di S. Andrea al Quirinale",   # "Giradino" e' scritto cosi' nella fonte
    "Centro Medicina Nucleare Italiano Villa Bianca",
    "Centro Internazionale di Schoenstatt a Belmonte",
)

# Roma e dintorni: una coordinata fuori da qui vuol dire assi invertiti o altro sistema.
BBOX_ROMA = (41.4, 12.0, 42.3, 13.1)   # sud, ovest, nord, est

# Nomi da guardare a mano: possibili aree non aperte al pubblico.
SOSPETTI = ("campus", "centro", "comprensorio", "quirinale", "casale", "ericsson")


def tenuto(nome):
    """True se l'area entra: tutte tranne le aree protette, salvo le quattro urbane aperte."""
    n = (nome or "").lower()
    if not any(p in n for p in PAROLE_PROTETTE):
        return True
    return any(a in n for a in APERTE)


def nome_pulito(grezzo):
    """Nome senza mojibake, con gli spazi normalizzati; "Parco" se manca."""
    nome = senza_mojibake(grezzo or "")   # prima il mojibake: "Ã\xa0" finisce in uno spazio
    nome = re.sub(r"\s+", " ", nome).strip()
    return nome or "Parco"


def _metri(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def campiona_anello(anello, passo_m=PASSO_M):
    """Punti (lat, lon) lungo un anello [[lon, lat], ...]: il primo e' il primo vertice,
    gli altri a passo uguale lungo il perimetro, mai oltre passo_m l'uno dall'altro
    (almeno due punti anche per un anello cortissimo)."""
    pts = [_metri(lat, lon) for lon, lat in anello]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    chiuso = pts + pts[:1]
    seg = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(chiuso, chiuso[1:])]
    lung = sum(seg)
    n = max(2, math.ceil(lung / passo_m - 1e-9))
    passo = lung / n
    out = []
    i, percorso = 0, 0.0   # segmento corrente e metri gia' consumati fino al suo inizio
    for k in range(n):
        d = k * passo
        while i < len(seg) - 1 and percorso + seg[i] < d:
            percorso += seg[i]
            i += 1
        a, b = chiuso[i], chiuso[i + 1]
        t = (d - percorso) / seg[i] if seg[i] > 0 else 0.0
        t = min(max(t, 0.0), 1.0)
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        out.append((LAT0 + y / KY, LON0 + x / KX))
    return out


def codifica(nome, punti):
    """[nome, lat0, lon0, dlat1, dlon1, ...] in interi da 1e-5 gradi, delta dopo la prima coppia."""
    riga = [nome]
    prec = None
    for lat, lon in punti:
        cur = (round(lat * 1e5), round(lon * 1e5))
        if prec is None:
            riga += [cur[0], cur[1]]
        else:
            riga += [cur[0] - prec[0], cur[1] - prec[1]]
        prec = cur
    return riga


def decodifica(riga):
    """Inverso di codifica: lista di (lat, lon) in gradi."""
    out = []
    la = lo = 0
    nums = riga[1:]
    for i in range(0, len(nums), 2):
        la, lo = (nums[i], nums[i + 1]) if i == 0 else (la + nums[i], lo + nums[i + 1])
        out.append((round(la / 1e5, 5), round(lo / 1e5, 5)))
    return out


def _poligoni(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def _controlla_assi(features):
    for f in features:
        for poly in _poligoni(f.get("geometry") or {"type": None}):
            lon, lat = poly[0][0][:2]
            s, o, n, e = BBOX_ROMA
            if not (s <= lat <= n and o <= lon <= e):
                sys.exit("Coordinate fuori da Roma (assi invertiti?): lon=%s lat=%s" % (lon, lat))
            return


def costruisci(features):
    """Da feature GeoJSON a (righe codificate, aree protette tolte, protette aperte,
    nomi da guardare, punti totali, nomi non aperti al pubblico tolti)."""
    _controlla_assi(features)
    righe, tolte, aperte, sospetti, non_aperte = [], 0, 0, [], []
    for f in features:
        prop = f.get("properties") or {}
        grezzo = prop.get("name")
        if not tenuto(grezzo):
            tolte += 1
            continue
        if any(p in (grezzo or "").lower() for p in PAROLE_PROTETTE):
            aperte += 1
        nome = nome_pulito(grezzo)
        if nome in NON_APERTE_AL_PUBBLICO:
            non_aperte.append(nome)
            continue
        punti = []
        for poly in _poligoni(f.get("geometry") or {"type": None}):
            punti += campiona_anello(poly[0])   # solo l'anello esterno
        if not punti:
            continue
        righe.append((nome, punti, prop.get("areamq")))
        if not (grezzo or "").strip() or any(s in nome.lower() for s in SOSPETTI):
            sospetti.append((nome, prop.get("areamq")))
    mancanti = [n for n in NON_APERTE_AL_PUBBLICO if n not in non_aperte]
    if mancanti:
        sys.exit("Aree non aperte al pubblico non trovate nella fonte (nome cambiato?): "
                 + "; ".join(mancanti))
    righe.sort(key=lambda r: (r[0], r[1][0]))
    return ([codifica(n, p) for n, p, _ in righe], tolte, aperte, sospetti,
            sum(len(p) for _, p, _ in righe), non_aperte)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", nargs="?", help="GABSIN_parchi.json gia' scaricato (altrimenti WFS)")
    ap.add_argument("--scaricato", help="data del download, AAAA-MM-GG")
    ap.add_argument("--out", default=str(OUT_PATH))
    a = ap.parse_args(argv)

    if a.file:
        sorgente = Path(a.file).expanduser()
        grezzo = json.loads(sorgente.read_text(encoding="utf-8"))
        data = datetime.date.fromtimestamp(sorgente.stat().st_mtime).isoformat()
    else:
        print("Scarico " + WFS_URL)
        grezzo = scarica_wfs(WFS_URL)
        data = datetime.date.today().isoformat()
    if a.scaricato:
        datetime.date.fromisoformat(a.scaricato)
        data = a.scaricato

    feats = grezzo["features"]
    righe, tolte, aperte, sospetti, n_punti, non_aperte = costruisci(feats)
    out = {"fonte": FONTE, "licenza": LICENZA, "scaricato": data, "passo_m": PASSO_M, "p": righe}
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    print("feature nel layer: %d" % len(feats))
    print("feature tenute: %d (di cui %d aree protette aperte)" % (len(righe), aperte))
    print("aree protette tolte: %d" % tolte)
    print("aree non aperte al pubblico tolte: %d" % len(non_aperte))
    for nome in sorted(non_aperte):
        print("  %s" % nome)
    print("punti totali: %d" % n_punti)
    print("scritto %s (%d KB)" % (dest.name, dest.stat().st_size // 1024))
    senza_nome = [a for n, a in sospetti if n == "Parco"]
    con_nome = sorted((s for s in sospetti if s[0] != "Parco"), key=lambda s: (s[0], s[1] or 0))
    print("nomi da guardare (%d con nome):" % len(con_nome))
    for nome, area in con_nome:
        print("  %s%s" % (nome, "" if area is None else "  (%d m2)" % round(area)))
    if senza_nome:
        aree = [a for a in senza_nome if a is not None]
        print("senza nome, mostrate come \"Parco\": %d%s" % (
            len(senza_nome), " (da %d a %d m2)" % (min(aree), max(aree)) if aree else ""))


if __name__ == "__main__":
    main()
