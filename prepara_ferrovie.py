#!/usr/bin/env python3
"""
Linee su ferro che il GTFS di Roma non contiene, per la lente Trasporti: FL1-FL8, Leonardo
Express, Metromare (Roma-Lido), Roma-Viterbo e Roma-Giardinetti (Termini-Centocelle), dentro
Roma Capitale, dall'estratto OpenStreetMap (Geofabrik, centro Italia).

Serve pyosmium (pip install osmium), come per prepara_trasporti.py.

Uso:
    python3 prepara_ferrovie.py <estratto.osm.pbf> [--consenti-mancanti]

Scrive solo data/tpl/ferrovie.json. Stampa un profilo (linee, km dentro Roma, stazioni per
linea, stazioni chiuse, linee attese e non trovate, differenze con le stazioni dei treni di
data/servizi/servizi.json) e si ferma con errore se una verifica bloccante fallisce (vedi
verifica()). Con --consenti-mancanti scrive anche se una linea attesa non c'e'.

Come si decide cosa entra
- Le linee vengono solo dalle relazioni route di OpenStreetMap riconosciute da
  prepara_trasporti.linea() (FL1-FL8, LEX, Metromare, Roma Viterbo urbana ed extraurbana,
  che qui sono una linea sola) e, in piu', dalla relazione "disused:route" ref=RMG di ATAC per
  la Termini-Centocelle (in OpenStreetMap la linea e' segnata come dismessa; qui e' "sospesa"
  con la nota di LINEE_SOSPESE). Niente binari
  generici, niente alta velocita' ne' lunga percorrenza, niente treni regionali senza sigla FL.
- Tracciato: le vie delle relazioni con ruolo vuoto, "forward" o "backward" (non le banchine),
  tagliate al confine di Roma Capitale (l'unione dei 15 municipi di
  data/municipi-roma.geojson, con le fessure fra municipi vicini chiuse: vedi
  confine_da_geojson; il punto di taglio e' sul bordo). I pezzi si uniscono dove si toccano;
  i binari percorsi da piu' relazioni (andata e ritorno, varianti) contano una volta; un
  binario che corre parallelo a uno gia' tenuto (entro 20 m, tipico del doppio binario
  disegnato come due vie) si toglie, tenendo solo i tratti che se ne allontanano; un estremo
  rimasto a meno di 50 m da un altro pezzo si riattacca (ricuci). Poi Douglas-Peucker a 6 m
  e codifica a delta (comprimi di prepara_biciplan).
- Stazioni: la logica e le due tabelle (LINEE_MANCANTI_IN_OSM, CHIUSE) di prepara_trasporti,
  importate e non copiate: le stazioni prendono le linee dalle relazioni, dalle stop_area, dai
  punti di fermata vicini e dal binario. Entrano solo quelle dentro il confine di Roma
  Capitale. Una stazione e' "chiusa" se e' in CHIUSE; altrimenti, se nessuna delle sue linee
  e' attiva, prende lo stato e la nota della sua prima linea ("sospesa" o "chiusa").
- Stato di una linea: "sospesa" se e' in LINEE_SOSPESE (servizio fermo, la linea esiste: la
  lente la disegna attenuata); "chiusa" se OpenStreetMap la da' come dismessa e non e' in
  LINEE_SOSPESE; altrimenti "attiva".
- Colore: quello delle relazioni OpenStreetMap (route e route_master) se e' uno solo; se
  OpenStreetMap non ne da' nessuno o ne da' piu' d'uno diversi, quello di COLORI_SCELTI
  (colore_fonte "scelto"); senza riga in COLORI_SCELTI, il colore del route_master o il piu'
  frequente fra le route (colore_linea).
- Niente orari: orario e orario_pdf sono gli indirizzi dell'orario ufficiale, dalla tabella
  ORARI (verificati il 10/11/2026). Metromare e Roma-Viterbo avranno gli orari anche da un GTFS
  ferroviario di Cotral: la lente usa quella versione quando c'e' e questa quando manca, per
  questo hanno il campo orari_da (tabella ORARI_DA), vuoto finche' non lo si compila con l'id
  della stessa linea nei dati con orario.

Formato di data/tpl/ferrovie.json (JSON compatto, UTF-8)

    {
      "v": 1,                          versione del formato
      "estratto": "2026-11-02",        data dell'estratto OpenStreetMap
      "fonte": "OpenStreetMap ...",    attribuzione (ODbL)
      "confine": "...",                da dove viene il confine usato per tagliare
      "linee": [ linea, ... ],         nell'ordine di LINEE (FL1 ... FL8, LEX, Metromare, ...)
      "stazioni": [ stazione, ... ]    ordinate per nome
    }

    linea = {
      "id": "fer-fl1",                 stabile, minuscolo, sicuro come nome di file: fer-fl1 ...
                                       fer-fl8, fer-lex, fer-metromare, fer-roma-viterbo,
                                       fer-roma-giardinetti
      "t": "treno",                    tipo di linea, come in FORMATO.md
      "sigla": "FL1",                  quella da scrivere sul bollino
      "nome": "Orte - Fiumicino Aeroporto",
      "gestore": "Trenitalia",         dal tag operator (Trenitalia, Cotral, Atac)
      "colore": "007663",              esadecimale senza "#", maiuscolo, come "c" di linee.json
      "colore_fonte": "osm",           "osm" (dalla relazione) o "scelto" (COLORI_SCELTI)
      "stato": "attiva",               "attiva", "sospesa" (servizio fermo) o "chiusa"
      "nota": "",                      perche' non e' attiva (vuota se attiva)
      "orario": "https://...",         pagina dell'orario ufficiale, "" se non nota
      "orario_pdf": "https://...",     PDF dell'orario ufficiale, "" se non c'e' (oggi solo FL)
      "orari_da": "",                  SOLO su fer-metromare e fer-roma-viterbo (tabella ORARI_DA):
                                       id della stessa linea nei dati con orario (GTFS
                                       ferroviario di Cotral), "" finche' non c'e'. Quando e'
                                       compilato, la lente usa quella linea e non questa
      "km": 41.3,                      chilometri di tracciato dentro Roma (dopo i tagli)
      "g": [[lat0, lon0, dlat, dlon, ...], ...]
                                       tracciato in pezzi, ognuno nella codifica a delta di
                                       prepara_biciplan.comprimi: primo punto in 1e-5 gradi,
                                       poi differenze; pezzi dal piu' lungo
    }

    stazione = {
      "id": "fer-roma-tiburtina",      stabile: "fer-" + nome senza accenti; se due stazioni
                                       hanno lo stesso nome, + "-" + sigla della prima linea
      "nome": "Roma Tiburtina",
      "lat": 41.91119, "lon": 12.53156,  5 decimali
      "linee": ["fer-fl1", "fer-fl2", "fer-fl3"],  id delle linee che ci fermano, ordine di LINEE
      "stato": "attiva",               "attiva", "sospesa" o "chiusa"
      "nota": ""                       la nota di CHIUSE o della linea non attiva
    }

Esempio corto:

    {"v":1,"estratto":"2026-11-02","fonte":"...","confine":"...",
     "linee":[{"id":"fer-fl8","t":"treno","sigla":"FL8","nome":"Roma Termini - Nettuno",
       "gestore":"Trenitalia","colore":"6CBF68","colore_fonte":"osm","stato":"attiva",
       "nota":"","orario":"https://www.trenitalia.com/it/regionale/lazio.html",
       "orario_pdf":"https://www.trenitalia.com/.../Regionale_Lazio.pdf","km":22.9,
       "g":[[4190058,1250253,-12,8,-40,31]]}],
     "stazioni":[{"id":"fer-torricola","nome":"Torricola","lat":41.80921,"lon":12.55778,
       "linee":["fer-fl7","fer-fl8"],"stato":"attiva","nota":""}]}
"""

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # anche con python3 -I

from importa_servizi import (bbox_di, dentro_bbox, distanza_a_geometria_metri, json_compatto,
                             punto_in_geometria)
from prepara_biciplan import comprimi, metri, semplifica

BASE = Path(__file__).resolve().parent
MUNICIPI_PATH = BASE / "data" / "municipi-roma.geojson"
SERVIZI_PATH = BASE / "data" / "servizi" / "servizi.json"
OUT_PATH = BASE / "data" / "tpl" / "ferrovie.json"

VERSIONE = 1
TOLLERANZA_M = 6.0          # Douglas-Peucker del tracciato
PARALLELO_M = 20.0          # un binario entro 20 m da uno gia' tenuto e' un doppione
STESSA_STAZIONE_M = 250.0   # stessa regola di prepara_trasporti
FESSURA_M = 100.0           # fessure fra municipi vicini (confine_da_geojson)
PESO_MAX = 2_000_000        # vincolo di tutti i file di data/tpl/
PESO_ATTESO = 300_000       # oltre, avviso
ID_SICURO = re.compile(r"[a-z0-9][a-z0-9-]*")   # id di linee e stazioni: sicuri in un nome di file

# Linee attese: chiave (il nome di prepara_trasporti.linea), id, sigla, nome, intervallo
# plausibile dei km dentro Roma. Nomi scelti a mano (capolinea principali), provvisori.
LINEE = [
    ("FL1", "fer-fl1", "FL1", "Orte - Fiumicino Aeroporto", 25, 70),
    ("FL2", "fer-fl2", "FL2", "Roma Tiburtina - Tivoli", 12, 35),
    ("FL3", "fer-fl3", "FL3", "Roma Tiburtina - Viterbo", 25, 70),
    ("FL4", "fer-fl4", "FL4", "Roma Termini - Castelli Romani", 4, 30),
    ("FL5", "fer-fl5", "FL5", "Roma Termini - Civitavecchia", 10, 40),
    ("FL6", "fer-fl6", "FL6", "Roma Termini - Cassino", 8, 35),
    ("FL7", "fer-fl7", "FL7", "Roma Termini - Minturno", 5, 35),
    ("FL8", "fer-fl8", "FL8", "Roma Termini - Nettuno", 5, 35),
    ("Leonardo Express", "fer-lex", "LEX", "Roma Termini - Fiumicino Aeroporto", 15, 40),
    ("Metromare", "fer-metromare", "Metromare", "Roma - Lido di Ostia", 20, 35),
    ("Roma-Viterbo", "fer-roma-viterbo", "Roma-Viterbo", "Roma Flaminio - Viterbo", 12, 35),
    ("Roma-Giardinetti", "fer-roma-giardinetti", "Termini-Centocelle",
     "Termini - Centocelle", 3, 9),
]

# Orario ufficiale: una riga per linea, (pagina, PDF); "" = non c'e'. Verificati il 10/11/2026.
# Le FL non hanno una pagina per linea: la pagina Trenitalia Lazio (cerca-treni) e il PDF unico
# con un quadro per linea.
# Linee che avranno gli orari da un'altra fonte: chiave -> id della stessa linea nei dati con
# orario ("" = non ancora). Lo compila chi integra il GTFS ferroviario di Cotral.
ORARI_DA = {
    "Metromare": "",
    "Roma-Viterbo": "",
}
TRENITALIA_LAZIO = "https://www.trenitalia.com/it/regionale/lazio.html"
TRENITALIA_LAZIO_PDF = ("https://www.trenitalia.com/content/dam/trenitalia/allegati/info/"
                        "orario-digitale/orari-regionali/Regionale_Lazio.pdf")
ORARI = {
    "FL1": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL2": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL3": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL4": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL5": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL6": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL7": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "FL8": (TRENITALIA_LAZIO, TRENITALIA_LAZIO_PDF),
    "Leonardo Express": ("https://www.trenitalia.com/it/regionale/collegamenti-regionale/leonardo-express.html", ""),
    "Metromare": ("https://cotralspa.it/metromare/", ""),
    "Roma-Viterbo": ("https://cotralspa.it/roma-civita-castellana-viterbo/", ""),
    "Roma-Giardinetti": ("https://romamobilita.it/muoversi-a-roma/linee-e-orari-di-metro-e-ferrovie/", ""),
}

# Colore quando OpenStreetMap non ne da' uno o ne da' piu' d'uno (scelta, non ufficiale).
# Roma-Viterbo: in OSM l'urbana ha 7E7BB4 e l'extraurbana 55B036; si tiene il viola
# dell'urbana, che non si confonde coi verdi di FL7 e FL8.
COLORI_SCELTI = {
    "Roma-Viterbo": "7E7BB4",
}
COLORE_DI_RIPIEGO = "6E6E6E"   # solo se manca anche in COLORI_SCELTI (lo segnala il profilo)

GESTORI_NOMI = {"COTRAL": "Cotral", "ATAC": "Atac", "TRENITALIA": "Trenitalia"}

# Linee sospese (servizio fermo, la linea resta): chiave -> (nota, fonte). Come CHIUSE di
# prepara_trasporti, da ricontrollare a ogni rigenerazione.
LINEE_SOSPESE = {
    # Verificato il 10/11/2026. In OSM la relazione e i binari sono "disused".
    "Roma-Giardinetti": ("servizio non attivo per lavori sull'infrastruttura",
                         "https://romamobilita.it/muoversi-a-roma/linee-e-orari-di-metro-e-ferrovie/"),
}
NOTA_DISMESSA_OSM = "segnata come dismessa in OpenStreetMap"
STATI = ("attiva", "sospesa", "chiusa")


# --- funzioni pure (test_ferrovie.py, senza pyosmium) ---------------------------------------

def confine_da_geojson(geojson, fessura_m=FESSURA_M):
    """Funzione dentro(lat, lon) sull'unione dei poligoni del GeoJSON.

    I municipi sono semplificati uno per uno: fra due municipi vicini restano fessure di
    qualche metro, e i confini fra municipi corrono spesso proprio sui binari (Roma Nomentana
    sta a 4 m dal II e dal III, dentro nessuno dei due). Un punto fuori da tutti i poligoni
    conta dentro se sta a meno di fessura_m da almeno due poligoni diversi."""
    poligoni = [(bbox_di(f["geometry"]), f["geometry"]) for f in geojson["features"]]
    gradi = fessura_m / 80000.0   # margine delle bbox, largo (1 grado di lon a Roma ~ 83 km)
    larghe = [(b[0] - gradi, b[1] - gradi, b[2] + gradi, b[3] + gradi) for b, _ in poligoni]
    tutto = (min(b[0] for b in larghe), min(b[1] for b in larghe),
             max(b[2] for b in larghe), max(b[3] for b in larghe))

    def dentro(lat, lon):
        if not dentro_bbox(lon, lat, tutto):
            return False
        if any(dentro_bbox(lon, lat, b) and punto_in_geometria(lon, lat, g) for b, g in poligoni):
            return True
        vicini = 0
        for (_, g), bl in zip(poligoni, larghe):
            if dentro_bbox(lon, lat, bl) and distanza_a_geometria_metri(lon, lat, g) <= fessura_m:
                vicini += 1
                if vicini >= 2:
                    return True
        return False
    return dentro


def _bordo(a, b, dentro, passi=30):
    """Punto sul confine fra a (dentro) e b (fuori), per bisezione; resta dal lato di dentro."""
    lo, hi = 0.0, 1.0
    for _ in range(passi):
        t = (lo + hi) / 2
        if dentro(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t):
            lo = t
        else:
            hi = t
    return (a[0] + (b[0] - a[0]) * lo, a[1] + (b[1] - a[1]) * lo)


def taglia(punti, dentro):
    """Pezzi di una polilinea [(lat, lon), ...] che stanno dentro: ogni uscita e ogni entrata
    finiscono con un punto sul confine. Pezzi di almeno due punti."""
    pezzi, cur, prec = [], [], None
    for p in punti:
        d = dentro(*p)
        if prec is None:
            if d:
                cur = [p]
        else:
            q, dq = prec
            if d and dq:
                cur.append(p)
            elif dq and not d:
                cur.append(_bordo(q, p, dentro))
                pezzi.append(cur)
                cur = []
            elif d and not dq:
                cur = [_bordo(p, q, dentro), p]
        prec = (p, d)
    if cur:
        pezzi.append(cur)
    return [pz for pz in pezzi if len(pz) >= 2]


def _chiave(p):
    return (round(p[0], 7), round(p[1], 7))


def unisci(polilinee):
    """Unisce le polilinee che si toccano in catene piu' lunghe (si spezza solo dove si
    incontrano tre o piu' rami). Un tratto percorso piu' volte (andata e ritorno sulla stessa
    via, varianti di una linea) conta una volta. Ritorna catene di almeno due punti."""
    vicini, coord = defaultdict(set), {}
    for pl in polilinee:
        for a, b in zip(pl, pl[1:]):
            ka, kb = _chiave(a), _chiave(b)
            if ka == kb:
                continue
            coord.setdefault(ka, a)
            coord.setdefault(kb, b)
            vicini[ka].add(kb)
            vicini[kb].add(ka)
    visti = set()

    def cammina(n, m):
        catena = [n, m]
        visti.add(frozenset((n, m)))
        cur = m
        while len(vicini[cur]) == 2:
            liberi = [x for x in sorted(vicini[cur]) if frozenset((cur, x)) not in visti]
            if not liberi:
                break
            nxt = liberi[0]
            visti.add(frozenset((cur, nxt)))
            catena.append(nxt)
            cur = nxt
        return catena

    catene = []
    nodi = sorted(vicini)
    for n in nodi:
        if len(vicini[n]) != 2:
            for m in sorted(vicini[n]):
                if frozenset((n, m)) not in visti:
                    catene.append(cammina(n, m))
    for n in nodi:  # anelli chiusi, senza estremi
        for m in sorted(vicini[n]):
            if frozenset((n, m)) not in visti:
                catene.append(cammina(n, m))
    return [[coord[k] for k in c] for c in catene]


def lunghezza_m(punti):
    return sum(metri(a, b) for a, b in zip(punti, punti[1:]))


class _Proiezione:
    """Metri locali (equirettangolare a 41,9 gradi): bastano dentro Roma."""
    KX = 111320 * math.cos(math.radians(41.9))
    KY = 110540

    @classmethod
    def xy(cls, p):
        return (p[1] * cls.KX, p[0] * cls.KY)


def _densifica(punti, passo_m):
    out = [punti[0]]
    for a, b in zip(punti, punti[1:]):
        n = max(1, int(math.ceil(metri(a, b) / passo_m)))
        for i in range(1, n + 1):
            t = i / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


class _Indice:
    """Segmenti in una griglia di celle quadrate, per la distanza punto-geometria."""
    def __init__(self, cella_m=50.0):
        self.cella = cella_m
        self.celle = defaultdict(list)

    def aggiungi(self, punti):
        xy = [_Proiezione.xy(p) for p in punti]
        for a, b in zip(xy, xy[1:]):
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            for i in range(int(x0 // self.cella), int(x1 // self.cella) + 1):
                for j in range(int(y0 // self.cella), int(y1 // self.cella) + 1):
                    self.celle[(i, j)].append((a, b))

    def vicino(self, p, raggio_m):
        """(distanza in metri, punto (lat, lon) piu' vicino) sui segmenti entro circa
        raggio_m; (inf, None) se non ce ne sono."""
        x, y = _Proiezione.xy(p)
        r = int(math.ceil(raggio_m / self.cella))
        ci, cj = int(x // self.cella), int(y // self.cella)
        best, punto = float("inf"), None
        for i in range(ci - r, ci + r + 1):
            for j in range(cj - r, cj + r + 1):
                for (ax, ay), (bx, by) in self.celle.get((i, j), ()):
                    dx, dy = bx - ax, by - ay
                    l2 = dx * dx + dy * dy
                    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
                    d = math.hypot(x - ax - t * dx, y - ay - t * dy)
                    if d < best:
                        best, punto = d, ((ay + t * dy) / _Proiezione.KY, (ax + t * dx) / _Proiezione.KX)
        return best, punto

    def distanza(self, p, raggio_m):
        return self.vicino(p, raggio_m)[0]


def ricuci(pezzi, raggio_m=50.0):
    """Un estremo a meno di raggio_m da un altro pezzo (e non gia' attaccato) si allunga fino
    al punto piu' vicino di quel pezzo: chiude i buchi lasciati dove togli_paralleli ha tolto
    il raccordo fra due binari (Termini-Centocelle a Ponte Casilino, 40 m)."""
    out = []
    for i, p in enumerate(pezzi):
        indice = _Indice()
        for j, o in enumerate(pezzi):
            if j != i:
                indice.aggiungi(o)
        p = list(p)
        d, q = indice.vicino(p[0], raggio_m)
        if 0.5 < d <= raggio_m:
            p.insert(0, q)
        d, q = indice.vicino(p[-1], raggio_m)
        if 0.5 < d <= raggio_m:
            p.append(q)
        out.append(p)
    return out


def _allunga(dist, i, verso, passi_max, aggancio_m):
    """Da i, nel verso dato, fino al primo punto a meno di aggancio_m dal gia' tenuto (entro
    passi_max punti); se non c'e', un punto solo. Resta dentro la catena."""
    j = i
    for _ in range(passi_max):
        if not 0 <= j + verso < len(dist):
            return j
        j += verso
        if dist[j] <= aggancio_m:
            return j
    return min(max(i + verso, 0), len(dist) - 1)


def togli_paralleli(catene, soglia_m=PARALLELO_M, passo_m=10.0, minimo_m=30.0,
                    aggancio_m=6.0, allunga_max_m=300.0):
    """Toglie i binari che corrono paralleli a uno gia' tenuto (le due vie di un doppio
    binario). Le catene si guardano dalla piu' lunga: di ognuna resta solo cio' che sta a piu'
    di soglia_m dal gia' tenuto, in tratti di almeno minimo_m. Un tratto tenuto si allunga
    all'indietro e in avanti fino al primo punto a meno di aggancio_m dal gia' tenuto (al
    massimo allunga_max_m), cosi' resta attaccato allo scambio da cui si separa."""
    ordinate = sorted(catene, key=lambda c: (-lunghezza_m(c), _chiave(c[0])))
    indice = _Indice()
    tenute = []
    raggio = max(soglia_m, aggancio_m)
    for c in ordinate:
        if not tenute:
            tenute.append(c)
            indice.aggiungi(c)
            continue
        d = _densifica(c, passo_m)
        dist = [indice.distanza(p, raggio) for p in d]
        coperto = [x <= soglia_m for x in dist]
        if not any(coperto):
            tenute.append(c)
            indice.aggiungi(c)
            continue
        passi_max = int(allunga_max_m // passo_m)
        nuove = []
        i = 0
        while i < len(d):
            if coperto[i]:
                i += 1
                continue
            s = i
            while i < len(d) and not coperto[i]:
                i += 1
            e = i - 1
            if lunghezza_m(d[s:e + 1]) < minimo_m:
                continue
            nuove.append(d[_allunga(dist, s, -1, passi_max, aggancio_m):
                           _allunga(dist, e, 1, passi_max, aggancio_m) + 1])
        for pz in nuove:
            tenute.append(pz)
        for pz in nuove:
            indice.aggiungi(pz)
    return tenute


def tracciato(vie, dentro, tolleranza_m=TOLLERANZA_M):
    """Dalle vie di una linea (liste di (lat, lon)) ai pezzi finali dentro il confine,
    semplificati, dal piu' lungo. Ritorna (pezzi, km)."""
    tagliate = [pz for v in vie for pz in taglia(v, dentro)]
    catene = unisci(ricuci(togli_paralleli(unisci(tagliate))))
    pezzi = [semplifica(c, tolleranza_m) for c in catene]
    pezzi = [p for p in pezzi if len(p) >= 2 and lunghezza_m(p) >= 1.0]
    pezzi.sort(key=lambda p: (-lunghezza_m(p), _chiave(p[0])))
    return pezzi, sum(lunghezza_m(p) for p in pezzi) / 1000


def normalizza_colore(valore):
    v = (valore or "").strip().lstrip("#").upper()
    if re.fullmatch(r"[0-9A-F]{6}", v):
        return v
    if re.fullmatch(r"[0-9A-F]{3}", v):
        return "".join(ch * 2 for ch in v)
    return None


def colore_linea(colori_master, colori_route, scelto=None):
    """(colore, fonte). colori_*: liste di valori grezzi del tag colour."""
    master = {c for c in map(normalizza_colore, colori_master) if c}
    route = Counter(c for c in map(normalizza_colore, colori_route) if c)
    tutti = master | set(route)
    if len(tutti) == 1:
        return tutti.pop(), "osm"
    if len(master) == 1 and not scelto:
        return next(iter(master)), "osm"
    if not tutti and not scelto:
        return COLORE_DI_RIPIEGO, "scelto"
    if scelto:
        return scelto, "scelto"
    return route.most_common(1)[0][0], "osm"


def slug(nome):
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def ids_stazioni(stazioni, sigle):
    """Assegna "id" a ogni stazione (dict con nome e linee, linee come chiavi). Omonime:
    + sigla della prima linea; se non basta, + numero, nell'ordine di lon."""
    per_nome = defaultdict(list)
    for s in stazioni:
        per_nome[slug(s["nome"])].append(s)
    usati = set()
    for base, gruppo in sorted(per_nome.items()):
        gruppo.sort(key=lambda s: (s["lon"], s["lat"]))
        for s in gruppo:
            cand = "fer-" + base
            if len(gruppo) > 1:
                cand += "-" + slug(sigle[s["linee"][0]])
            k, finale = 2, cand
            while finale in usati:
                finale = "%s-%d" % (cand, k)
                k += 1
            usati.add(finale)
            s["id"] = finale


def componi(estratto, linee, stazioni):
    """Il dict di ferrovie.json. linee: dict gia' nel formato (senza g compresso: "pezzi");
    stazioni: dict con id, nome, lat, lon, linee (id), stato, nota."""
    return {
        "v": VERSIONE,
        "estratto": estratto,
        "fonte": "OpenStreetMap (ODbL), estratto Geofabrik centro Italia del " + estratto,
        "confine": "Roma Capitale, unione dei 15 municipi di data/municipi-roma.geojson "
                   "(fessure fra municipi fino a %d m chiuse)" % FESSURA_M,
        "linee": [dict([(k, v) for k, v in l.items() if k != "pezzi"]
                       + [("g", [comprimi(p) for p in l["pezzi"]])]) for l in linee],
        "stazioni": sorted(stazioni, key=lambda s: (s["nome"], s["id"])),
    }


CAMPI_LINEA = ("id", "t", "sigla", "nome", "gestore", "colore", "colore_fonte", "stato", "nota",
               "orario", "orario_pdf", "km", "g")
CAMPI_LINEA_ORARI_DA = CAMPI_LINEA[:11] + ("orari_da",) + CAMPI_LINEA[11:]
CAMPI_STAZIONE = ("id", "nome", "lat", "lon", "linee", "stato", "nota")


def verifica(dati, dentro, intervalli_km, peso):
    """Verifiche bloccanti: ritorna l'elenco degli errori (vuoto se va tutto bene).
    intervalli_km: id linea -> (minimo, massimo)."""
    err = []
    if peso > PESO_MAX:
        err.append("file di %d byte, oltre i 2 MB" % peso)
    id_linee = [l["id"] for l in dati["linee"]]
    if len(set(id_linee)) != len(id_linee):
        err.append("id di linea ripetuti")
    id_staz = [s["id"] for s in dati["stazioni"]]
    if len(set(id_staz)) != len(id_staz):
        err.append("id di stazione ripetuti")
    insicuri = [i for i in id_linee + id_staz if not ID_SICURO.fullmatch(i or "")]
    if insicuri:
        err.append("id non sicuri: %s" % insicuri[:5])
    per_linea = Counter(l for s in dati["stazioni"] for l in s["linee"])
    for l in dati["linee"]:
        attesi = CAMPI_LINEA if "orari_da" not in l else CAMPI_LINEA_ORARI_DA
        if tuple(l) != attesi:
            err.append("%s: campi %s" % (l["id"], list(l)))
        if not l["g"] or not any(len(p) >= 4 for p in l["g"]):
            err.append("%s: tracciato vuoto" % l["id"])
        if not per_linea[l["id"]]:
            err.append("%s: nessuna stazione dentro Roma" % l["id"])
        lo, hi = intervalli_km.get(l["id"], (0, float("inf")))
        if not lo <= l["km"] <= hi:
            err.append("%s: %.1f km dentro Roma, fuori da %s-%s" % (l["id"], l["km"], lo, hi))
        if not isinstance(l.get("orari_da", ""), str):
            err.append("%s: orari_da non e' una stringa" % l["id"])
        if any(u and not u.startswith("https://") for u in (l.get("orario"), l.get("orario_pdf"))):
            err.append("%s: indirizzo d'orario non https" % l["id"])
        if not re.fullmatch(r"[0-9A-F]{6}", l["colore"]):
            err.append("%s: colore %r" % (l["id"], l["colore"]))
        if l["stato"] not in STATI or (l["stato"] != "attiva") != bool(l["nota"]):
            err.append("%s: stato %r con nota %r" % (l["id"], l["stato"], l["nota"]))
    for s in dati["stazioni"]:
        if tuple(s) != CAMPI_STAZIONE:
            err.append("%s: campi %s" % (s["id"], list(s)))
        if not s["linee"] or any(x not in id_linee for x in s["linee"]):
            err.append("%s: linee %s" % (s["id"], s["linee"]))
        if not dentro(s["lat"], s["lon"]):
            err.append("%s: fuori dal confine di Roma" % s["id"])
        if s["stato"] not in STATI or (s["stato"] != "attiva") != bool(s["nota"]):
            err.append("%s: stato %r con nota %r" % (s["id"], s["stato"], s["nota"]))
    return err


def stato_linea(chiave, dismessa_in_osm):
    """(stato, nota) di una linea: LINEE_SOSPESE prima di tutto, poi la dismissione in OSM."""
    if chiave in LINEE_SOSPESE:
        return "sospesa", LINEE_SOSPESE[chiave][0]
    if dismessa_in_osm:
        return "chiusa", NOTA_DISMESSA_OSM
    return "attiva", ""


def stato_stazione(nota_chiusa, linee, non_attive):
    """(stato, nota) di una stazione: CHIUSE vince; se nessuna delle sue linee e' attiva, lo
    stato e la nota della prima. non_attive: id linea -> (stato, nota)."""
    if nota_chiusa:
        return "chiusa", nota_chiusa
    if linee and all(i in non_attive for i in linee):
        return non_attive[linee[0]]
    return "attiva", ""


def chiave_dismessa(tags):
    """La Termini-Centocelle: in OSM e' una relazione "disused:route" (o un route_master)
    ref=RMG di ATAC. Ritorna la chiave della linea o None."""
    if (tags.get("ref") or "").strip() != "RMG":
        return None
    if "ATAC" not in tags.get("network", "") + tags.get("operator", ""):
        return None
    if tags.get("type") in ("disused:route", "route_master", "route"):
        return "Roma-Giardinetti"
    return None


# --- lettura dell'estratto (pyosmium) -------------------------------------------------------

def leggi_estratto(pbf):
    import osmium
    import prepara_trasporti as pt

    class Relazioni(pt.Relazioni):
        def __init__(self):
            super().__init__()
            self.binari = defaultdict(set)    # id via -> {chiave linea}: il tracciato
            self.meta = defaultdict(lambda: {"master": [], "route": [], "gestori": Counter(),
                                             "relazioni": [], "dismessa": False})

        def relation(self, r):
            tags = {t.k: t.v for t in r.tags}
            tipo = tags.get("type")
            if tipo == "route_master":
                k = chiave_dismessa(tags)
                if not k:
                    l = pt.linea(dict(tags, route=tags.get("route_master")))
                    k = l[1] if l and l[0] == "treno" else None
                if k:
                    self.meta[k]["master"].append(tags.get("colour"))
                return
            if tipo == "disused:route":
                k = chiave_dismessa(tags)
                if not k:
                    return
                l = ("treno", k)
                for m in r.members:   # come pt.Relazioni.relation
                    if m.type == "n":
                        self.linee_nodo[m.ref].add(l)
                    elif m.type == "w":
                        if "platform" in m.role:
                            self.linee_via[m.ref].add(l)
                        elif not m.role:
                            self.linee_binario[m.ref].add(l)
                self.meta[k]["dismessa"] = True
            else:
                super().relation(r)
                if tipo != "route":
                    return
                l = pt.linea(tags)
                if not l or l[0] != "treno":
                    return
                k = l[1]
            m = self.meta[k]
            m["route"].append(tags.get("colour"))
            if tags.get("operator"):
                m["gestori"][tags["operator"]] += 1
            m["relazioni"].append(r.id)
            for mb in r.members:
                if mb.type == "w" and mb.role in ("", "forward", "backward"):
                    self.binari[mb.ref].add(k)

    class Punti(pt.Punti):
        def __init__(self, rel):
            super().__init__(rel)
            self.geometrie = {}   # id via del tracciato -> [(lat, lon)]

        def way(self, w):
            super().way(w)
            if w.id in self.rel.binari:
                self.geometrie[w.id] = [(n.location.lat, n.location.lon) for n in w.nodes
                                        if n.location.valid()]

    rel = Relazioni()
    rel.apply_file(str(pbf), osmium.osm.RELATION)
    punti = Punti(rel)
    punti.apply_file(str(pbf), locations=True, idx="flex_mem")
    pt.assegna_linee(rel, punti)
    ricavate = pt.stazioni_dai_punti_di_fermata(rel, punti)
    punti.stazioni += ricavate
    dal_binario, aggiunte = pt.stazioni_dal_binario(punti)
    punti.stazioni += dal_binario

    from prepara_rete_pedonale import data_estratto
    return {
        "estratto": data_estratto(pbf),
        "rel": rel, "punti": punti, "pt": pt,
        "ricavate": ricavate, "aggiunte": aggiunte,
    }


def stazioni_ferro(punti, pt):
    """Stazioni con almeno una linea su ferro: (nome, lat, lon, {chiavi}), una per nome entro
    250 m, come fa prepara_trasporti.main()."""
    unici = {}
    for s in punti.stazioni:
        if not s["nome"] or s["tipo"] != "stazione":
            continue
        linee = {l[1] for l in s["linee"] if l[0] == "treno"}
        if not linee:
            continue
        nome = pt.nome_pulito(s["nome"], "treno")
        vecchio = unici.get(nome)
        if vecchio and metri((vecchio[1], vecchio[2]), (s["lat"], s["lon"])) <= STESSA_STAZIONE_M:
            vecchio[3] |= linee
            continue
        chiave = nome if not vecchio else (nome, s["lat"], s["lon"])
        unici[chiave] = [nome, s["lat"], s["lon"], set(linee)]
    return list(unici.values())


def confronta_servizi(stazioni, chiavi_a_sigla):
    """Differenze con le stazioni dei treni di servizi.json (stesso estratto, stessa logica,
    ma confine diverso: le aree della deliberazione con l'area vicina, e senza la RMG)."""
    if not SERVIZI_PATH.exists():
        return ["(manca " + str(SERVIZI_PATH) + ")"]
    d = json.loads(SERVIZI_PATH.read_text(encoding="utf-8"))
    i = d["c"].index("treno")
    serv = {}
    for p in d["p"]:
        if p[0] == i:
            dettaglio = p[7].split(" · ")[0]   # [c, nome, area, mun, lat, lon, "", dettaglio, ...]
            serv[(p[1], round(p[4], 3), round(p[5], 3))] = set(re.split(r", | e ", dettaglio))
    nostre = {(s["nome"], round(s["lat"], 3), round(s["lon"], 3)):
              {chiavi_a_sigla.get(l, l) for l in s["chiavi"]} for s in stazioni}
    nomi_serv = defaultdict(list)
    for (n, la, lo), v in serv.items():
        nomi_serv[n].append(((la, lo), v))
    righe = []
    visti = set()
    for (n, la, lo), v in sorted(nostre.items()):
        cand = [x for x in nomi_serv.get(n, []) if metri(x[0], (la, lo)) <= 300]
        if not cand:
            righe.append("solo qui: %s (%s)" % (n, ", ".join(sorted(v))))
            continue
        visti.add((n,) + cand[0][0])
        if cand[0][1] != v:
            righe.append("linee diverse: %s, qui %s, in servizi %s"
                         % (n, ", ".join(sorted(v)), ", ".join(sorted(cand[0][1]))))
    for (n, la, lo), v in sorted(serv.items()):
        if (n, la, lo) not in visti:
            righe.append("solo in servizi.json: %s (%s)" % (n, ", ".join(sorted(v))))
    return righe


def main(argv=None):
    ap = argparse.ArgumentParser(description="Linee su ferro dentro Roma da OpenStreetMap")
    ap.add_argument("pbf")
    ap.add_argument("--consenti-mancanti", action="store_true",
                    help="scrive anche se una linea attesa non c'e' nell'estratto")
    args = ap.parse_args(argv)

    dentro = confine_da_geojson(json.loads(MUNICIPI_PATH.read_text(encoding="utf-8")))
    letto = leggi_estratto(args.pbf)
    rel, punti, pt = letto["rel"], letto["punti"], letto["pt"]
    print("Estratto del", letto["estratto"], "· relazioni su ferro:",
          sum(len(m["relazioni"]) for m in rel.meta.values()))
    if letto["ricavate"]:
        print("Stazioni ricavate dai punti di fermata:", ", ".join(sorted(
            "%s (%s)" % (s["nome"], ", ".join(sorted(l[1] for l in s["linee"] if l[0] == "treno")))
            for s in letto["ricavate"] if any(l[0] == "treno" for l in s["linee"]))))
    if letto["aggiunte"]:
        print("Linee prese dal binario:", ", ".join(
            "%s (%s)" % (n, ", ".join(sorted(l))) for n, l in sorted(letto["aggiunte"].items())))

    chiavi = {k: (id_, sigla) for k, id_, sigla, *_ in LINEE}
    vie_per_linea = defaultdict(list)
    for via, ks in rel.binari.items():
        g = punti.geometrie.get(via)
        if g and len(g) >= 2:
            for k in ks:
                vie_per_linea[k].append(g)

    linee, mancanti, intervalli = [], [], {}
    for k, id_, sigla, nome, km_min, km_max in LINEE:
        m = rel.meta.get(k)
        if not m or not m["relazioni"]:
            mancanti.append(k)
            continue
        pezzi, km = tracciato(vie_per_linea[k], dentro)
        colore, fonte = colore_linea(m["master"], m["route"], COLORI_SCELTI.get(k))
        gestore = m["gestori"].most_common(1)[0][0] if m["gestori"] else ""
        gestore = GESTORI_NOMI.get(gestore.upper(), gestore)
        stato, nota = stato_linea(k, m["dismessa"])
        orario, orario_pdf = ORARI.get(k, ("", ""))
        linee.append({"id": id_, "t": "treno", "sigla": sigla, "nome": nome, "gestore": gestore,
                      "colore": colore, "colore_fonte": fonte, "stato": stato, "nota": nota,
                      "orario": orario, "orario_pdf": orario_pdf})
        if k in ORARI_DA:
            linee[-1]["orari_da"] = ORARI_DA[k]
        linee[-1].update(km=round(km, 1), pezzi=pezzi)
        intervalli[id_] = (km_min, km_max)
        colori_osm = sorted({c for c in map(normalizza_colore, m["master"] + m["route"]) if c})
        if fonte == "scelto":
            print("  colore scelto per %s: %s (in OSM: %s)" % (sigla, colore, ", ".join(colori_osm) or "nessuno"))

    trovate = {k for k, *_ in LINEE if k not in mancanti}
    non_attive = {l["id"]: (l["stato"], l["nota"]) for l in linee if l["stato"] != "attiva"}
    stazioni, fuori = [], []
    for nome, lat, lon, ks in stazioni_ferro(punti, pt):
        ks = {k for k in ks if k in trovate}
        if not ks:
            continue
        if not dentro(lat, lon):
            fuori.append("%s (%s)" % (nome, ", ".join(sorted(chiavi[k][1] for k in ks))))
            continue
        ids = [chiavi[k][0] for k, *_ in LINEE if k in ks]
        stato, nota = stato_stazione(pt.CHIUSE.get(("treno", nome), ""), ids, non_attive)
        stazioni.append({"id": None, "nome": nome, "lat": round(lat, 5), "lon": round(lon, 5),
                         "linee": ids, "stato": stato, "nota": nota, "chiavi": ks})
    sigle = {chiavi[k][0]: chiavi[k][1] for k in chiavi}
    ids_stazioni(stazioni, sigle)
    confronto = confronta_servizi(stazioni, {k: k for k in chiavi})
    for s in stazioni:
        del s["chiavi"]

    dati = componi(letto["estratto"], linee, [{k: s[k] for k in CAMPI_STAZIONE} for s in stazioni])
    testo = json_compatto(dati)
    peso = len(testo.encode("utf-8"))

    # Profilo
    per_linea = defaultdict(list)
    for s in dati["stazioni"]:
        for l in s["linee"]:
            per_linea[l].append(s["nome"])
    print("\nLinee trovate: %d di %d" % (len(linee), len(LINEE)))
    for l in dati["linee"]:
        print("  %-18s %-10s %-7s %5.1f km in %2d pezzi · %2d stazioni%s" % (
            l["sigla"], l["gestore"], l["colore"] + ("*" if l["colore_fonte"] == "scelto" else ""),
            l["km"], len(l["g"]), len(per_linea[l["id"]]),
            " · %s: %s" % (l["stato"].upper(), l["nota"]) if l["stato"] != "attiva" else ""))
        print("      " + ", ".join(sorted(per_linea[l["id"]])))
    print("  (* colore scelto, non da OSM)")
    print("Stazioni dentro Roma:", len(dati["stazioni"]))
    for stato in ("chiusa", "sospesa"):
        elenco = [s for s in dati["stazioni"] if s["stato"] == stato]
        print("Stazioni con stato %s: %d" % (stato, len(elenco)))
        for s in elenco:
            print("  %s - %s" % (s["nome"], s["nota"]))
    print("Stazioni fuori dal confine (escluse):", ", ".join(sorted(fuori)) or "-")
    print("Attese ma non trovate:", ", ".join(mancanti) or "-")
    print("Confronto con le stazioni dei treni di servizi.json:")
    for r in confronto or ["identiche"]:
        print("  " + r)
    print("Peso: %d byte (%.0f kB)%s" % (peso, peso / 1024,
          " - oltre i 300 kB attesi" if peso > PESO_ATTESO else ""))

    errori = verifica(dati, dentro, intervalli, peso)
    if mancanti and not args.consenti_mancanti:
        errori.append("linee attese non trovate: " + ", ".join(mancanti))
    if errori:
        print("\nVerifiche bloccanti FALLITE, file non scritto:")
        for e in errori:
            print("  - " + e)
        return 1
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(testo, encoding="utf-8")
    print("\nVerifiche bloccanti superate. Scritto", OUT_PATH.relative_to(BASE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
