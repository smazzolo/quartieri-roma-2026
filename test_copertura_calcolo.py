"""Test del calcolo della copertura dei 15 minuti: aggancio multiplo alla rete, caso
dello stesso arco, 1.200 m esatti, nidi chiusi per lavori, parchi dal bordo, riepilogo
su tutti gli abitanti. Rete finta costruita qui: una strada dritta di 2 km da ovest a
est a LAT0, archi di 100 m, piu' un viadotto parallelo a 21 m dalla strada che non ha
uscite fino a 1,5 km (come il caso Vescovio)."""

import math

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")

import prepara_copertura_15_minuti as cop  # noqa: E402

LAT0, LON0 = cop.LAT0, cop.LON0
Y_VIADOTTO = 21.0


def latlon(x, y):
    """Dal piano locale (metri) a (lat, lon), con le stesse costanti del modulo."""
    return LAT0 + y / cop.KY, LON0 + x / cop.KX


def rete_finta():
    """Archi nel formato di leggi_rete: (a, b, metri, [(lat, lon), ...]).
    Strada: nodi 0..20 ogni 100 m a y = 0. Viadotto: un arco solo da (0, 21) a
    (1500, 21), nodi 100 (vicolo cieco) e 101, collegato alla strada solo a 1,5 km
    con una rampa di 21 m fino al nodo 15."""
    archi = []
    for i in range(20):
        archi.append((i, i + 1, 100.0, [latlon(100 * i, 0), latlon(100 * (i + 1), 0)]))
    viadotto = len(archi)
    archi.append((100, 101, 1500.0, [latlon(0, Y_VIADOTTO), latlon(1500, Y_VIADOTTO)]))
    archi.append((101, 15, Y_VIADOTTO, [latlon(1500, Y_VIADOTTO), latlon(1500, 0)]))
    return archi, viadotto


ARCHI, VIADOTTO = rete_finta()
IDS = cop.grafo(ARCHI)
AGGANCIO = cop.Aggancio(ARCHI)


def tempo(punto, servizio, extra=None):
    """Metri dal punto al servizio sulla rete finta, come nel main: aggancio multiplo di
    entrambi, Dijkstra dalle sorgenti, poi tempo_cella."""
    extra = cop.EXTRA_AGGANCIO if extra is None else extra
    sorgenti = AGGANCIO.tutti(*servizio, extra=extra)
    dist = cop.distanze(ARCHI, IDS, sorgenti, cop.OLTRE_M - 1)
    return cop.tempo_cella(AGGANCIO.tutti(*punto, extra=extra), dist, ARCHI, IDS, cop.per_arco(sorgenti))


def test_nomi_della_pr_3_invariati():
    for n in ("KX", "KY", "LATO", "RETE_DIR", "SCRIPT_DIR", "SERVIZI", "SOGLIA", "VEL",
              "Aggancio", "centro_esagono", "grafo", "leggi_rete"):
        assert hasattr(cop, n)
    assert cop.SOGLIA * cop.VEL == cop.SOGLIA_M == 1200
    assert cop.EXTRA_AGGANCIO == 30 and cop.OLTRE_M == 4801


def test_aggancio_singolo_resta_il_piu_vicino():
    e, s, d = AGGANCIO(*latlon(200, 20))
    assert e == VIADOTTO and d == pytest.approx(1, abs=0.01) and s == pytest.approx(200, abs=0.5)


def test_metri_interi_conserva_il_confronto_a_1200():
    assert cop.metri_interi(1200.0) == 1200
    assert cop.metri_interi(1199.01) <= 1200
    assert cop.metri_interi(1200.01) > 1200
    assert cop.metri_interi(float("inf")) == cop.OLTRE_M
    assert cop.metri_interi(4800.0) == 4800
    assert cop.metri_interi(4800.2) == cop.OLTRE_M


def test_aggancio_multiplo_prende_la_strada_vera():
    # caso Vescovio: il punto sta a 1 m dal viadotto e a 20 m dalla strada
    cand = AGGANCIO.tutti(*latlon(200, 20))
    archi = {c[0] for c in cand}
    strada = 2                                  # l'arco da 200 a 300 m (o quello prima, sul nodo)
    assert VIADOTTO in archi and (strada in archi or strada - 1 in archi)
    minima = min(c[2] for c in cand)
    assert minima == pytest.approx(1, abs=0.01)
    assert all(c[2] <= minima + 30 for c in cand)
    assert len(archi) == len(cand)              # una voce per arco


def test_aggancio_multiplo_non_supera_300():
    assert AGGANCIO.tutti(*latlon(500, -310)) == []
    assert AGGANCIO(*latlon(500, -310)) is None


def test_aggancio_multiplo_tiene_il_limite_di_300():
    # strada a 290 m, viadotto a 311: con +30 il viadotto passerebbe, il tetto di 300 m no
    cand = AGGANCIO.tutti(*latlon(550, -290))
    assert 5 in {c[0] for c in cand} and VIADOTTO not in {c[0] for c in cand}
    assert all(c[2] <= 300 for c in cand)


def test_vescovio_il_servizio_vicino_non_fa_il_giro_dal_viadotto():
    # nido sulla strada a 50 m: con il solo aggancio al viadotto si arriva dopo 1,5 km
    t = tempo(latlon(200, 20), latlon(250, -5))
    assert t == pytest.approx(20 + 50 + 5, abs=0.5)
    t_singolo = tempo(latlon(200, 20), latlon(250, -5), extra=0)
    assert t_singolo > 1200


def test_stesso_arco_sorgente_e_cella():
    # servizio e cella sulla stessa strada a 50 m: tempo = d + 50 + d2, non il giro dagli incroci
    d_cella, d_servizio = 10, 5
    t = tempo(latlon(220, -d_cella), latlon(270, -d_servizio))
    assert t == pytest.approx(d_cella + 50 + d_servizio, abs=0.5)
    sorgenti = AGGANCIO.tutti(*latlon(270, -d_servizio))
    dist = cop.distanze(ARCHI, IDS, sorgenti, cop.OLTRE_M - 1)
    cand = AGGANCIO.tutti(*latlon(220, -d_cella))
    # senza il caso stesso arco si passerebbe dall'incrocio a 200 m (5 + 70, poi in
    # diagonale fino alla cella): piu' lungo del tratto dritto
    giro = 5 + 70 + math.hypot(20, d_cella)
    assert cop.tempo_cella(cand, dist, ARCHI, IDS, {}) == pytest.approx(giro, abs=0.5)
    assert giro > d_cella + 50 + d_servizio + 20


def test_tempo_cella_irraggiungibile_e_infinito():
    dist = cop.distanze(ARCHI, IDS, [], cop.OLTRE_M - 1)
    cand = AGGANCIO.tutti(*latlon(220, -10))
    assert math.isinf(cop.tempo_cella(cand, dist, ARCHI, IDS, {}))
    assert math.isinf(cop.tempo_cella([], dist, ARCHI, IDS, {}))


def test_nidi_chiusi_per_lavori_fuori():
    servizi = {"c": ["nido"], "p": [[0, "Brontolo", "x", "I", 41.9, 12.5, "", "", "", {"l": 1}],
                                    [0, "Aperto", "x", "I", 41.91, 12.5]]}
    assert cop.sorgenti_categoria("nido", servizi, {"p": []}) == [(41.91, 12.5)]


def test_previste_fuori_e_salute_somma_due_registri():
    servizi = {"c": ["casa_comunita", "pronto_soccorso", "nido"],
               "p": [[0, "Casa", "x", "I", 41.9, 12.5, "", "", "prevista"],
                     [0, "Casa aperta", "x", "I", 41.92, 12.5, "", "", ""],
                     [1, "PS", "x", "I", 41.93, 12.5],
                     [2, "Nido", "x", "I", 41.94, 12.5]]}
    assert cop.sorgenti_categoria("salute", servizi, {"p": []}) == [(41.92, 12.5), (41.93, 12.5)]


def test_parchi_sono_punti_piu_bordo():
    servizi = {"c": ["parchi_e_aree_gioco"], "p": [[0, "Villa", "x", "I", 41.9, 12.5]]}
    bordo = {"p": [["Villa", 4190000, 1250000, 10, -5, 0, 20]]}
    pts = cop.sorgenti_categoria("parchi", servizi, bordo)
    assert len(pts) == 4
    assert pts[1:] == [(41.9, 12.5), (41.9001, 12.49995), (41.9001, 12.50015)]


def test_bordo_fuori_dalle_altre_categorie():
    servizi = {"c": ["nido"], "p": [[0, "Nido", "x", "I", 41.9, 12.5]]}
    bordo = {"p": [["Villa", 4190000, 1250000]]}
    assert cop.sorgenti_categoria("nido", servizi, bordo) == [(41.9, 12.5)]


CATEGORIE = ["nido", "infanzia", "primaria", "media", "farmacie", "salute", "parchi"]
CONTA = ["nido", "infanzia", "primaria", "media", "farmacie", "parchi"]


def cella(abitanti, media, altri=300, salute=4801, q=0, r=0):
    m = {c: altri for c in CATEGORIE}
    m["media"], m["salute"] = media, salute
    return [q, r, abitanti, 0, 0] + [m[c] for c in CATEGORIE]


def test_riepilogo_su_tutti_gli_abitanti_e_a_1200():
    # due celle: una da 10 abitanti con la media a 1200 m (entro), una da 30 con la media a 1201 (oltre)
    celle = cella(10, 1200) + cella(30, 1201, r=1)
    r = cop.riepilogo(celle, CATEGORIE, CONTA)
    assert r["abitanti"] == 40 and r["toccati"] == 30 and r["media_unica"] == 30
    assert r["quota"] == 75.0
    assert r["per_categoria"]["media"] == 30 and r["per_categoria"]["nido"] == 0
    assert r["per_categoria"]["salute"] == 40          # la salute si conta, ma non nel numero
    # a passo lento (900 m) restano fuori tutte e due
    assert r["toccati_lento"] == 40 and r["quota_lento"] == 100.0


def test_riepilogo_media_unica_solo_se_manca_solo_la_media():
    celle = cella(10, 1500, altri=1500) + cella(5, 1500, r=1)
    r = cop.riepilogo(celle, CATEGORIE, CONTA)
    assert r["toccati"] == 15 and r["media_unica"] == 5


def test_senza_strada_conta_come_lontano():
    celle = [0, 0, 25, 0, 0] + [cop.OLTRE_M] * len(CATEGORIE)
    r = cop.riepilogo(celle, CATEGORIE, CONTA)
    assert r["toccati"] == r["abitanti"] == 25


def test_modulo_importabile_senza_tifffile():
    # tifffile serve solo a leggi_popolazione: il modulo non lo importa in testa
    assert "tifffile" not in vars(cop)
