"""Test dell'indice dei trasporti per area (prepara_indice_trasporti.py) su dati finti: le soglie
al limite (399 e 401 m, 5,9 e 6 passaggi, stazione entro 800 m), le stazioni per verso,
l'assegnazione di esagoni e fermate alle aree, le corse distinte, l'area senza abitanti, la
classifica con le parita', i tipi di linea sconosciuti, le verifiche bloccanti e la parita' con
prepara_gtfs. Solo libreria standard piu' pytest."""

import json
import math
import random
from pathlib import Path

import pytest

import prepara_classifica_15_minuti as cl
import prepara_indice_trasporti as it

BASE = Path(__file__).resolve().parent
INDICE = BASE / "data" / "tpl" / "indice.json"

GIORNO, RIF = "2026-11-10", "2026-11-11"
ESAGONO = {"lato": 144.0, "lat0": 41.9, "lon0": 12.5,
           "kx": 111320 * math.cos(math.radians(41.9)), "ky": 110540.0}
MASCHERA = {"metro": 1, "tram": 2, "bus": 4, "cotral": 16, "treno": 32}


def a_nord(lat, lon, metri):
    """Punto a `metri` esatti a nord (stessa longitudine: la distanza e' solo in latitudine)."""
    return lat + metri / 110540, lon


def quadrato(lat, lon, d):
    return {"type": "MultiPolygon", "coordinates": [[[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                                      [lon - d, lat + d], [lon - d, lat - d]]]]}


class Mondo:
    """Un mondo finto: esagoni, aree quadrate, fermate e linee con corse nella fascia 7-10."""

    def __init__(self):
        self.celle, self.aree, self.linee, self.punti, self.files = [], [], [], {}, {}
        self.ferrovie = None

    def esagono(self, q, ab):
        self.celle += [q, 0, ab, 0, 0, 0]
        return cl.baricentro(q, 0, 0, 0, ESAGONO)

    def area(self, codice, lat, lon, tipo="QUARTIERE", d=0.01, nome="AREA DI PROVA"):
        self.aree.append({"type": "Feature", "geometry": quadrato(lat, lon, d),
                          "properties": {"codice": codice, "denominazione": nome, "tipo": tipo, "municipio": "I"}})

    def punto(self, sid, lat, lon):
        self.punti[sid] = (round(lat * 1e5), round(lon * 1e5))

    def linea(self, lid, tipo, fermate, corse, versi=(0,)):
        """Una linea che parte da fermate[0], tocca le altre e finisce a un capolinea lontano;
        `corse` corse alle 7:00, 7:05, ... ripartite fra i versi."""
        fine = "FINE-" + lid
        self.punto(fine, 43.0, 12.5)
        seq = list(fermate) + [fine]
        m = [10 * i for i in range(len(seq) - 1)] + [100000]
        p = [{"d": d, "h": "x", "f": seq, "m": m, "tp": [0, len(seq) - 1], "g": []} for d in versi]
        blocco = [[n % len(versi), 420 + (5 * n) % 170, 5] for n in range(corse)]
        self.files[lid] = {"v": 2, "id": lid, "rif": RIF, "p": p, "b": [blocco], "bd": {GIORNO: 0}}
        self.linee.append({"id": lid, "t": tipo, "s": [], "n": lid, "a": "", "fo": "roma", "c": "",
                           "k": {GIORNO: corse} if corse else {}})

    def dati(self):
        linee = {"v": 2, "rif": RIF, "date": [GIORNO], "l": self.linee}
        passaggi, indici = {}, {}
        for i, l in enumerate(self.linee):
            f = self.files[l["id"]]
            for riga in f["b"][0]:
                p = f["p"][riga[0]]
                orari = it.ricostruisci_orari(p["m"], p["tp"], riga[1], riga[2:])
                ultima = len(p["f"]) if p.get("ap", [0, 0])[1] else len(p["f"]) - 1   # FORMATO.md, "ap"
                for k in range(ultima):
                    if 420 <= it.minuti(orari[k]) < 600:
                        passaggi[p["f"][k]] = passaggi.get(p["f"][k], 0) + 1
            for pp in f["p"]:
                for sid in pp["f"]:
                    indici.setdefault(sid, set()).add(i)
        fermate = []
        for sid in sorted(self.punti):
            li = sorted(indici.get(sid, ()))
            maschera = 0
            for i in li:
                maschera |= MASCHERA.get(self.linee[i]["t"], 64)
            fermate.append([sid, sid, self.punti[sid][0], self.punti[sid][1], li, maschera,
                            [it.per_ora(passaggi.get(sid, 0), 3), 0, 0, 0]])
        manifest = {"v": 2, "generato": "2026-11-11T00:00:00+01:00", "rif": RIF, "date": [GIORNO],
                    "frequenze": {"giorno": GIORNO, "ripiego": False, "fasce": [[7, 10], [10, 16], [16, 20], [20, 24]]},
                    "feed": {"roma": {"fonte": "prova", "licenza": "prova", "data": GIORNO, "date": {GIORNO: "ok"}}}}
        copertura = {"categorie": ["x"], "esagono": ESAGONO, "celle": self.celle,
                     "riepilogo": {"abitanti": sum(self.celle[2::6])}, "attribuzione": "prova"}
        quartieri = {"type": "FeatureCollection", "features": self.aree}
        return (manifest, linee, {"v": 2, "rif": RIF, "f": fermate}, self.ferrovie, self.files.__getitem__,
                copertura, quartieri)

    def calcola(self, **kw):
        d = self.dati()
        indice, interno = it.calcola(*d, log=lambda *a: None, **kw)
        it.verifica_coerenza(indice, interno, d[2])
        return indice, interno


def un_esagono_con(tipo, metri, corse, versi=(0,), ab=1000):
    m = Mondo()
    lat, lon = m.esagono(0, ab)
    m.area("Q.1", lat, lon)
    m.punto("S", *a_nord(lat, lon, metri))
    m.linea("L", tipo, ["S"], corse, versi)
    return m


# ---------- soglie ----------

@pytest.mark.parametrize("metri,servito", [(399, True), (401, False)])
def test_raggio_superficie_al_limite(metri, servito):
    # le coordinate dei dati sono al centomillesimo di grado (circa 1 m): il limite esatto si
    # prova sotto, sulla regola
    indice, _ = un_esagono_con("bus", metri, 18).calcola()
    assert indice["aree"]["Q.1"]["serviti"] == (1000 if servito else 0)


def test_entro_comprende_il_limite():
    assert it.servito({6: (400.0, None)}, 6, 400, 800)
    assert not it.servito({6: (400.01, None)}, 6, 400, 800)
    assert it.servito({6: (None, 800.0)}, 6, 400, 800)
    assert not it.servito({6: (None, None)}, 6, 400, 800)


def test_passaggi_al_limite():
    assert not it.abbastanza(5.9, 6)
    assert it.abbastanza(6, 6)
    assert it.abbastanza(18 / 3, 6)
    assert not it.abbastanza(17 / 3, 6)
    # 17 corse in tre ore sono 5,7 all'ora: non basta; 18 sono 6: basta
    assert un_esagono_con("bus", 100, 17).calcola()[0]["roma"]["serviti"] == 0
    assert un_esagono_con("bus", 100, 18).calcola()[0]["roma"]["serviti"] == 1000


@pytest.mark.parametrize("tipo,metri,servito", [
    ("metro", 799, True), ("metro", 801, False), ("treno", 799, True),
    ("bus", 799, False), ("tram", 450, False), ("cotral", 399, True)])
def test_stazione_entro_800_m(tipo, metri, servito):
    indice, _ = un_esagono_con(tipo, metri, 18).calcola()
    assert indice["roma"]["serviti"] == (1000 if servito else 0)


def test_stazione_per_verso():
    # 9 corse per verso: 6 all'ora sommate, 3 per verso. Per verso non basta; sommate si'
    indice, _ = un_esagono_con("treno", 500, 18, versi=(0, 1)).calcola()
    assert indice["roma"]["serviti"] == 0
    assert indice["roma"]["quota_stazioni_altra_regola"] == 1.0
    c = {("ferro", 0): 9, ("ferro", 1): 9}
    assert it.valore_ferro(c, per_verso=True) == 9
    assert it.valore_ferro(c, per_verso=False) == 18
    # la superficie somma sempre i versi della palina
    assert un_esagono_con("bus", 300, 18, versi=(0, 1)).calcola()[0]["roma"]["serviti"] == 1000


def test_banchina_con_due_linee_nello_stesso_verso():
    # come MEB e MEB1 sul tronco: 9 + 9 corse nello stesso verso fanno 6 all'ora
    m = Mondo()
    lat, lon = m.esagono(0, 500)
    m.area("Q.1", lat, lon)
    m.punto("S", *a_nord(lat, lon, 700))
    m.linea("B", "metro", ["S"], 9)
    m.linea("B1", "metro", ["S"], 9)
    assert m.calcola()[0]["roma"]["serviti"] == 500


# ---------- assegnazione ----------

def test_assegnazione_esagoni_e_fermate():
    m = Mondo()
    lat1, lon1 = m.esagono(0, 1000)
    lat2, lon2 = m.esagono(40, 3000)          # circa 10 km piu' in la'
    m.area("Q.1", lat1, lon1)
    m.area("Q.2", lat2, lon2)
    m.punto("A", *a_nord(lat1, lon1, 100))     # dentro Q.1
    m.punto("B", lat2, lon2 + 0.0102)          # appena fuori Q.2 (circa 17 m): la piu' vicina
    m.punto("C", 41.0, 12.0)                   # lontano da tutto: nessuna area
    m.linea("L1", "bus", ["A"], 18)
    m.linea("L2", "bus", ["B"], 18)
    m.linea("L3", "bus", ["C"], 18)
    indice, interno = m.calcola()
    a1, a2 = indice["aree"]["Q.1"], indice["aree"]["Q.2"]
    assert (a1["abitanti"], a2["abitanti"]) == (1000, 3000)
    assert a1["fermate_totale"] == 1 and a2["fermate_totale"] == 1
    # A, B in un'area; C e i tre capolinea lontani in nessuna
    assert indice["roma"]["fermate_senza_area"] == 4
    assert interno["area_fermata"]["B"] == 1
    assert a1["fermate"] == {"bus": 1} and a1["linee"] == {"bus": 1}
    # B fuori dal quadrato ma a circa 850 m dal punto di misura: non serve Q.2
    assert a2["serviti"] == 0 and a1["serviti"] == 1000


def test_fermata_fuori_dalle_aree_serve_lo_stesso():
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon, d=0.001)           # area piccola: la fermata a 300 m ne sta fuori
    m.punto("S", *a_nord(lat, lon, 300))
    m.linea("L", "bus", ["S"], 18)
    indice, interno = m.calcola()
    assert interno["area_fermata"]["S"] is None
    assert indice["aree"]["Q.1"]["serviti"] == 1000


def test_area_senza_abitanti():
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon)
    m.area("Q.VUOTA", lat + 0.1, lon)
    m.punto("S", lat + 0.1, lon)
    m.linea("L", "bus", ["S"], 18)
    indice, _ = m.calcola()
    v = indice["aree"]["Q.VUOTA"]
    assert v["abitanti"] == 0 and v["serviti"] == 0 and v["quota"] is None
    assert v["fermate_totale"] == 1
    assert all(c != "Q.VUOTA" for c, _ in indice["classifica"]["ammesse"])


def test_corse_distinte_nell_area():
    # 6 corse che fermano a tre fermate della stessa area contano 6, non 18: 2 all'ora
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon)
    for i, s in enumerate("XYZ"):
        m.punto(s, *a_nord(lat, lon, 100 * (i + 1)))
    m.linea("L", "bus", ["X", "Y", "Z"], 6)
    m.linea("M", "metro", ["X"], 3)
    a = m.calcola()[0]["aree"]["Q.1"]
    assert a["corse_ora"] == 3
    assert a["corse_ora_tipo"] == {"metro": 1, "bus": 2}
    assert a["fermate"] == {"metro": 1, "bus": 3}
    assert a["stazioni"]["metro"] == 1


def test_stazioni_della_metro_raggruppate():
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon, d=0.03)
    m.punto("A1", lat, lon)
    m.punto("A2", *a_nord(lat, lon, 60))              # altra banchina, altro nome: stessa stazione
    m.punto("B1", *a_nord(lat, lon, 1200))            # un'altra stazione
    m.linea("MA", "metro", ["A1", "B1"], 3)
    m.linea("MC", "metro", ["A2"], 3)
    a = m.calcola()[0]["aree"]["Q.1"]
    assert a["stazioni"]["metro"] == 2
    assert a["nomi_stazioni"]["metro"] == ["A1", "B1"]


# ---------- tipi sconosciuti e feed ----------

def test_tipo_sconosciuto_trattato_come_superficie():
    indice, _ = un_esagono_con("funivia", 399, 18).calcola()
    assert indice["roma"]["serviti"] == 1000
    assert any("funivia" in a for a in indice["avvisi"])
    assert "funivia" in indice["tipi"]
    # col raggio della superficie, non con quello delle stazioni
    assert un_esagono_con("funivia", 600, 18).calcola()[0]["roma"]["serviti"] == 0


def test_feed_senza_orari_nel_giorno():
    m = un_esagono_con("bus", 100, 18)
    d = list(m.dati())
    d[0]["feed"]["roma"]["date"][GIORNO] = "stub"
    d[2]["f"] = [f[:6] + [[0, 0, 0, 0]] for f in d[2]["f"]]
    indice, _ = it.calcola(*d, log=lambda *a: None)
    assert indice["roma"]["serviti"] == 0
    assert any("non ha orari" in a for a in indice["avvisi"])


# ---------- classifica ----------

def riga(codice, ab, serv, tipo="QUARTIERE"):
    return {"codice": codice, "nome": codice, "tipo": tipo, "municipio": "I", "abitanti": ab, "serviti": serv}


def test_classifica_ammesse_e_parita():
    righe = [riga("A", 6000, 6000), riga("B", 9000, 9000), riga("C", 8000, 4000),
             riga("D", 12000, 6000), riga("E", 4999, 0), riga("F", 20000, 0, tipo="ZONA FUNZIONALE"),
             riga("G", 7000, 0, tipo="RIONE"), riga("H", 10000, 9990), riga("I", 10000, 9000)]
    c = it.classifica(righe)
    assert "piu_servite" not in c
    # a parita' di quota, prima chi ha piu' non serviti (D 6.000 prima di C 4.000); senza
    # varianti tutte le dieci vanno in meno_servite
    assert [r["codice"] for r in c["meno_servite"]] == ["G", "D", "C", "I", "H", "A", "B"]
    assert c["al_limite"] == []
    assert [x[0] for x in c["ammesse"]] == ["A", "B", "C", "D", "G", "H", "I"]
    assert all(x[2] == "misurata" for x in c["ammesse"])
    # tutte servite: A, B; oltre il 90% (strettamente): A, B, H; I e' al 90% esatto
    assert c["conteggi"] == {"ammesse": 7, "misurate": 7, "non_misurate": 0, "dati_in_dubbio": 0,
                             "tutte_servite": 2, "oltre_90": 3}
    h = next(r for r in c["meno_servite"] if r["codice"] == "H")
    assert (h["abitanti"], h["serviti"], h["non_serviti"], h["quota"]) == (10000, 10000, 0, 0.999)
    assert h["ferro_sotto_soglia"] == [] and h["varianti"] == 1


def test_classifica_stati_e_conteggi_sulle_sole_misurate():
    righe = [riga("A", 6000, 0), riga("B", 6000, 100), riga("C", 6000, 200), riga("D", 6000, 300),
             riga("E", 6000, 6000), riga("F", 6000, 5900)]
    righe[0]["stato"] = "dati_in_dubbio"
    righe[1].update(stato="non_misurata", treni_senza_orari=[{"stazione": "S", "linee": ["FL1"], "residenti": 900}])
    righe[4]["stato"] = "dati_in_dubbio"                     # servita del tutto, ma fuori dal confronto
    righe[2]["ferro_sotto_soglia"] = [{"linea": "x", "nome": "Metromare", "ogni_min": 15,
                                       "stazione": "V", "residenti": 900}]
    c = it.classifica(righe)
    assert [r["codice"] for r in c["meno_servite"]] == ["C", "D", "F"]
    assert c["meno_servite"][0]["ferro_sotto_soglia"][0]["ogni_min"] == 15
    nm = c["non_misurate"]
    assert [(r["codice"], r["treni_senza_orari"][0]["stazione"]) for r in nm] == [("B", "S")]
    assert not any(k in nm[0] for k in ("quota", "serviti", "non_serviti"))
    assert [x[1:] for x in c["ammesse"]] == [[None, "dati_in_dubbio"], [None, "non_misurata"],
                                            [round(200 / 6000, 4), "misurata"], [0.05, "misurata"],
                                            [None, "dati_in_dubbio"], [round(5900 / 6000, 4), "misurata"]]
    assert c["conteggi"] == {"ammesse": 6, "misurate": 3, "non_misurate": 1, "dati_in_dubbio": 2,
                             "tutte_servite": 0, "oltre_90": 1}


def test_classifica_stabile_e_al_limite():
    righe = [riga(f"Q{i:02d}", 6000, 100 * i) for i in range(12)]
    for i, r in enumerate(righe):
        r["varianti"] = [9, 9, 7, 6, 9, 2, 8, 7, 1, 0, 3, 5][i]
    c = it.classifica(righe, n_varianti=9)
    assert [(r["codice"], r["varianti"]) for r in c["meno_servite"]] == [
        ("Q00", 9), ("Q01", 9), ("Q02", 7), ("Q04", 9), ("Q06", 8), ("Q07", 7)]
    assert [(r["codice"], r["varianti"]) for r in c["al_limite"]] == [
        ("Q03", 6), ("Q05", 2), ("Q08", 1), ("Q09", 0)]


def test_dieci_meno_servite_con_altri_serviti():
    righe = [riga(f"Q{i:02d}", 6000, 0) for i in range(12)]
    serviti = {f"Q{i:02d}": 6000 - 100 * i for i in range(12)}
    assert it.dieci_meno_servite(righe, serviti) == [f"Q{i:02d}" for i in range(11, 1, -1)]


def test_classifica_persone_al_centinaio():
    c = it.classifica([riga("A", 12345, 6789)])
    r = c["meno_servite"][0]
    assert (r["abitanti"], r["serviti"], r["non_serviti"]) == (12300, 6800, 5600)
    assert r["quota"] == round(6789 / 12345, 4)


def test_classifica_dieci_per_lista():
    c = it.classifica([riga(f"Q{i:02d}", 6000 + i, 3000 + 100 * i) for i in range(25)])
    assert len(c["meno_servite"]) == 10 and len(c["ammesse"]) == 25
    assert c["meno_servite"][0]["codice"] == "Q00" and c["meno_servite"][-1]["codice"] == "Q09"


# ---------- stati delle aree ----------

def ferrovie_di_prova(stazioni, linee=None):
    linee = linee or [{"id": "fer-fl1", "sigla": "FL1", "stato": "attiva"},
                      {"id": "fer-metromare", "sigla": "Metromare", "stato": "attiva", "orari_da": ""},
                      {"id": "fer-vecchia", "sigla": "RMG", "stato": "sospesa"}]
    return {"v": 1, "fonte": "prova", "estratto": "2026-11-02", "linee": linee,
            "stazioni": [dict({"id": "fer-" + s["nome"], "stato": "attiva", "nota": ""}, **s) for s in stazioni]}


def mondo_con_stazione(dove_m, linee_stazione, metri_bus=900, stato="attiva"):
    """Un'area da 6.000 abitanti (un esagono), un bus a metri_bus e una stazione a dove_m metri a
    est del punto di misura; l'area e' larga 1 km per lato, la stazione puo' starne fuori."""
    m = Mondo()
    lat, lon = m.esagono(0, 6000)
    m.area("Q.1", lat, lon, d=0.005)
    m.punto("S", *a_nord(lat, lon, metri_bus))
    m.linea("L", "bus", ["S"], 18)
    kx = 111320 * math.cos(math.radians(lat))
    m.ferrovie = ferrovie_di_prova([{"nome": "Stazione", "lat": round(lat, 5),
                                     "lon": round(lon + dove_m / kx, 5), "linee": linee_stazione,
                                     "stato": stato}])
    return m


@pytest.mark.parametrize("dove_m,linee_stazione,stato_stazione,atteso", [
    (100, ["fer-fl1"], "attiva", "non_misurata"),          # dentro l'area, vicina alla gente
    (790, ["fer-fl1"], "attiva", "non_misurata"),          # fuori dall'area, ma entro 800 m dalla gente
    (810, ["fer-fl1"], "attiva", "misurata"),              # oltre 800 m
    (100, ["fer-fl1"], "chiusa", "misurata"),              # stazione non attiva
    (100, ["fer-vecchia"], "attiva", "misurata"),          # linea non attiva
    (100, ["fer-metromare"], "attiva", "misurata"),        # linea con orari (stesso id in linee.json)
])
def test_area_non_misurata_per_treni_senza_orari(dove_m, linee_stazione, stato_stazione, atteso):
    m = mondo_con_stazione(dove_m, linee_stazione, stato=stato_stazione)
    m.punto("V", 50.0, 10.0)                                # la Metromare "con orari", lontana
    m.linea("fer-metromare", "treno", ["V"], 3)
    indice, _ = m.calcola()
    a = indice["aree"]["Q.1"]
    assert a["stato"] == atteso
    c = indice["classifica"]
    if atteso == "non_misurata":
        assert a["treni_senza_orari"] == [{"stazione": "Stazione", "linee": ["FL1"], "residenti": 6000}]
        assert a["residenti_treni_senza_orari"] == 6000
        assert a["quota"] is None and a["serviti"] is None
        assert c["meno_servite"] == [] and [r["codice"] for r in c["non_misurate"]] == ["Q.1"]
    else:
        assert "treni_senza_orari" not in a
        assert [r["codice"] for r in c["meno_servite"]] == ["Q.1"] and c["non_misurate"] == []


@pytest.mark.parametrize("vicini,atteso", [(1000, "non_misurata"), (999, "misurata")])
def test_non_misurata_dal_10_per_cento_dei_residenti(vicini, atteso):
    # 10.000 abitanti, nessuno servito: la stazione FL raggiunge solo l'esagono con `vicini`
    m = Mondo()
    lat, lon = m.esagono(0, vicini)
    m.esagono(6, 10000 - vicini)                 # circa 1,5 km piu' in la'
    m.area("Q.1", lat, lon, d=0.05)
    m.punto("S", 43.5, 12.5)
    m.linea("L", "bus", ["S"], 18)
    m.ferrovie = ferrovie_di_prova([{"nome": "Stazione", "lat": round(lat, 5), "lon": round(lon, 5),
                                     "linee": ["fer-fl1"]}])
    a = m.calcola()[0]["aree"]["Q.1"]
    assert a["stato"] == atteso
    assert ("treni_senza_orari" in a) == (atteso == "non_misurata")


def test_area_tutta_servita_con_treno_senza_orari_resta_misurata():
    m = mondo_con_stazione(-500, ["fer-fl1"], metri_bus=100)
    a = m.calcola()[0]["aree"]["Q.1"]
    assert a["quota"] == 1.0 and a["stato"] == "misurata" and a["treni_senza_orari"]


@pytest.mark.parametrize("serviti,atteso", [(8999, "non_misurata"), (9000, "misurata")])
def test_non_misurata_solo_sotto_il_90(serviti, atteso):
    # due esagoni nella stessa area: uno servito (serviti abitanti), uno no
    m = Mondo()
    lat, lon = m.esagono(0, serviti)
    m.esagono(3, 10000 - serviti)               # circa 750 m piu' in la', lontano dal bus
    m.area("Q.1", lat, lon, d=0.02)
    m.punto("S", *a_nord(lat, lon, 100))
    m.linea("L", "bus", ["S"], 18)
    m.ferrovie = ferrovie_di_prova([{"nome": "Stazione", "lat": round(lat, 5), "lon": round(lon, 5),
                                     "linee": ["fer-fl1"]}])
    indice, interno = m.calcola()
    a = indice["aree"]["Q.1"]
    assert interno["righe"][0]["serviti"] == serviti and a["stato"] == atteso
    assert (a["quota"] is None) == (atteso == "non_misurata")


def test_orari_da_compilato_vale_come_orari():
    m = mondo_con_stazione(-500, ["fer-x"])
    m.ferrovie["linee"].append({"id": "fer-x", "sigla": "X", "stato": "attiva", "orari_da": "gtfs-x"})
    m.punto("V", 50.0, 10.0)
    m.linea("gtfs-x", "treno", ["V"], 3)
    assert m.calcola()[0]["aree"]["Q.1"]["stato"] == "misurata"


def test_dati_in_dubbio_solo_col_suo_motivo():
    m = un_esagono_con("bus", 900, 18, ab=6000)
    indice, _ = m.calcola(giudizi={"escluse": {"Q.1": "dati-da-riverificare"}})
    assert indice["aree"]["Q.1"]["stato"] == "dati_in_dubbio"
    assert indice["classifica"]["meno_servite"] == [] and indice["classifica"]["non_misurate"] == []
    assert indice["classifica"]["ammesse"] == [["Q.1", None, "dati_in_dubbio"]]
    assert indice["aree"]["Q.1"]["quota"] is None and indice["aree"]["Q.1"]["serviti"] is None
    assert indice["classifica"]["conteggi"]["dati_in_dubbio"] == 1
    assert indice["roma"]["abitanti"] == 6000
    indice, _ = m.calcola(giudizi={"escluse": {"Q.1": "smentita-sul-posto"}})
    assert indice["aree"]["Q.1"]["stato"] == "misurata"
    assert [r["codice"] for r in indice["classifica"]["meno_servite"]] == ["Q.1"]


def test_ferro_sotto_soglia():
    # 12 corse per verso in tre ore: 4 all'ora, un treno ogni 15 minuti
    m = un_esagono_con("treno", 500, 24, versi=(0, 1), ab=6000)
    m.linee[0]["id"] = "fer-metromare"
    m.files["fer-metromare"] = dict(m.files.pop("L"), id="fer-metromare")
    m.ferrovie = ferrovie_di_prova([])
    indice, _ = m.calcola()
    atteso = [{"linea": "fer-metromare", "nome": "Metromare", "ogni_min": 15, "stazione": "S", "residenti": 6000}]
    assert indice["aree"]["Q.1"]["ferro_sotto_soglia"] == atteso
    assert indice["classifica"]["meno_servite"][0]["ferro_sotto_soglia"] == atteso


@pytest.mark.parametrize("vicini,c_e", [(1000, True), (999, False)])
def test_ferro_sotto_soglia_solo_dal_10_per_cento_dei_residenti(vicini, c_e):
    # 10.000 abitanti: la stazione raggiunge solo l'esagono con `vicini` abitanti
    m = Mondo()
    lat, lon = m.esagono(0, vicini)
    m.esagono(6, 10000 - vicini)                 # circa 1,5 km piu' in la', oltre 800 m dalla stazione
    m.area("Q.1", lat, lon, d=0.05)
    m.punto("A", *a_nord(lat, lon, 500))
    m.linea("T", "treno", ["A"], 24, versi=(0, 1))
    a = m.calcola()[0]["aree"]["Q.1"]
    assert a["abitanti"] == 10000
    assert ("ferro_sotto_soglia" in a) == c_e
    if c_e:
        assert a["ferro_sotto_soglia"][0]["residenti"] == 1000


def test_ferro_sotto_soglia_fuori_area_e_stazione_che_serve_piu_residenti():
    m = Mondo()
    lat, lon = m.esagono(0, 4000)
    lat2, lon2 = m.esagono(2, 2000)             # circa 500 m a est, stessa area
    m.area("Q.1", lat, lon, d=0.001)            # area piccola: le stazioni stanno fuori
    m.punto("A", *a_nord(lat2, lon2, 700))      # entro 800 m solo dal secondo esagono
    m.punto("B", *a_nord(lat, lon, 790))        # entro 800 m dal primo (e non dal secondo)
    m.punto("C", *a_nord(lat, lon, 1500))       # troppo lontana
    m.linea("T", "treno", ["A", "B"], 24, versi=(0, 1))
    m.linea("U", "treno", ["C"], 24, versi=(0, 1))
    indice, interno = m.calcola()
    assert interno["area_fermata"]["A"] is None and interno["area_fermata"]["B"] is None
    fss = indice["aree"]["Q.1"]["ferro_sotto_soglia"]
    assert fss == [{"linea": "T", "nome": "T", "ogni_min": 15, "stazione": "B", "residenti": 4000}]
    # una banchina frequente non e' sotto soglia
    assert "ferro_sotto_soglia" not in un_esagono_con("metro", 500, 18).calcola()[0]["aree"]["Q.1"]


# ---------- per tipo, sensibilita', linee, avvisi ----------

def test_per_tipo_e_stazioni_sopra_soglia_nelle_varianti():
    # un esagono servito solo dal bus, uno solo dalla metro con 7 passaggi all'ora (21 corse)
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    lat2, lon2 = m.esagono(30, 2000)
    m.area("Q.1", lat, lon)
    m.area("Q.2", lat2, lon2)
    m.punto("B", *a_nord(lat, lon, 100))
    m.punto("M", *a_nord(lat2, lon2, 600))
    m.linea("L", "bus", ["B"], 18)
    m.linea("MEA", "metro", ["M"], 21)
    indice, _ = m.calcola()
    pt = indice["roma"]["per_tipo"]
    assert pt["bus"] == {"fermate_sopra_soglia": 1, "residenti_in_piu": 1000}
    assert pt["metro"] == {"stazioni_sopra_soglia": 1, "residenti_in_piu": 2000}
    sens = {(x["raggio_superficie_m"], x["passaggi_min"]): x for x in indice["sensibilita"]}
    assert sens[(400, 6)]["stazioni_sopra_soglia"] == {"metro": 1}
    assert sens[(400, 8)]["stazioni_sopra_soglia"] == {"metro": 0}
    # con 8 passaggi la metro (7) esce, il bus (6) pure; con le stazioni alla soglia base resta la metro
    assert sens[(400, 8)]["quota"] == 0.0 and sens[(400, 8)]["quota_stazioni_base"] == round(2000 / 3000, 4)
    assert sens[(400, 6)]["quota"] == sens[(400, 6)]["quota_stazioni_base"] == 1.0


def test_tipo_che_non_passa_la_soglia_da_solo():
    # palina con bus (12 corse) e tram (6): insieme 6 all'ora, da soli no
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon)
    m.punto("P", *a_nord(lat, lon, 100))
    m.linea("L", "bus", ["P"], 12)
    m.linea("T", "tram", ["P"], 6)
    indice, _ = m.calcola()
    pt = indice["roma"]["per_tipo"]
    assert indice["roma"]["serviti"] == 1000
    assert pt["bus"]["fermate_sopra_soglia"] == 0 and pt["tram"]["fermate_sopra_soglia"] == 0
    assert pt["bus"]["residenti_in_piu"] == 1000 and pt["tram"]["residenti_in_piu"] == 1000


def test_linee_senza_corse_nel_giorno():
    m = un_esagono_con("bus", 100, 18)
    m.linea("FERMA", "tram", ["S"], 0)          # nessuna corsa nel giorno misurato
    a = m.calcola()[0]["aree"]["Q.1"]
    assert a["linee"] == {"bus": 1} and a["linee_senza_corse"] == 1
    assert "linee_senza_corse" not in un_esagono_con("bus", 100, 18).calcola()[0]["aree"]["Q.1"]


def test_avvisi_pagina():
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.esagono(40, 77)                            # fuori da ogni area
    m.area("Q.1", lat, lon)
    m.punto("S", *a_nord(lat, lon, 100))
    m.linea("L", "bus", ["S"], 18)
    indice, _ = m.calcola()
    assert indice["avvisi_pagina"] == {"feed_non_ok": [], "abitanti_fuori_aree": 77}
    d = list(m.dati())
    d[0]["feed"]["roma"]["date"][GIORNO] = "stub"
    d[2]["f"] = [f[:6] + [[0, 0, 0, 0]] for f in d[2]["f"]]
    indice, _ = it.calcola(*d, log=lambda *a: None)
    assert indice["avvisi_pagina"]["feed_non_ok"] == [{"feed": "roma", "stato": "stub"}]
    d[0]["saltati"] = {"cotral": "nessuna data della finestra ha orari"}
    indice, _ = it.calcola(*d, log=lambda *a: None)
    assert indice["avvisi_pagina"]["feed_non_ok"] == [{"feed": "cotral", "stato": "saltato"},
                                                      {"feed": "roma", "stato": "stub"}]


def test_quota_nascosta_scritta_ferma_lo_script():
    m = un_esagono_con("bus", 900, 18, ab=6000)
    d = m.dati()
    indice, interno = it.calcola(*d, log=lambda *a: None, giudizi={"escluse": {"Q.1": "dati-da-riverificare"}})
    it.verifica_coerenza(indice, interno, d[2])
    indice["classifica"]["ammesse"][0][1] = 0.0
    with pytest.raises(it.Errore):
        it.verifica_coerenza(indice, interno, d[2])


# ---------- verifiche ----------

def test_passaggi_diversi_da_fermate_json_fermano_lo_script():
    d = list(un_esagono_con("bus", 100, 18).dati())
    fs = next(f for f in d[2]["f"] if f[0] == "S")
    fs[6][0] = 5
    with pytest.raises(it.Errore):
        it.calcola(*d, log=lambda *a: None)


def test_quota_implausibile_ferma_lo_script():
    indice, _ = un_esagono_con("bus", 900, 18).calcola()
    with pytest.raises(it.Errore):
        it.verifica_plausibile(indice)


def test_controllo_indipendente_concorda(monkeypatch):
    m = Mondo()
    for q, metri, tipo in ((0, 350, "bus"), (30, 450, "bus"), (60, 750, "metro"), (90, 790, "treno")):
        lat, lon = m.esagono(q, 1000 + q)
        m.area(f"Q.{q}", lat, lon)
        m.punto(f"S{q}", *a_nord(lat, lon, metri))
        m.linea(f"L{q}", tipo, [f"S{q}"], 18)
    d = m.dati()
    indice, interno = it.calcola(*d, log=lambda *a: None)
    monkeypatch.setattr(it, "AREE_CONTROLLO_MIN", 4)
    righe = it.verifica_indipendente(indice, interno, d[0], d[2], d[6], d[1], d[4], log=lambda *a: None)
    assert righe[0][1:3] == (4180, 3150)
    assert len(righe) >= 5


def test_opzione_tpl_legge_e_scrive_nella_cartella_data(tmp_path, monkeypatch):
    # quattro aree, tre servite: quota 0,75, dentro l'intervallo plausibile
    m = Mondo()
    for q, metri in ((0, 100), (30, 200), (60, 300), (90, 900)):
        lat, lon = m.esagono(q, 1000)
        m.area(f"Q.{q}", lat, lon)
        m.punto(f"S{q}", *a_nord(lat, lon, metri))
        m.linea(f"L{q}", "bus", [f"S{q}"], 18)
    manifest, linee, fermate, _, _, copertura, quartieri = m.dati()
    tpl = tmp_path / "pubblica"
    (tpl / "linee").mkdir(parents=True)
    for nome, d in (("manifest.json", manifest), ("linee.json", linee), ("fermate.json", fermate)):
        (tpl / nome).write_text(json.dumps(d), encoding="utf-8")
    for lid, f in m.files.items():
        (tpl / "linee" / f"{lid}.json").write_text(json.dumps(f), encoding="utf-8")
    lat0, lon0 = cl.baricentro(0, 0, 0, 0, ESAGONO)   # una stazione attiva e una chiusa in Q.0
    stazioni = [{"id": f"fer-{n}", "nome": f"Stazione {n}", "lat": round(lat0, 5), "lon": round(lon0, 5),
                 "linee": [], "stato": stato, "nota": ""} for n, stato in (("X", "attiva"), ("Y", "chiusa"))]
    (tpl / "ferrovie.json").write_text(json.dumps({"v": 1, "fonte": "prova", "estratto": "2026-11-02",
                                                   "stazioni": stazioni}), encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "copertura.json").write_text(json.dumps(copertura), encoding="utf-8")
    (repo / "quartieri.geojson").write_text(json.dumps(quartieri), encoding="utf-8")
    # copertura e confini dal "repo" (costanti del modulo), dati dei trasporti dalla cartella --tpl
    monkeypatch.setattr(it, "COPERTURA", repo / "copertura.json")
    monkeypatch.setattr(it, "QUARTIERI", repo / "quartieri.geojson")
    monkeypatch.setattr(it, "TPL", tmp_path / "non-esiste")
    monkeypatch.setattr(it, "AREE_CONTROLLO_MIN", 4)
    assert it.main(["--tpl", str(tpl)]) == 0
    d = json.loads((tpl / "indice.json").read_text(encoding="utf-8"))
    assert d["roma"]["abitanti"] == 4000 and d["roma"]["serviti"] == 3000
    assert d["aree"]["Q.0"]["stazioni"]["treno"] == 1 and d["aree"]["Q.0"]["nomi_stazioni"]["treno"] == ["Stazione X"]
    assert not (tmp_path / "non-esiste").exists()
    assert not list(tpl.glob("*.nuovo"))
    # una verifica che fallisce: esce con 1 e lascia il file di prima
    prima = (tpl / "indice.json").read_bytes()
    fermate["f"][0][6][0] = 99
    (tpl / "fermate.json").write_text(json.dumps(fermate), encoding="utf-8")
    assert it.main(["--tpl", str(tpl)]) == 1
    assert (tpl / "indice.json").read_bytes() == prima


# ---------- contratto dei dati: ap, fermata sola, gen, notti incerte ----------

def test_ultima_fermata_conta_se_la_corsa_prosegue():
    # due fermate dentro Roma, la corsa prosegue fuori (ap [0, 1]): anche l'ultima e' una partenza
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon)
    m.punto("A", *a_nord(lat, lon, 2000))       # lontana dall'esagono
    m.punto("B", *a_nord(lat, lon, 300))
    m.linea("C", "cotral", ["A", "B"], 18)
    f = m.files["C"]
    f["p"][0]["f"] = ["A", "B"]                  # niente capolinea lontano: il tratto finisce in B
    f["p"][0]["m"], f["p"][0]["tp"] = [0, 1000], [0, 1]
    indice, interno = m.calcola()
    assert indice["roma"]["serviti"] == 0         # senza ap, B e' solo un arrivo
    f["p"][0]["ap"] = [0, 1]
    indice, interno = m.calcola()
    assert interno["passaggi"]["B"]["superficie"] == 18 and indice["roma"]["serviti"] == 1000
    assert indice["aree"]["Q.1"]["corse_ora"] == 6


def test_percorso_di_una_fermata_sola():
    # tratto Cotral di una fermata dentro Roma: [percorso, partenza], l'orario e' la partenza
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.area("Q.1", lat, lon)
    m.punto("U", *a_nord(lat, lon, 200))
    m.linea("C", "cotral", ["U"], 18)
    f = m.files["C"]
    f["p"] = [{"d": 0, "h": "Latina", "f": ["U"], "m": [0], "tp": [0], "g": [], "ap": [0, 1]}]
    f["b"] = [[[0, 420 + 9 * n] for n in range(18)]]
    assert it.ricostruisci_orari([0], [0], 500, []) == [30000.0]
    indice, interno = m.calcola()
    assert interno["passaggi"]["U"]["superficie"] == 18 and indice["roma"]["serviti"] == 1000
    # senza ap [.., 1] la fermata sola e' un arrivo da fuori: non e' una partenza
    del f["p"][0]["ap"]
    assert m.calcola()[0]["roma"]["serviti"] == 0


def test_passaggi_come_prepara_gtfs_con_ap_e_fermata_sola():
    gtfs = pytest.importorskip("prepara_gtfs")
    p = [{"d": 0, "f": ["A", "B", "C"], "m": [0, 400, 900], "tp": [0, 2], "ap": [1, 1]},
         {"d": 1, "f": ["C", "B", "A"], "m": [0, 500, 900], "tp": [0, 2]},
         {"d": 0, "f": ["U"], "m": [0], "tp": [0], "ap": [0, 1]},
         {"d": 1, "f": ["V"], "m": [0], "tp": [0]}]
    blocco = [[0, 418, 5], [1, 450, 6], [2, 599], [3, 430], [0, 597, 4], [1, 700, 3]]
    _, attesi = gtfs.passaggi_blocco(blocco, p)
    miei = {}
    for riga in blocco:
        pp = p[riga[0]]
        orari = it.ricostruisci_orari(pp["m"], pp["tp"], riga[1], riga[2:])
        for k in range(it.fermate_di_partenza(pp)):
            if 420 <= it.minuti(orari[k]) < 600:
                miei[pp["f"][k]] = miei.get(pp["f"][k], 0) + 1
    assert miei == {sid: c[0] for sid, c in attesi.items() if c[0]}


def con_gen(d, gen="20261111100421"):
    manifest, linee, fermate = d[0], d[1], d[2]
    for x in (manifest, linee, fermate):
        x["gen"] = gen
    return d


def test_gen_uguale_in_tutti_i_file():
    m = un_esagono_con("bus", 100, 18)
    for f in m.files.values():
        f["gen"] = "20261111100421"
    d = con_gen(list(m.dati()))
    indice, _ = it.calcola(*d, log=lambda *a: None)
    assert indice["gen"] == "20261111100421" and list(indice)[:3] == ["v", "rif", "gen"]
    d[2]["gen"] = "20261111023207"               # fermate.json di un'altra generazione
    with pytest.raises(it.Errore, match="gen"):
        it.calcola(*d, log=lambda *a: None)
    d[2]["gen"] = "20261111100421"
    m.files["L"]["gen"] = "20261111023207"       # un file di linea di un'altra generazione
    with pytest.raises(it.Errore, match="gen"):
        it.calcola(*d, log=lambda *a: None)


def test_saltati_col_nome_e_il_motivo():
    m = manifest_completo()
    m["saltati"] = {"cotral": {"nome": "Cotral, autobus", "motivo": "nessuna data della finestra ha orari"}}
    motivi = it.controlla_completezza(m, linee_con_nd(10))
    assert len(motivi) == 1 and "cotral" in motivi[0] and "nessuna data della finestra ha orari" in motivi[0]


def test_notte_incerta_del_giorno_misurato():
    # finisce alle 06:15: non tocca la fascia 7-10; alle 07:30 si', e conta come linea senza dati
    l = linee_con_nd(10)
    l["l"][0]["ni"] = {GIORNO: [375, "divergente"]}
    assert it.controlla_completezza(manifest_completo(), l) == []
    l["l"][0]["ni"] = {GIORNO: [450, "divergente"]}
    motivi = it.controlla_completezza(manifest_completo(), l)
    assert len(motivi) == 1 and "notte incerta" in motivi[0]
    l["l"][0]["ni"] = {"2026-11-12": [450, "divergente"]}     # un altro giorno: niente
    assert it.controlla_completezza(manifest_completo(), l) == []


# ---------- completezza dei dati ----------

def manifest_completo(**feed_extra):
    feed = {"roma": {"date": {GIORNO: "ok"}, "gestori": {"Atac": "2026-12-16", "Troiani": "2026-11-30"}}}
    feed.update(feed_extra)
    return {"frequenze": {"giorno": GIORNO}, "feed": feed, "saltati": {}}


def linee_con_nd(n, senza=0, motivo="assente"):
    return {"l": [{"id": f"L{i}", **({"nd": {GIORNO: motivo}} if i < senza else {})} for i in range(n)]}


def test_completezza_dati_buoni_e_feed_non_chiesto():
    # Cotral non chiesto: non e' nel manifest ne' fra i saltati, e non e' un motivo
    assert it.controlla_completezza(manifest_completo(), linee_con_nd(100)) == []
    # l'1% di linee senza dati e' ammesso, una in piu' no
    assert it.controlla_completezza(manifest_completo(), linee_con_nd(100, 1, "incerto")) == []
    motivi = it.controlla_completezza(manifest_completo(), linee_con_nd(100, 2))
    assert len(motivi) == 1 and "2 linee su 100" in motivi[0]


def test_completezza_feed_saltato():
    m = manifest_completo()
    m["saltati"] = {"cotral": "nessuna data della finestra ha orari"}
    motivi = it.controlla_completezza(m, linee_con_nd(10))
    assert len(motivi) == 1 and "cotral" in motivi[0] and "saltato" in motivi[0]


def test_completezza_gestore_oltre_l_orizzonte():
    m = manifest_completo()
    m["feed"]["roma"]["gestori"]["Troiani"] = "2026-11-09"     # prima del giorno misurato
    motivi = it.controlla_completezza(m, linee_con_nd(10))
    assert len(motivi) == 1 and "Troiani" in motivi[0] and "2026-11-09" in motivi[0]
    m["feed"]["roma"]["gestori"]["Troiani"] = GIORNO             # dati fino al giorno stesso: basta
    assert it.controlla_completezza(m, linee_con_nd(10)) == []


def test_completezza_feed_non_ok_nel_giorno():
    m = manifest_completo(cotral={"date": {GIORNO: "stub"}, "gestori": {"Cotral": "2026-12-01"}})
    motivi = it.controlla_completezza(m, linee_con_nd(10))
    assert len(motivi) == 1 and "cotral" in motivi[0] and "stub" in motivi[0]


def test_dati_incompleti_non_scrivono_e_parziale_scrive_a_parte(tmp_path, monkeypatch):
    m = Mondo()
    for q, metri in ((0, 100), (30, 200), (60, 300), (90, 900)):
        lat, lon = m.esagono(q, 1000)
        m.area(f"Q.{q}", lat, lon)
        m.punto(f"S{q}", *a_nord(lat, lon, metri))
        m.linea(f"L{q}", "bus", [f"S{q}"], 18)
    manifest, linee, fermate, _, _, copertura, quartieri = m.dati()
    tpl = tmp_path / "tpl"
    (tpl / "linee").mkdir(parents=True)
    for nome, d in (("linee.json", linee), ("fermate.json", fermate)):
        (tpl / nome).write_text(json.dumps(d), encoding="utf-8")
    for lid, f in m.files.items():
        (tpl / "linee" / f"{lid}.json").write_text(json.dumps(f), encoding="utf-8")
    (tmp_path / "copertura.json").write_text(json.dumps(copertura), encoding="utf-8")
    (tmp_path / "quartieri.geojson").write_text(json.dumps(quartieri), encoding="utf-8")
    monkeypatch.setattr(it, "COPERTURA", tmp_path / "copertura.json")
    monkeypatch.setattr(it, "QUARTIERI", tmp_path / "quartieri.geojson")
    monkeypatch.setattr(it, "AREE_CONTROLLO_MIN", 4)
    (tpl / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert it.main(["--tpl", str(tpl)]) == 0
    prima = (tpl / "indice.json").read_bytes()
    # un gestore oltre l'orizzonte: codice 2, indice.json intatto, niente file d'appoggio
    manifest["feed"]["roma"]["gestori"] = {"Troiani": "2026-11-01"}
    (tpl / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert it.main(["--tpl", str(tpl)]) == 2
    assert (tpl / "indice.json").read_bytes() == prima and not list(tpl.glob("*.nuovo"))
    # --parziale: scrive solo indice-parziale.json, marcato, coi motivi
    assert it.main(["--tpl", str(tpl), "--parziale"]) == 0
    assert (tpl / "indice.json").read_bytes() == prima
    p = json.loads((tpl / "indice-parziale.json").read_text(encoding="utf-8"))
    assert p["v"] == "3-parziale" and list(p)[:2] == ["v", "parziale"]
    assert any("Troiani" in x for x in p["parziale"]["motivi"])
    # --parziale non scrive mai un indice.json
    assert it.main(["--tpl", str(tpl), "--parziale", "--out", str(tmp_path / "indice.json")]) == 1
    assert not (tmp_path / "indice.json").exists()


def test_esagono_in_due_aree_sovrapposte(monkeypatch):
    # due aree che si sovrappongono sull'esagono di mezzo: va alla prima del GeoJSON, sia nello
    # script sia nel controllo indipendente, e finisce negli avvisi
    m = Mondo()
    lat, lon = m.esagono(0, 1000)
    m.esagono(2, 30)                             # circa 500 m a est: nella zona sovrapposta
    lat3, lon3 = m.esagono(4, 2000)
    m.area("Q.A", lat, lon + 0.003, d=0.0045)    # copre i primi due
    m.area("Q.B", lat3, lon3 - 0.003, d=0.0045)  # copre gli ultimi due
    m.punto("S", *a_nord(lat, lon, 100))
    m.linea("L", "bus", ["S"], 18)
    d = m.dati()
    indice, interno = it.calcola(*d, log=lambda *a: None)
    assert indice["aree"]["Q.A"]["abitanti"] == 1030 and indice["aree"]["Q.B"]["abitanti"] == 2000
    assert any("1 esagoni (30 abitanti)" in a for a in indice["avvisi"])
    monkeypatch.setattr(it, "AREE_CONTROLLO_MIN", 2)
    righe = it.verifica_indipendente(indice, interno, d[0], d[2], d[6], d[1], d[4], log=lambda *a: None)
    assert {r[0]: r[1] for r in righe[1:]} == {"Q.A": 1030, "Q.B": 2000}


def test_riproducibile():
    m = un_esagono_con("bus", 100, 18)
    a = it.json_compatto(m.calcola()[0])
    b = it.json_compatto(m.calcola()[0])
    assert a == b


# ---------- parita' con prepara_gtfs ----------

def test_orari_come_prepara_gtfs():
    gtfs = pytest.importorskip("prepara_gtfs")
    rnd = random.Random(7)
    for _ in range(300):
        n = rnd.randint(2, 12)
        m = sorted(rnd.choice([0, 0, 50, 300, 1000]) + rnd.randint(0, 40) * 10 for _ in range(n))
        m[0] = 0
        tp = sorted({0, n - 1} | set(rnd.sample(range(n), rnd.randint(0, n))))
        partenza = rnd.randint(300, 1700)
        delta = [rnd.randint(0, 9) for _ in range(len(tp) - 1)]
        a = it.ricostruisci_orari(m, tp, partenza, delta)
        assert a == gtfs.ricostruisci_orari(m, tp, partenza, delta)
        assert [it.minuti(x) for x in a] == [gtfs.minuti(x) for x in a]
        riga_ = [0, partenza] + delta
        p = {"m": m, "tp": tp}
        for k in range(n):
            assert abs(it._orario_alla_fermata(p, riga_, k) * 60 - a[k]) < 1e-6
    for n in range(0, 1000):
        assert it.per_ora(n, 3) == gtfs.per_ora(n, 0)


# ---------- il file scritto ----------

@pytest.mark.skipif(not INDICE.exists(), reason="indice.json non ancora generato")
def test_file_scritto():
    testo = INDICE.read_text(encoding="utf-8")
    assert len(testo.encode("utf-8")) < 2_000_000
    d = json.loads(testo)
    assert d["v"] == it.VERSIONE
    manifest = json.loads((INDICE.parent / "manifest.json").read_text(encoding="utf-8"))
    assert (d["rif"], d["gen"], d["generato"]) == (manifest["rif"], manifest.get("gen", ""), manifest["generato"])
    assert len(d["aree"]) == 457
    assert it.QUOTA_ROMA_PLAUSIBILE[0] <= d["roma"]["quota"] <= it.QUOTA_ROMA_PLAUSIBILE[1]
    c = d["classifica"]
    n = c["conteggi"]
    assert "piu_servite" not in c and len(c["meno_servite"]) + len(c["al_limite"]) == 10
    assert n["ammesse"] == len(c["ammesse"]) == n["misurate"] + n["non_misurate"] + n["dati_in_dubbio"]
    assert n["tutte_servite"] <= n["oltre_90"] <= n["misurate"]
    stati = {x[0]: x[2] for x in c["ammesse"]}
    for r in c["meno_servite"]:
        assert r["varianti"] >= it.STABILITA_MIN
    for r in c["al_limite"]:
        assert r["varianti"] < it.STABILITA_MIN
    for r in c["meno_servite"] + c["al_limite"]:
        assert stati[r["codice"]] == "misurata" and d["aree"][r["codice"]]["stato"] == "misurata"
    for r in c["non_misurate"]:
        assert stati[r["codice"]] == "non_misurata" and r["treni_senza_orari"] and "quota" not in r
    for x in c["ammesse"]:
        assert (x[1] is None) == (x[2] != "misurata")
    for a in d["aree"].values():
        if a["stato"] != "misurata":
            assert a["quota"] is None and a["serviti"] is None
    assert set(d["roma"]["per_tipo"]) == set(d["tipi"])
    assert d["avvisi_pagina"]["abitanti_fuori_aree"] == d["roma"]["abitanti_senza_area"]
    for r in c["meno_servite"] + c["al_limite"] + c["non_misurate"]:
        assert r["abitanti"] >= 4900 and r["abitanti"] % 100 == 0
    assert len(d["sensibilita"]) == 9
    assert sum(a["abitanti"] for a in d["aree"].values()) + d["roma"]["abitanti_senza_area"] == d["roma"]["abitanti"]
