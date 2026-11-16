#!/usr/bin/env python3
"""
Classifica della pagina "La Roma dei 15 minuti": le aree dove i servizi di base sono
oltre i 15 minuti a piedi (1.200 m a 4,8 km/h). Si ricava da data/copertura/copertura.json
e dai confini di data/quartieri-2026.simplified.geojson, ed e' riproducibile: stesso
file, stessa classifica. Solo libreria standard.

Ogni esagono abitato va all'area che contiene il suo baricentro pesato sugli abitanti
(il punto da cui la copertura misura i metri). Per ogni area si contano gli abitanti, i
"toccati" (almeno una categoria contata oltre la soglia), quelli senza almeno due
servizi, quelli toccati categoria per categoria, quelli toccati senza contare i parchi
e quelli ancora toccati a 18 minuti (1.440 m).

Un'area si nomina solo se tutte e sei le condizioni della regola sono vere:
  1. e' un quartiere o un rione;
  2. ha almeno 5.000 abitanti;
  3. almeno meta' dei residenti e' senza un servizio, con tre definizioni di parco;
  4. non dipende dal solo parco (togliendo i parchi resta almeno il 30% dei toccati);
  5. a 18 minuti resta almeno meta' dei toccati;
  6. il controllo sul posto non la smentisce.
Lo script applica la 1, la 2, la 4 e la 5. La 3 e la 6 vengono da varianti e controlli
che non stanno qui: diventano la lista esplicita di data/copertura/classifica-giudizi.json,
scritta a mano, con le aree escluse e il motivo, le note da mostrare accanto al nome, le
aree da nominare solo per la scuola media e quelle a cui manca una sola categoria ma con
la carenza confermata. Le chiavi sono i codici delle aree.

Le liste:
  principale  le prime 10 ammesse per persone senza almeno due servizi;
  seconda     le altre ammesse, per toccati; con una sola categoria mancante solo se
              confermata;
Nelle due liste entrano solo le aree con almeno meta' dei residenti toccati (la parte
della condizione 3 che si misura qui, coi parchi dal bordo).
  solo_media  le aree dei giudizi da nominare solo per la media, con i toccati dalla media.
"mancano" sono le categorie che toccano almeno il 40% dei toccati, dalla piu' pesante.
Le persone sono arrotondate al centinaio.

Uso:
    python3 prepara_classifica_15_minuti.py

Scrive data/copertura/classifica.json:
  {"versione": 1, "soglia_m": 1200, "principale": [riga], "seconda": [riga],
   "solo_media": [riga]}
  riga = {"codice", "nome", "municipio", "persone", "mancano": [categorie], "nota"}
"""

import json
import math
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
COPERTURA = SCRIPT_DIR / "data" / "copertura" / "copertura.json"
QUARTIERI = SCRIPT_DIR / "data" / "quartieri-2026.simplified.geojson"
GIUDIZI = SCRIPT_DIR / "data" / "copertura" / "classifica-giudizi.json"
OUT = SCRIPT_DIR / "data" / "copertura" / "classifica.json"

TIPI = ("QUARTIERE", "RIONE")           # condizione 1
ABITANTI_MIN = 5000                     # condizione 2
QUOTA_SENZA_PARCO = 0.3                 # condizione 4: sotto, dipende dal parco
QUOTA_18 = 0.5                          # condizione 5: sotto, non regge a 18 minuti
QUOTA_MANCA = 0.4                       # una categoria "manca" se tocca il 40% dei toccati
PARCO = "parchi"
MEDIA = "media"
N_PRINCIPALE = 10
MOTIVI = ("smentita-sul-posto", "non-regge-alle-varianti-del-parco", "dipende-dalla-rete",
          "dati-da-riverificare")


# ---------- aree ----------

def _anelli(geometria):
    poligoni = [geometria["coordinates"]] if geometria["type"] == "Polygon" else geometria["coordinates"]
    return [anello for p in poligoni for anello in p]


def _dentro(lon, lat, anelli):
    """Pari-dispari su tutti gli anelli, come dentro_comune: i buchi si annullano da soli."""
    dentro = False
    for a in anelli:
        for (xa, ya), (xb, yb) in zip(a, a[1:]):
            if (ya > lat) != (yb > lat):
                xi = xa + (lat - ya) * (xb - xa) / ((yb - ya) or 1e-12)
                if lon < xi:
                    dentro = not dentro
    return dentro


def baricentro(q, r, dx, dy, esagono):
    """(lat, lon) del baricentro di una cella: centro dell'esagono piu' dx, dy in metri."""
    lato = esagono["lato"]
    x = lato * math.sqrt(3) * (q + r / 2) + dx
    y = lato * 1.5 * r + dy
    return esagono["lat0"] + y / esagono["ky"], esagono["lon0"] + x / esagono["kx"]


def assegna_aree(celle, esagono, aree, passo):
    """Per ogni cella del formato piatto di copertura.json, l'indice della geometria di
    aree che contiene il suo baricentro (None se nessuna). La prima che lo contiene vince."""
    pronte = []
    for g in aree:
        anelli = _anelli(g)
        xs = [p[0] for a in anelli for p in a]
        ys = [p[1] for a in anelli for p in a]
        pronte.append((min(xs), min(ys), max(xs), max(ys), anelli))
    out = []
    for i in range(0, len(celle), passo):
        lat, lon = baricentro(celle[i], celle[i + 1], celle[i + 3], celle[i + 4], esagono)
        trovata = None
        for k, (x0, y0, x1, y1, anelli) in enumerate(pronte):
            if x0 <= lon <= x1 and y0 <= lat <= y1 and _dentro(lon, lat, anelli):
                trovata = k
                break
        out.append(trovata)
    return out


# ---------- misure ----------

def misure_area(righe, categorie, conta, soglia_m):
    """righe: (abitanti, metri per categoria nell'ordine di categorie) delle celle dell'area.
    Oltre la soglia vuol dire metri > soglia_m (1.200 m esatti sono dentro); a 18 minuti la
    soglia e' 18/15 di soglia_m (1.440 m)."""
    jc = [categorie.index(c) for c in conta]
    jnp = [categorie.index(c) for c in conta if c != PARCO]
    m = {"abitanti": 0, "toccati": 0, "senza2": 0, "per_categoria": {c: 0 for c in conta},
         "toccati_senza_parco": 0, "toccati_18": 0}
    for ab, metri in righe:
        m["abitanti"] += ab
        oltre = [j for j in jc if metri[j] > soglia_m]
        if oltre:
            m["toccati"] += ab
        if len(oltre) >= 2:
            m["senza2"] += ab
        for c, j in zip(conta, jc):
            if metri[j] > soglia_m:
                m["per_categoria"][c] += ab
        if any(metri[j] > soglia_m for j in jnp):
            m["toccati_senza_parco"] += ab
        if any(metri[j] * 15 > soglia_m * 18 for j in jc):
            m["toccati_18"] += ab
    return m


def ammessa(m, tipo):
    """Condizioni 1, 2, 4 e 5 della regola. (True, "") oppure (False, motivo del no):
    "tipo", "abitanti", "parco", "18"."""
    if tipo not in TIPI:
        return False, "tipo"
    if m["abitanti"] < ABITANTI_MIN:
        return False, "abitanti"
    if m["toccati_senza_parco"] < QUOTA_SENZA_PARCO * m["toccati"]:
        return False, "parco"
    if m["toccati_18"] < QUOTA_18 * m["toccati"]:
        return False, "18"
    return True, ""


def mancano(m):
    """Le categorie che toccano almeno il 40% dei toccati, dalla piu' pesante (a pari
    peso, nell'ordine delle categorie)."""
    pc = m["per_categoria"]
    ordine = sorted(pc, key=lambda c: -pc[c])
    return [c for c in ordine if pc[c] > 0 and pc[c] >= QUOTA_MANCA * m["toccati"]]


def centinaio(x):
    return int(math.floor(x / 100 + 0.5)) * 100


# ---------- nomi ----------

PARTICELLE = {"di", "de", "del", "della", "dello", "dei", "degli", "delle", "da", "dal", "dalla",
              "e", "a", "al", "alla", "ai", "in", "sul", "sulla", "tra", "fra"}
ELISIONI = {"d", "dell", "all", "nell", "sull", "dall", "de"}


def _parola(p, prima):
    if p.endswith("A'") and len(p) > 3:                 # CINECITTA' -> Cinecitta' accentata
        return p[0] + p[1:-2].lower() + "à"
    if "'" in p:
        testa, _, coda = p.partition("'")
        t = testa.lower()
        t = t if (t in ELISIONI and not prima) else t.capitalize()
        return t + "'" + (_parola(coda, False) if coda else "")
    w = p.lower()
    return w if (w in PARTICELLE and not prima) else w.capitalize()


def nome_leggibile(denominazione):
    """Dalla denominazione maiuscola del geojson al nome da mostrare: Castel di Leva."""
    parole = denominazione.split(" ")
    return " ".join(p if p == "-" else _parola(p, i == 0) for i, p in enumerate(parole))


# ---------- classifica ----------

def tabella(copertura, quartieri):
    """Le misure di tutte le aree: [{"codice", "nome", "tipo", "municipio", "misure"}]."""
    categorie, conta = copertura["categorie"], copertura["conta"]
    passo = 5 + len(categorie)
    celle = copertura["celle"]
    features = quartieri["features"]
    dove = assegna_aree(celle, copertura["esagono"], [f["geometry"] for f in features], passo)
    righe = [[] for _ in features]
    for n, k in enumerate(dove):
        if k is not None:
            i = n * passo
            righe[k].append((celle[i + 2], celle[i + 5:i + passo]))
    out = []
    for f, rr in zip(features, righe):
        p = f["properties"]
        out.append({"codice": p["codice"], "nome": nome_leggibile(p["denominazione"]),
                    "tipo": p["tipo"], "municipio": p["municipio"],
                    "misure": misure_area(rr, categorie, conta, copertura["soglia_m"])})
    return out


def _riga(a, persone, mancanti, nota):
    return {"codice": a["codice"], "nome": a["nome"], "municipio": a["municipio"],
            "persone": centinaio(persone), "mancano": mancanti, "nota": nota}


def liste(aree, giudizi):
    """Le tre liste della pagina dalle misure delle aree e dai giudizi."""
    escluse = set(giudizi.get("escluse", {}))
    note = giudizi.get("note", {})
    solo_media = giudizi.get("solo_media", {})
    confermate = set(giudizi.get("una_categoria_confermata", []))
    fuori = escluse | set(solo_media)
    ammesse = [a for a in aree if a["codice"] not in fuori and ammessa(a["misure"], a["tipo"])[0]]

    # condizione 3, la parte che si misura qui (parco V5b): almeno meta' dei residenti toccati
    ammesse = [a for a in ammesse if a["misure"]["toccati"] * 2 >= a["misure"]["abitanti"]]
    principale = sorted((a for a in ammesse if a["misure"]["senza2"] > 0),
                        key=lambda a: (-a["misure"]["senza2"], a["codice"]))[:N_PRINCIPALE]
    nella_principale = {a["codice"] for a in principale}
    seconda = []
    for a in sorted(ammesse, key=lambda a: (-a["misure"]["toccati"], a["codice"])):
        m = a["misure"]
        if a["codice"] in nella_principale:
            continue
        if len(mancano(m)) == 1 and a["codice"] not in confermate:
            continue
        seconda.append(a)

    media = [a for a in aree if a["codice"] in solo_media and a["codice"] not in escluse]
    media.sort(key=lambda a: (-a["misure"]["per_categoria"][MEDIA], a["codice"]))
    return {
        "principale": [_riga(a, a["misure"]["senza2"], mancano(a["misure"]), note.get(a["codice"], ""))
                       for a in principale],
        "seconda": [_riga(a, a["misure"]["toccati"], mancano(a["misure"]), note.get(a["codice"], ""))
                    for a in seconda],
        "solo_media": [_riga(a, a["misure"]["per_categoria"][MEDIA], [MEDIA], solo_media[a["codice"]])
                       for a in media],
    }


def classifica(copertura, quartieri, giudizi):
    out = {"versione": 1, "soglia_m": copertura["soglia_m"]}
    out.update(liste(tabella(copertura, quartieri), giudizi))
    return out


def main():
    leggi = lambda p: json.loads(p.read_text(encoding="utf-8"))
    out = classifica(leggi(COPERTURA), leggi(QUARTIERI), leggi(GIUDIZI))
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for sezione in ("principale", "seconda", "solo_media"):
        print(sezione + ":")
        for r in out[sezione]:
            print("  %-28s %-5s %6d  %s%s" % (r["nome"], r["municipio"], r["persone"],
                                             ", ".join(r["mancano"]),
                                             ("  (" + r["nota"] + ")") if r["nota"] else ""))


if __name__ == "__main__":
    main()
