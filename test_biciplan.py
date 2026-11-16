"""Test dei dati della lente Ciclabili (prepara_biciplan.py)."""

import json
from pathlib import Path

import pytest

import prepara_biciplan as bp
from importa_servizi import bbox_di

BASE = Path(__file__).resolve().parent
BICIPLAN = BASE / "data" / "ciclabili" / "biciplan.json"
LAT0, LON0 = 41.9, 12.5
M_LAT = 1 / 110540  # gradi per metro


def retta(lunghezza_m, spostamento_m=0.0):
    """Linea nord-sud di lunghezza_m, spostata a est di spostamento_m."""
    lon = LON0 + spostamento_m / (111320 * 0.7455)
    return [(LAT0, lon), (LAT0 + lunghezza_m * M_LAT, lon)]


def test_gruppi():
    assert bp.gruppo(0) == 0
    assert all(bp.gruppo(c) == 1 for c in range(1, 6))
    assert bp.gruppo(6) == bp.gruppo(7) == 2


def test_nomi():
    assert bp.pulisci_nome("-") == ""
    assert bp.pulisci_nome(None) == ""
    assert bp.pulisci_nome("Bocca della Verit?") == "Bocca della Verità"
    assert bp.pulisci_nome("  Via Arenula ") == "Via Arenula"
    assert bp.pulisci_nome("Via dell'Amba <Aradam>") == "Via dell'Amba <Aradam>"


def test_lotto():
    assert bp.lotto_grab("LOTTO 4 (Dicembre 2023)") == 4
    assert bp.lotto_grab("-") == 0


def test_km():
    assert bp.km_linee([[(41.9, 12.5), (41.91, 12.5)]]) == pytest.approx(1.112, abs=0.005)


def test_regola_2():
    osm = bp.indice_osm([retta(500)])
    assert bp.copertura_osm([retta(500, 5)], osm) >= 0.95
    assert bp.copertura_osm([retta(500, 60)], osm) == 0
    meta = bp.copertura_osm([retta(1000)], osm)
    assert meta == pytest.approx(0.5, abs=0.05)


def test_promozione():
    assert not bp.promossa(1, 1.0) and not bp.promossa(2, 1.0) and not bp.promossa(0, 1.0)
    assert bp.promossa(3, 0.81) and bp.promossa(7, 1.0)
    assert not bp.promossa(3, 0.79)
    assert not bp.promossa(3, 0.95, 620) and bp.promossa(3, 0.95, 1)


def test_municipi():
    quadrato = {"type": "Polygon", "coordinates": [[[12.4, 41.8], [12.6, 41.8], [12.6, 42.0],
                                                    [12.4, 42.0], [12.4, 41.8]]]}
    poligoni = [{"bbox": bbox_di(quadrato), "geometry": quadrato, "props": {"municipio": "II"}}]
    assert bp.municipi_di([retta(300)], poligoni) == [2]


def test_anni():
    assert bp.anno_timeline(0) == 2016
    assert bp.anno_timeline(2030) is None
    assert bp.anno_timeline(2021) == 2021


def test_stima_vuota_senza_approvazione():
    voci = [{"data": "2025-04-16", "km": 0.4}, {"data": "2026-10-26", "km": 2.7}]
    assert bp.serie_stima(bp.ISTAT, {"approvato": False, "voci": voci}) == []
    assert bp.serie_stima(bp.ISTAT, {"approvato": True, "voci": voci}) == [
        [2025, 328.5], [2026, 331.2]]


def test_pista_osm():
    assert bp.pista_osm({"highway": "cycleway"})
    assert bp.pista_osm({"highway": "footway", "bicycle": "designated"})
    assert bp.pista_osm({"highway": "secondary", "cycleway:right": "track"})
    assert not bp.pista_osm({"highway": "footway"})
    assert not bp.pista_osm({"highway": "secondary", "cycleway": "lane"})
    assert not bp.pista_osm({"highway": "cycleway", "construction": "yes"})
    assert not bp.pista_osm({"highway": "cycleway", "bicycle": "no"})
    assert not bp.pista_osm({"highway": "cycleway", "access": "private"})
    assert bp.pista_osm({"highway": "cycleway", "access": "private", "bicycle": "designated"})


def test_piste_nuove():
    prima = [retta(1000)]
    gia = [retta(300, 500)]          # gia' nello strato RSM
    nuova = retta(400, 1000)        # lontana da tutto: nuova
    corta = retta(50, 2000)         # nuova ma sotto gli 80 m: rumore
    ridisegnata = retta(1000, 5)    # la stessa pista spostata di 5 m: non e' nuova
    dopo = [ridisegnata, nuova, corta, retta(300, 503)]
    out = bp.piste_nuove(prima, dopo, gia, lambda lat, lon: True)
    assert len(out) == 1
    assert 0.38 <= bp.km_linee(out) <= 0.41
    # fuori da Roma non conta
    assert bp.piste_nuove(prima, dopo, gia, lambda lat, lon: False) == []


def test_piste_nuove_pezzo_in_mezzo():
    # una pista allungata: solo il pezzo nuovo, non tutta la linea
    prima = [retta(500)]
    dopo = [retta(900)]
    out = bp.piste_nuove(prima, dopo, [], lambda lat, lon: True)
    assert len(out) == 1
    assert 0.36 <= bp.km_linee(out) <= 0.4


def test_voci_osm(tmp_path):
    def istantanea(data, linee):
        el = [{"type": "way", "tags": {"highway": "cycleway"}, "geometry": [{"lat": a, "lon": b} for a, b in l]}
              for l in linee]
        (tmp_path / ("piste-%s.json" % data)).write_text(json.dumps({"elements": el}))
    istantanea("2023-01-01", [retta(1000)])
    istantanea("2024-01-01", [retta(1000), retta(400, 1000)])
    istantanea("2025-01-01", [retta(1000), retta(400, 1000)])
    istantanea("2026-01-01", [retta(1000), retta(400, 1000), retta(200, 3000)])
    voci = bp.voci_osm(tmp_path, [], lambda lat, lon: True)
    assert [v["y"] for v in voci] == [2023, 2024, 2025]
    assert all(v["osm"] == 1 and v["n"] == v["da"] == v["a"] == "" for v in voci)
    per = {v["y"]: v for v in voci}
    # 2023: la pista da 400 m; km presenti a fine anno = istantanea del 1 gennaio 2024 (1,4 km)
    assert 38 <= per[2023]["k"] <= 41 and per[2023]["c"] and 138 <= per[2023]["km_osm"] <= 141
    # un anno senza piste nuove ha comunque la sua voce: il passo c'e' e la riga dice i km
    assert per[2024]["k"] == 0 and per[2024]["c"] == [] and 138 <= per[2024]["km_osm"] <= 141
    assert 18 <= per[2025]["k"] <= 21 and 158 <= per[2025]["km_osm"] <= 161
    # manca un'istantanea: nessuna voce (i passi si fermano al 2022)
    (tmp_path / "piste-2026-01-01.json").unlink()
    assert bp.voci_osm(tmp_path, [], lambda lat, lon: True) == []


@pytest.fixture(scope="module")
def reale():
    if not BICIPLAN.exists():
        pytest.skip("biciplan.json non generato")
    return json.loads(BICIPLAN.read_text(encoding="utf-8"))


def test_file_reale(reale):
    t = reale["t"]
    assert len(t) == 1847
    assert 350 <= sum(x["k"] for x in t if x["s"] == 0) / 100 <= 360
    assert 45 <= sum(x["k"] for x in t if x["l"]) / 100 <= 55
    for x in t:
        for flat in x["c"]:
            assert len(flat) % 2 == 0 and len(bp.decomprimi(flat)) >= 2
    assert reale["stati"][0] == "ESISTENTE"
    assert "Biciplan di Roma Servizi per la Mobilità, stato a febbraio 2025" in reale["fonte"]
    assert reale["data_biciplan"] == "2025-02-27"
    assert reale["istat"][0] == [2008, 230.0] and reale["istat"][-1] == [2024, 328.1]
    assert all(y["y"] in (2016, 2018, 2019, 2020, 2021, 2022) for y in reale["a"] if not y.get("osm"))
    # i nomi veri si conservano come sono (apostrofi, accenti): l'escape e' dello schermo
    nomi = {x["n"] for x in t}
    assert "Viale Appio Claudio (Via Lemonia - Viale Anicio Gallo)" in nomi
    assert any("'" in n for n in nomi) and any("à" in n for n in nomi)
    assert not any("?" in n for n in nomi)


def test_anni_osm(reale):
    osm = [a for a in reale["a"] if a.get("osm")]
    assert [a["y"] for a in osm] == [2023, 2024, 2025]
    # km presenti in OSM a fine anno, dentro Roma: vicini a ohsome (231,6; 251,6; 264,0)
    for a, atteso in zip(osm, (231.6, 251.6, 264.0)):
        assert abs(a["km_osm"] / 100 - atteso) <= 3
        assert a["k"] > 0 and a["n"] == "" and a["c"]


def test_dimensione(reale):
    assert BICIPLAN.stat().st_size < 400000


def test_km_osm_presenti(reale):
    osm = reale["osm_km"]
    assert osm["pista"] > 0 and osm["corsia"] > 0
    assert 300 <= (osm["pista"] + osm["corsia"]) / 100 <= 350


# Elenco approvato il 2026-11-08: le barre di stima del file sono quelle che darebbe lo script.
def test_stima_approvata_e_coerente():
    voci = json.loads((BASE / "data" / "ciclabili" / "inaugurazioni.json").read_text())
    reale = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text())
    assert voci["approvato"] is True and len(voci["voci"]) == 3
    assert reale["stima"] == bp.serie_stima(reale["istat"], voci)
    assert [a for a, _ in reale["stima"]] == [2025, 2026]
