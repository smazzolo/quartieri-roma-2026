"""Test di quello che il build mette nel sito per la lente Trasporti (build.py, prepara_rete_sito,
tpl_orari_sito e copia_tpl): tpl/rete.json (formato 3, rete e fermate raggruppate) e, dal quarto giro,
tpl/manifest.json e tpl/linee/<id>.json con gli orari, tutti della stessa generazione. Su una cartella
finta e sui dati veri di data/tpl/."""

import json
import shutil
from pathlib import Path

import pytest

import build


def _scrivi(cartella, nome, dati):
    p = cartella / nome
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(dati), encoding="utf-8")


FEED = {"roma": {"nome": "Roma Servizi per la Mobilità", "fonte": "Roma Servizi per la Mobilità / Roma Capitale, GTFS, CC BY-SA 4.0",
                 "licenza": "CC BY-SA 4.0", "pagina": "https://dati.comune.roma.it/catalog/dataset/c_h501-d-9000", "data": "2026-11-19"}}


def _finta(tmp_path, ferrovie=True):
    gen = {"v": 2, "rif": "2026-11-23", "gen": "20261122233458"}
    _scrivi(tmp_path, "manifest.json", dict(gen, generato="2026-11-22T23:34:58+01:00", feed=FEED))
    linee = [
        {"id": "MEA", "t": "metro", "s": [], "n": "Anagnina / Battistini", "a": "Atac", "fo": "roma", "c": "E27439", "k": {"2026-11-23": 5}, "g": [[4190000, 1250000, 10, 10]]},
        {"id": "64", "t": "bus", "s": [], "n": "S. Pietro / Termini", "a": "Atac", "fo": "roma", "c": "", "k": {"2026-11-23": 5}, "g": [[4190000, 1250000, 10, 10]]},
        {"id": "5", "t": "tram", "s": [], "n": "", "a": "Atac", "fo": "roma", "c": "", "k": {}, "g": []},   # nessuna corsa: fuori
        {"id": "n8", "t": "bus", "s": ["notturna"], "n": "Venezia / Casaletto", "a": "Atac", "fo": "roma", "c": "", "k": {"2026-11-23": 2}, "g": []},
        {"id": "fer-metromare", "t": "treno", "s": [], "n": "Porta San Paolo / Cristoforo Colombo", "a": "Cotral", "fo": "roma", "c": "", "k": {"2026-11-23": 9}, "g": [], "sg": "Metromare"},
    ]
    _scrivi(tmp_path, "linee.json", dict(gen, l=linee))
    # due paline "P.za Venezia" a 80 m (una fermata), una omonima lontana, una diversa vicina
    fermate = [
        ["70078", "P.za Venezia", 4189600, 1248250, [1, 3]],
        ["70079", "P.za Venezia", 4189670, 1248250, [1, 2]],
        ["90000", "P.za Venezia", 4199600, 1258250, [1]],
        ["70100", "Ara Coeli", 4189620, 1248260, [0]],
    ]
    _scrivi(tmp_path, "fermate.json", dict(gen, f=fermate))
    _scrivi(tmp_path, "linee/64.json", dict(gen, id="64", p=[
        {"d": 0, "h": "Termini", "f": ["70078", "70100", "90000"]},
        {"d": 1, "h": "S. Pietro", "f": ["90000", "70079"]},                     # 70079 ultima: si scende e basta
        {"d": 1, "h": "Porta Cavalleggeri", "f": ["90000", "70079"], "ap": [0, 1]},   # prosegue oltre: li' si sale
    ]))
    _scrivi(tmp_path, "linee/n8.json", dict(gen, id="n8", p=[{"d": 0, "h": "Casaletto", "f": ["70078", "70100"]}]))
    _scrivi(tmp_path, "linee/MEA.json", dict(gen, id="MEA", p=[{"d": 0, "h": "Battistini", "f": ["70100", "90000"]}]))
    if ferrovie:
        _scrivi(tmp_path, "ferrovie.json", {"v": 1, "estratto": "2026-11-02", "fonte": "OpenStreetMap (ODbL), estratto Geofabrik", "confine": "x",
                                             "linee": [
                                                 {"id": "fer-fl1", "t": "treno", "sigla": "FL1", "nome": "Orte - Fiumicino Aeroporto", "gestore": "Trenitalia",
                                                  "colore": "007663", "stato": "attiva", "nota": "", "orario": "https://www.trenitalia.com/x", "g": [[4180577, 1230943, 10, 10]]},
                                                 {"id": "fer-metromare", "t": "treno", "sigla": "Metromare", "nome": "Roma - Lido", "gestore": "Cotral",
                                                  "colore": "C8A200", "stato": "attiva", "nota": "", "orario": "https://www.cotralspa.it/x", "g": []},
                                                 {"id": "fer-tc", "t": "treno", "sigla": "TC", "nome": "Termini - Centocelle", "gestore": "Atac",
                                                  "colore": "", "stato": "sospesa", "nota": "Lavori", "orario": "", "g": []}],
                                             "stazioni": [
                                                 {"id": "fer-tuscolana", "nome": "Tuscolana", "lat": 41.88, "lon": 12.52, "linee": ["fer-fl1"], "stato": "attiva", "nota": ""},
                                                 {"id": "fer-acilia", "nome": "Acilia", "lat": 41.78, "lon": 12.36, "linee": ["fer-metromare"], "stato": "attiva", "nota": ""},
                                                 {"id": "fer-alessi", "nome": "Alessi", "lat": 41.88, "lon": 12.53, "linee": ["fer-tc"], "stato": "sospesa", "nota": ""}]})
    return tmp_path


def test_gruppi_stesso_nome_vicine(tmp_path):
    r = build.prepara_rete_sito(_finta(tmp_path))
    paline = sorted(tuple(sorted(f[3])) for f in r["f"] if f[5:6] != [1])
    assert ("70078", "70079") in paline          # stesso nome entro 250 m: una fermata
    assert ("90000",) in paline                  # stesso nome ma a 1,4 km: un'altra
    assert ("70100",) in paline                  # vicina ma con un altro nome: un'altra


def test_linee_senza_corse_fuori_e_indici_rifatti(tmp_path):
    r = build.prepara_rete_sito(_finta(tmp_path))
    ids = [l["id"] for l in r["l"]]
    assert "5" not in ids
    per_id = {l["id"]: i for i, l in enumerate(r["l"])}
    venezia = next(f for f in r["f"] if "70078" in f[3])
    assert sorted(x[0] for x in venezia[4]) == sorted([per_id["64"], per_id["n8"]])
    assert r["l"][per_id["n8"]]["k"] == "nott"
    assert "orari" not in json.dumps(r) and all("fq" not in l and "b" not in l for l in r["l"])


def test_destinazioni_dal_percorso(tmp_path):
    r = build.prepara_rete_sito(_finta(tmp_path))
    per_id = {l["id"]: i for i, l in enumerate(r["l"])}
    venezia = next(f for f in r["f"] if "70078" in f[3])
    dest = dict((li, d) for li, d in venezia[4])
    # Termini dalla 70078; S. Pietro no (alla 70079 quella corsa finisce); Porta Cavalleggeri si' (prosegue)
    assert dest[per_id["64"]] == "Termini · Porta Cavalleggeri"
    assert dest[per_id["n8"]] == "Casaletto"


def test_ferrovie_gemelle_e_stazioni(tmp_path):
    r = build.prepara_rete_sito(_finta(tmp_path))
    per_id = {l["id"]: l for l in r["l"]}
    # la gemella con orari prende colore e pagina, non si duplica
    assert [l["id"] for l in r["l"]].count("fer-metromare") == 1
    assert per_id["fer-metromare"]["c"] == "C8A200" and per_id["fer-metromare"]["url"].startswith("https://")
    assert per_id["fer-fl1"]["k"] == "treno" and per_id["fer-fl1"]["n"] == "Orte / Fiumicino Aeroporto"
    assert per_id["fer-tc"]["st"] == "sospesa" and per_id["fer-tc"]["nota"] == "Lavori"
    stazioni = {f[0]: f for f in r["f"] if f[5:6] == [1]}
    assert "Acilia" not in stazioni                        # servita solo dalla gemella con orari
    assert stazioni["Tuscolana"][4][0][1] == "Orte · Fiumicino Aeroporto"
    assert stazioni["Alessi"][6] == "sospesa"
    assert r["ferrovie"]["estratto"] == "2026-11-02"


def test_senza_ferrovie(tmp_path):
    r = build.prepara_rete_sito(_finta(tmp_path, ferrovie=False))
    assert r["ferrovie"] is None and not any(f[5:6] == [1] for f in r["f"])


def test_generazioni_diverse_rifiutate(tmp_path):
    c = _finta(tmp_path)
    d = json.loads((c / "fermate.json").read_text())
    d["gen"] = "20260101000000"
    (c / "fermate.json").write_text(json.dumps(d))
    with pytest.raises(ValueError):
        build.prepara_rete_sito(c)


def test_vercel_con_e_senza_pagina():
    con = build.config_vercel(trasporti=True)
    senza = build.config_vercel(trasporti=False)
    assert {"source": "/trasporti", "destination": "/trasporti/index.html"} in con["rewrites"]
    assert not any(r["source"] == "/trasporti" for r in senza["rewrites"])
    assert any(h["source"] == "/tpl/(.*)" for h in con["headers"])


@pytest.mark.skipif(not (build.TPL_SRC / "manifest.json").exists(), reason="senza data/tpl/")
def test_dati_veri():
    r = build.prepara_rete_sito()
    per_id = {l["id"]: i for i, l in enumerate(r["l"])}
    assert {"MEA", "MEB", "MEC"} <= set(per_id)
    venezia = max((f for f in r["f"] if f[0] == "P.za Venezia"), key=lambda f: len(f[3]))
    assert len(venezia[3]) >= 6
    sigle = {r["l"][li]["id"] for li, _ in venezia[4]}
    assert {"40", "64", "70", "H"} <= sigle
    assert all(d for li, d in venezia[4] if r["l"][li]["id"] == "64")
    assert len(json.dumps(r, separators=(",", ":"), ensure_ascii=False).encode()) < 4_000_000


def test_destinazioni_solo_dai_file_della_stessa_generazione(tmp_path):
    c = _finta(tmp_path)
    d = json.loads((c / "linee/64.json").read_text())
    d["gen"] = "20260101000000"
    (c / "linee/64.json").write_text(json.dumps(d))
    r = build.prepara_rete_sito(c)
    per_id = {l["id"]: i for i, l in enumerate(r["l"])}
    venezia = next(f for f in r["f"] if "70078" in f[3])
    assert dict((li, d) for li, d in venezia[4])[per_id["64"]] == ""   # mai mischiare: niente destinazioni da un altro giro


def test_orari_di_un_altra_generazione_restano_fuori(tmp_path):
    # Sulla cartella finta il controllo di generazione viene prima della pulizia campo per campo.
    c = _finta(tmp_path)
    gen = {"v": 2, "rif": "2026-11-23", "gen": "20261122233458"}
    for i in ("5", "fer-metromare"):   # un file per ogni linea di linee.json, come li scrive prepara_gtfs.py
        _scrivi(c, "linee/" + i + ".json", dict(gen, id=i, p=[]))
    d = json.loads((c / "linee/n8.json").read_text())
    d["gen"] = "20260101000000"
    (c / "linee/n8.json").write_text(json.dumps(d))
    man, motivo = build.tpl_orari_sito(c)
    assert man is None and "n8" in motivo and "20260101000000" in motivo
    (c / "linee/n8.json").unlink()
    man, motivo = build.tpl_orari_sito(c)
    assert man is None and motivo == "manca il file della linea n8"
    # rete.json di un'altra generazione del manifest
    man, motivo = build.tpl_orari_sito(_finta(tmp_path / "b"), rete={"gen": "20260101000000", "rif": "2026-11-23"})
    assert man is None and "generazioni diverse" in motivo


VERI = build.TPL_SRC / "manifest.json"


@pytest.fixture
def sito(tmp_path, monkeypatch):
    """Una copia di data/tpl/ e un dist/tpl/ finti: copia_tpl() scrive li'."""
    src = tmp_path / "tpl-src"
    shutil.copytree(build.TPL_SRC, src)
    out = tmp_path / "dist" / "tpl"
    monkeypatch.setattr(build, "TPL_SRC", src)
    monkeypatch.setattr(build, "TPL_OUT", out)
    monkeypatch.setattr(build, "TPL_RETE_OUT", out / "rete.json")
    monkeypatch.setattr(build, "TPL_MANIFEST_OUT", out / "manifest.json")
    monkeypatch.setattr(build, "TPL_LINEE_OUT", out / "linee")
    monkeypatch.setattr(build, "check_zero_footprint", lambda *a, **k: 0)
    return src, out


def _cambia(f, **campi):
    d = json.loads(f.read_text(encoding="utf-8"))
    d.update(campi)
    f.write_text(json.dumps(d), encoding="utf-8")


@pytest.mark.skipif(not VERI.exists(), reason="senza data/tpl/")
def test_file_per_linea_nel_sito_stessa_generazione(sito):
    src, out = sito
    versione, orari = build.copia_tpl()
    assert orari is True
    ids = [l["id"] for l in json.loads((src / "linee.json").read_text(encoding="utf-8"))["l"]]
    assert sorted(p.stem for p in (out / "linee").iterdir()) == sorted(ids)
    assert sorted(p.name for p in out.iterdir()) == ["linee", "manifest.json", "rete.json"]   # niente linee.json ne' fermate.json
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    rete = json.loads((out / "rete.json").read_text(encoding="utf-8"))
    assert man["v"] == 2 and rete["v"] == 3 and (man["gen"], man["rif"]) == (rete["gen"], rete["rif"])
    assert {json.loads(p.read_text(encoding="utf-8"))["gen"] for p in (out / "linee").iterdir()} == {man["gen"]}
    # un file di linea come lo legge la lente: percorsi, blocchi e date dei blocchi
    l64 = json.loads((out / "linee" / "64.json").read_text(encoding="utf-8"))
    assert l64["id"] == "64" and l64["p"] and l64["b"] and set(l64["bd"]) <= set(man["date"])
    # l'hash (?v= di tutti i file di tpl/) cambia anche se cambia solo un file di linea
    tutti = [out / "rete.json", out / "manifest.json"] + list((out / "linee").iterdir())
    assert versione == build.hash_corto(tutti)
    assert versione != build.hash_corto([out / "rete.json"])


@pytest.mark.skipif(not VERI.exists(), reason="senza data/tpl/")
def test_gen_diversa_niente_orari_e_avviso(sito, capsys):
    src, out = sito
    _cambia(src / "linee" / "64.json", gen="20260101000000")
    versione, orari = build.copia_tpl()
    assert versione and orari is False
    assert sorted(p.name for p in out.iterdir()) == ["rete.json"]   # rete e fermate si', orari no
    testo = capsys.readouterr().out
    assert "ATTENZIONE: orari dei trasporti fuori dal sito" in testo and "64" in testo
    assert versione == build.hash_corto([out / "rete.json"])


@pytest.mark.skipif(not VERI.exists(), reason="senza data/tpl/")
def test_file_di_linea_mancante_niente_orari(sito):
    src, out = sito
    (src / "linee" / "64.json").unlink()
    _, orari = build.copia_tpl()
    assert orari is False and not (out / "manifest.json").exists() and not (out / "linee").exists()


@pytest.mark.skipif(not VERI.exists(), reason="senza data/tpl/")
def test_file_di_linea_rotto_ferma_il_build(sito):
    # stessa generazione ma fatto male (blocchi che non tornano con le corse di linee.json): e' un errore, non un ripiego
    src, out = sito
    f = src / "linee" / "64.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["bd"] = {}
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        build.copia_tpl()
    assert "linea 64" in str(e.value)


@pytest.mark.skipif(not VERI.exists(), reason="senza data/tpl/")
def test_manifest_di_un_altra_generazione_ferma_il_build(sito):
    # manifest e linee.json/fermate.json di giri diversi: rete.json non si puo' scrivere, il build si ferma
    src, out = sito
    _cambia(src / "manifest.json", gen="20260101000000")
    with pytest.raises(SystemExit):
        build.copia_tpl()
