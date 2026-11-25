"""Test delle ferrovie della lente Trasporti (prepara_ferrovie.py), senza pbf e senza pyosmium."""

import json
import math
from pathlib import Path

import pytest

import prepara_ferrovie as pf
from prepara_biciplan import decomprimi

BASE = Path(__file__).resolve().parent
LAT0, LON0 = 41.9, 12.5
M_LAT = 1 / 110540                               # gradi di latitudine per metro
M_LON = 1 / (111320 * math.cos(math.radians(LAT0)))  # gradi di longitudine per metro


def punto(nord_m, est_m):
    return (LAT0 + nord_m * M_LAT, LON0 + est_m * M_LON)


def quadrato(ovest_m, sud_m, lato_m):
    """Feature GeoJSON quadrata (coordinate lon, lat) in metri dal punto di origine."""
    a = [punto(sud_m, ovest_m), punto(sud_m, ovest_m + lato_m), punto(sud_m + lato_m, ovest_m + lato_m),
         punto(sud_m + lato_m, ovest_m), punto(sud_m, ovest_m)]
    return {"type": "Feature", "properties": {},
            "geometry": {"type": "Polygon", "coordinates": [[[lon, lat] for lat, lon in a]]}}


def confine(*quadrati):
    return pf.confine_da_geojson({"type": "FeatureCollection", "features": list(quadrati)})


# Due "municipi" di 1 km affiancati, con una fessura di 10 m fra i due.
DUE = confine(quadrato(0, 0, 1000), quadrato(1010, 0, 1000))


def retta(da, a, passo_m=50):
    """Polilinea da (nord, est) ad (nord, est), in metri, un punto ogni passo_m."""
    n = max(1, int(math.hypot(a[0] - da[0], a[1] - da[1]) // passo_m))
    return [punto(da[0] + (a[0] - da[0]) * i / n, da[1] + (a[1] - da[1]) * i / n) for i in range(n + 1)]


# Le lunghezze di metri() (sfera di 6371 km) e le coordinate di punto() differiscono di
# qualche millesimo: i confronti di lunghezza sono relativi.

# --- confine ---------------------------------------------------------------------------------

def test_confine_chiude_le_fessure_fra_municipi():
    assert DUE(*punto(500, 500))
    assert DUE(*punto(500, 1505))
    assert DUE(*punto(500, 1005))           # nella fessura: vicino a due municipi
    assert not DUE(*punto(500, 2050))       # 50 m fuori dal bordo esterno: un solo municipio vicino
    assert not DUE(*punto(1200, 500))
    assert not DUE(*punto(0, 50000))


# --- taglio al confine ---------------------------------------------------------------------

def test_taglia_al_bordo():
    linea = retta((500, -500), (500, 2500))  # attraversa tutto, da ovest a est
    pezzi = pf.taglia(linea, DUE)
    assert len(pezzi) == 1                   # la fessura non spezza
    pz = pezzi[0]
    assert all(DUE(*p) for p in pz)
    # i due estremi stanno sul bordo (entro un metro)
    assert abs((pz[0][1] - LON0) / M_LON - 0) < 1
    assert abs((pz[-1][1] - LON0) / M_LON - 2010) < 1
    assert pf.lunghezza_m(pz) == pytest.approx(2010, rel=0.005)


def test_taglia_esce_e_rientra():
    solo = confine(quadrato(0, 0, 1000), quadrato(2000, 0, 1000))  # due isole lontane
    pezzi = pf.taglia(retta((500, -500), (500, 3500)), solo)
    assert len(pezzi) == 2
    assert [pf.lunghezza_m(p) for p in pezzi] == pytest.approx([1000, 1000], rel=0.005)


def test_taglia_fuori_e_corta():
    assert pf.taglia(retta((5000, 5000), (6000, 5000)), DUE) == []
    assert pf.taglia([punto(500, 500)], DUE) == []


# --- unione dei pezzi ----------------------------------------------------------------------

def test_unisci_attacca_i_pezzi_che_si_toccano():
    a = retta((0, 0), (0, 500))
    b = retta((0, 500), (0, 1000))
    catene = pf.unisci([b, a])
    assert len(catene) == 1
    assert pf.lunghezza_m(catene[0]) == pytest.approx(1000, rel=0.005)


def test_unisci_andata_e_ritorno_sulla_stessa_via_contano_una_volta():
    andata = retta((0, 0), (0, 1000))
    catene = pf.unisci([andata, list(reversed(andata)), andata[3:8]])
    assert len(catene) == 1
    assert pf.lunghezza_m(catene[0]) == pytest.approx(1000, rel=0.005)


def test_unisci_si_spezza_al_bivio():
    tronco = retta((0, 0), (0, 1000))
    ramo1 = retta((0, 1000), (500, 1500))
    ramo2 = retta((0, 1000), (-500, 1500))
    catene = pf.unisci([tronco, ramo1, ramo2])
    assert len(catene) == 3
    assert sum(map(pf.lunghezza_m, catene)) == pytest.approx(1000 + 2 * 707, rel=0.005)


def test_unisci_anello():
    anello = retta((0, 0), (0, 500)) + retta((0, 500), (500, 500))[1:] + retta((500, 500), (0, 0))[1:]
    catene = pf.unisci([anello])
    assert len(catene) == 1 and pf.lunghezza_m(catene[0]) == pytest.approx(500 + 500 + 707, rel=0.005)


# --- binari paralleli e ricucitura ---------------------------------------------------------

def test_doppio_binario_diventa_uno():
    pari = retta((0, 0), (0, 2000), 20)
    dispari = retta((4, 0), (4, 2000), 20)      # l'altro binario, 4 m piu' a nord
    tenute = pf.togli_paralleli([pari, dispari])
    assert len(tenute) == 1


def test_binario_che_si_allontana_resta_attaccato():
    tronco = retta((0, 0), (0, 3000), 20)
    # l'altro binario corre a 4 m, poi se ne va a 150 m per 1 km (una stazione larga, un
    # ramo), poi torna: resta solo il tratto lontano, attaccato al tronco
    altro = retta((4, 0), (4, 1000), 20) + retta((150, 1100), (150, 1900), 20) + retta((4, 2000), (4, 3000), 20)
    tenute = pf.togli_paralleli([tronco, altro])
    assert len(tenute) == 2
    ramo = tenute[1]
    indice = pf._Indice()
    indice.aggiungi(tronco)
    assert indice.distanza(ramo[0], 100) <= 7 and indice.distanza(ramo[-1], 100) <= 7
    assert 900 <= pf.lunghezza_m(ramo) <= 1300


def test_ricuci_chiude_un_buco_corto_e_non_uno_lungo():
    a = retta((0, 0), (0, 1000))
    b = retta((0, 1030), (0, 2000))             # 30 m di buco
    c = retta((0, 2300), (0, 3000))             # 300 m: resta
    ricuciti = pf.ricuci([a, b, c])
    assert ricuciti[0][-1] == pytest.approx(b[0], abs=1e-6)
    assert len(pf.unisci(ricuciti)) == 2


def test_tracciato_andata_e_ritorno_su_due_binari_tagliati_al_confine():
    # andata sul binario sud, ritorno (al contrario) sul binario nord a 4 m, da fuori a dentro
    andata = retta((500, -300), (500, 1500), 20)
    ritorno = list(reversed(retta((504, -300), (504, 1500), 20)))
    pezzi, km = pf.tracciato([andata, ritorno], DUE)
    assert len(pezzi) == 1
    assert km == pytest.approx(1.5, abs=0.01)
    assert all(DUE(*p) for p in pezzi[0])
    assert len(pezzi[0]) == 2                   # una retta: Douglas-Peucker tiene i due estremi


# --- colori, id, chiavi --------------------------------------------------------------------

def test_colore_linea():
    assert pf.colore_linea([], ["#007663", None, "#007663"]) == ("007663", "osm")
    assert pf.colore_linea(["#CA0A23"], [None, None]) == ("CA0A23", "osm")
    assert pf.colore_linea(["#fff"], []) == ("FFFFFF", "osm")
    assert pf.colore_linea(["#7e7bb4", "#55b036"], ["#55b036"], "7E7BB4") == ("7E7BB4", "scelto")
    assert pf.colore_linea([], ["red"], "112233") == ("112233", "scelto")
    assert pf.colore_linea([], []) == (pf.COLORE_DI_RIPIEGO, "scelto")


def test_ids_stazioni_stabili_e_unici():
    stazioni = [
        {"nome": "Roma Tiburtina", "lat": 41.9, "lon": 12.53, "linee": ["fer-fl1"]},
        {"nome": "La Giustiniana", "lat": 42.0, "lon": 12.48, "linee": ["fer-roma-viterbo"]},
        {"nome": "La Giustiniana", "lat": 41.98, "lon": 12.40, "linee": ["fer-fl3"]},
        {"nome": "Val d'Ala", "lat": 41.94, "lon": 12.51, "linee": ["fer-fl2"]},
        {"nome": "Città", "lat": 41.9, "lon": 12.6, "linee": ["fer-fl2"]},
    ]
    sigle = {"fer-fl1": "FL1", "fer-fl2": "FL2", "fer-fl3": "FL3", "fer-roma-viterbo": "Roma-Viterbo"}
    pf.ids_stazioni(stazioni, sigle)
    assert [s["id"] for s in stazioni] == [
        "fer-roma-tiburtina", "fer-la-giustiniana-roma-viterbo", "fer-la-giustiniana-fl3",
        "fer-val-d-ala", "fer-citta"]


def test_stato_di_linee_e_stazioni():
    assert pf.stato_linea("Roma-Giardinetti", True) == ("sospesa", pf.LINEE_SOSPESE["Roma-Giardinetti"][0])
    assert pf.stato_linea("FL1", True) == ("chiusa", pf.NOTA_DISMESSA_OSM)
    assert pf.stato_linea("FL1", False) == ("attiva", "")
    non_attive = {"fer-roma-giardinetti": ("sospesa", "lavori")}
    assert pf.stato_stazione("", ["fer-roma-giardinetti"], non_attive) == ("sospesa", "lavori")
    assert pf.stato_stazione("", ["fer-fl1", "fer-roma-giardinetti"], non_attive) == ("attiva", "")
    assert pf.stato_stazione("raddoppio", ["fer-roma-viterbo"], non_attive) == ("chiusa", "raddoppio")


def test_chiave_dismessa():
    assert pf.chiave_dismessa({"type": "disused:route", "ref": "RMG", "network": "ATAC"}) == "Roma-Giardinetti"
    assert pf.chiave_dismessa({"type": "route_master", "ref": "RMG", "operator": "ATAC"}) == "Roma-Giardinetti"
    assert pf.chiave_dismessa({"type": "disused:route", "ref": "RMG", "network": "Altro"}) is None
    assert pf.chiave_dismessa({"type": "disused:route", "ref": "FL1", "network": "ATAC"}) is None


def test_tabelle_coerenti():
    chiavi = [k for k, *_ in pf.LINEE]
    assert set(pf.ORARI) == set(chiavi)
    assert all(len(v) == 2 and all(u == "" or u.startswith("https://") for u in v) for v in pf.ORARI.values())
    ids = [r[1] for r in pf.LINEE]
    assert len(set(ids)) == len(ids) and all(pf.ID_SICURO.fullmatch(i) for i in ids)
    assert all(r[4] < r[5] for r in pf.LINEE)
    assert set(pf.ORARI_DA) == {"Metromare", "Roma-Viterbo"}
    assert set(pf.COLORI_SCELTI) <= set(chiavi) and set(pf.LINEE_SOSPESE) <= set(chiavi)
    assert all(nota and fonte.startswith("https://") for nota, fonte in pf.LINEE_SOSPESE.values())


# --- forma del file ------------------------------------------------------------------------

def file_finto():
    linea = {"id": "fer-fl8", "t": "treno", "sigla": "FL8", "nome": "Roma Termini - Nettuno",
             "gestore": "Trenitalia", "colore": "6CBF68", "colore_fonte": "osm", "stato": "attiva",
             "nota": "", "orario": "https://www.trenitalia.com/it/regionale/lazio.html",
             "orario_pdf": "", "km": 1.5,
             "pezzi": [retta((500, 0), (500, 1500))]}
    stazione = {"id": "fer-torricola", "nome": "Torricola", "lat": punto(500, 700)[0],
                "lon": punto(500, 700)[1], "linee": ["fer-fl8"], "stato": "attiva", "nota": ""}
    return pf.componi("2026-11-02", [linea], [stazione])


def test_componi_forma():
    d = file_finto()
    assert list(d) == ["v", "estratto", "fonte", "confine", "linee", "stazioni"]
    assert d["v"] == pf.VERSIONE and d["estratto"] == "2026-11-02"
    l = d["linee"][0]
    assert tuple(l) == pf.CAMPI_LINEA
    giu = decomprimi(l["g"][0])
    assert giu[0] == pytest.approx(punto(500, 0), abs=1e-5)
    assert giu[-1] == pytest.approx(punto(500, 1500), abs=1e-5)
    assert pf.verifica(d, DUE, {"fer-fl8": (1, 2)}, 1000) == []


def test_verifica_trova_gli_errori():
    d = file_finto()
    assert any("fuori da" in e for e in pf.verifica(d, DUE, {"fer-fl8": (5, 9)}, 1000))
    assert any("2 MB" in e for e in pf.verifica(d, DUE, {}, 3_000_000))
    d["stazioni"][0]["lon"] += 0.05                      # fuori dal confine
    assert any("fuori dal confine" in e for e in pf.verifica(d, DUE, {}, 1000))
    d = file_finto()
    d["stazioni"][0]["linee"] = ["fer-fl9"]
    err = pf.verifica(d, DUE, {}, 1000)
    assert any("nessuna stazione" in e for e in err) and any("linee" in e for e in err)
    d = file_finto()
    d["linee"][0]["stato"] = "chiusa"                    # chiusa senza nota
    assert any("stato" in e for e in pf.verifica(d, DUE, {}, 1000))
    d = file_finto()
    d["linee"][0]["g"] = []
    assert any("tracciato vuoto" in e for e in pf.verifica(d, DUE, {}, 1000))
    d = file_finto()
    d["linee"][0]["stato"], d["linee"][0]["nota"] = "sospesa", "lavori"
    assert pf.verifica(d, DUE, {}, 1000) == []
    d["linee"][0]["orario"] = "http://esempio.it"
    assert any("https" in e for e in pf.verifica(d, DUE, {}, 1000))
    d = file_finto()
    campi = list(d["linee"][0].items())
    d["linee"][0] = dict(campi[:11] + [("orari_da", "")] + campi[11:])   # campo facoltativo
    assert pf.verifica(d, DUE, {}, 1000) == []
    d["linee"][0] = dict(campi + [("orari_da", "")])                      # fuori posto
    assert any("campi" in e for e in pf.verifica(d, DUE, {}, 1000))
    d = file_finto()
    d["linee"][0]["orario"] = "http://esempio.it"
    assert any("https" in e for e in pf.verifica(d, DUE, {}, 1000))


def test_file_vero_se_presente():
    if not pf.OUT_PATH.exists():
        pytest.skip("data/tpl/ferrovie.json non ancora generato")
    testo = pf.OUT_PATH.read_text(encoding="utf-8")
    d = json.loads(testo)
    dentro = pf.confine_da_geojson(json.loads(pf.MUNICIPI_PATH.read_text(encoding="utf-8")))
    intervalli = {r[1]: (r[4], r[5]) for r in pf.LINEE}
    assert pf.verifica(d, dentro, intervalli, len(testo.encode("utf-8"))) == []
    assert {l["id"] for l in d["linee"] if "orari_da" in l} <= {"fer-metromare", "fer-roma-viterbo"}
    ids = [l["id"] for l in d["linee"]]
    assert ids == [r[1] for r in pf.LINEE if r[1] in ids]   # nell'ordine di LINEE
