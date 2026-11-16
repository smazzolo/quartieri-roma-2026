"""Test della rete pedonale: quali strade OSM entrano nel grafo a piedi e la data
dell'estratto scritta in indice.json. Serve pyosmium: senza, il file si salta."""

import pytest

osmium = pytest.importorskip("osmium")

import prepara_rete_pedonale as rete  # noqa: E402


def test_motorroad_fuori_anche_con_foot():
    assert not rete.percorribile({"highway": "primary", "motorroad": "yes", "foot": "yes"})


def test_veloce_senza_marciapiede_fuori():
    assert not rete.percorribile({"highway": "trunk", "foot": "yes", "maxspeed": "70"})
    assert not rete.percorribile({"highway": "secondary", "sidewalk": "no"})
    assert not rete.percorribile({"highway": "unclassified", "maxspeed": "90 km/h"})


def test_veloce_con_marciapiede_dentro():
    for lato in ("both", "left", "right", "yes", "separate"):
        assert rete.percorribile({"highway": "primary", "maxspeed": "70", "sidewalk": lato})


def test_residenziale_veloce_resta():
    assert rete.percorribile({"highway": "residential", "maxspeed": "70"})


def test_maxspeed_non_numerico_non_toglie():
    assert rete.percorribile({"highway": "primary", "maxspeed": "IT:urban"})


def test_vietata_ai_pedoni_soglie():
    assert rete.vietata_ai_pedoni({"highway": "tertiary", "maxspeed": "70"})
    assert not rete.vietata_ai_pedoni({"highway": "tertiary", "maxspeed": "50"})
    assert not rete.vietata_ai_pedoni({"highway": "primary"})


def scrivi_pbf(percorso, timestamp):
    header = osmium.io.Header()
    if timestamp:
        header.set("osmosis_replication_timestamp", timestamp)
    w = osmium.SimpleWriter(str(percorso), 1000, header)
    w.close()
    return str(percorso)


def test_data_estratto_dall_header(tmp_path):
    pbf = scrivi_pbf(tmp_path / "con.osm.pbf", "2026-11-02T21:21:26Z")
    assert rete.data_estratto(pbf) == "2026-11-02"


def test_data_estratto_senza_header_usa_il_parametro(tmp_path):
    pbf = scrivi_pbf(tmp_path / "senza.osm.pbf", None)
    assert rete.data_estratto(pbf, "2026-10-01") == "2026-10-01"


def test_data_estratto_senza_header_ne_parametro_esce(tmp_path):
    pbf = scrivi_pbf(tmp_path / "senza.osm.pbf", None)
    with pytest.raises(SystemExit):
        rete.data_estratto(pbf)


def nodo(nid):
    return (nid, 41.9 + nid * 0.001, 12.5)


def via(*ids):
    return [nodo(n) for n in ids]


def componenti(archi):
    padre = {}

    def trova(x):
        padre.setdefault(x, x)
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    for a, b, _, _ in archi:
        padre[trova(a)] = trova(b)
    return len({trova(a) for a, _, _, _ in archi})


def lat_degli_archi(archi):
    return {round(p[0], 3) for _, _, _, punti in archi for p in punti}


def test_isola_dietro_una_strada_vietata_resta_staccata():
    # Principale: 1-2, 2-3, 2-4 (3 archi). Isola P (10-11, 11-12) raggiungibile solo dalla
    # strada vietata 3-10. Frammento Q (20-21, 21-22) staccato gia' nei dati grezzi.
    vie = [
        (via(1, 2), False), (via(2, 3), False), (via(2, 4), False),
        (via(3, 10), True),
        (via(10, 11), False), (via(11, 12), False),
        (via(20, 21), False), (via(21, 22), False),
    ]
    archi = rete.costruisci_archi(vie)
    lat = lat_degli_archi(archi)
    assert {round(41.9 + n * 0.001, 3) for n in (10, 11, 12)} <= lat                        # isola P tenuta
    assert not lat & {round(41.9 + n * 0.001, 3) for n in (20, 21, 22)}                    # frammento Q buttato
    assert len(archi) == 5                                                                  # 3 + 2, niente vietata
    assert componenti(archi) == 2                                                           # principale e isola, staccate
    # id rinumerati da 0 senza buchi
    ids = {x for a, b, _, _ in archi for x in (a, b)}
    assert ids == set(range(len(ids)))


def test_senza_vietate_la_componente_maggiore_resta_una():
    vie = [(via(1, 2), False), (via(2, 3), False), (via(2, 4), False), (via(20, 21), False)]
    archi = rete.costruisci_archi(vie)
    assert len(archi) == 3 and componenti(archi) == 1
