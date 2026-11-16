"""Test dei parchi misurati dal bordo: quali aree entrano, il campionamento ogni 40 m,
il nome pulito e la codifica compatta. Solo libreria standard."""

import math

import pytest

import prepara_parchi_bordo as pb

LAT0 = 41.9
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110540.0


def quadrato(lato_m, lon0=12.5, lat0=LAT0):
    """Anello chiuso [[lon, lat], ...] di un quadrato di lato_m metri."""
    dlon, dlat = lato_m / KX, lato_m / KY
    return [[lon0, lat0], [lon0 + dlon, lat0], [lon0 + dlon, lat0 + dlat],
            [lon0, lat0 + dlat], [lon0, lat0]]


def quadrato_400m():
    return quadrato(400)


def quadrato_10m():
    return quadrato(10)


def distanze_consecutive(pts):
    out = []
    for (la1, lo1), (la2, lo2) in zip(pts, pts[1:]):
        out.append(math.hypot((lo2 - lo1) * KX, (la2 - la1) * KY))
    return out


def test_aree_protette_fuori_tranne_le_quattro():
    assert pb.tenuto("Parco Garbatella")
    assert not pb.tenuto("Riserva Naturale della Marcigliana")
    assert not pb.tenuto("Parco Regionale dell'Appia Antica")
    assert pb.tenuto("Parco Regionale Urbano del Pineto")
    assert pb.tenuto("Riserva Naturale di Monte Mario")
    assert pb.tenuto("Parco Regionale Urbano di Aguzzano")
    assert pb.tenuto("Monumento Naturale Parco della Cellulosa")


def test_senza_nome_tenuto():
    assert pb.tenuto("")
    assert pb.tenuto(None)


def test_campionamento_ogni_40_metri():
    # quadrato di circa 400 x 400 m vicino a LAT0: perimetro 1.600 m, circa 40 punti
    pts = pb.campiona_anello(quadrato_400m())
    assert 38 <= len(pts) <= 42
    assert max(distanze_consecutive(pts)) <= 41


def test_campionamento_parte_dal_primo_vertice():
    pts = pb.campiona_anello(quadrato_400m())
    assert abs(pts[0][0] - LAT0) < 1e-9
    assert abs(pts[0][1] - 12.5) < 1e-9


def test_anello_corto_ha_almeno_due_punti():
    assert len(pb.campiona_anello(quadrato_10m())) >= 2


def test_nome_senza_mojibake_e_mai_vuoto():
    assert pb.nome_pulito("Comprensorio Santa Maria della PietÃ\xa0") == "Comprensorio Santa Maria della Pietà"
    assert pb.nome_pulito("") == "Parco"
    assert pb.nome_pulito(None) == "Parco"
    assert pb.nome_pulito("  Riserva  Naturale della  Valle ") == "Riserva Naturale della Valle"


def test_codifica_delta_in_interi_da_1e5():
    riga = pb.codifica("Parco", [(41.90000, 12.50000), (41.90012, 12.49990), (41.90020, 12.50010)])
    assert riga == ["Parco", 4190000, 1250000, 12, -10, 8, 20]


def test_codifica_decodifica_tondo():
    pts = [(41.85802, 12.49175), (41.85835, 12.49220), (41.85800, 12.49100)]
    riga = pb.codifica("X", pts)
    assert pb.decodifica(riga) == pts


def _feature(nome, lato_m=100):
    return {"properties": {"name": nome, "areamq": lato_m * lato_m},
            "geometry": {"type": "Polygon", "coordinates": [quadrato(lato_m)]}}


def test_aree_non_aperte_al_pubblico_tolte_i_casali_restano():
    feats = [_feature(n) for n in sorted(pb.NON_APERTE_AL_PUBBLICO)]
    feats += [_feature("Parco Garbatella"), _feature("Casale Ceribelli"),
              _feature("Casale Giulio Salierno"), _feature("Comprensorio Santa Maria della Pietà")]
    righe, _tolte, _aperte, _sospetti, _n, non_aperte = pb.costruisci(feats)
    nomi = [r[0] for r in righe]
    assert sorted(non_aperte) == sorted(pb.NON_APERTE_AL_PUBBLICO)
    assert len(pb.NON_APERTE_AL_PUBBLICO) == 5
    assert "Ericsson Campus" not in nomi
    assert "Giardini del Quirinale" not in nomi
    assert "Casale Ceribelli" in nomi
    assert "Casale Giulio Salierno" in nomi
    assert "Comprensorio Santa Maria della Pietà" in nomi
    assert "Parco Garbatella" in nomi


def test_nome_in_lista_non_trovato_ferma_tutto():
    feats = [_feature("Parco Garbatella")]   # nessuna delle cinque aree
    with pytest.raises(SystemExit):
        pb.costruisci(feats)
