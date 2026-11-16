import json
import shutil
import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import build  # noqa: E402


def intestazioni_generali(config):
    return {h["key"]: h["value"] for h in config["headers"][0]["headers"]}


def test_anteprima_ha_x_robots_tag():
    gen = intestazioni_generali(build.config_vercel(produzione=False))
    assert gen["X-Robots-Tag"] == "noindex, nofollow"


def test_produzione_toglie_x_robots_tag():
    gen = intestazioni_generali(build.config_vercel(produzione=True))
    assert "X-Robots-Tag" not in gen


@pytest.mark.parametrize("produzione", [False, True])
def test_header_di_sicurezza(produzione):
    cfg = build.config_vercel(produzione)
    gen = intestazioni_generali(cfg)
    assert gen["X-Content-Type-Options"] == "nosniff"
    assert gen["Referrer-Policy"] == "strict-origin-when-cross-origin"
    csp = gen["Content-Security-Policy-Report-Only"]
    assert "font-src 'self' data:" in csp and "tile.openstreetmap.org" in csp
    assert "frame-ancestors" not in csp
    assert "X-Frame-Options" not in json.dumps(cfg)


def test_produzione_toglie_il_meta_noindex():
    html = "<head>\n" + build.META_NOINDEX + "\n<title>x</title></head>"
    out = build.senza_noindex(html)
    assert "noindex" not in out and "<title>x</title>" in out


def test_senza_noindex_fallisce_se_il_meta_manca():
    with pytest.raises(SystemExit):
        build.senza_noindex("<head></head>")


def test_template_ha_il_meta_noindex():
    assert build.META_NOINDEX in (BASE / "mappa-quartieri.template.html").read_text(encoding="utf-8")


def test_produzione_fallisce_senza_rete(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "RETE_SRC", tmp_path / "manca")
    monkeypatch.setattr(build, "RETE_OUT", tmp_path / "out" / "rete")
    monkeypatch.setattr(build, "QUINDICI_VECCHIO_OUT", tmp_path / "out" / "v.json")
    with pytest.raises(SystemExit):
        build.copia_rete(produzione=True)
    assert build.copia_rete(produzione=False) is None


def test_produzione_fallisce_senza_rete_bici(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "RETE_BICI_SRC", tmp_path / "manca")
    monkeypatch.setattr(build, "RETE_BICI_OUT", tmp_path / "out" / "rete-bici")
    with pytest.raises(SystemExit):
        build.copia_rete_bici(produzione=True)
    # Per scelta (--senza-bici) o in anteprima esce col solo "a piedi".
    assert build.copia_rete_bici(produzione=True, senza_bici=True) is None
    assert build.copia_rete_bici(produzione=False) is None


def test_licenze_presenti():
    assert "BSD 2-Clause" in (BASE / "vendor" / "leaflet" / "LICENSE").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE" in (BASE / "vendor" / "fonts" / "OFL.txt").read_text(encoding="utf-8")
    terzi = (BASE / "THIRD_PARTY.md").read_text(encoding="utf-8")
    righe = [r for r in terzi.splitlines() if r.startswith("|")]

    def riga(chiave):
        trovate = [r for r in righe if chiave in r]
        assert trovate, "THIRD_PARTY.md: manca la voce %r" % chiave
        return trovate[0]

    biciplan = riga("Biciplan: tratte")
    assert "Roma Servizi per la Mobilità" in biciplan and "non dichiarata" in biciplan and "attribuzione" in biciplan
    piste = riga("Piste ciclabili gennaio 2023")
    assert "CC BY 4.0" in piste and "Roma Servizi per la Mobilità" in piste
    istat = riga("ISTAT")
    assert "CC BY 4.0" in istat and "creativecommons.org/licenses/by/4.0" in istat
    assert "istantanee" in terzi and "ODbL" in riga("istantanee")
    # la mappa dice dove stanno le fonti della lente Ciclabili
    modello = (BASE / "mappa-quartieri.template.html").read_text(encoding="utf-8")
    cose = modello[modello.index('id="about-panel"'):modello.index('<div id="tour-veil"')]
    fonte = cose[cose.index('id="fonte-ciclabili"'):]
    fonte = fonte[:fonte.index("</p>")]
    assert fonte.count("https://creativecommons.org/licenses/by/4.0/deed.it") == 2 and fonte.count(">CC BY 4.0</a>") == 2
    assert "senza modifiche" in fonte and "con rielaborazioni" not in fonte
    assert "Ciclabili" in cose and "Biciplan" in cose and "ISTAT" in cose and "Roma Servizi per la Mobilit&agrave;" in cose


def test_copertura_in_cache_lunga():
    sorgenti = [h["source"] for h in build.config_vercel(False)["headers"]]
    assert "/copertura/(.*)" in sorgenti


RIEPILOGO_PROVA = {"abitanti": 120, "toccati": 120, "quota": 100.0, "toccati_lento": 120, "quota_lento": 100.0,
                   "media_unica": 0, "per_categoria": {"nido": 120, "salute": 0}}


def _copertura_v2(**sovrascrivi):
    base = {"versione": 2,
            "esagono": {"lato": 144, "lat0": 41.9, "lon0": 12.5, "kx": 82900, "ky": 110540},
            "categorie": ["nido", "salute"], "conta": ["nido"], "unita": "metri", "vel": 80,
            "soglia_m": 1200, "oltre_m": 4801, "abitanti_min": 50, "estratto_osm": "2026-11-02",
            "licenza": "ODbL-1.0",
            "attribuzione": "\u00a9 OpenStreetMap contributors (ODbL); abitanti GHS-POP R2023A, JRC",
            "riepilogo": RIEPILOGO_PROVA,
            "celle": [0, 0, 120, 5, -3, 1500, 4801]}
    base.update(sovrascrivi)
    return base


@pytest.fixture
def copertura_tmp(tmp_path, monkeypatch):
    src = tmp_path / "copertura.json"
    monkeypatch.setattr(build, "COPERTURA_SRC", src)
    monkeypatch.setattr(build, "COPERTURA_OUT", tmp_path / "out" / "copertura")
    return src


def test_copertura_v2_tiene_licenza_e_attribuzione(copertura_tmp, tmp_path):
    celle = [0, 0, 120, 5, -3, 1500, 4801, 1, 0, 50, 0, 0, 4, 1200]
    d = _copertura_v2(celle=celle, fonti="testo che non deve arrivare in dist", extra=1)
    copertura_tmp.write_text(json.dumps(d), encoding="utf-8")
    versione = build.copia_copertura()
    assert versione and len(versione) == 10
    out = json.loads((tmp_path / "out" / "copertura" / "copertura.json").read_text(encoding="utf-8"))
    assert out["versione"] == 2 and out["licenza"] == "ODbL-1.0" and "OpenStreetMap" in out["attribuzione"]
    assert out["celle"] == celle and out["riepilogo"] == RIEPILOGO_PROVA
    assert out["soglia_m"] == 1200 and out["oltre_m"] == 4801 and out["unita"] == "metri"
    assert "fonti" not in out and "extra" not in out


@pytest.mark.parametrize("cambia", [
    {"versione": 1},
    {"celle": [0, 0, 120, 5, -3, 1500]},              # una cella monca
    {"celle": [0, 0, 120, 5, -3, 0, 4801]},           # un tempo a 0
    {"celle": [0, 0, 120, 5, -3, 1500, 4802]},        # oltre oltre_m
    {"celle": [0, 0, 120, 5, -3, 1500.5, 4801]},      # non intero
    {"celle": [0, 0, 0, 5, -3, 1500, 4801]},          # zero abitanti
    {"celle": [0, 0, 120.0, 5, -3, 1500, 4801]},      # abitanti non interi
    {"celle": [0, 0, True, 5, -3, 1500, 4801]},       # un booleano non e' un intero
    {"soglia_m": 900},
    {"licenza": "CC0"},
    {"unita": "minuti"},
    {"conta": ["nido", "sconosciuta"]},
    {"riepilogo": {"abitanti": 120}},                 # riepilogo senza il resto
])
def test_copertura_v2_rifiuta_dati_fuori_scala(copertura_tmp, cambia):
    copertura_tmp.write_text(json.dumps(_copertura_v2(**cambia)), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.copia_copertura()


def test_copertura_v2_rifiuta_un_campo_mancante(copertura_tmp):
    d = _copertura_v2()
    del d["attribuzione"]
    copertura_tmp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.copia_copertura()


def test_copertura_copiata_anche_se_spenta_nella_mappa(copertura_tmp, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "COPERTURA_NEL_RILASCIO", False)
    copertura_tmp.write_text(json.dumps(_copertura_v2()), encoding="utf-8")
    assert build.copia_copertura()          # la pagina la usa
    assert (tmp_path / "out" / "copertura" / "copertura.json").exists()


def test_copertura_mancante_in_anteprima_e_in_produzione(copertura_tmp):
    assert build.copia_copertura() is None  # anteprima: niente strato, build avanti
    with pytest.raises(SystemExit):
        build.copia_copertura(produzione=True)


def test_produzione_fallisce_senza_copertura(copertura_tmp):
    with pytest.raises(SystemExit):
        build.copia_copertura(produzione=True)


def test_copertura_coerente_coi_dati():
    d = json.loads((BASE / "data" / "copertura" / "copertura.json").read_text(encoding="utf-8"))
    assert d["versione"] == 2 and d["licenza"] == "ODbL-1.0" and d["soglia_m"] == 1200
    passo = 5 + len(d["categorie"])
    celle = d["celle"]
    assert len(celle) % passo == 0 and len(celle) // passo > 10000
    assert "salute" in d["categorie"]
    assert min(celle[i + 2] for i in range(0, len(celle), passo)) >= 1
    assert sum(celle[i + 2] for i in range(0, len(celle), passo)) == d["riepilogo"]["abitanti"]


def _parchi(**sovrascrivi):
    base = {"fonte": "Roma Capitale, geoportale GeoRoma, strato GABSIN:parchi", "licenza": "Dati aperti",
            "scaricato": "2026-11-04", "passo_m": 40,
            "p": [["Villa Prova", 4178760, 1236615, -13, -39, -13, -40]]}
    base.update(sovrascrivi)
    return base


@pytest.fixture
def servizi_tmp(tmp_path, monkeypatch):
    src = tmp_path / "servizi"
    src.mkdir()
    shutil.copy(BASE / "data" / "servizi" / "servizi.json", src / "servizi.json")
    monkeypatch.setattr(build, "SERVIZI_SRC", src)
    monkeypatch.setattr(build, "SERVIZI_OUT", tmp_path / "out" / "servizi")
    return src


def test_parchi_bordo_in_dist_e_dal_gate(servizi_tmp, tmp_path):
    parchi = _parchi(extra="non deve arrivare")
    # Un parco con il nome di una piazza: il gate semplice lo ferma, quello dei servizi no.
    parchi["p"].append(["Piazza Riccardo Balsamo Crivelli", 4178900, 1236700, 10, 10, -10, -10])
    (servizi_tmp / "parchi-bordo.json").write_text(json.dumps(parchi), encoding="utf-8")
    prima = build.hash_corto([build.SERVIZI_SRC / "servizi.json"])
    versione = build.copia_servizi()
    out = json.loads((tmp_path / "out" / "servizi" / "parchi-bordo.json").read_text(encoding="utf-8"))
    assert out["p"] == parchi["p"] and out["passo_m"] == 40 and out["scaricato"] == "2026-11-04"
    assert "extra" not in out and set(out) == {"fonte", "licenza", "scaricato", "passo_m", "p"}
    assert (tmp_path / "out" / "servizi" / "servizi.json").exists()
    # l'hash dei servizi copre anche i parchi: cambiando i parchi cambia
    (servizi_tmp / "parchi-bordo.json").write_text(json.dumps(_parchi(passo_m=50)), encoding="utf-8")
    assert build.copia_servizi() != versione and versione and prima


@pytest.mark.parametrize("cambia", [
    {"passo_m": 0},
    {"passo_m": "40"},
    {"p": [["Villa", 1, 2, 3]]},                      # deltas dispari
    {"p": [["Villa", 1, 2, 3.5, 4]]},                 # delta non intero
    {"p": [["Villa", 1.5, 2, 3, 4]]},                 # origine non intera
    {"p": [[7, 1, 2, 3, 4]]},                         # nome non testo
    {"p": "no"},
])
def test_parchi_bordo_rifiuta_dati_non_validi(servizi_tmp, cambia):
    (servizi_tmp / "parchi-bordo.json").write_text(json.dumps(_parchi(**cambia)), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.copia_servizi()


def test_parchi_bordo_mancanti_fermano_la_build(servizi_tmp):
    with pytest.raises(SystemExit):
        build.copia_servizi()


def test_parchi_bordo_reali_validi(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "SERVIZI_OUT", tmp_path / "out" / "servizi")
    assert build.copia_servizi()
    d = json.loads((tmp_path / "out" / "servizi" / "parchi-bordo.json").read_text(encoding="utf-8"))
    assert len(d["p"]) > 100


# ---------- Statistiche anonime (Umami) ----------

ID_FINTO = "0f1e2d3c-4b5a-4968-8778-695a4b3c2d1e"
LINK_FINTO = "https://statistiche.romaquartieri.it/share/abc123/romaquartieri.it"


ID_VERO = "e64e0e86-8411-4550-a522-5042428e6f63"
LINK_VERO = "https://statistiche.romaquartieri.it/share/yOxOhcv40CICQKN3"
SRI_VERO = "sha384-ZMxgpYfO/phGz4GiYTIZhcauuGKTb2onmOB5gsiigjmBR38DGAmIna5J1Y/dM/13"


@pytest.fixture
def senza_env(monkeypatch):
    # Nessuna variabile d'ambiente che scavalchi le costanti.
    monkeypatch.delenv("MAPPA_STATISTICHE_ID", raising=False)
    monkeypatch.delenv("MAPPA_STATISTICHE_LINK", raising=False)
    monkeypatch.delenv("MAPPA_STATISTICHE_SRI", raising=False)
    return monkeypatch


@pytest.fixture
def statistiche(senza_env):
    # Costanti vuote, come in un fork che le spegne.
    senza_env.setattr(build, "STATISTICHE_WEBSITE_ID", "")
    senza_env.setattr(build, "STATISTICHE_LINK_PUBBLICO", "")
    return senza_env


def _template():
    # Il template della mappa con traccia.js gia' al suo posto, come lo inlina il build.
    t = (BASE / "mappa-quartieri.template.html").read_text(encoding="utf-8")
    return t.replace(build.MARKER_TRACCIA_JS, (BASE / "traccia.js").read_text(encoding="utf-8"))


def _csp():
    return intestazioni_generali(build.config_vercel(True))["Content-Security-Policy-Report-Only"]


def _direttiva(csp, nome):
    return next(d.strip() for d in csp.split(";") if d.strip().startswith(nome + " "))


def test_statistiche_spente_senza_id(statistiche):
    assert build.tag_statistiche() == ""
    out = build.applica_statistiche(_template())
    assert 'id="rq-statistiche"' not in out and "script.js" not in out and "data-website-id" not in out
    assert "statistiche.romaquartieri.it" not in out
    assert "<<STATISTICHE" not in out and "<</STATISTICHE" not in out
    assert "statistiche.romaquartieri.it" not in _csp()


def test_statistiche_tag_con_id(statistiche):
    statistiche.setattr(build, "STATISTICHE_WEBSITE_ID", ID_FINTO)
    tag = build.tag_statistiche()
    assert tag.startswith("<script async ") and tag.endswith("></script>") and " defer" not in tag
    for attributo in ('id="rq-statistiche"', 'src="https://statistiche.romaquartieri.it/script.js"',
                      'data-website-id="' + ID_FINTO + '"', 'data-domains="romaquartieri.it"',
                      'data-auto-track="false"', 'data-do-not-track="true"',
                      'data-exclude-search="true"', 'data-exclude-hash="true"'):
        assert attributo in tag, attributo
    out = build.applica_statistiche(_template())
    testa = out[:out.index("</head>")]
    assert testa.count(tag) == 1 and out.count('id="rq-statistiche"') == 1
    # il tag arriva dopo MAPPA_TRACCIA, che ne ascolta il caricamento
    assert testa.index("window.MAPPA_TRACCIA = function") < testa.index(tag)


@pytest.mark.skipif(not build.STATISTICHE_WEBSITE_ID, reason="ID svuotato (fork senza statistiche, vedi README)")
def test_statistiche_del_repository_accese(senza_env):
    # Le costanti committate: il sito vero e il link pubblico vero.
    assert build.STATISTICHE_WEBSITE_ID == ID_VERO and build.STATISTICHE_LINK_PUBBLICO == LINK_VERO
    tag = build.tag_statistiche()
    assert 'data-website-id="' + ID_VERO + '"' in tag and 'data-domains="romaquartieri.it"' in tag
    assert 'data-auto-track="false"' in tag and "data-distinct-id" not in tag and "data-performance" not in tag
    assert 'integrity="' + SRI_VERO + '"' in tag and 'crossorigin="anonymous"' in tag
    out = build.applica_statistiche(_template())
    assert out.count('id="rq-statistiche"') == 1 and out.count('href="' + LINK_VERO + '"') == 1
    csp = _csp()
    assert "https://statistiche.romaquartieri.it" in _direttiva(csp, "script-src")
    assert "https://statistiche.romaquartieri.it" in _direttiva(csp, "connect-src")


def test_statistiche_spente_dalla_variabile_d_ambiente(senza_env):
    # MAPPA_STATISTICHE_ID vuota spegne lo script anche con l'ID nel file (build di prova, fork).
    senza_env.setenv("MAPPA_STATISTICHE_ID", "")
    assert build.tag_statistiche() == ""
    assert "statistiche.romaquartieri.it" not in _csp() and "statistiche.romaquartieri.it" not in build.csp_report_only()


def test_statistiche_id_dalla_variabile_d_ambiente(statistiche):
    statistiche.setenv("MAPPA_STATISTICHE_ID", ID_FINTO)
    assert ID_FINTO in build.tag_statistiche()


def test_statistiche_id_non_valido(statistiche):
    statistiche.setattr(build, "STATISTICHE_WEBSITE_ID", "non-un-uuid\" onload=\"x")
    with pytest.raises(SystemExit):
        build.tag_statistiche()


def test_sri_vuoto_niente_integrity(senza_env):
    senza_env.setattr(build, "STATISTICHE_SRI", "")
    tag = build.tag_statistiche()
    assert "integrity=" not in tag and "crossorigin=" not in tag


def test_sri_pieno_integrity_e_crossorigin(senza_env):
    hash_ = "sha384-oqVuAfXRKap7fdgcCY5uykM6+R9GqQ8K/uxy9rx7HNQlGYl1kPzQho1wx4JwY8wC"
    senza_env.setattr(build, "STATISTICHE_SRI", hash_)
    tag = build.tag_statistiche()
    assert 'integrity="' + hash_ + '"' in tag and 'crossorigin="anonymous"' in tag
    senza_env.setenv("MAPPA_STATISTICHE_ID", "")      # senza ID niente tag, quindi niente integrity
    assert build.tag_statistiche() == ""


def test_sri_dalla_variabile_d_ambiente(senza_env):
    # MAPPA_STATISTICHE_SRI vuota toglie l'integrity anche con l'hash nel file (dist delle suite).
    senza_env.setattr(build, "STATISTICHE_SRI", "sha384-oqVuAfXRKap7fdgcCY5uykM6+R9GqQ8K/uxy9rx7HNQlGYl1kPzQho1wx4JwY8wC")
    senza_env.setenv("MAPPA_STATISTICHE_SRI", "")
    assert "integrity=" not in build.tag_statistiche() and "crossorigin=" not in build.tag_statistiche()


def test_sri_non_valido(senza_env):
    senza_env.setattr(build, "STATISTICHE_SRI", 'md5-abc" onerror="x')
    with pytest.raises(SystemExit):
        build.tag_statistiche()


def test_csp_con_le_statistiche(statistiche):
    statistiche.setattr(build, "STATISTICHE_WEBSITE_ID", ID_FINTO)
    csp = _csp()
    for direttiva in ("script-src", "connect-src"):
        assert "https://statistiche.romaquartieri.it" in _direttiva(csp, direttiva), direttiva
    assert "statistiche" not in _direttiva(csp, "img-src")
    assert "tile.openstreetmap.org" in _direttiva(csp, "connect-src")


def test_link_statistiche_solo_col_link_pubblico(statistiche):
    t = _template()
    assert "Le statistiche sono pubbliche" in t
    senza = build.applica_statistiche(t)
    assert "Le statistiche sono pubbliche" not in senza and 'id="ab-statistiche"' not in senza
    statistiche.setattr(build, "STATISTICHE_LINK_PUBBLICO", LINK_FINTO)
    con = build.applica_statistiche(t)
    assert con.count('href="' + LINK_FINTO + '"') == 1 and "Le statistiche sono pubbliche" in con
    assert "<<STATISTICHE" not in con and "<</STATISTICHE" not in con
    # il link sta nel pannello "Cos'e'", accanto alla nota sulla privacy
    pannello = con[con.index('id="about-panel"'):con.index('id="tour-veil"')]
    assert 'id="ab-statistiche"' in pannello
    # il link e' indipendente dall'ID: senza ID niente script, ma il link resta
    assert "data-website-id" not in con


def test_link_statistiche_non_https(statistiche):
    statistiche.setattr(build, "STATISTICHE_LINK_PUBBLICO", "javascript:alert(1)")
    with pytest.raises(SystemExit):
        build.applica_statistiche(_template())


def test_testo_visibile_delle_statistiche_senza_lineette():
    t = _template()
    blocco = t[t.index("<!--<<STATISTICHE_LINK>>-->"):t.index("<!--<</STATISTICHE_LINK>>-->")]
    assert "—" not in blocco and "--" not in blocco.replace("<!--<<STATISTICHE_LINK>>-->", "")
    # il commento sopra il blocco esce nell'HTML pubblico: niente "provvisorio"
    inizio = t.index("<!--<<STATISTICHE_LINK>>-->")
    assert "provvisori" not in t[inizio - 300:inizio]


def test_eventi_agganciati_nel_codice():
    # Gli eventi passano da traccia/MAPPA_TRACCIA, con i nomi concordati.
    codice = _template() + (BASE / "vista-3d" / "aggancio.js").read_text(encoding="utf-8")
    for evento in ('"municipio"', '"quartiere"', '"via"', '"ricerca-vuota"', '"servizio"', '"15-minuti"',
                   '"vista"', '"condividi"', '"dove-sono"', '"intro"', '"link-condiviso"',
                   '"15-minuti-modo"', '"ciclabili"', '"lente"', '"ciclabili-scheda"',
                   '"ciclabili-ricerca"', '"ciclabili-timeline"'):
        assert ("traccia(" + evento) in codice or ("MAPPA_TRACCIA(" + evento) in codice, evento
    # mai l'hash o la query nell'URL inviato; Global Privacy Control spegne tutto
    assert "p.url = location.pathname;" in codice
    assert "navigator.globalPrivacyControl === true" in codice and 'stato = gpc ? "spento"' in codice
    # il 3D si conta a 3D aperta (in apri3d), non sul clic del tasto
    assert 'else if (daTasto && aperta) traccia("vista", { modo: "3D" })' in codice
    assert 'btn3d.addEventListener("click", function () { apri3d(null, true); });' in codice


# ---------- Intro: il contorno di Roma ----------

def _municipi():
    return json.loads((BASE / "data" / "municipi-roma.geojson").read_text(encoding="utf-8"))


def _area(anello):
    return sum(anello[i][0] * anello[(i + 1) % len(anello)][1] - anello[(i + 1) % len(anello)][0] * anello[i][1]
               for i in range(len(anello))) / 2.0


def test_contorno_e_l_unione_dei_municipi():
    # Due anelli: il contorno principale e l'isola amministrativa del Municipio XV. Il buco del
    # Vaticano e le schegge cadono; antiorari, quindi con area positiva.
    anelli = build.contorno_unione(_municipi())
    assert len(anelli) == 2
    aree = [_area(a) for a in anelli]
    assert 0.130 < aree[0] < 0.145 and 0.0008 < aree[1] < 0.0016      # gradi quadrati
    assert len(anelli[0]) > 500


def test_contorno_senza_confini_interni():
    # Nessuno spigolo del contorno e' condiviso fra due municipi: se un confine interno
    # restasse, comparirebbe come spigolo percorso in entrambi i versi dai municipi.
    g = _municipi()
    verso = {}
    for f in g["features"]:
        geo = f["geometry"]
        for pol in ([geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]):
            for anello in pol:
                pts = [(round(c[0], 6), round(c[1], 6)) for c in anello]
                for a, b in zip(pts, pts[1:]):
                    verso.setdefault(frozenset((a, b)), set()).add((a, b))
    interni = {e for e, versi in verso.items() if len(versi) > 1}
    assert len(interni) > 100           # i municipi si toccano davvero, per molti spigoli
    for anello in build.contorno_unione(g):
        for a, b in zip(anello, anello[1:] + anello[:1]):
            assert frozenset((a, b)) not in interni


def test_intro_svg_un_tratto_solo_con_il_riquadro_dei_municipi():
    import math
    import re
    g = _municipi()
    svg = build.costruisci_intro_svg(g)
    assert svg.count("<path") == 1 and 'pathLength="1"' in svg and 'id="intro-tratto"' in svg
    d = re.search(r' d="([^"]+)"', svg).group(1)
    quota = float(re.search(r'data-anello="([0-9.]+)"', svg).group(1))
    assert 0.85 < quota < 1.0          # l'anello principale e' quasi tutto il tratto
    assert 1 <= d.count("M") <= 2 and d.count("M") == d.count("Z")      # niente confini interni: al massimo due sottopercorsi
    # il riquadro e' quello dei municipi (x lineare in longitudine, y in Mercatore)
    lon = [c[0] for f in g["features"] for pol in ([f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]) for an in pol for c in an]
    lat = [c[1] for f in g["features"] for pol in ([f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]) for an in pol for c in an]
    attr = {k: float(re.search(r'data-%s="([^"]+)"' % k, svg).group(1)) for k in ("ovest", "est", "nord", "sud")}
    assert attr["ovest"] == pytest.approx(min(lon), abs=1e-6) and attr["est"] == pytest.approx(max(lon), abs=1e-6)
    assert attr["nord"] == pytest.approx(max(lat), abs=1e-6) and attr["sud"] == pytest.approx(min(lat), abs=1e-6)
    larg, alt = (int(v) for v in re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).groups())
    merc = lambda la: math.degrees(math.log(math.tan(math.pi / 4 + math.radians(la) / 2)))
    scala = larg / (attr["est"] - attr["ovest"])
    assert alt == math.ceil((merc(attr["nord"]) - merc(attr["sud"])) * scala)      # altezza arrotondata per eccesso
    # tutti i punti del tratto stanno dentro il riquadro, e il primo e' sulla costa (foce del Tevere)
    num = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
    xs, ys = num[0::2], num[1::2]
    assert min(xs) >= 0 and max(xs) <= larg and min(ys) >= 0 and max(ys) <= alt
    x0 = (build.FOCE_TEVERE[0] - attr["ovest"]) * scala
    assert abs(xs[0] - x0) < 25


def test_template_ha_i_punti_dell_intro():
    t = (BASE / "mappa-quartieri.template.html").read_text(encoding="utf-8")
    for pezzo in ("<<INTRO_SVG>>", 'localStorage.getItem("rq-intro")', 'localStorage.setItem("rq-intro"',
                  "I.contorno = function", "I.conta = function", "I.composta = function", "I.ponteCambiato = function",
                  "disegnato: function (cb)", "saltata: false", "data-anello"):
        assert pezzo in t, pezzo
    assert "intro-municipi" not in t and "data-m=" not in t       # via il disegno dei municipi
    # la scritta e' una sola, il cartello: niente parametri di prova ne' varianti
    for avanzo in ("ritmo", "?titolo", "intro-t-", "intro-lt"):
        assert avanzo not in t, avanzo


# ---------- La pagina "La Roma dei 15 minuti" (/15-minuti) ----------

import html as _html  # noqa: E402
import re as _re  # noqa: E402

from test_classifica import MAI_NOMINATE  # noqa: E402

QUINDICI = BASE / "quindici-minuti.template.html"
MARKER_QUINDICI = ("/*<<FONTS_CSS>>*/", "/*<<LEAFLET_CSS>>*/", "/*<<LEAFLET_JS>>*/", "/*<<TRACCIA_JS>>*/",
                   "/*<<VERSIONI>>*/", "<!--<<STATISTICHE_TAG>>-->", "<!--<<CLASSIFICA_PRINCIPALE>>-->",
                   "<!--<<CLASSIFICA_SECONDA>>-->", "<!--<<CLASSIFICA_SOLO_MEDIA>>-->")
VIETATI = ("19,4%", "524mila", "tutti i servizi essenziali", "100%", "\u2014", "--")


def _testo_visibile(html):
    # Il testo che legge chi visita: senza <style>, <script> e commenti (le variabili CSS hanno "--").
    if isinstance(html, Path):
        html = html.read_text(encoding="utf-8")
    html = _re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=_re.S | _re.I)
    html = _re.sub(r"<!--.*?-->", " ", html, flags=_re.S)
    html = _re.sub(r"<[^>]+>", " ", html)
    return _re.sub(r"\s+", " ", _html.unescape(html))


def _testi_nascosti(html):
    # Il resto della copy che legge chi visita: i valori degli attributi letti a voce o mostrati
    # altrove (meta content, aria-label, alt, title) e le stringhe dello script della pagina (il
    # foglio dell'esagono si scrive in JS). Lo script della pagina e' l'ultimo <script>; fuori i
    # nomi delle variabili CSS ("--tono-1"), che non sono testo.
    if isinstance(html, Path):
        html = html.read_text(encoding="utf-8")
    attributi = _re.findall(r'\b(?:content|aria-label|alt|title)="([^"]*)"', html)
    script = _re.findall(r"<script\b[^>]*>(.*?)</script>", html, flags=_re.S | _re.I)[-1]
    script = _re.sub(r"^\s*//.*$", "", script, flags=_re.M)
    letterali = [m.group(2) for m in _re.finditer(r"(\"|')((?:\\.|(?!\1).)*)\1", script)]
    letterali = [s for s in letterali if not _re.match(r"^--[a-z0-9-]*$", s)]
    # gli escape del JS come li vede chi legge: \' \" \uXXXX
    letterali = [_re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s).replace("\\'", "'").replace('\\"', '"')
                 for s in letterali]
    return " ".join(_html.unescape(x) for x in attributi + letterali)


def _senza_omonimi(testo):
    # "Valle Borghesiana" e' in classifica: "Borghesiana" (mai nominata) resta vietata da sola.
    return testo.replace("Valle Borghesiana", "")


@pytest.fixture
def pagina(tmp_path, monkeypatch):
    # Costruisce la pagina in una cartella temporanea e ne restituisce l'HTML (anteprima).
    monkeypatch.setattr(build, "QUINDICI_OUT", tmp_path / "15-minuti" / "index.html")
    monkeypatch.setattr(build, "OG_15_OUT", tmp_path / "og-15-minuti.png")

    def costruisci(produzione=False, versione="abc1234567"):
        build.costruisci_pagina_15_minuti(produzione, versione)
        return (tmp_path / "15-minuti" / "index.html").read_text(encoding="utf-8")
    return costruisci


def test_pagina_15_minuti_marker_una_volta():
    t = QUINDICI.read_text(encoding="utf-8")
    for marker in MARKER_QUINDICI:
        assert t.count(marker) == 1, marker
    assert build.META_NOINDEX in t


def test_vercel_serve_15_minuti():
    for produzione in (False, True):
        cfg = build.config_vercel(produzione)
        assert {"source": "/15-minuti", "destination": "/15-minuti/index.html"} in cfg["rewrites"]
        cache = {h["source"]: h["headers"] for h in cfg["headers"]}
        for sorgente in ("/15-minuti", "/15-minuti/index.html"):
            assert {"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"} in cache[sorgente]


def test_pagina_15_minuti_testi_vietati(pagina):
    out = pagina()
    nascosti = _testi_nascosti(out)
    # il controllo vede davvero le stringhe del foglio e gli attributi
    assert "Oltre un'ora a piedi" in nascosti and "Mappa a esagoni di Roma" in nascosti
    for t in (_testo_visibile(QUINDICI), _testo_visibile(out), _testi_nascosti(QUINDICI), nascosti):
        t = _senza_omonimi(t)
        for v in VIETATI + tuple(MAI_NOMINATE):
            assert v not in t, v


def test_pagina_15_minuti_dice_chi_la_fa(pagina):
    for t in (_testo_visibile(QUINDICI), _testo_visibile(pagina())):
        assert "La Roma dei 15 minuti" in t
        assert "È la prima fase di un progetto sperimentale di Urbe Hub su dati aperti. I risultati sono stime indicative e non ufficiali: non è un servizio di Roma Capitale." in t
        assert "© OpenStreetMap contributors" in t and "10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE" in t
    t = QUINDICI.read_text(encoding="utf-8")
    assert 'href="https://www.openstreetmap.org/copyright"' in t


def test_pagina_15_minuti_numeri_dal_riepilogo():
    # I numeri del Metodo sono scritti nel testo approvato: devono restare quelli del file.
    d = json.loads((BASE / "data" / "copertura" / "copertura.json").read_text(encoding="utf-8"))
    t = _testo_visibile(QUINDICI)
    virgola = lambda x: ("%.1f" % x).replace(".", ",") + "%"
    assert "Al " + virgola(d["riepilogo"]["quota"]) + " degli abitanti" in t
    assert "sale al " + virgola(d["riepilogo"]["quota_lento"]) in t
    assert d["riepilogo"]["media_unica"] > 100000                       # "oltre 100mila"
    anno, mese, giorno = d["estratto_osm"].split("-")
    mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
            "settembre", "ottobre", "novembre", "dicembre"]
    data = "%d %s %s" % (int(giorno), mesi[int(mese) - 1], anno)
    assert t.count("estratto del " + data) == 2                         # Metodo e Fonti


def test_pagina_15_minuti_classifica_dal_file(pagina):
    out = pagina()
    cl = json.loads((BASE / "data" / "copertura" / "classifica.json").read_text(encoding="utf-8"))
    for sezione in ("principale", "seconda", "solo_media"):
        for r in cl[sezione]:
            assert 'href="/#' + r["codice"] + '"' in out, r["codice"]
            assert _html.escape(r["nome"]) + " ·\u00a0" + r["municipio"] in out     # il punto va a capo col municipio, mai da solo
    assert 'data-sezione="principale"' in out and 'data-sezione="solo_media"' in out
    # nomi delle categorie per chi legge: farmacia e parco al singolare
    selva = cl["principale"][0]
    assert "media, infanzia, primaria" in _testo_visibile(out) and selva["nome"] == "Selva Candida"
    assert "farmacie" not in _testo_visibile(out).split("Dove mancano almeno due servizi")[1].split("Come abbiamo fatto")[0]
    assert "10.100" in out


def test_pagina_15_minuti_classifica_non_valida(pagina, tmp_path, monkeypatch):
    cl = json.loads((BASE / "data" / "copertura" / "classifica.json").read_text(encoding="utf-8"))
    cl["principale"][0]["mancano"] = ["salute"]
    f = tmp_path / "classifica.json"
    f.write_text(json.dumps(cl), encoding="utf-8")
    monkeypatch.setattr(build, "CLASSIFICA_SRC", f)
    with pytest.raises(SystemExit):
        pagina()
    cl["principale"][0]["mancano"] = ["media"]
    cl["principale"][0]["codice"] = 'QU.I.1"><script>'
    f.write_text(json.dumps(cl), encoding="utf-8")
    with pytest.raises(SystemExit):
        pagina()


def test_pagina_15_minuti_versioni_e_percorsi(pagina):
    out = pagina(versione="abc1234567")
    assert 'var VERSIONI = {"copertura":"abc1234567"};' in out
    # percorsi assoluti: /15-minuti e /15-minuti/ leggono lo stesso file
    assert '"/copertura/copertura.json"' in out and '"copertura/copertura.json"' not in out
    assert "/*<<" not in out and "<!--<<" not in out
    vuota = pagina(versione=None)
    assert 'var VERSIONI = {"copertura":null};' in vuota


def test_pagina_15_minuti_anteprima_e_produzione(pagina):
    anteprima = pagina(produzione=False)
    assert build.META_NOINDEX in anteprima
    prod = pagina(produzione=True)
    assert "noindex" not in prod
    assert '<meta property="og:title" content="La Roma dei 15 minuti">' in prod
    assert 'content="https://romaquartieri.it/og-15-minuti.png"' in prod
    assert '<link rel="canonical" href="https://romaquartieri.it/15-minuti">' in prod
    desc = _re.search(r'<meta property="og:description" content="([^"]+)">', prod).group(1)
    assert _html.unescape(desc).startswith("Circa un romano su cinque abita dove almeno uno fra nido, scuole, farmacia e parco")


def test_pagina_15_minuti_statistiche_accese(pagina, statistiche):
    statistiche.setattr(build, "STATISTICHE_WEBSITE_ID", ID_FINTO)
    out = pagina()
    testa = out[:out.index("</head>")]
    assert testa.count('id="rq-statistiche"') == 1
    assert testa.index("window.MAPPA_TRACCIA = function") < testa.index('id="rq-statistiche"')
    for evento in ('"15min-esagono"', '"15min-classifica"', '"15min-metodo"'):
        assert "MAPPA_TRACCIA(" + evento in out, evento
    # gli eventi portano solo sezione e parte, mai valori o coordinate
    assert _re.findall(r'MAPPA_TRACCIA\("15min-classifica", \{ sezione: [a-z.]+ \}\)', out)
    assert _re.findall(r'MAPPA_TRACCIA\("15min-metodo", \{ parte: [a-z.]+ \}\)', out)
    assert 'MAPPA_TRACCIA("15min-esagono")' in out


def test_pagina_15_minuti_senza_statistiche_in_un_fork(pagina, statistiche):
    out = pagina()
    assert 'id="rq-statistiche"' not in out and "statistiche.romaquartieri.it" not in out
    assert "<<STATISTICHE" not in out
    assert "statistiche.romaquartieri.it" not in _csp()
    assert "window.MAPPA_TRACCIA = function" in out          # la porta resta, senza script non manda nulla


def test_pagina_15_minuti_gate_toglie_la_pagina(pagina, tmp_path, monkeypatch):
    pagina()
    assert (tmp_path / "15-minuti" / "index.html").exists()
    monkeypatch.setattr(build, "check_zero_footprint", lambda path, **kw: 1)
    with pytest.raises(SystemExit):
        pagina()
    assert not (tmp_path / "15-minuti" / "index.html").exists()


def test_mappa_ha_ancora_mappa_traccia():
    t = (BASE / "mappa-quartieri.template.html").read_text(encoding="utf-8")
    assert t.count(build.MARKER_TRACCIA_JS) == 1 and "window.MAPPA_TRACCIA = function" not in t
    traccia = (BASE / "traccia.js").read_text(encoding="utf-8")
    assert "window.MAPPA_TRACCIA = function" in traccia and "p.url = location.pathname;" in traccia
    # il marker sta nel primo script della testata, prima del tag delle statistiche
    testa = t[:t.index("</head>")]
    assert testa.index(build.MARKER_TRACCIA_JS) < testa.index("<!--<<STATISTICHE_TAG>>-->")
    assert "</script" not in traccia.lower()


# --- Lente Ciclabili: dati in dist/piste, /ciclabili libero per la pagina ---------------

def test_piste_in_cache_lunga():
    for produzione in (False, True):
        cfg = build.config_vercel(produzione)
        sorgenti = {h["source"]: h["headers"] for h in cfg["headers"]}
        immutabile = {"key": "Cache-Control", "value": "public, max-age=31536000, immutable"}
        assert immutabile in sorgenti["/piste/(.*)"]
        assert "/ciclabili/(.*)" not in sorgenti


def test_pagina_ciclabili_rivalida():
    for produzione in (False, True):
        cfg = build.config_vercel(produzione)
        assert {"source": "/ciclabili", "destination": "/ciclabili/index.html"} in cfg["rewrites"]
        cache = {h["source"]: h["headers"] for h in cfg["headers"]}
        for sorgente in ("/ciclabili", "/ciclabili/index.html"):
            assert {"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"} in cache[sorgente]


def _biciplan_ok():
    return {"fonte": "prova", "data_biciplan": "2025-02-27",
            "stati": ["a", "b", "c", "d", "e", "f", "g", "h"],
            "t": [{"i": 1, "n": "Via di prova", "s": 0, "g": 0, "p": 0, "k": 19, "m": [], "l": 0, "v": 0,
                   "c": [[4189511, 1250947, 121, 126]]}],
            "a": [{"y": 2020, "n": "Via di prova", "da": "A", "a": "B", "k": 3, "c": [[4189511, 1250947, 5, 5]]}],
            "istat": [[2008, 230.0]], "stima": [], "osm_km": {"pista": 100, "corsia": 20},
            "grab": {"aggiornato": "2026-11", "lotti": [{"n": 1, "tratta": "X - Y", "km": 7.0, "stato": "ok"}]}}


@pytest.fixture
def biciplan_tmp(tmp_path, monkeypatch):
    src = tmp_path / "biciplan.json"
    monkeypatch.setattr(build, "BICIPLAN_SRC", src)
    monkeypatch.setattr(build, "PISTE_OUT", tmp_path / "out" / "piste")
    return src


def test_biciplan_copiato_dal_gate(biciplan_tmp, tmp_path):
    d = _biciplan_ok()
    d["extra"] = "non deve arrivare"
    biciplan_tmp.write_text(json.dumps(d), encoding="utf-8")
    versione = build.copia_biciplan()
    assert versione and len(versione) == 10
    out = json.loads((tmp_path / "out" / "piste" / "biciplan.json").read_text(encoding="utf-8"))
    assert "extra" not in out
    for k in ("fonte", "data_biciplan", "stati", "t", "a", "istat", "stima", "osm_km", "grab"):
        assert out[k] == d[k]


@pytest.mark.skipif(not (BASE / "zero_footprint_termini.json").exists(),
                    reason="file dei termini del gate assente (repo pubblico)")
def test_biciplan_fermato_dal_gate(biciplan_tmp):
    # un termine del gate fa fallire la build
    d = _biciplan_ok()
    termini = json.loads((BASE / "zero_footprint_termini.json").read_text(encoding="utf-8"))
    termine = next(iter(v for k, v in termini.items() if isinstance(v, list) and v and isinstance(v[0], str)
                        and k != "strade_omonime"))[0]
    d["t"][0]["n"] = "Via " + termine
    biciplan_tmp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.copia_biciplan()


def test_biciplan_anni_osm(biciplan_tmp, tmp_path):
    # le voci della timeline da OpenStreetMap passano con "osm" e "km_osm"; senza, nessun campo in piu'
    d = _biciplan_ok()
    d["a"].append({"y": 2023, "n": "", "da": "", "a": "", "k": 0, "c": [], "osm": 1, "km_osm": 23116})
    biciplan_tmp.write_text(json.dumps(d), encoding="utf-8")
    build.copia_biciplan()
    out = json.loads((tmp_path / "out" / "piste" / "biciplan.json").read_text(encoding="utf-8"))
    assert out["a"] == d["a"]
    assert "osm" not in out["a"][0]


def _osm_due(d):
    d["a"][0]["osm"] = 2
    d["a"][0]["km_osm"] = 100


def _osm_senza_km(d):
    d["a"][0]["osm"] = 1


def test_biciplan_assente(biciplan_tmp):
    assert build.copia_biciplan() is None


def _senza_t(d):
    del d["t"]


def _stato_fuori(d):
    d["t"][0]["s"] = 8


def _c_dispari(d):
    d["t"][0]["c"] = [[1, 2, 3, 4, 5]]


def _c_corto(d):
    d["a"][0]["c"] = [[1, 2]]


def _gruppo_fuori(d):
    d["t"][0]["g"] = 3


def _km_float(d):
    d["t"][0]["k"] = 1.5


def _osm_manca(d):
    del d["osm_km"]["corsia"]


@pytest.mark.parametrize("rompi", [_senza_t, _stato_fuori, _c_dispari, _c_corto, _gruppo_fuori, _km_float,
                                   _osm_manca, _osm_due, _osm_senza_km])
def test_biciplan_rifiuta_forma_sbagliata(biciplan_tmp, rompi):
    d = _biciplan_ok()
    rompi(d)
    biciplan_tmp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.copia_biciplan()


# --- Pagina /ciclabili --------------------------------------------------------------------

CICLABILI_TPL = BASE / "ciclabili.template.html"


def _it(x, dec=None):
    # numero all'italiana, come lo scrive la pagina: al massimo un decimale, ",0" tolto (1.115, 328,1);
    # con dec fisso (lotti) quel numero di decimali
    s = f"{x:,.1f}" if dec is None else f"{x:,.{dec}f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return s[:-2] if dec is None and s.endswith(",0") else s


@pytest.fixture
def pagina_cicl(tmp_path, monkeypatch):
    # Costruisce la pagina in una cartella temporanea e ne restituisce l'HTML (anteprima).
    monkeypatch.setattr(build, "CICLABILI_PAGINA_OUT", tmp_path / "ciclabili" / "index.html")
    monkeypatch.setattr(build, "INAUGURAZIONI_SRC", tmp_path / "inaugurazioni.json")
    # Base dei test: il biciplan.json vero con la stima vuota, come prima dell'approvazione delle
    # inaugurazioni (i test che vogliono la stima piena se ne scrivono uno loro).
    d = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text(encoding="utf-8"))
    d["stima"] = []
    base = tmp_path / "biciplan-base.json"
    base.write_text(json.dumps(d), encoding="utf-8")
    monkeypatch.setattr(build, "BICIPLAN_SRC", base)

    def costruisci(produzione=False, versione="abc1234567"):
        build.costruisci_pagina_ciclabili(produzione, versione)
        return (tmp_path / "ciclabili" / "index.html").read_text(encoding="utf-8")
    return costruisci


def test_pagina_ciclabili_generata(pagina_cicl):
    out = pagina_cicl()
    assert "@@" not in out and "<<CICL_" not in out and "/*<<" not in out and "<!--<<" not in out
    t = _testo_visibile(out)
    assert "Apri la mappa delle ciclabili" in t
    assert 'href="/#ciclabili"' in out
    assert "nostro calcolo" not in out   # stima vuota: niente nota sulle barre di stima
    # la licenza di ISTAT (CC BY 4.0, con il link) sta nella riga della serie dei km
    istat = [r for r in out.split("<li>") if r.startswith("Serie dei km")]
    assert istat and "CC BY 4.0" in istat[0] and "creativecommons.org/licenses/by/4.0" in istat[0]
    # i km sono quelli del file, non scritti a mano
    d = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text(encoding="utf-8"))
    osm = (d["osm_km"]["pista"] + d["osm_km"]["corsia"]) / 100
    esistenti = sum(x["k"] for x in d["t"] if x["s"] == 0) / 100
    istat = dict((int(a), k) for a, k in d["istat"])
    assert _it(osm) + " km" in t
    assert _it(esistenti) + " km" in t
    assert _it(istat[2024]) + " km" in t
    assert _it(istat[2023]) + " km" in t
    osm_anni = {a["y"]: a["km_osm"] for a in d["a"] if a.get("osm")}
    for anno in (2023, 2024, 2025):
        assert _it(osm_anni[anno] / 100) + " km" in t
    # i sei lotti col km e lo stato del file
    for lotto in d["grab"]["lotti"]:
        assert lotto["stato"] in t and lotto["tratta"] in t and _it(lotto["km"], 1) + " km" in t


def test_pagina_ciclabili_parti_e_totale_osm(pagina_cicl):
    # i km di piste e di corsie che si leggono sommano al totale che si legge (niente 299 + 27 = 325)
    t = _testo_visibile(pagina_cicl())
    m = _re.search(r"([\d.,]+) km di piste separate dalle auto e ([\d.,]+) km di corsie", t)
    tot = _re.search(r"OpenStreetMap, oggi.*?([\d.,]+) km Piste e corsie", t)
    assert m and tot
    num = lambda x: float(x.replace(".", "").replace(",", "."))
    assert round(num(m.group(1)) + num(m.group(2)), 1) == num(tot.group(1))
    m2 = _re.search(r"([\d.,]+) km di piste e ([\d.,]+) km di corsie: ([\d.,]+) km in tutto", t)
    assert m2 and round(num(m2.group(1)) + num(m2.group(2)), 1) == num(m2.group(3))


def test_pagina_ciclabili_dati_veri_coerenti(tmp_path, monkeypatch):
    # inaugurazioni.json e biciplan.json veri, insieme: la pagina esce con l'elenco e le barre di stima
    monkeypatch.setattr(build, "CICLABILI_PAGINA_OUT", tmp_path / "ciclabili" / "index.html")
    build.costruisci_pagina_ciclabili(False, "abc1234567")
    out = (tmp_path / "ciclabili" / "index.html").read_text(encoding="utf-8")
    ina = json.loads((BASE / "data" / "ciclabili" / "inaugurazioni.json").read_text(encoding="utf-8"))
    d = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text(encoding="utf-8"))
    assert bool(ina["approvato"]) == bool(d["stima"])
    t = _testo_visibile(out)
    if ina["approvato"]:
        for v in ina["voci"]:
            assert v["nome"] in t and 'href="' + v["fonte_url"] + '"' in out


def test_pagina_ciclabili_stima_e_inaugurazioni_coerenti(pagina_cicl, tmp_path, monkeypatch):
    ina = tmp_path / "inaugurazioni.json"
    voce = {"data": "2026-10-26", "nome": "X", "km": 2.7, "misura": "fonte", "fonte_url": "https://example.org/x"}
    # approvato ma biciplan.json con stima vuota: la build si ferma
    ina.write_text(json.dumps({"approvato": True, "voci": [voce]}), encoding="utf-8")
    with pytest.raises(SystemExit):
        pagina_cicl()
    # non approvato ma stima piena: si ferma
    d = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text(encoding="utf-8"))
    d["stima"] = [[2025, 330.0], [2026, 336.5]]
    sorg = tmp_path / "bp.json"
    sorg.write_text(json.dumps(d), encoding="utf-8")
    monkeypatch.setattr(build, "BICIPLAN_SRC", sorg)
    ina.write_text(json.dumps({"approvato": False, "voci": [voce]}), encoding="utf-8")
    with pytest.raises(SystemExit):
        pagina_cicl()
    # approvato e stima piena: esce
    ina.write_text(json.dumps({"approvato": True, "voci": [voce]}), encoding="utf-8")
    piena = pagina_cicl()
    assert "Fonte" in piena
    assert "Numeri senza modifiche; le barre di stima per il 2025 e il 2026 sono un nostro calcolo" in piena
    # chiavi mancanti o fonte non http(s): SystemExit, non un'eccezione grezza
    for brutta in ({"data": "2026-10-26", "nome": "X", "km": 2.7},
                   dict(voce, fonte_url="javascript:alert(1)")):
        ina.write_text(json.dumps({"approvato": True, "voci": [brutta]}), encoding="utf-8")
        with pytest.raises(SystemExit):
            pagina_cicl()


def test_pagina_ciclabili_spiega_354_contro_331(pagina_cicl):
    t = _testo_visibile(pagina_cicl())
    assert "331 km" in t and "Non abbiamo verificato da cosa dipenda" in t


def test_pagina_ciclabili_ordine_sezioni(pagina_cicl):
    out = pagina_cicl()
    ids = ["tre-numeri", "strati", "biciplan", "grab", "timeline", "fonti"]
    pos = [out.index('id="' + i + '"') for i in ids]
    assert pos == sorted(pos)
    t = _testo_visibile(out)
    # il gate vieta la parola "giunta": il testo dice "approvato con una delibera"
    assert "Non risulta ancora approvato con una delibera" in t
    for n in ("516 km", "circa 781 km", "circa 1.575 km"):
        assert n in t
    assert "km di piste separate in OpenStreetMap" in t and "Cosa misurano i km di OpenStreetMap" in t
    assert "dai volontari" in t.lower() or "un volontario" in t
    assert "passi si fermano" not in t   # l'OSM 2023-2025 c'e': niente avviso che il cursore salta al 2022


def test_pagina_ciclabili_inaugurazioni_solo_se_approvate(pagina_cicl, tmp_path, monkeypatch):
    ina = tmp_path / "inaugurazioni.json"
    voci = [{"data": "2026-10-26", "nome": "Viadotto di prova", "km": 2.7, "misura": "fonte",
             "fonte_url": "https://romamobilita.it/prova"}]
    # file assente o non approvato: niente elenco, niente barre, niente segnaposto
    assert not ina.exists()
    out = pagina_cicl()
    assert "Viadotto di prova" not in out and "inaugurazion" not in _testo_visibile(out).lower()
    ina.write_text(json.dumps({"approvato": False, "voci": voci}), encoding="utf-8")
    out = pagina_cicl()
    assert "Viadotto di prova" not in out and "inaugurazion" not in _testo_visibile(out).lower()
    # approvato (con la stima in biciplan.json, come la scrive prepara_biciplan.py): l'elenco con data, km e fonte
    d = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text(encoding="utf-8"))
    d["stima"] = [[2025, 330.0], [2026, 333.0]]
    sorg = tmp_path / "bp.json"
    sorg.write_text(json.dumps(d), encoding="utf-8")
    monkeypatch.setattr(build, "BICIPLAN_SRC", sorg)
    ina.write_text(json.dumps({"approvato": True, "voci": voci}), encoding="utf-8")
    out = pagina_cicl()
    t = _testo_visibile(out)
    assert "Viadotto di prova" in t and "26/10/2026" in t and "2,7 km" in t
    assert 'href="https://romamobilita.it/prova"' in out


def test_pagina_ciclabili_testi_vietati(pagina_cicl):
    out = pagina_cicl()
    for t in (_testo_visibile(CICLABILI_TPL), _testo_visibile(out)):
        for v in VIETATI + ("100 km", "140 km", "Bologna", "Milano", "Torino", "candidat"):
            assert v not in t, v
        assert "—" not in t and " -- " not in t


def test_pagina_ciclabili_senza_biciplan(pagina_cicl, tmp_path, monkeypatch):
    # senza il file la pagina non esce (non ci sono numeri) e una vecchia non resta
    monkeypatch.setattr(build, "BICIPLAN_SRC", tmp_path / "manca.json")
    vecchia = tmp_path / "ciclabili" / "index.html"
    vecchia.parent.mkdir(parents=True)
    vecchia.write_text("vecchia", encoding="utf-8")
    build.costruisci_pagina_ciclabili(False, None)
    assert not vecchia.exists()


def test_pagina_ciclabili_dist_solo_la_pagina(pagina_cicl, tmp_path):
    cartella = tmp_path / "ciclabili"
    cartella.mkdir(parents=True)
    for vecchio in ("ciclabili.json", "biciplan.json"):
        (cartella / vecchio).write_text("{}", encoding="utf-8")
    pagina_cicl()
    assert [p.name for p in cartella.iterdir()] == ["index.html"]


def test_pagina_ciclabili_anteprima_e_produzione(pagina_cicl):
    assert build.META_NOINDEX in pagina_cicl(False)
    assert build.META_NOINDEX not in pagina_cicl(True)


def test_pagina_ciclabili_marker_e_gate(pagina_cicl, monkeypatch, tmp_path):
    t = CICLABILI_TPL.read_text(encoding="utf-8")
    for m in ("/*<<FONTS_CSS>>*/", "/*<<TRACCIA_JS>>*/", "<!--<<STATISTICHE_TAG>>-->",
              "<!--<<CICL_LOTTI>>-->", "<!--<<CICL_INAUGURAZIONI>>-->"):
        assert t.count(m) == 1, m
    # il gate toglie la pagina e ferma la build
    monkeypatch.setattr(build, "check_zero_footprint", lambda *a, **k: 1)
    with pytest.raises(SystemExit):
        pagina_cicl()
    assert not (tmp_path / "ciclabili" / "index.html").exists()


def test_km_osm_oggi_somma_dei_valori_arrotondati():
    # La pagina dice "somma dei valori con un decimale": il totale e' la somma delle parti arrotondate,
    # anche quando i valori esatti darebbero un altro decimale (298,74 + 26,74 = 325,48, ma 298,7 + 26,7 = 325,4).
    d = json.loads((BASE / "data" / "ciclabili" / "biciplan.json").read_text(encoding="utf-8"))
    d["osm_km"] = {"pista": 29874, "corsia": 2674}
    n = build.numeri_pagina_ciclabili(d)
    num = lambda x: float(x.replace(".", "").replace(",", "."))
    assert round(num(n["KM_OSM_PISTE"]) + num(n["KM_OSM_CORSIE"]), 1) == num(n["KM_OSM_OGGI"])


# ---------- Il municipio in cifre ----------

def test_municipi_cifre_dal_file_del_repository():
    d = build.costruisci_municipi_cifre()
    assert sorted(d["m"], key=int) == [str(n) for n in range(1, 16)]
    assert sorted(r["p"] for r in d["m"].values()) == list(range(1, 16))
    # Municipio I: 91.523.033,82 euro stanziati / 160.377 residenti, come sul sito dei conti
    assert d["m"]["1"]["s"] == pytest.approx(570.67, abs=0.01)
    for r in d["m"].values():
        assert 0 <= r["nn"] <= r["n"] and r["e"] >= 0
    assert d["sito"] == build.SITO_CONTI
    assert d["fonte"].startswith("Fonte: Roma Capitale, ") and "/2026" in d["fonte"]


def test_municipi_cifre_ogni_cifra_ha_fonte_periodo_e_data():
    d = json.loads(build.MUNICIPI_CIFRE_PATH.read_text(encoding="utf-8"))
    for ind in d["indicatori"].values():
        for campo in ("fonte", "fonte_breve", "periodo", "data_lettura", "licenza"):
            assert ind[campo], campo
        build.data_it(ind["data_lettura"])


def test_municipi_cifre_non_valide(tmp_path):
    d = json.loads(build.MUNICIPI_CIFRE_PATH.read_text(encoding="utf-8"))
    del d["municipi"]["15"]
    f = tmp_path / "cifre.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.costruisci_municipi_cifre(f)
    d = json.loads(build.MUNICIPI_CIFRE_PATH.read_text(encoding="utf-8"))
    d["municipi"]["3"]["progetti_senza_importo"] = d["municipi"]["3"]["progetti"] + 1
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SystemExit):
        build.costruisci_municipi_cifre(f)


def test_municipi_cifre_nome_e_indirizzo_del_sito_in_un_punto_solo():
    # Il template non conosce il sito: lo riceve dal build. Nessuna richiesta, solo il link.
    t = _template()
    host = build.SITO_CONTI["url"].split("//", 1)[1]
    assert host not in t.lower() and build.SITO_CONTI["nome"] not in t
    assert (BASE / "build.py").read_text(encoding="utf-8").count(host) == 1
    assert build.SITO_CONTI["url"].startswith("https://") and not build.SITO_CONTI["url"].endswith("/")
    assert 'link.target = "_blank"; link.rel = "noopener";' in t
    assert 'MUNICIPI_CIFRE.sito.url + "/municipio/" + n + "/"' in t


def test_municipi_cifre_testo_senza_lineette():
    t = _template()
    blocco = t[t.index("function riempiCifreMunicipio"):]
    blocco = blocco[:blocco.index("\n  }\n")]
    d = build.costruisci_municipi_cifre()
    for testo in (blocco, d["fonte"], d["dettaglio"]):
        assert "—" not in testo and "–" not in testo


def test_municipi_cifre_nel_riquadro_del_municipio_non_nella_scheda():
    t = _template()
    scheda = t[t.index('<div id="info-panel"'):t.index('<div id="scheda-servizio"')]
    assert "cifre" not in scheda
    assert '<div class="cifre-mun" id="cartiglio-cifre" hidden></div>' in t
    assert "riempiCifreMunicipio(cifre, activeMunicipio, false)" in t      # barra laterale (2D)
    assert "riempiCifreMunicipio(cifre, s.arabo, true)" in t               # cartiglio del telefono
    assert "cifre: riempiCifreMunicipio," in (BASE / "vista-3d" / "aggancio.js").read_text(encoding="utf-8")
    v3d = (BASE / "vista-3d" / "vista-3d.js").read_text(encoding="utf-8")
    assert 'true, m);' in v3d and "S.opt.cifre(u.cifre, arabo, false)" in v3d
