"""Test della classifica dei 15 minuti: le condizioni 1, 2, 4 e 5 della regola, le misure
per area sugli esagoni, l'assegnazione dal baricentro, le liste dei giudizi e il file
scritto (nessuna area mai nominata, numeri al centinaio). Solo libreria standard."""

import json
import math
from pathlib import Path

import prepara_classifica_15_minuti as cl

BASE = Path(__file__).resolve().parent
CLASSIFICA = BASE / "data" / "copertura" / "classifica.json"
GIUDIZI = BASE / "data" / "copertura" / "classifica-giudizi.json"
QUARTIERI = BASE / "data" / "quartieri-2026.simplified.geojson"
COPERTURA = BASE / "data" / "copertura" / "copertura.json"

# Le aree che non si nominano mai in pubblico (vincoli globali della pagina dei 15 minuti).
MAI_NOMINATE = [
    "Collina Fleming", "Quarto Miglio", "La Storta", "Finocchio", "Vallerano",
    "Gregna Sant'Andrea", "Vigna Clara", "Ostia Antica", "Acilia Sud", "Casal Palocco",
    "Torrino Nord", "Borghesiana", "La Giustiniana", "Isola Farnese",
]

CONTA = ["nido", "infanzia", "primaria", "media", "farmacie", "parchi"]
CATEGORIE = ["nido", "infanzia", "primaria", "media", "farmacie", "salute", "parchi"]
ESAGONO = {"lato": 144.0, "lat0": 41.9, "lon0": 12.5,
           "kx": 111320 * math.cos(math.radians(41.9)), "ky": 110540.0}


def misure(abitanti, toccati, toccati_senza_parco=None, toccati_18=None, senza2=0):
    return {"abitanti": abitanti, "toccati": toccati, "senza2": senza2,
            "per_categoria": {c: 0 for c in CONTA},
            "toccati_senza_parco": toccati if toccati_senza_parco is None else toccati_senza_parco,
            "toccati_18": toccati if toccati_18 is None else toccati_18}


def leggi(p):
    return json.loads(p.read_text(encoding="utf-8"))


# ---------- la regola ----------

def test_regola_zona_funzionale_e_sotto_5000():
    assert cl.ammessa(misure(abitanti=9000, toccati=6000), "ZONA FUNZIONALE") == (False, "tipo")
    assert cl.ammessa(misure(abitanti=4900, toccati=4000), "QUARTIERE")[0] is False
    assert cl.ammessa(misure(abitanti=4900, toccati=4000), "QUARTIERE") == (False, "abitanti")
    assert cl.ammessa(misure(abitanti=5000, toccati=4000), "RIONE") == (True, "")


def test_regola_solo_parco():
    # 6.000 toccati, 1.000 senza il parco: dipende dal parco
    assert cl.ammessa(misure(abitanti=8000, toccati=6000, toccati_senza_parco=1000), "QUARTIERE") == (False, "parco")
    # al 30% dei toccati regge
    assert cl.ammessa(misure(abitanti=8000, toccati=6000, toccati_senza_parco=1800), "QUARTIERE") == (True, "")


def test_regola_18_minuti():
    assert cl.ammessa(misure(abitanti=8000, toccati=6000, toccati_18=2900), "QUARTIERE") == (False, "18")
    assert cl.ammessa(misure(abitanti=8000, toccati=6000, toccati_18=3000), "QUARTIERE") == (True, "")


# ---------- misure e assegnazione ----------

def riga(abitanti, metri):
    """Una cella: (abitanti, metri per categoria nell'ordine di CATEGORIE)."""
    return abitanti, metri


def test_misure_1200_esatti_e_18_minuti():
    righe = [
        riga(100, [1200, 1200, 1200, 1200, 1200, 4801, 1200]),   # tutto entro: la salute non conta
        riga(200, [1201, 300, 300, 300, 300, 300, 300]),          # solo il nido, appena oltre
        riga(300, [1500, 300, 300, 1441, 300, 300, 300]),         # nido e media, oltre i 18 minuti
        riga(400, [300, 300, 300, 300, 300, 300, 2000]),          # solo il parco
    ]
    m = cl.misure_area(righe, CATEGORIE, CONTA, 1200)
    assert m["abitanti"] == 1000
    assert m["toccati"] == 900
    assert m["senza2"] == 300
    assert m["per_categoria"] == {"nido": 500, "infanzia": 0, "primaria": 0, "media": 300,
                                  "farmacie": 0, "parchi": 400}
    assert m["toccati_senza_parco"] == 500
    assert m["toccati_18"] == 700        # 1.440 m esatti restano dentro i 18 minuti


def test_mancano_al_40_per_cento_in_ordine():
    m = misure(abitanti=10000, toccati=1000)
    m["per_categoria"].update({"nido": 400, "media": 900, "parchi": 399})
    assert cl.mancano(m) == ["media", "nido"]


def test_assegna_aree_dal_baricentro():
    def quadrato(x0, y0, lato):
        lon = lambda x: ESAGONO["lon0"] + x / ESAGONO["kx"]
        lat = lambda y: ESAGONO["lat0"] + y / ESAGONO["ky"]
        anello = [[lon(x0), lat(y0)], [lon(x0 + lato), lat(y0)], [lon(x0 + lato), lat(y0 + lato)],
                  [lon(x0), lat(y0 + lato)], [lon(x0), lat(y0)]]
        return {"type": "MultiPolygon", "coordinates": [[anello]]}
    # area 0 a ovest dell'origine, area 1 a est; l'esagono (0, 0) ha il centro sull'origine
    aree = [quadrato(-1000, -1000, 1000 - 1e-3), quadrato(0, -1000, 1000)]
    n = 5 + len(CATEGORIE)
    celle = ([0, 0, 10, -50, -50] + [0] * len(CATEGORIE)       # baricentro a ovest
             + [0, 0, 10, 50, -50] + [0] * len(CATEGORIE)      # stesso esagono, baricentro a est
             + [0, 20, 10, 0, 0] + [0] * len(CATEGORIE))       # fuori da tutte e due
    assert len(celle) == 3 * n
    assert cl.assegna_aree(celle, ESAGONO, aree, n) == [0, 1, None]


def test_nome_leggibile():
    assert cl.nome_leggibile("CASTEL DI LEVA") == "Castel di Leva"
    assert cl.nome_leggibile("GREGNA SANT'ANDREA") == "Gregna Sant'Andrea"
    assert cl.nome_leggibile("CORTINA D'AMPEZZO") == "Cortina d'Ampezzo"
    assert cl.nome_leggibile("TRE PINI - VILLAGGIO AZZURRO") == "Tre Pini - Villaggio Azzurro"
    assert cl.nome_leggibile("CINECITTA' EST") == "Cinecittà Est"


# ---------- le liste ----------

def area(codice, tipo="QUARTIERE", municipio="I", **kw):
    m = misure(**kw)
    return {"codice": codice, "nome": codice.title(), "tipo": tipo, "municipio": municipio, "misure": m}


def test_liste_dai_giudizi():
    aree = []
    for i in range(12):   # dodici aree ammesse, senza2 decrescente
        a = area("A%02d" % i, abitanti=8000, toccati=7000, senza2=6000 - 100 * i)
        a["misure"]["per_categoria"].update({"media": 7000, "nido": 5000})
        aree.append(a)
    escl = area("ESCL", abitanti=9000, toccati=9000, senza2=9000)
    escl["misure"]["per_categoria"]["media"] = 9000
    una = area("UNA", abitanti=7000, toccati=6950)
    una["misure"]["per_categoria"]["nido"] = 6950
    una_ok = area("UNAOK", abitanti=7000, toccati=6900)
    una_ok["misure"]["per_categoria"]["nido"] = 6900
    sotto = area("SOTTO", abitanti=8000, toccati=3900, senza2=9000)   # meno di meta': fuori da tutte e due
    sotto["misure"]["per_categoria"]["media"] = 3900
    media = area("MEDIA", abitanti=8000, toccati=7500, senza2=50)
    media["misure"]["per_categoria"]["media"] = 7449
    aree += [escl, una, una_ok, sotto, media]
    giudizi = {"escluse": {"ESCL": "smentita-sul-posto"}, "note": {"A00": "con cautela"},
               "solo_media": {"MEDIA": "solo per la media"}, "una_categoria_confermata": ["UNAOK"]}
    out = cl.liste(aree, giudizi)
    assert [r["codice"] for r in out["principale"]] == ["A%02d" % i for i in range(10)]
    assert out["principale"][0] == {"codice": "A00", "nome": "A00", "municipio": "I", "persone": 6000,
                                    "mancano": ["media", "nido"], "nota": "con cautela"}
    assert [r["codice"] for r in out["seconda"]] == ["A10", "A11", "UNAOK"]
    assert out["seconda"][0]["persone"] == 7000
    assert out["solo_media"] == [{"codice": "MEDIA", "nome": "Media", "municipio": "I", "persone": 7400,
                                  "mancano": ["media"], "nota": "solo per la media"}]


def test_arrotonda_al_centinaio():
    assert [cl.centinaio(x) for x in (0, 49, 50, 149, 150, 9849)] == [0, 0, 100, 100, 200, 9800]


# ---------- i file ----------

def test_giudizi_codici_e_motivi():
    g = leggi(GIUDIZI)
    codici = {f["properties"]["codice"] for f in leggi(QUARTIERI)["features"]}
    assert set(g) == {"escluse", "note", "solo_media", "una_categoria_confermata"}
    usati = set(g["escluse"]) | set(g["note"]) | set(g["solo_media"]) | set(g["una_categoria_confermata"])
    assert usati <= codici
    assert set(g["escluse"].values()) <= set(cl.MOTIVI)
    # ogni area mai nominata e' fra le escluse
    per_nome = {f["properties"]["denominazione"].lower(): f["properties"]["codice"]
                for f in leggi(QUARTIERI)["features"] if f["properties"]["tipo"] != "ZONA FUNZIONALE"}
    for n in MAI_NOMINATE:
        assert per_nome[n.lower()] in g["escluse"], n


def test_escluse_e_mai_nominate_non_escono():
    out = leggi(CLASSIFICA)
    nomi = {r["nome"].lower() for s in ("principale", "seconda", "solo_media") for r in out[s]}
    assert not nomi & {n.lower() for n in MAI_NOMINATE}     # la lista dei Global Constraints
    codici = {r["codice"] for s in ("principale", "seconda", "solo_media") for r in out[s]}
    assert not codici & set(leggi(GIUDIZI)["escluse"])


def test_numeri_al_centinaio_e_mai_100():
    out = leggi(CLASSIFICA)
    assert out["versione"] == 1 and out["soglia_m"] == 1200
    assert all(r["persone"] % 100 == 0 for s in out.values() if isinstance(s, list) for r in s)
    assert len(out["principale"]) <= 10
    assert "100%" not in CLASSIFICA.read_text(encoding="utf-8")
    for s in ("principale", "seconda", "solo_media"):
        for r in out[s]:
            assert set(r) == {"codice", "nome", "municipio", "persone", "mancano", "nota"}
            assert r["mancano"] and set(r["mancano"]) <= set(CONTA)


def test_classifica_riproducibile():
    """Il file scritto e' quello che lo script ricava oggi da copertura e giudizi."""
    if not COPERTURA.exists():
        import pytest
        pytest.skip("copertura.json assente")
    out = cl.classifica(leggi(COPERTURA), leggi(QUARTIERI), leggi(GIUDIZI))
    assert out == leggi(CLASSIFICA)
