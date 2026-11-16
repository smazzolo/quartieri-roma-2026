#!/usr/bin/env python3
"""
Copertura dei 15 minuti su tutta Roma: per ogni esagono abitato (circa 250 m da lato
a lato) i metri a piedi fino al servizio essenziale piu' vicino, categoria per
categoria. E' il dato della pagina dei 15 minuti: dove i servizi essenziali NON si
raggiungono a piedi in 15 minuti, cioe' entro 1.200 m a 4,8 km/h.

Stesso calcolo del pulsante "A piedi in 15 minuti", fatto una volta per tutta la
citta' invece che da un punto: la rete pedonale di data/rete/ (prepara_rete_pedonale.py,
senza le strade vietate ai pedoni), i servizi di data/servizi/servizi.json, i parchi
anche dal bordo (data/servizi/parchi-bordo.json, prepara_parchi_bordo.py). Al contrario
del browser si parte dai servizi: un Dijkstra con tutte le sedi di una categoria come
sorgenti da' a ogni incrocio la distanza dalla sede piu' vicina.

Aggancio alla rete, per l'esagono e per il servizio: tutte le strade entro la distanza
della piu' vicina piu' EXTRA_AGGANCIO metri (al massimo AGGANCIO_MAX), una per arco, e
vale il tempo minore. Cosi' un punto accanto a un viadotto o a un sottopasso senza
uscite non resta legato a quello. Se esagono e servizio stanno sullo stesso arco si
conta anche il tratto diretto lungo l'arco. Restano fuori le sedi previste e i nidi
chiusi per lavori.

Abitanti: la griglia di popolazione GHS-POP 2025 (Commissione europea, JRC, CC BY 4.0),
pixel di 3 secondi d'arco (circa 90 x 70 m), sommati per esagono. Entrano tutti gli
esagoni del comune con almeno un abitante: il riepilogo conta tutti; la pagina colora
solo quelli da ABITANTI_MIN in su (zone agricole, parchi grandi, aree industriali restano
bianche). I metri di un esagono si misurano dal suo baricentro pesato sugli abitanti,
cioe' da dove la gente abita davvero.

Serve numpy, scipy, tifffile e imagecodecs (il GeoTIFF e' compresso LZW; tifffile si
importa solo per leggerlo); non sono dipendenze del build: il dato si rifa' solo quando
cambiano rete o servizi. La griglia si scarica dal sito del GHSL, tessera R5_C20 del
prodotto GHS_POP_E2025_GLOBE_R2023A_4326_3ss:
  https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/
  GHS_POP_E2025_GLOBE_R2023A_4326_3ss/V1-0/tiles/

Uso:
    python3 prepara_copertura_15_minuti.py <GHS_POP_..._R5_C20.tif>

Scrive data/copertura/copertura.json (versione 2):
  {"versione": 2, "esagono": {"lato": metri, "lat0", "lon0", "kx", "ky"},
   "categorie": [...], "conta": [categorie del numero, senza la salute],
   "unita": "metri", "vel": metri al minuto, "soglia_m": 1200, "oltre_m": 4801,
   "abitanti_min": N, "estratto_osm": data della rete, "licenza", "attribuzione",
   "riepilogo": {"abitanti", "toccati", "quota", "toccati_lento", "quota_lento",
                 "media_unica", "per_categoria": {categoria: abitanti oltre soglia_m}},
   "celle": [q, r, abitanti, dx, dy, metri categoria 1, ..., metri categoria n, q, r, ...]}
q e r sono le coordinate assiali dell'esagono (punta in alto) nel piano locale
x = (lon - lon0) * kx, y = (lat - lat0) * ky; dx e dy sono il baricentro pesato meno il
centro dell'esagono, in metri interi. I metri sono interi per eccesso (m <= 1200 vale
esattamente come "entro 15 minuti"); oltre_m vuol dire oltre 4,8 km o nessuna strada
entro AGGANCIO_MAX. "toccati" sono gli abitanti con almeno una categoria di "conta"
oltre soglia_m; "_lento" e' lo stesso a 3,6 km/h (900 m); "media_unica" sono quelli a
cui manca solo la scuola media. Il riepilogo si calcola sugli interi scritti.
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

SCRIPT_DIR = Path(__file__).resolve().parent
RETE_DIR = SCRIPT_DIR / "data" / "rete"
SERVIZI = SCRIPT_DIR / "data" / "servizi" / "servizi.json"
PARCHI_BORDO = SCRIPT_DIR / "data" / "servizi" / "parchi-bordo.json"
MUNICIPI = SCRIPT_DIR / "data" / "municipi-roma.geojson"
OUT = SCRIPT_DIR / "data" / "copertura" / "copertura.json"

VEL = 80                    # metri al minuto, 4,8 km/h: come Q15_VEL della mappa
VEL_LENTA = 60              # metri al minuto, 3,6 km/h: il passo di chi ha piu' di 65 anni
SOGLIA = 15                 # minuti
SOGLIA_M = SOGLIA * VEL     # 1.200 m: "entro 15 minuti" vuol dire fino a qui, compreso
SOGLIA_LENTO_M = SOGLIA * VEL_LENTA
OLTRE_M = 4801              # oltre un'ora a 4,8 km/h, o nessuna strada vicina
LATO = 144.0                # metri dal centro al vertice: 250 m da lato a lato, 0,054 km²
ABITANTI_MIN = 50           # sotto, l'esagono non si colora (circa 900 abitanti per km²)
AGGANCIO_MAX = 300          # metri dalla strada, come l'aggancio dei servizi nel browser
EXTRA_AGGANCIO = 30         # metri oltre la strada piu' vicina: anche quelle valgono

LICENZA = "ODbL-1.0"
ATTRIBUZIONE = ("© OpenStreetMap contributors (ODbL); abitanti GHS-POP R2023A, JRC, "
                "© Unione europea (CC BY 4.0, dato modificato)")

LAT0, LON0 = 41.9, 12.5
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110540.0

# Categorie essenziali, nell'ordine del file: chiave -> categorie del registro.
# La salute conta le Case della Comunita' attive e i pronto soccorso generali; si
# calcola e si scrive, ma non entra nel numero (CONTA).
ESSENZIALI = [
    ("nido", ["nido"]),
    ("infanzia", ["infanzia"]),
    ("primaria", ["primaria"]),
    ("media", ["media"]),
    ("farmacie", ["farmacie"]),
    ("salute", ["casa_comunita", "pronto_soccorso"]),
    ("parchi", ["parchi_e_aree_gioco"]),
]
CONTA = ["nido", "infanzia", "primaria", "media", "farmacie", "parchi"]


# ---------- esagoni ----------

def in_metri(lat, lon):
    return (np.asarray(lon) - LON0) * KX, (np.asarray(lat) - LAT0) * KY


def esagono_di(x, y):
    """Coordinate assiali (q, r) dell'esagono a punta in alto che contiene (x, y)."""
    qf = (math.sqrt(3) / 3 * x - y / 3) / LATO
    rf = (2 / 3 * y) / LATO
    sf = -qf - rf
    q, r, s = np.rint(qf), np.rint(rf), np.rint(sf)
    dq, dr, ds = np.abs(q - qf), np.abs(r - rf), np.abs(s - sf)
    fix_q = (dq > dr) & (dq > ds)
    fix_r = ~fix_q & (dr > ds)
    q = np.where(fix_q, -r - s, q)
    r = np.where(fix_r, -q - s, r)
    return q.astype(np.int64), r.astype(np.int64)


def centro_esagono(q, r):
    x = LATO * math.sqrt(3) * (q + r / 2)
    y = LATO * 1.5 * r
    return LAT0 + y / KY, LON0 + x / KX


# ---------- popolazione ----------

def leggi_popolazione(tif, sud, ovest, nord, est):
    """Pixel della griglia GHS-POP dentro il riquadro: (lat, lon, abitanti) dei pixel abitati.
    Legge solo le tessere interne del GeoTIFF che toccano il riquadro."""
    import tifffile     # solo qui: il resto del modulo si importa anche senza
    with tifffile.TiffFile(tif) as t:
        pg = t.pages[0]
        sx, sy = pg.tags["ModelPixelScaleTag"].value[:2]
        x0, y0 = pg.tags["ModelTiepointTag"].value[3:5]
        c0, c1 = int((ovest - x0) / sx), int((est - x0) / sx) + 1
        r0, r1 = int((y0 - nord) / sy), int((y0 - sud) / sy) + 1
        tw, tl = pg.tilewidth, pg.tilelength
        per_riga = -(-pg.imagewidth // tw)
        out = np.zeros((r1 - r0, c1 - c0), dtype=np.float64)
        fh = t.filehandle
        for tr in range(r0 // tl, (r1 - 1) // tl + 1):
            for tc in range(c0 // tw, (c1 - 1) // tw + 1):
                i = tr * per_riga + tc
                fh.seek(pg.dataoffsets[i])
                blocco = pg.decode(fh.read(pg.databytecounts[i]), i)[0].reshape(tl, tw)
                ra, ca = tr * tl, tc * tw
                a0, a1 = max(r0, ra), min(r1, ra + tl)
                b0, b1 = max(c0, ca), min(c1, ca + tw)
                out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = blocco[a0 - ra:a1 - ra, b0 - ca:b1 - ca]
    out[out < 0] = 0                     # nodata (-200) e simili
    rr, cc = np.nonzero(out > 0)
    lat = y0 - (rr + r0 + 0.5) * sy
    lon = x0 + (cc + c0 + 0.5) * sx
    return lat, lon, out[rr, cc]


# ---------- confine del comune ----------

def anelli_comune():
    d = json.loads(MUNICIPI.read_text())
    anelli = []
    for f in d["features"]:
        g = f["geometry"]
        poligoni = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for p in poligoni:
            for anello in p:
                anelli.append(np.asarray(anello, dtype=np.float64))
    return anelli


def dentro_comune(lat, lon, anelli):
    """Pari-dispari su tutti gli anelli dei municipi: i buchi si annullano da soli."""
    dentro = np.zeros(len(lat), dtype=bool)
    for a in anelli:
        xa, ya = a[:-1, 0], a[:-1, 1]
        xb, yb = a[1:, 0], a[1:, 1]
        for i in range(len(xa)):
            attraversa = (ya[i] > lat) != (yb[i] > lat)
            if not attraversa.any():
                continue
            xi = xa[i] + (lat - ya[i]) * (xb[i] - xa[i]) / ((yb[i] - ya[i]) or 1e-12)
            dentro ^= attraversa & (lon < xi)
    return dentro


# ---------- rete pedonale ----------

def leggi_rete():
    archi = []          # (a, b, lunghezza, [(lat, lon), ...])
    indice = json.loads((RETE_DIR / "indice.json").read_text())
    for k in indice["riquadri"]:
        for a, b, lun, f in json.loads((RETE_DIR / ("r%s.json" % k)).read_text())["e"]:
            la, lo = f[0], f[1]
            pts = [(la / 1e5, lo / 1e5)]
            for i in range(2, len(f), 2):
                la += f[i]
                lo += f[i + 1]
                pts.append((la / 1e5, lo / 1e5))
            archi.append((a, b, lun, pts))
    return archi


class Aggancio:
    """La strada piu' vicina a un punto: arco, metri lungo l'arco, metri per arrivarci.
    Come q15Aggancia della mappa: lunghezze lungo il tracciato riscalate sulla lunghezza
    dell'arco, distanze nel piano locale."""

    PASSO = 0.002       # celle dell'indice, circa 220 x 165 m

    def __init__(self, archi):
        sa, sb, arco, s0, s1 = [], [], [], [], []
        for i, (_, _, lun, pts) in enumerate(archi):
            p = np.asarray(pts)
            x, y = in_metri(p[:, 0], p[:, 1])
            seg = np.hypot(np.diff(x), np.diff(y))
            cum = np.concatenate([[0], np.cumsum(seg)])
            k = lun / cum[-1] if cum[-1] else 1
            for j in range(len(p) - 1):
                sa.append((x[j], y[j]))
                sb.append((x[j + 1], y[j + 1]))
                arco.append(i)
                s0.append(cum[j] * k)
                s1.append(cum[j + 1] * k)
        self.a, self.b = np.asarray(sa), np.asarray(sb)
        self.arco, self.s0, self.s1 = np.asarray(arco), np.asarray(s0), np.asarray(s1)
        # indice a celle: ogni segmento nelle celle del suo riquadro
        passo_x, passo_y = self.PASSO * KX, self.PASSO * KY
        self.passo = (passo_x, passo_y)
        lo = np.minimum(self.a, self.b)
        hi = np.maximum(self.a, self.b)
        self.celle = {}
        for i in range(len(self.a)):
            for cx in range(int(lo[i, 0] // passo_x), int(hi[i, 0] // passo_x) + 1):
                for cy in range(int(lo[i, 1] // passo_y), int(hi[i, 1] // passo_y) + 1):
                    self.celle.setdefault((cx, cy), []).append(i)

    def _vicini(self, lat, lon, massimo):
        """Segmenti dell'indice attorno al punto: (indici, posizione sul segmento, metri)."""
        x, y = in_metri(lat, lon)
        x, y = float(x), float(y)
        px, py = self.passo
        raggio = int(math.ceil(massimo / min(px, py)))
        cx0, cy0 = int(x // px), int(y // py)
        cand = []
        for cx in range(cx0 - raggio, cx0 + raggio + 1):
            for cy in range(cy0 - raggio, cy0 + raggio + 1):
                cand.extend(self.celle.get((cx, cy), ()))
        if not cand:
            return None
        c = np.unique(np.asarray(cand))
        a, b = self.a[c], self.b[c]
        d = b - a
        l2 = (d ** 2).sum(1)
        t = np.where(l2 > 0, np.clip(((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / np.where(l2 > 0, l2, 1), 0, 1), 0)
        qx, qy = a[:, 0] + t * d[:, 0], a[:, 1] + t * d[:, 1]
        return c, t, np.hypot(qx - x, qy - y)

    def _metri_lungo(self, k, t):
        return float(self.s0[k] + t * (self.s1[k] - self.s0[k]))

    def __call__(self, lat, lon, massimo=AGGANCIO_MAX):
        """Solo la strada piu' vicina, o None oltre massimo."""
        v = self._vicini(lat, lon, massimo)
        if v is None:
            return None
        c, t, dist = v
        j = int(np.argmin(dist))
        if dist[j] > massimo:
            return None
        k = c[j]
        return int(self.arco[k]), self._metri_lungo(k, t[j]), float(dist[j])

    def tutti(self, lat, lon, extra=EXTRA_AGGANCIO, massimo=AGGANCIO_MAX):
        """Tutte le strade entro la distanza della piu' vicina piu' extra, al massimo
        massimo metri: [(arco, metri lungo l'arco, metri per arrivarci)], una voce per
        arco (il suo punto piu' vicino), dalla piu' vicina. [] se non c'e' strada."""
        v = self._vicini(lat, lon, massimo)
        if v is None:
            return []
        c, t, dist = v
        d0 = float(dist.min())
        if d0 > massimo:
            return []
        limite = min(d0 + extra, massimo)
        migliori = {}
        for j in np.nonzero(dist <= limite + 1e-9)[0]:
            e = int(self.arco[c[j]])
            if e not in migliori or dist[j] < migliori[e][1]:
                migliori[e] = (int(j), float(dist[j]))
        out = [(e, self._metri_lungo(c[j], t[j]), d) for e, (j, d) in migliori.items()]
        return sorted(out, key=lambda x: (x[2], x[0]))


def grafo(archi):
    """Grafo non orientato sugli incroci, con un nodo in piu' (l'ultimo) come super-sorgente."""
    ids = {}
    for a, b, _, _ in archi:
        ids.setdefault(a, len(ids))
        ids.setdefault(b, len(ids))
    return ids


def distanze(archi, ids, sorgenti, limite):
    """Metri dalla sede piu' vicina a ogni incrocio. sorgenti: (arco, s, d) agganciati."""
    n = len(ids) + 1
    sup = n - 1
    da, a_, w = [], [], []
    for a, b, lun, _ in archi:
        ia, ib = ids[a], ids[b]
        da += [ia, ib]
        a_ += [ib, ia]
        w += [lun, lun]
    for e, s, d in sorgenti:
        a, b, lun, _ = archi[e]
        da += [sup, sup]
        a_ += [ids[a], ids[b]]
        w += [d + s, d + lun - s]
    da, a_, w = np.asarray(da), np.asarray(a_), np.maximum(np.asarray(w, dtype=np.float64), 1e-3)
    # archi doppi: csr_matrix li sommerebbe, si tiene il piu' corto
    ordine = np.lexsort((w, a_, da))
    da, a_, w = da[ordine], a_[ordine], w[ordine]
    primo = np.ones(len(da), dtype=bool)
    primo[1:] = (da[1:] != da[:-1]) | (a_[1:] != a_[:-1])
    m = csr_matrix((w[primo], (da[primo], a_[primo])), shape=(n, n))
    return dijkstra(m, directed=True, indices=sup, limit=limite)


def per_arco(sorgenti):
    """Le sorgenti agganciate raccolte per arco: {arco: [(metri lungo l'arco, metri), ...]}."""
    out = {}
    for e, s, d in sorgenti:
        out.setdefault(e, []).append((s, d))
    return out


def tempo_cella(cand, dist, archi, ids, sorgenti_per_arco):
    """Metri dalla sede piu' vicina a un punto agganciato a piu' archi (cand, da
    Aggancio.tutti): per ogni arco si entra da uno dei due incroci oppure, se una sede
    sta sullo stesso arco, si va dritti lungo l'arco. inf se irraggiungibile."""
    t = math.inf
    for e, s, d in cand:
        a, b, lun, _ = archi[e]
        te = min(dist[ids[a]] + s, dist[ids[b]] + lun - s) + d
        for s2, d2 in sorgenti_per_arco.get(e, ()):
            te = min(te, d + abs(s - s2) + d2)
        t = min(t, float(te))
    return t


def metri_interi(t):
    """Metri interi per eccesso, cosi' m <= 1200 vale come t <= 1200; OLTRE_M oltre
    OLTRE_M - 1 metri o se irraggiungibile."""
    if not math.isfinite(t) or t > OLTRE_M - 1:
        return OLTRE_M
    return int(math.ceil(t))


def _attiva(p):
    """Sede che conta: non prevista e non chiusa per lavori (info.l == 1)."""
    if len(p) > 8 and p[8] == "prevista":
        return False
    if len(p) > 9 and isinstance(p[9], dict) and p[9].get("l") == 1:
        return False
    return True


def decodifica_bordo(riga):
    """[nome, lat0, lon0, dlat1, dlon1, ...] in interi da 1e-5 gradi -> [(lat, lon), ...]."""
    la, lo = riga[1], riga[2]
    pts = [(la / 1e5, lo / 1e5)]
    for i in range(3, len(riga) - 1, 2):
        la += riga[i]
        lo += riga[i + 1]
        pts.append((la / 1e5, lo / 1e5))
    return pts


def sorgenti_categoria(chiave, servizi, bordo_parchi):
    """Punti (lat, lon) delle sedi di una categoria essenziale (chiave di ESSENZIALI):
    righe attive del registro; per i parchi anche i punti del bordo."""
    registri = dict(ESSENZIALI)[chiave]
    idx = {servizi["c"].index(c) for c in registri if c in servizi["c"]}
    pts = [(p[4], p[5]) for p in servizi["p"] if p[0] in idx and _attiva(p)]
    if chiave == "parchi":
        for riga in bordo_parchi["p"]:
            pts.extend(decodifica_bordo(riga))
    return pts


def _quota(parte, tutto):
    return round(100 * parte / tutto, 2) if tutto else 0.0


def riepilogo(celle, categorie, conta):
    """Il numero della pagina, sugli interi scritti in celle (formato v2, piatto):
    abitanti di tutte le celle, toccati (almeno una categoria di conta oltre SOGLIA_M),
    lo stesso a passo lento, quelli a cui manca solo la media, e categoria per categoria."""
    passo = 5 + len(categorie)
    jc = [categorie.index(c) for c in conta]
    jm = categorie.index("media") if "media" in conta else None
    abitanti = toccati = lento = media_unica = 0
    per_cat = {c: 0 for c in categorie}
    for i in range(0, len(celle), passo):
        ab = celle[i + 2]
        m = celle[i + 5:i + passo]
        abitanti += ab
        oltre = [j for j in jc if m[j] > SOGLIA_M]
        if oltre:
            toccati += ab
        if any(m[j] > SOGLIA_LENTO_M for j in jc):
            lento += ab
        if jm is not None and oltre == [jm]:
            media_unica += ab
        for j, c in enumerate(categorie):
            if m[j] > SOGLIA_M:
                per_cat[c] += ab
    return {"abitanti": abitanti, "toccati": toccati, "quota": _quota(toccati, abitanti),
            "toccati_lento": lento, "quota_lento": _quota(lento, abitanti),
            "media_unica": media_unica, "per_categoria": per_cat}


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python3 prepara_copertura_15_minuti.py <GHS_POP_E2025_..._R5_C20.tif>")
    if not (RETE_DIR / "indice.json").exists():
        raise SystemExit("Manca la rete pedonale in " + str(RETE_DIR) + " (prepara_rete_pedonale.py).")
    if not PARCHI_BORDO.exists():
        raise SystemExit("Manca " + str(PARCHI_BORDO) + " (prepara_parchi_bordo.py).")
    estratto = json.loads((RETE_DIR / "indice.json").read_text()).get("estratto")
    if not estratto:
        raise SystemExit("La rete non dice la data dell'estratto OSM (prepara_rete_pedonale.py).")

    # 1. Abitanti per esagono, solo dentro il comune, tutti quelli con almeno un abitante.
    sud, ovest, nord, est = 41.64, 12.22, 42.17, 12.87
    plat, plon, pab = leggi_popolazione(sys.argv[1], sud, ovest, nord, est)
    px, py = in_metri(plat, plon)
    q, r = esagono_di(px, py)
    chiave = (q + 10000) * 100000 + (r + 10000)
    uniche, inv = np.unique(chiave, return_inverse=True)
    ab = np.bincount(inv, weights=pab)
    bx = np.bincount(inv, weights=pab * px) / np.maximum(ab, 1e-9)
    by = np.bincount(inv, weights=pab * py) / np.maximum(ab, 1e-9)
    eq = uniche // 100000 - 10000
    er = uniche % 100000 - 10000
    clat, clon = np.array([centro_esagono(a, b) for a, b in zip(eq, er)]).T
    nel_comune = dentro_comune(clat, clon, anelli_comune())
    ab_int = np.rint(ab).astype(np.int64)
    tenere = nel_comune & (ab_int >= 1)
    print("Abitanti nel comune (GHS-POP 2025): %d, in %d esagoni" % (ab_int[tenere].sum(), tenere.sum()))
    eq, er, ab_int, bx, by = eq[tenere], er[tenere], ab_int[tenere], bx[tenere], by[tenere]
    # baricentro come lo scrive il file (centro + dx, dy interi): la pagina parte da li'
    cx = LATO * math.sqrt(3) * (eq + er / 2)
    cy = LATO * 1.5 * er
    dx, dy = np.rint(bx - cx).astype(np.int64), np.rint(by - cy).astype(np.int64)
    blat, blon = LAT0 + (cy + dy) / KY, LON0 + (cx + dx) / KX

    # 2. Rete, aggancio multiplo dei baricentri.
    archi = leggi_rete()
    ids = grafo(archi)
    aggancia = Aggancio(archi)
    print("Rete (estratto OSM %s): %d archi, %d incroci" % (estratto, len(archi), len(ids)))
    celle = [aggancia.tutti(la, lo) for la, lo in zip(blat, blon)]
    senza = sum(1 for c in celle if not c)
    print("Esagoni senza strada entro %d m: %d; agganci per esagono in media: %.2f"
          % (AGGANCIO_MAX, senza, sum(len(c) for c in celle) / max(1, len(celle) - senza)))

    # 3. Servizi essenziali attivi, agganciati allo stesso modo.
    sv = json.loads(SERVIZI.read_text())
    bordo = json.loads(PARCHI_BORDO.read_text())
    metri = np.full((len(eq), len(ESSENZIALI)), OLTRE_M, dtype=np.int64)
    for j, (chiave_ess, _) in enumerate(ESSENZIALI):
        punti = sorgenti_categoria(chiave_ess, sv, bordo)
        sorgenti, fuori = [], 0
        for la, lo in punti:
            ag = aggancia.tutti(la, lo)
            if not ag:
                fuori += 1
            sorgenti.extend(ag)
        dist = distanze(archi, ids, sorgenti, OLTRE_M - 1)
        pa = per_arco(sorgenti)
        for i, c in enumerate(celle):
            metri[i, j] = metri_interi(tempo_cella(c, dist, archi, ids, pa))
        print("%-9s %5d punti (%d senza strada), %d agganci" % (chiave_ess, len(punti), fuori, len(sorgenti)))

    categorie = [c for c, _ in ESSENZIALI]
    flat = []
    for i in range(len(eq)):
        flat += [int(eq[i]), int(er[i]), int(ab_int[i]), int(dx[i]), int(dy[i])] + [int(m) for m in metri[i]]
    rie = riepilogo(flat, categorie, CONTA)

    print("Abitanti: %d. Con almeno un servizio di %s oltre %d m: %d, %.2f%%"
          % (rie["abitanti"], "/".join(CONTA), SOGLIA_M, rie["toccati"], rie["quota"]))
    print("A passo lento (%d m): %d, %.2f%%" % (SOGLIA_LENTO_M, rie["toccati_lento"], rie["quota_lento"]))
    print("Solo la scuola media oltre %d m: %d" % (SOGLIA_M, rie["media_unica"]))
    for c in categorie:
        print("  %-9s oltre %d m: %8d abitanti, %5.2f%%"
              % (c, SOGLIA_M, rie["per_categoria"][c], _quota(rie["per_categoria"][c], rie["abitanti"])))
    mappa = ab_int >= ABITANTI_MIN
    rie50 = riepilogo([x for i in np.nonzero(mappa)[0] for x in flat[i * (5 + len(categorie)):(i + 1) * (5 + len(categorie))]],
                      categorie, CONTA)
    print("Sulla mappa (esagoni da %d abitanti): %d esagoni, %d abitanti, toccati %.2f%%"
          % (ABITANTI_MIN, mappa.sum(), rie50["abitanti"], rie50["quota"]))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "versione": 2,
        "esagono": {"lato": LATO, "lat0": LAT0, "lon0": LON0, "kx": round(KX, 3), "ky": KY},
        "categorie": categorie,
        "conta": CONTA,
        "unita": "metri", "vel": VEL, "soglia_m": SOGLIA_M, "oltre_m": OLTRE_M, "abitanti_min": ABITANTI_MIN,
        "estratto_osm": estratto,
        "licenza": LICENZA,
        "attribuzione": ATTRIBUZIONE,
        "riepilogo": rie,
        "celle": flat,
    }, separators=(",", ":")))
    print("Scritto %s: %d esagoni, %.0f KB" % (OUT.relative_to(SCRIPT_DIR), len(eq), OUT.stat().st_size / 1024))


if __name__ == "__main__":
    main()
