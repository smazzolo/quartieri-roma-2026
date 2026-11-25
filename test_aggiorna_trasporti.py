"""Test di aggiorna_trasporti.py su un mini-feed finto (quello di test_gtfs.py): niente rete, niente feed vero.
prepara_gtfs.py gira davvero (come sottoprocesso, con python3 -I); l'indice no: prepara_indice_trasporti.py
lavora sulle 457 aree vere e sul mini-feed non passerebbe le sue verifiche, quindi qui e' sostituito da un
finto che scrive indice.json. rete.json invece si scrive davvero, con prepara_rete_sito di build.py. La
cartella pubblicata di notte contiene orari, rete.json e indice.json, tutti della stessa generazione."""

import json
import shutil
import urllib.error
import zipfile
from pathlib import Path

import pytest

import aggiorna_trasporti as at
import prepara_gtfs as pg
from test_gtfs import scrivi_feed

OGGI = "2026-11-12"  # giovedi': la finestra 11-18 novembre sta tutta nel calendario del mini-feed (9-22)
FERROVIE = '{"v":1,"estratto":"2026-11-02","fonte":"OpenStreetMap (ODbL)","confine":"x","linee":[],"stazioni":[]}'


def zippa(cartella_txt, zp):
    zp.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(Path(cartella_txt).glob("*.txt")):
            z.write(p, p.name)


def sporca(cartella_txt):
    """Un orario fuori posto che rompe la ricostruzione: prepara_gtfs.py si ferma."""
    st = Path(cartella_txt) / "stop_times.txt"
    righe = st.read_text().splitlines()
    righe = ["t1,07:06:00,07:06:00,S2,2,500,0" if r.startswith("t1,") and ",S2," in r else r for r in righe]
    st.write_text("\n".join(righe) + "\n")


CHIAMATE_INDICE = []


def indice_finto(cartella, log=print):
    """Come prepara_indice_trasporti.py: legge il manifest della cartella e scrive indice.json con gli stessi rif, gen e generato."""
    CHIAMATE_INDICE.append(str(cartella))
    m = json.loads((Path(cartella) / "manifest.json").read_text(encoding="utf-8"))
    (Path(cartella) / "indice.json").write_text(json.dumps({"v": 3, "rif": m["rif"], "gen": m["gen"], "generato": m["generato"],
                                                            "finto": True}), encoding="utf-8")


def file_di(cartella):
    c = Path(cartella)
    return {p.relative_to(c).as_posix(): p.read_bytes() for p in c.rglob("*") if p.is_file()}


@pytest.fixture
def amb(tmp_path, monkeypatch):
    txt = tmp_path / "txt"
    scrivi_feed(txt)
    grezzi = tmp_path / "grezzi"
    zippa(txt, grezzi / "roma" / pg.FEED["roma"].nome_zip)
    tpl = tmp_path / "repo-tpl"  # la copia interna finta
    tpl.mkdir()
    (tpl / "FORMATO.md").write_text("contratto", encoding="utf-8")
    (tpl / "ferrovie.json").write_text(FERROVIE, encoding="utf-8")
    monkeypatch.setattr(at, "TPL_INTERNA", tpl)
    monkeypatch.setattr(at, "FERROVIE", tpl / "ferrovie.json")
    monkeypatch.setattr(at, "passo_indice", indice_finto)
    CHIAMATE_INDICE.clear()
    monkeypatch.setattr(at, "PAUSE_SCARICO_S", (0,))

    class A:
        pass

    a = A()
    a.tmp, a.txt, a.grezzi, a.tpl = tmp_path, txt, grezzi, tpl
    a.out = tmp_path / "pagina" / "tpl"
    a.riep = tmp_path / "riepilogo.md"

    def lancia(*extra, feed="roma", out=True):
        argv = ["--grezzi", str(grezzi), "--feed", feed, "--data", OGGI, "--riepilogo", str(a.riep)]
        if out:
            argv += ["--out", str(a.out)]
        return at.main(argv + [str(x) for x in extra])

    a.lancia = lancia
    return a


def test_cartella_completa_e_uguale_a_prepara_gtfs(amb):
    assert amb.lancia() == at.FEED_SALTATO
    out = amb.out
    assert sorted(p.name for p in out.iterdir()) == sorted(at.FILE_PUBBLICATI + ("linee",))
    linee = json.loads((out / "linee.json").read_text(encoding="utf-8"))
    assert sorted(p.stem for p in (out / "linee").iterdir()) == sorted(L["id"] for L in linee["l"])
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert man["rif"] == OGGI and OGGI in man["date"] and man["feed"]["roma"]["date"][OGGI] == "ok"
    assert (out / "ferrovie.json").read_text(encoding="utf-8") == FERROVIE
    assert CHIAMATE_INDICE and (out / "indice.json").exists()  # di notte l'indice si rigenera coi dati nuovi
    # rete.json come lo scrive build.py, e tutto della stessa generazione
    rete = json.loads((out / "rete.json").read_text(encoding="utf-8"))
    assert rete["v"] == 3 and rete["l"] and rete["f"]
    gen = {json.loads(p.read_text(encoding="utf-8"))["gen"] for p in out.rglob("*.json") if p.name != "ferrovie.json"}
    assert gen == {man["gen"]}
    # gli stessi file che scrive prepara_gtfs.py da solo, salvo l'ora di generazione nel manifest
    diretto = amb.tmp / "diretto"
    pg.main([str(amb.grezzi), "--feed", "roma", "--data", OGGI, "--out", str(diretto)])
    a, b = file_di(out), file_di(diretto)
    for nome in ("ferrovie.json", "rete.json", "indice.json"):
        a.pop(nome)
    ma, mb = json.loads(a.pop("manifest.json")), json.loads(b.pop("manifest.json"))
    ma.pop("generato"), mb.pop("generato")
    assert a == b and ma == mb
    # niente avanzi accanto all'uscita, copia interna intatta
    assert sorted(p.name for p in out.parent.iterdir()) == ["tpl"]
    assert sorted(p.name for p in amb.tpl.iterdir()) == ["FORMATO.md", "ferrovie.json"]
    testo = amb.riep.read_text(encoding="utf-8")
    # alla prima generazione non c'e' niente con cui confrontare: si pubblica, ma con l'avviso (codice 3)
    assert "codice 3" in testo and "| roma |" in testo
    assert "nessuna generazione precedente con cui confrontare" in testo


def test_feed_rotto_lascia_l_uscita_intatta(amb):
    assert amb.lancia() == at.FEED_SALTATO
    prima = file_di(amb.out)
    sporca(amb.txt)
    zippa(amb.txt, amb.grezzi / "roma" / pg.FEED["roma"].nome_zip)
    assert amb.lancia() == at.NON_PUBBLICABILE
    assert file_di(amb.out) == prima
    assert sorted(p.name for p in amb.out.parent.iterdir()) == ["tpl"]
    testo = amb.riep.read_text(encoding="utf-8")
    assert "non pubblicabile (codice 1)" in testo and "prepara_gtfs.py" in testo and "Ricostruzione" in testo


def test_feed_rotto_alla_prima_generazione_non_crea_l_uscita(amb):
    sporca(amb.txt)
    zippa(amb.txt, amb.grezzi / "roma" / pg.FEED["roma"].nome_zip)
    assert amb.lancia() == at.NON_PUBBLICABILE
    assert not amb.out.exists() and list(amb.out.parent.iterdir()) == []


def test_feed_saltato(amb):
    assert amb.lancia(feed="roma,cotral-ferro") == at.FEED_SALTATO
    man = json.loads((amb.out / "manifest.json").read_text(encoding="utf-8"))
    assert list(man["feed"]) == ["roma"]
    assert list(man["saltati"]) == ["cotral-ferro"]  # lo scrive prepara_gtfs.py: la lente puo' dirlo
    assert "Cotral, ferrovie (cotral-ferro): nessuno zip" in amb.riep.read_text(encoding="utf-8")


def test_scarico_fallito_salta_il_feed_dopo_i_tentativi(amb, monkeypatch):
    zip_roma = amb.tmp / "roma.zip"
    shutil.move(str(amb.grezzi / "roma" / pg.FEED["roma"].nome_zip), zip_roma)
    chiamate = []

    def scarica(url, dest):
        chiamate.append(url)
        if url == pg.FEED["roma"].url:
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(zip_roma, dest)
            return dest
        raise urllib.error.URLError("rete giu'")

    monkeypatch.setattr(at, "scarica", scarica)
    assert amb.lancia("--scarica", feed="roma,cotral") == at.FEED_SALTATO
    assert chiamate.count(pg.FEED["cotral"].url) == at.TENTATIVI_SCARICO
    assert chiamate.count(pg.FEED["roma"].url) == 1
    assert "Cotral (cotral): non scaricato dopo 3 tentativi" in amb.riep.read_text(encoding="utf-8")
    man = json.loads((amb.out / "manifest.json").read_text(encoding="utf-8"))
    assert list(man["feed"]) == ["roma"] and "cotral" in man["saltati"]


def test_scarico_fallito_con_uno_zip_vecchio_non_lo_usa(amb, monkeypatch):
    vecchio = amb.grezzi / "cotral" / pg.FEED["cotral"].nome_zip
    vecchio.parent.mkdir(parents=True)
    shutil.copyfile(amb.grezzi / "roma" / pg.FEED["roma"].nome_zip, vecchio)  # uno zip qualsiasi, di ieri
    zip_roma = amb.tmp / "roma.zip"
    shutil.copyfile(amb.grezzi / "roma" / pg.FEED["roma"].nome_zip, zip_roma)

    def scarica(url, dest):
        if url == pg.FEED["roma"].url:
            shutil.copyfile(zip_roma, dest)
            return dest
        raise urllib.error.URLError("rete giu'")

    monkeypatch.setattr(at, "scarica", scarica)
    assert amb.lancia("--scarica", feed="roma,cotral") == at.FEED_SALTATO
    man = json.loads((amb.out / "manifest.json").read_text(encoding="utf-8"))
    assert list(man["feed"]) == ["roma"] and "cotral" not in man["saltati"]  # non passato a prepara_gtfs.py
    assert vecchio.exists()  # lo zip di chi lancia non si tocca


def test_senza_il_primo_feed_non_si_pubblica(amb):
    shutil.rmtree(amb.grezzi / "roma")
    assert amb.lancia(feed="roma,cotral") == at.NON_PUBBLICABILE
    assert not amb.out.exists()
    assert "il feed roma manca" in amb.riep.read_text(encoding="utf-8")


def pubblicata(amb):
    """Una generazione buona copiata a parte, come se fosse quella pubblicata ieri."""
    assert amb.lancia() == at.FEED_SALTATO
    p = amb.tmp / "pubblicata"
    shutil.copytree(amb.out, p)
    return p


def modifica(p, nome, fn):
    d = json.loads((p / nome).read_text(encoding="utf-8"))
    fn(d)
    (p / nome).write_text(json.dumps(d), encoding="utf-8")


def test_crollo_di_linee_rispetto_alla_precedente(amb):
    p = pubblicata(amb)
    prima = file_di(amb.out)
    modifica(p, "manifest.json", lambda m: m["feed"]["roma"].update(linee=m["feed"]["roma"]["linee"] * 2))
    assert amb.lancia("--precedente", p) == at.NON_PUBBLICABILE
    assert file_di(amb.out) == prima
    assert "roma: linee da" in amb.riep.read_text(encoding="utf-8")
    assert amb.lancia("--precedente", p, "--senza-confronto") == at.FEED_SALTATO


def test_crollo_di_corse_rispetto_alla_precedente(amb):
    p = pubblicata(amb)

    def raddoppia(linee):
        for L in linee["l"]:
            L["k"] = {d: 2 * n for d, n in L["k"].items()}

    modifica(p, "linee.json", raddoppia)
    assert amb.lancia("--precedente", p) == at.NON_PUBBLICABILE
    assert "roma: corse del" in amb.riep.read_text(encoding="utf-8")


def test_calo_sotto_soglia_e_rif_piu_vecchio(amb):
    p = pubblicata(amb)
    assert amb.lancia("--precedente", p) == at.OK
    assert "roma, linee: 4 -> 4 (+0,0%)" in amb.riep.read_text(encoding="utf-8")
    modifica(p, "manifest.json", lambda m: m.update(rif="2026-11-20"))
    assert amb.lancia("--precedente", p) == at.NON_PUBBLICABILE
    assert "piu' vecchia" in amb.riep.read_text(encoding="utf-8")


def test_precedente_da_url_e_ripiego_sulla_copia_interna(amb, monkeypatch):
    p = pubblicata(amb)
    chieste = []

    def da_disco(url):
        chieste.append(url)
        nome = url.split("/tpl/")[1].split("?")[0]
        return json.loads((p / nome).read_text(encoding="utf-8"))

    monkeypatch.setattr(at, "scarica_json", da_disco)
    modifica(p, "manifest.json", lambda m: m["feed"]["roma"].update(fermate=m["feed"]["roma"]["fermate"] * 2))
    assert amb.lancia("--precedente", "https://esempio.invalid/repo/tpl/") == at.NON_PUBBLICABILE
    assert chieste[0] == "https://esempio.invalid/repo/tpl/manifest.json"
    assert chieste[1].startswith("https://esempio.invalid/repo/tpl/linee.json?g=")

    def giu(url):
        raise urllib.error.URLError("404")

    monkeypatch.setattr(at, "scarica_json", giu)
    assert amb.lancia("--precedente", "https://esempio.invalid/repo/tpl/") == at.FEED_SALTATO  # non risponde e la copia interna e' vuota: avviso
    testo = amb.riep.read_text(encoding="utf-8")
    assert "la generazione pubblicata non risponde" in testo and "nessuna generazione precedente" in testo


def test_aggiorna_la_copia_interna(amb):
    assert amb.lancia("--aggiorna-copia", out=False) == at.FEED_SALTATO
    nomi = sorted(p.name for p in amb.tpl.iterdir())
    assert nomi == sorted(["FORMATO.md", "fermate.json", "ferrovie.json", "indice.json", "linee", "linee.json", "manifest.json"])
    assert (amb.tpl / "FORMATO.md").read_text(encoding="utf-8") == "contratto"
    assert (amb.tpl / "ferrovie.json").read_text(encoding="utf-8") == FERROVIE
    prima = file_di(amb.tpl)
    # di nuovo, con --out: stessi file nei due posti (la copia interna e' ora la precedente)
    assert amb.lancia("--aggiorna-copia") == at.OK
    a, b = file_di(amb.tpl), file_di(amb.out)
    a.pop("FORMATO.md")
    assert "rete.json" not in a  # rete.json va solo nella cartella pubblicata: nel sito lo scrive il build
    b.pop("rete.json")
    indice = json.loads(a["indice.json"])  # l'indice nei due posti, della stessa generazione
    assert a.keys() == b.keys() and all(a[k] == b[k] for k in a)
    man = json.loads(b["manifest.json"])
    assert (indice["rif"], indice["gen"], indice["generato"]) == (man["rif"], man["gen"], man["generato"])
    assert "corse: 8 date in comune" in amb.riep.read_text(encoding="utf-8")
    # un feed rotto non tocca la copia interna
    prima = file_di(amb.tpl)
    sporca(amb.txt)
    zippa(amb.txt, amb.grezzi / "roma" / pg.FEED["roma"].nome_zip)
    assert amb.lancia("--aggiorna-copia", out=False) == at.NON_PUBBLICABILE
    assert file_di(amb.tpl) == prima


def test_uscite_rifiutate(amb):
    assert at.main(["--grezzi", str(amb.grezzi), "--feed", "roma", "--data", OGGI, "--out", str(amb.tpl)]) == at.USO
    estranea = amb.tmp / "estranea"
    estranea.mkdir()
    (estranea / "mio.txt").write_text("non toccare")
    assert at.main(["--grezzi", str(amb.grezzi), "--feed", "roma", "--data", OGGI, "--out", str(estranea)]) == at.USO
    assert (estranea / "mio.txt").read_text() == "non toccare"
    assert at.main(["--grezzi", str(amb.grezzi), "--feed", "roma", "--data", OGGI]) == at.USO
    assert at.main(["--grezzi", str(amb.grezzi), "--feed", "nessuno", "--data", OGGI, "--out", str(amb.out)]) == at.USO
    assert not amb.out.exists()


def test_controlli_sulla_cartella(amb, monkeypatch):
    import datetime
    assert amb.lancia() == at.FEED_SALTATO
    c = amb.tmp / "copia"
    oggi = datetime.date.fromisoformat(OGGI)

    def problemi(prepara):
        if c.exists():
            shutil.rmtree(c)
        shutil.copytree(amb.out, c)
        for nome in at.FILE_SITO:  # controlla_cartella guarda la cartella prima di rete.json e indice.json
            (c / nome).unlink()
        prepara()
        r = at.Riepilogo()
        at.controlla_cartella(c, oggi, "roma", r)
        return r.problemi, r.avvisi

    assert problemi(lambda: None) == ([], [])
    assert problemi(lambda: (c / ".nascosto").write_text("x"))[0] == ["file non atteso nella cartella: .nascosto"]
    assert "file di linea non atteso: linee/intrusa.json" in problemi(lambda: (c / "linee" / "intrusa.json").write_text("{}"))[0]
    assert problemi(lambda: (c / "linee" / "10.json").unlink())[0] == ["manca il file della linea 10"]
    assert "non e' un JSON leggibile" in problemi(lambda: (c / "linee" / "10.json").write_text("{rotto"))[0][0]
    assert problemi(lambda: modifica(c, "linee/10.json", lambda d: d.update(rif="2026-11-11")))[0] == [
        "linee/10.json: rif '2026-11-11' diverso dal manifest ('2026-11-12')"]
    assert problemi(lambda: (c / "ferrovie.json").write_text("{}"))[0] == ["ferrovie.json diverso da quello del repo"]
    assert problemi(lambda: modifica(c, "manifest.json", lambda m: m["feed"]["roma"]["date"].update({OGGI: "stub"})))[0] == [
        "il feed roma non ha gli orari di oggi (stato 'stub')"]
    monkeypatch.setattr(at, "PESO_MAX_FILE", 100)
    assert any("oltre 100" in p for p in problemi(lambda: None)[0])
    monkeypatch.setattr(at, "PESO_MAX_FILE", 2_000_000)
    problemi(lambda: None)  # c torna una copia pulita, senza rete.json e indice.json
    r = at.Riepilogo()
    at.controlla_cartella(c, datetime.date(2026, 11, 13), "roma", r)
    assert "rif 2026-11-12 non e' oggi (2026-11-13)" in r.problemi


# ---------------------------------------------------------------- casi corretti, uno per test


def test_inattivita_del_repository(amb):
    p = pubblicata(amb)
    assert amb.lancia("--precedente", p, "--ultimo-commit", "2026-10-13") == at.OK  # 30 giorni: solo una nota
    testo = amb.riep.read_text(encoding="utf-8")
    assert "ultimo commit sul ramo predefinito: 2026-10-13, 30 giorni fa" in testo and "senza commit da" not in testo
    assert amb.lancia("--precedente", p, "--ultimo-commit", "2026-09-23") == at.FEED_SALTATO  # 50 giorni: avviso
    testo = amb.riep.read_text(encoding="utf-8")
    assert "senza commit da 50 giorni" in testo and "entro il 2026-11-22" in testo and "Enable workflow" in testo


def test_pubblicata_irraggiungibile_e_avviso_non_zero(amb, monkeypatch):
    assert amb.lancia("--aggiorna-copia", out=False) == at.FEED_SALTATO  # la copia interna ora c'e'
    assert amb.lancia() == at.OK  # confronto con la copia interna, chiesto: tutto bene

    def giu(url):
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(at, "scarica_json", giu)
    assert amb.lancia("--precedente", "https://esempio.invalid/repo/tpl/") == at.FEED_SALTATO
    testo = amb.riep.read_text(encoding="utf-8")
    assert "la generazione pubblicata non risponde" in testo and "roma, corse: 8 date in comune" in testo


def test_corse_non_confrontabili_danno_l_avviso(amb):
    p = pubblicata(amb)
    modifica(p, "manifest.json", lambda m: m["feed"]["roma"]["date"].update({d: "stub" for d in m["date"]}))
    assert amb.lancia("--precedente", p) == at.FEED_SALTATO
    assert "nessuna data con orari in comune" in amb.riep.read_text(encoding="utf-8")
    shutil.rmtree(p)
    p = pubblicata(amb)
    (p / "linee.json").unlink()
    assert amb.lancia("--precedente", p) == at.FEED_SALTATO
    assert "corse confrontate solo sui totali" in amb.riep.read_text(encoding="utf-8")


def test_blocco_dice_cosa_resta_online_e_come_rilanciare(amb):
    p = pubblicata(amb)
    modifica(p, "manifest.json", lambda m: m["feed"]["roma"].update(linee=m["feed"]["roma"]["linee"] * 2))
    assert amb.lancia("--precedente", p) == at.NON_PUBBLICABILE
    testo = amb.riep.read_text(encoding="utf-8")
    assert "Cosa resta online:" in testo
    assert "fino al 2026-11-18 compreso: restano 7 giorni, oggi compreso" in testo  # finestra 11-18, oggi 12
    assert "Il blocco non si risolve da solo" in testo and "Salta il confronto" in testo and "--senza-confronto" in testo
    # un feed rotto non e' un blocco del confronto: resta la scadenza, non il consiglio di saltare il confronto
    sporca(amb.txt)
    zippa(amb.txt, amb.grezzi / "roma" / pg.FEED["roma"].nome_zip)
    assert amb.lancia("--precedente", p) == at.NON_PUBBLICABILE
    testo = amb.riep.read_text(encoding="utf-8")
    assert "restano 7 giorni" in testo and "Il blocco non si risolve da solo" not in testo


def L(id_, t, a, k, fo="roma", nd=None):
    linea = {"id": id_, "t": t, "a": a, "fo": fo, "k": k}
    if nd:
        linea["nd"] = nd
    return linea


def prec_e_nuova(prima, dopo, date, gestori=None, stati=None):
    stati = stati or {d: "ok" for d in date}
    feed = lambda: {"roma": {"linee": 10, "fermate": 10, "date": dict(stati), "gestori": dict(gestori or {})}}
    pman = {"v": 2, "rif": date[1], "generato": "x", "date": list(date), "feed": feed()}
    man = {"v": 2, "rif": date[1], "generato": "y", "date": list(date), "feed": feed()}
    return {"man": pman, "linee": {"l": prima}, "come": "prova", "pubblicata": True, "ripiego": False}, man, {"l": dopo}


D3 = ["2026-11-10", "2026-11-11", "2026-11-12"]


def test_confronto_per_tipo_e_gestore():
    k = lambda n: {d: n for d in D3}
    bus = [L(f"b{i}", "bus", "Atac", k(400)) for i in range(10)]          # 4.000 corse al giorno
    tram = [L(f"t{i}", "tram", "Atac", k(70)) for i in range(5)]          # 350: il 8% del feed
    troiani = [L(f"r{i}", "bus", "Troiani", k(60)) for i in range(4)]     # 240
    tutto = bus + tram + troiani

    def esito(prima, dopo, **kw):
        prec, man, linee = prec_e_nuova(prima, dopo, D3, **kw)
        r = at.Riepilogo()
        at.confronta(prec, man, linee, r)
        return r.problemi, r

    assert esito(tutto, tutto)[0] == []
    # tutti i tram spariti in una data: il feed perde l'8% (sotto il 25%), il tipo tram il 100%
    senza_tram = bus + [L(f"t{i}", "tram", "Atac", {**k(70), "2026-11-11": 0}) for i in range(5)] + troiani
    problemi = esito(tutto, senza_tram)[0]
    assert problemi == ["roma, tipo tram: corse del 2026-11-11 da 350 a 0, calo oltre il 50%"]
    # un gestore intero perso: bloccato
    senza_troiani = bus + tram + [L(f"r{i}", "bus", "Troiani", {}) for i in range(4)]
    assert all("gestore Troiani" in p for p in esito(tutto, senza_troiani)[0]) and len(esito(tutto, senza_troiani)[0]) == 3
    # ...ma se il suo calendario e' finito le sue linee hanno nd "assente": non e' un crollo
    finito = bus + tram + [L(f"r{i}", "bus", "Troiani", {}, nd={d: "assente" for d in D3}) for i in range(4)]
    assert esito(tutto, finito)[0] == []
    assert esito(tutto, senza_troiani, gestori={"Troiani": "2026-11-09", "Atac": "2026-12-16"})[0] == []  # oltre l'orizzonte
    # i tram che ripartono (da 0 a 70 corse): un aumento, mai un blocco
    fermi = bus + [L(f"t{i}", "tram", "Atac", {}) for i in range(5)] + troiani
    assert esito(fermi, tutto)[0] == []
    # linee-data incerte (anche uno stato nuovo, mai visto) fuori da tutte e due le parti
    incerti = bus + [L(f"t{i}", "tram", "Atac", {}, nd={d: "notte incerta" for d in D3}) for i in range(5)] + troiani
    assert esito(tutto, incerti)[0] == []
    # un gruppo sotto MIN_CORSE_GRUPPO non si confronta: un gestore da 60 corse che le perde tutte
    piccolo = bus + tram + [L("x", "bus", "Piccolo", k(60))]
    assert esito(piccolo, bus + tram + [L("x", "bus", "Piccolo", {})])[0] == []
    # il confronto riporta il gruppo peggiore
    r = esito(tutto, tutto)[1]
    assert any("corse per tipo e gestore: 3 date in comune" in c for c in r.confronto)


def test_campi_facoltativi_nuovi_non_si_rifiutano(amb):
    import datetime
    assert amb.lancia() == at.FEED_SALTATO
    c = amb.tmp / "nuovi"
    shutil.copytree(amb.out, c)
    for nome in at.FILE_SITO:  # controlla_cartella guarda la cartella prima di rete.json e indice.json
        (c / nome).unlink()
    for f in ["manifest.json", "linee.json", "fermate.json"] + [f"linee/{p.name}" for p in (c / "linee").iterdir()]:
        modifica(c, f, lambda d: d.update(gen="2026-11-12T04:23:10+01:00#1"))
    modifica(c, "manifest.json", lambda m: m["feed"]["roma"].update(pagina="https://esempio.invalid/fonte"))

    def nd_nuovo(linee):
        linee["l"][0]["nd"] = {OGGI: "notte incerta"}

    modifica(c, "linee.json", nd_nuovo)
    r = at.Riepilogo()
    at.controlla_cartella(c, datetime.date.fromisoformat(OGGI), "roma", r)
    assert r.problemi == [] and r.avvisi == []
    # gen e' l'identificativo del giro: se il manifest lo ha, deve essere lo stesso in ogni file
    modifica(c, "linee/10.json", lambda d: d.update(gen="un altro giro"))
    r = at.Riepilogo()
    at.controlla_cartella(c, datetime.date.fromisoformat(OGGI), "roma", r)
    assert r.problemi == ["linee/10.json: gen 'un altro giro' diverso dal manifest ('2026-11-12T04:23:10+01:00#1')"]


def test_il_workflow_taglia_il_riepilogo_senza_spezzare_caratteri(tmp_path):
    yaml = pytest.importorskip("yaml")
    import subprocess
    w = yaml.safe_load((Path(at.__file__).parent / ".github" / "workflows" / "aggiorna-trasporti.yml").read_text(encoding="utf-8"))
    passo = next(s for s in w["jobs"]["genera"]["steps"] if s.get("id") == "aggiorna")["run"]
    finto = tmp_path / "repo"
    finto.mkdir()
    (finto / "aggiorna_trasporti.py").write_text(
        "import sys\na = sys.argv\nopen(a[a.index('--riepilogo') + 1], 'w', encoding='utf-8').write('x' + 'è' * 40000)\nsys.exit(3)\n",
        encoding="utf-8")
    rt = tmp_path / "rt"
    rt.mkdir()
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "RUNNER_TEMP": str(rt), "GITHUB_OUTPUT": str(tmp_path / "out"),
           "GITHUB_STEP_SUMMARY": str(tmp_path / "sum"), "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1",
           "FEED": "roma", "SENZA_CONFRONTO": "no", "BASE_URL": "https://esempio.invalid/r"}
    subprocess.run(["bash", "-e", "-c", "git init -q . && git -c user.name=t -c user.email=t@e.invalid commit -q --allow-empty -m x && " + passo],
                   cwd=finto, env=env, check=True)
    uscita = (tmp_path / "out").read_bytes()
    testo = uscita.decode("utf-8")  # niente carattere spezzato: si decodifica
    corpo = testo.split("riepilogo<<", 1)[1]
    assert "codice=3" in testo and len(corpo.encode("utf-8")) < 61000 and "riepilogo tagliato" in corpo


def test_indice_fermo_non_aggiorna_niente(amb, monkeypatch):
    assert amb.lancia("--aggiorna-copia") == at.FEED_SALTATO
    tpl, out = file_di(amb.tpl), file_di(amb.out)

    def indice_fermo(cartella, log=print):
        raise at.NonPubblicabile(("prepara_indice_trasporti.py", ["ERRORE: dati incompleti"], "prepara_indice_trasporti.py e' "
                                  "uscito con codice 1: copia interna non aggiornata"))

    monkeypatch.setattr(at, "passo_indice", indice_fermo)
    assert amb.lancia("--aggiorna-copia") == at.NON_PUBBLICABILE
    assert file_di(amb.tpl) == tpl and file_di(amb.out) == out  # ne' la copia interna ne' l'uscita a meta'
    assert sorted(p.name for p in amb.out.parent.iterdir()) == ["tpl"]
    assert not [p for p in amb.tpl.iterdir() if p.name.startswith(".")]
    assert "dati incompleti" in amb.riep.read_text(encoding="utf-8")
    # anche di notte (senza --aggiorna-copia) un indice fermo ferma la pubblicazione: la copia remota deve essere
    # completa e di una generazione sola, quindi resta online quella di prima
    assert amb.lancia() == at.NON_PUBBLICABILE
    assert file_di(amb.out) == out

    def indice_di_un_altro_giro(cartella, log=print):
        (Path(cartella) / "indice.json").write_text('{"v":3,"rif":"2026-11-01","generato":"x"}', encoding="utf-8")

    monkeypatch.setattr(at, "passo_indice", indice_di_un_altro_giro)
    assert amb.lancia("--aggiorna-copia") == at.NON_PUBBLICABILE
    assert file_di(amb.tpl) == tpl
    assert "indice.json ha rif '2026-11-01'" in amb.riep.read_text(encoding="utf-8")


def test_saltati_nella_forma_nuova_e_in_quella_di_prima():
    nuova = {"saltati": {"cotral": {"nome": "Cotral", "motivo": "Feed cotral: nessuna data della finestra ha orari"}}}
    vecchia = {"saltati": {"cotral": "Feed cotral: nessuna data della finestra ha orari"}}
    attesa = {"cotral": ("Cotral", "Feed cotral: nessuna data della finestra ha orari")}
    assert at.voci_saltati(nuova) == attesa and at.voci_saltati(vecchia) == attesa
    assert at.voci_saltati({"esclusi": {"cotral": "scaduto"}}) == {"cotral": ("Cotral", "scaduto")}
    assert at.voci_saltati({"saltati": {}}) == {} and at.voci_saltati({}) == {}
    assert at.voci_saltati({"saltati": {"x": {"motivo": "m"}}}) == {"x": ("x", "m")}  # senza nome: la chiave


def test_riepilogo_col_nome_del_manifest(amb, monkeypatch):
    """prepara_gtfs.py che scrive saltati nella forma nuova: il riepilogo usa il nome e il motivo."""
    vero = at.passo_gtfs

    def gtfs_e_saltati_nuovi(grezzi, feed, oggi, cartella, log=print):
        vero(grezzi, feed, oggi, cartella, log)
        m = json.loads((Path(cartella) / "manifest.json").read_text(encoding="utf-8"))
        m["saltati"] = {"cotral": {"nome": "Cotral", "motivo": "Feed cotral: nessuna data della finestra ha orari"}}
        (Path(cartella) / "manifest.json").write_text(json.dumps(m), encoding="utf-8")

    monkeypatch.setattr(at, "passo_gtfs", gtfs_e_saltati_nuovi)
    assert amb.lancia() == at.FEED_SALTATO
    testo = amb.riep.read_text(encoding="utf-8")
    assert "- Cotral (cotral): saltato da prepara_gtfs.py: Feed cotral: nessuna data della finestra ha orari" in testo


def test_rete_nella_copia_remota_e_stessa_generazione(amb, monkeypatch):
    """La cartella pubblicata ha rete.json (formato 3, da build.py) della generazione del manifest; un file di
    un'altra generazione, uno in piu' o rete.json che non si scrive fermano la pubblicazione."""
    import build
    assert amb.lancia() == at.FEED_SALTATO
    out = amb.out
    prima = file_di(out)
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    rete = json.loads((out / "rete.json").read_text(encoding="utf-8"))
    attesa = build.prepara_rete_sito(out)
    assert rete == json.loads(json.dumps(attesa)) and (rete["gen"], rete["rif"]) == (man["gen"], man["rif"])

    # un indice di un'altra generazione (stesso rif e generato, gen diverso): niente pubblicazione
    def indice_altro_gen(cartella, log=print):
        indice_finto(cartella, log)
        modifica(Path(cartella), "indice.json", lambda d: d.update(gen="20260101000000"))

    monkeypatch.setattr(at, "passo_indice", indice_altro_gen)
    assert amb.lancia() == at.NON_PUBBLICABILE
    assert "indice.json ha gen '20260101000000'" in amb.riep.read_text(encoding="utf-8")
    assert file_di(out) == prima
    monkeypatch.setattr(at, "passo_indice", indice_finto)

    # rete.json che non si scrive (dati non validi per la lente): niente pubblicazione, issue col motivo
    def rete_rotta(cartella):
        raise ValueError("versione dei dati (attesa 2)")

    monkeypatch.setattr(build, "prepara_rete_sito", rete_rotta)
    assert amb.lancia() == at.NON_PUBBLICABILE
    assert "rete.json non si scrive" in amb.riep.read_text(encoding="utf-8")
    assert file_di(out) == prima


def test_controlla_pubblicazione(amb):
    assert amb.lancia() == at.FEED_SALTATO
    c = amb.tmp / "verifica"
    shutil.copytree(amb.out, c)
    riep = at.Riepilogo()
    assert at.controlla_pubblicazione(c, riep) and not riep.problemi
    # un file di linea di un'altra generazione
    primo = sorted((c / "linee").iterdir())[0]
    modifica(c / "linee", primo.name, lambda d: d.update(gen="20260101000000"))
    riep = at.Riepilogo()
    assert not at.controlla_pubblicazione(c, riep)
    assert any(f"linee/{primo.stem}.json: gen" in p for p in riep.problemi)
    shutil.rmtree(c)
    # rete.json mancante, o di un altro formato
    shutil.copytree(amb.out, c)
    (c / "rete.json").unlink()
    riep = at.Riepilogo()
    assert not at.controlla_pubblicazione(c, riep) and "manca rete.json nella cartella da pubblicare" in riep.problemi
    shutil.rmtree(c)
    shutil.copytree(amb.out, c)
    modifica(c, "rete.json", lambda d: d.update(v=2))
    riep = at.Riepilogo()
    assert not at.controlla_pubblicazione(c, riep) and "rete.json: v = 2, atteso 3" in riep.problemi
