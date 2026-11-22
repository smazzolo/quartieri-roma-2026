#!/usr/bin/env python3
"""
Builder della mappa "Quartieri di Roma 2026": esploratore pubblico della nuova
geografia amministrativa di Roma, nella palette amaranto (senza il marchio di Roma
Capitale). Un progetto di Urbe Hub con i dati aperti di Roma Capitale.

I dati arrivano gia' neutri (geometria e superficie) e stanno in data/. La neutralita'
del bundle e' blindata da:
  1. la whitelist delle properties (sotto), che ricostruisce le FeatureCollection
     tenendo solo i campi geografici consentiti, scartando tutto il resto;
  2. il gate a pattern check_zero_footprint.py, eseguito sul bundle finale (importato
     in modo facoltativo: i termini stanno in zero_footprint_termini.json, se presente).

Consuma SOLO input dentro questa cartella:
  - data/quartieri-2026.simplified.geojson  (quartieri/rioni/zone funzionali)
  - data/municipi-roma.geojson              (confini dei 15 municipi)
  - data/strade/*.json                      (stradario incrociato con le aree:
                                             copiato accanto al bundle, la mappa
                                             lo carica solo quando si cerca una via)
  - data/servizi/servizi.json               (servizi del focus e dei 15 minuti: Piano dei
                                             Servizi piu' scuole e presidi, da
                                             importa_servizi.py; copiato accanto al
                                             bundle, la mappa lo carica solo al primo
                                             focus o alla prima citta' dei 15 minuti)
  - data/rete/                              (rete pedonale OSM in riquadri, fuori da
                                             git: prepara_rete_pedonale.py; senza, la mappa
                                             esce senza "A piedi in 15 minuti", e con
                                             --produzione la build fallisce)
  - data/copertura/copertura.json           (metri a piedi ai servizi essenziali per
                                             esagono abitato, formato v2, validato campo per
                                             campo: prepara_copertura_15_minuti.py; copiato
                                             sempre accanto al bundle per la pagina dei 15
                                             minuti; nella mappa lo strato resta spento con
                                             COPERTURA_NEL_RILASCIO; con --produzione la
                                             build fallisce se manca)
  - data/servizi/parchi-bordo.json          (parchi e ville col perimetro, per i 15 minuti
                                             misurati dal bordo: prepara_parchi_bordo.py;
                                             copiato con i servizi, entra nel loro hash)
  - data/antenne/                           (antenne.json e civici.json da prepara_antenne.py, con
                                             antenne.template.html: pagina dist/antenne/, beta;
                                             senza i dati o con ANTENNE_NEL_RILASCIO spento
                                             la build esce senza)
  - data/municipi-in-cifre.json             (due cifre per municipio nel suo riquadro:
                                             spesa per abitante e progetti PNRR e Giubileo
                                             2025, da prepara_municipi_in_cifre.py; inlinato)
  - icone/*.svg                             (icone dei servizi, tessere da app con
                                             l'illustrazione centrata: inlinate nel bundle,
                                             una per categoria, vedi CATEGORIA_ICONA; si
                                             rifanno con icone/prepara_icone_app.py)
  - vendor/leaflet.css, vendor/leaflet.js   (libreria vendorizzata, licenza in vendor/leaflet/)
  - vendor/fonts/                           (Montserrat, licenza OFL accanto)
  - brand/urbe-hub-donor.png                (logo Urbe Hub)
  - brand/og.png                            (anteprima social, facoltativa)
  - quindici-minuti.template.html           (la pagina "La Roma dei 15 minuti", servita su
                                             /15-minuti: stessi font, Leaflet e statistiche
                                             della mappa; legge copertura.json da sola)
  - data/copertura/classifica.json          (le aree della pagina dei 15 minuti, da
                                             prepara_classifica_15_minuti.py: scritte nella
                                             pagina, riga per riga, validate campo per campo)
  - brand/og-15-minuti.png                  (anteprima social della pagina, facoltativa)
  - traccia.js                              (MAPPA_TRACCIA, la porta delle statistiche:
                                             inlinata nella testata di tutte e due le pagine)

Scrive anche dist/vercel.json: dati a parte (strade, servizi, rete) con cache lunga
e immutabile, richiesti dalla mappa con ?v=<hash corto del contenuto> (VERSIONI);
index.html senza cache lunga; header di sicurezza; noindex anche come header, oltre al meta.

Statistiche anonime (Umami sul nostro server): solo se STATISTICHE_WEBSITE_ID (o la variabile
MAPPA_STATISTICHE_ID) e' pieno; senza, nel bundle non entra nessuno script di statistiche.

Uso:
    python3 build.py               # anteprima: noindex (meta e header)
    python3 build.py --produzione  # indicizzabile; fallisce se manca data/rete/ o data/rete-bici/
    python3 build.py --produzione --senza-bici  # produzione col solo "a piedi", per scelta

Variabile d'ambiente MAPPA_DIST: cartella di uscita diversa da dist/.
"""

import base64
import contextlib
import datetime
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
from html import escape as html_escape
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
try:
    from check_zero_footprint import check as check_zero_footprint
except ImportError:
    # Il gate e' facoltativo: senza, la build prosegue e lo dice una volta.
    print("Avviso: check_zero_footprint.py non trovato, build senza gate.", file=sys.stderr)

    def check_zero_footprint(path, strade=False, servizi=False):
        return 0

TEMPLATE_PATH = SCRIPT_DIR / "mappa-quartieri.template.html"
# Cartella di uscita: dist/ di default, MAPPA_DIST per costruire altrove senza toccarla.
DIST_DIR = Path(os.environ.get("MAPPA_DIST", SCRIPT_DIR / "dist")).resolve()
OUTPUT_PATH = DIST_DIR / "index.html"
STRADE_SRC = SCRIPT_DIR / "data" / "strade"
STRADE_OUT = DIST_DIR / "strade"
SERVIZI_SRC = SCRIPT_DIR / "data" / "servizi"
SERVIZI_OUT = DIST_DIR / "servizi"
ICONE_SRC = SCRIPT_DIR / "icone"
OG_SRC = SCRIPT_DIR / "brand" / "og.png"
OG_OUT = DIST_DIR / "og.png"
LEAFLET_LICENSE_SRC = SCRIPT_DIR / "vendor" / "leaflet" / "LICENSE"
LEAFLET_LICENSE_OUT = DIST_DIR / "leaflet-LICENSE.txt"
OFL_SRC = SCRIPT_DIR / "vendor" / "fonts" / "OFL.txt"
OFL_OUT = DIST_DIR / "OFL.txt"
META_NOINDEX = '<meta name="robots" content="noindex, nofollow">'
RETE_SRC = SCRIPT_DIR / "data" / "rete"
RETE_OUT = DIST_DIR / "rete"
# 15 minuti in bici: rete a parte (prepara_rete_bici.py, ~20 MB, fuori da git come la pedonale)
# e piste ciclabili da mostrare sulla mappa (~0,1 MB, nel repository).
RETE_BICI_SRC = SCRIPT_DIR / "data" / "rete-bici"
RETE_BICI_OUT = DIST_DIR / "rete-bici"
CICLABILI_SRC = SCRIPT_DIR / "data" / "ciclabili" / "ciclabili.json"
BICIPLAN_SRC = SCRIPT_DIR / "data" / "ciclabili" / "biciplan.json"
# Dati delle piste in dist/piste/ (cache lunga); dist/ciclabili/ e' la pagina della lente.
PISTE_OUT = DIST_DIR / "piste"
# Lente 15 minuti della 2D: dove i servizi essenziali non si raggiungono a piedi in 15 minuti
# (prepara_copertura_15_minuti.py). Il file si copia sempre in dist/ (lo legge la pagina dei 15 minuti).
COPERTURA_SRC = SCRIPT_DIR / "data" / "copertura" / "copertura.json"
COPERTURA_OUT = DIST_DIR / "copertura"
# Spenta in questo rilascio: la mappa non carica lo strato (versione a None). Torna con True.
COPERTURA_NEL_RILASCIO = True
# I 15 minuti leggono lo stesso data/servizi/servizi.json del focus:
# dist/servizi-15-minuti.json non esiste piu' (si toglie se e' rimasto li').
QUINDICI_VECCHIO_OUT = DIST_DIR / "servizi-15-minuti.json"
VERCEL_OUT = DIST_DIR / "vercel.json"
# Antenne (beta): pagina dedicata dist/antenne/index.html con i due file di dati accanto
# (prepara_antenne.py). Spenta con False, o senza i dati: la build esce come prima, senza
# pagina. La mappa dei quartieri non la collega: la pagina si apre dal suo indirizzo /antenne/.
ANTENNE_NEL_RILASCIO = True
ANTENNE_TEMPLATE_PATH = SCRIPT_DIR / "antenne.template.html"
ANTENNE_SRC = SCRIPT_DIR / "data" / "antenne"
ANTENNE_OUT = DIST_DIR / "antenne"
MARKER_MUNICIPI_ANTENNE = "/*<<MUNICIPI_II_V>>*/"
MARKER_ICONA = "<!--<<ICONA>>-->"
MUNICIPI_ANTENNE = ("II", "V")
# Vista 3D: MapLibre vendorizzato + il modulo, copiati in dist/3d/ e scaricati dalla
# mappa solo al primo "3D"; il tasto e il contratto con la 2D (aggancio) si inlinano.
VISTA3D_SRC = SCRIPT_DIR / "vista-3d"
VISTA3D_OUT = DIST_DIR / "3d"
MAPLIBRE_DIR = SCRIPT_DIR / "vendor" / "maplibre-gl"
MARKER_VISTA3D_CSS = "/*<<VISTA_3D_CSS>>*/"
MARKER_VISTA3D_JS = "/*<<VISTA_3D_JS>>*/"
# Base della 3D: lo stile "Liberty" di OpenFreeMap (vendor/openfreemap/, licenze accanto),
# adattato da stile_base_3d e scritto dentro vista-3d.js al posto di MARKER_BASE_3D; le tile
# vettoriali arrivano da OpenFreeMap, i glifi Montserrat da dist/3d/glifi/.
BASE3D_STILE = SCRIPT_DIR / "vendor" / "openfreemap" / "liberty.json"
BASE3D_GLIFI = SCRIPT_DIR / "vendor" / "glifi"
MARKER_BASE_3D = "/*<<BASE_3D>>*/null"
OPENFREEMAP_HOST = "https://tiles.openfreemap.org"

QUARTIERI_PATH = SCRIPT_DIR / "data" / "quartieri-2026.simplified.geojson"
MUNICIPI_PATH = SCRIPT_DIR / "data" / "municipi-roma.geojson"
LEAFLET_CSS_PATH = SCRIPT_DIR / "vendor" / "leaflet.css"
LEAFLET_JS_PATH = SCRIPT_DIR / "vendor" / "leaflet.js"
URBE_LOGO_PATH = SCRIPT_DIR / "brand" / "urbe-hub-donor.png"
MONTSERRAT_FONT_PATH = SCRIPT_DIR / "vendor" / "fonts" / "montserrat-latin.woff2"

MARKER_FONTS_CSS = "/*<<FONTS_CSS>>*/"
MARKER_LEAFLET_CSS = "/*<<LEAFLET_CSS>>*/"
MARKER_LEAFLET_JS = "/*<<LEAFLET_JS>>*/"
MARKER_QUARTIERI = "/*<<QUARTIERI>>*/"
MARKER_MUNICIPI = "/*<<MUNICIPI>>*/"
# Contorno di Roma (unione dei municipi, anelli chiusi in gradi): la maschera fuori Roma della 3D
MARKER_ROMA_CONTORNO = "/*<<ROMA_CONTORNO>>*/"
MARKER_URBE_LOGO = "<<URBE_LOGO>>"
MARKER_ICONE_SERVIZI = "/*<<ICONE_SERVIZI>>*/"
MARKER_VERSIONI = "/*<<VERSIONI>>*/"
MARKER_INTRO_SVG = "<<INTRO_SVG>>"
MARKER_MUNICIPI_CIFRE = "/*<<MUNICIPI_CIFRE>>*/"

# Il municipio in cifre nel riquadro del municipio: due cifre del municipio e il link
# alla sua pagina sul sito dei conti dei municipi. Nome e indirizzo del sito stanno solo qui.
# La mappa non scarica niente da quel sito: le cifre sono inlinate, resta solo il link.
SITO_CONTI = {"nome": "Roma in chiaro", "url": "https://romainchiaro.it"}
MUNICIPI_CIFRE_PATH = SCRIPT_DIR / "data" / "municipi-in-cifre.json"
MARKER_TRACCIA_JS = "/*<<TRACCIA_JS>>*/"
TRACCIA_JS_PATH = SCRIPT_DIR / "traccia.js"

# Pagina "La Roma dei 15 minuti": dist/15-minuti/index.html, servita su /15-minuti (rewrite in
# vercel.json). Legge /copertura/copertura.json da se' (percorso assoluto: /15-minuti e
# /15-minuti/ chiedono lo stesso file) e scrive la classifica gia' nel suo HTML.
QUINDICI_TEMPLATE_PATH = SCRIPT_DIR / "quindici-minuti.template.html"
QUINDICI_OUT = DIST_DIR / "15-minuti" / "index.html"
# Pagina /ciclabili: dist/ciclabili/index.html (rewrite in vercel.json). Statica: i numeri si leggono a
# build da data/ciclabili/biciplan.json e si scrivono nell'HTML; l'elenco delle inaugurazioni esce solo
# se inaugurazioni.json ha "approvato": true (lo decide chi cura il progetto, la build non lo tocca).
CICLABILI_PAGINA_TEMPLATE_PATH = SCRIPT_DIR / "ciclabili.template.html"
CICLABILI_PAGINA_OUT = DIST_DIR / "ciclabili" / "index.html"
INAUGURAZIONI_SRC = SCRIPT_DIR / "data" / "ciclabili" / "inaugurazioni.json"
MARKER_CICL_LOTTI = "<!--<<CICL_LOTTI>>-->"
MARKER_CICL_INAUGURAZIONI = "<!--<<CICL_INAUGURAZIONI>>-->"
MARKER_CICL_ISTAT_STIME = "<!--<<CICL_ISTAT_STIME>>-->"
# Fonti di ogni lotto del GRAB (lo stato viene da biciplan.json["grab"], scritto a mano da grab.md).
_RSM_GRAB = ("Roma Servizi per la Mobilità, pagina del progetto, 17/03/2026",
             "https://romamobilita.it/piani-e-progetti/grab-la-ciclovia-romana/")
_ASTRAL = ("Astral, determinazioni 2025-2026", "https://www.astralspa.it/delibere-2026-dal-1-gennaio-al-31-maggio/")
GRAB_FONTI = {
    1: [("Roma Capitale, notizia del 16/04/2025",
         "https://www.comune.roma.it/web/it/notizia/inaugurato-primo-lotto-lavori-grab.page"), _RSM_GRAB,
        ("Astral, determinazioni dell'08/06 e del 03/08/2026", "https://www.astralspa.it/delibere-2026-dal-1-gennaio-al-31-maggio/")],
    2: [_RSM_GRAB, ("Astral, determina n. 806 del 07/11/2025", None)],
    3: [("Un articolo del 07/09/2026 di 7colli, che riporta cinque avvisi di proroga dei lavori pubblicati il 27-28/08/2026 sull'Albo Pretorio di Roma Capitale (gli avvisi non sono stati letti)", None)],
    4: [_RSM_GRAB, ("Astral, determinazione del 13/07/2026", "https://www.astralspa.it/delibere-2026-dal-1-gennaio-al-31-maggio/")],
    5: [_RSM_GRAB, ("Astral, determinazione del 13/07/2026", "https://www.astralspa.it/delibere-2026-dal-1-gennaio-al-31-maggio/")],
    6: [_RSM_GRAB],
}
CLASSIFICA_SRC = SCRIPT_DIR / "data" / "copertura" / "classifica.json"
OG_15_SRC = SCRIPT_DIR / "brand" / "og-15-minuti.png"
OG_15_OUT = DIST_DIR / "og-15-minuti.png"
MARKER_CLASSIFICA = {
    "principale": "<!--<<CLASSIFICA_PRINCIPALE>>-->",
    "seconda": "<!--<<CLASSIFICA_SECONDA>>-->",
    "solo_media": "<!--<<CLASSIFICA_SOLO_MEDIA>>-->",
}
# Chiavi delle categorie del file -> come le legge chi visita, nella riga della classifica.
CLASSIFICA_NOMI = {"nido": "nido", "infanzia": "infanzia", "primaria": "primaria", "media": "media",
                   "farmacie": "farmacia", "parchi": "parco"}
_RE_CODICE_AREA = re.compile(r"^[A-Z]{2}\.[IVX]+\.\d{2}$")
_RE_MUNICIPIO = re.compile(r"^[IVX]+$")

# ---------- Statistiche anonime (Umami, sul nostro server) ----------
# Si accendono solo con l'ID del sito: senza, nel bundle non entra nessuno script di
# statistiche e la CSP non cita l'host (un fork del repository pubblico esce cosi'). Chi
# usa un proprio Umami cambia host, ID, link e domini; le variabili d'ambiente
# MAPPA_STATISTICHE_ID, MAPPA_STATISTICHE_LINK e MAPPA_STATISTICHE_SRI valgono piu' delle costanti.
STATISTICHE_HOST = "https://statistiche.romaquartieri.it"
# L'ID del sito in Umami (un UUID). Vuoto = niente statistiche.
STATISTICHE_WEBSITE_ID = "e64e0e86-8411-4550-a522-5042428e6f63"
# Il link pubblico di condivisione di Umami. Vuoto = niente link nel pannello "Cos'e'".
STATISTICHE_LINK_PUBBLICO = "https://statistiche.romaquartieri.it/share/yOxOhcv40CICQKN3"
# Lo script manda dati solo da questi host (confronto esatto con window.location.hostname,
# separati da virgola): anteprime, localhost e fork su altri domini non contano mai.
# www.romaquartieri.it rimanda all'apex con un 308, quindi basta l'apex.
STATISTICHE_DOMINI = "romaquartieri.it"
# Subresource Integrity dello script ("sha384-..."): il browser lo esegue solo se il file e'
# quello. Vuoto = niente attributo integrity. OGNI AGGIORNAMENTO DI UMAMI CAMBIA script.js:
# va ricalcolato e aggiornato qui nello stesso momento, se no lo script non parte (la mappa
# resta intatta, le statistiche si fermano). Con l'integrity il tag porta anche
# crossorigin="anonymous": il server deve mandare Access-Control-Allow-Origin su script.js
# (Umami lo fa da se' in produzione). Per i test nel browser, che servono uno script vuoto al
# posto di quello vero, il dist/ si costruisce con MAPPA_STATISTICHE_SRI= (vuota).
# Umami 3.4.1 (script.js servito dal nostro server, hash uguale prima e dopo un riavvio).
STATISTICHE_SRI = "sha384-ZMxgpYfO/phGz4GiYTIZhcauuGKTb2onmOB5gsiigjmBR38DGAmIna5J1Y/dM/13"
# Il tag dello script, in testa al template; il blocco del link (testo nel template) fra i
# due marker del pannello "Cos'e'", con <<STATISTICHE_URL>> al posto dell'indirizzo.
MARKER_STATISTICHE_TAG = "<!--<<STATISTICHE_TAG>>-->"
MARKER_STATISTICHE_LINK = "<!--<<STATISTICHE_LINK>>-->"
MARKER_STATISTICHE_LINK_FINE = "<!--<</STATISTICHE_LINK>>-->"
MARKER_STATISTICHE_URL = "<<STATISTICHE_URL>>"
_RE_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


# Categoria -> file SVG in icone/ (inlinato nel bundle). La categoria
# "altro" (Universita', Parrocchie, CAF, Carabinieri, Polizia, Sedi Municipi, Stazioni,
# Aree cani: 9 strati eterogenei senza un'icona comune)
# resta senza icona per scelta: niente marker sulla mappa, ma il conteggio compare comunque
# nella scheda dell'area. Scuole (per tipo), case della comunita' e pronto soccorso vengono
# dalla citta' dei 15 minuti; "sanita" sono solo ambulatori e CUP del Piano dei Servizi, con
# un'icona propria per non confonderli col pronto soccorso (vedi importa_servizi.py).
CATEGORIA_ICONA = {
    "nido": "nido.svg",
    "infanzia": "infanzia.svg",
    "primaria": "primaria.svg",
    "media": "media.svg",
    "superiore": "superiore.svg",
    "casa_comunita": "casa-comunita.svg",
    "pronto_soccorso": "pronto-soccorso.svg",
    "pronto_soccorso_specialistico": "pronto-soccorso.svg",
    "pronto_soccorso_pediatrico": "pronto-soccorso.svg",
    "sanita": "ambulatorio.svg",
    "farmacie": "farmacia.svg",
    "parchi_e_aree_gioco": "parco.svg",
    "musei_e_cultura": "museo.svg",
    "centri_anziani": "centro-anziani.svg",
    "impianti_sportivi": "sport.svg",
    "mercati": "mercato.svg",
    "biblioteche": "biblioteca.svg",
    "consultori": "consultorio.svg",
    "metro": "metro.svg",
    "tram": "tram.svg",
    "treno": "treno.svg",
}

# Whitelist delle properties: garanzia sul CONTENUTO, non solo sui file di input.
# Qualunque property fuori da questi elenchi viene scartata prima dell'inlining.
QUARTIERI_PROPERTIES_WHITELIST = (
    "denominazione",
    "tipo",
    "municipio",
    "municipio_num_arabo",
    "codice",
    "superficie_kmq",
    "classe_funzionalita",
)
MUNICIPI_PROPERTIES_WHITELIST = (
    "municipio",
    "name",
    "romano",
)


# Accenti mancanti nei toponimi: la vocale finale accentata (A) e' scritta come
# apostrofo (A'). Correzione SOLO su questa classe, con match esatto sull'intera
# denominazione: gli apostrofi legittimi restano intatti per costruzione, incluse
# le elisioni "DE'" (CASAL DE' PAZZI, TOR DE' CENCI...) e SANT'/DELL'/D'.
# Fonte confermata: resa ufficiale dei toponimi (Cinecitta', Citta', Pieta', Universita').
DENOMINAZIONI_ACCENTI = {
    "CINECITTA'": "CINECITTÀ",
    "CINECITTA' EST": "CINECITTÀ EST",
    "CITTA' MILITARE DELLA CECCHIGNOLA": "CITTÀ MILITARE DELLA CECCHIGNOLA",
    "LAMARO - CINECITTA'": "LAMARO - CINECITTÀ",
    "SANTA MARIA DELLA PIETA'": "SANTA MARIA DELLA PIETÀ",
    "SAPIENZA UNIVERSITA'": "SAPIENZA UNIVERSITÀ",
    "TOR VERGATA UNIVERSITA'": "TOR VERGATA UNIVERSITÀ",
}


def normalizza_denominazioni(geojson):
    for feature in geojson.get("features", []):
        props = feature.get("properties") or {}
        nome = props.get("denominazione")
        if nome in DENOMINAZIONI_ACCENTI:
            props["denominazione"] = DENOMINAZIONI_ACCENTI[nome]
    return geojson


def whitelist_feature_collection(geojson, properties_whitelist):
    features_in = geojson.get("features", []) if isinstance(geojson, dict) else []
    features_out = []
    for feature in features_in:
        props_in = feature.get("properties") or {}
        props_out = {
            chiave: props_in[chiave]
            for chiave in properties_whitelist
            if chiave in props_in
        }
        features_out.append({
            "type": "Feature",
            "properties": props_out,
            "geometry": feature.get("geometry"),
        })
    return {"type": "FeatureCollection", "features": features_out}


def anello_a_delta(anello):
    # [[lon, lat], ...] -> [x0, y0, dx1, dy1, ...] in interi da 1e-5 gradi (~1 m): stessa
    # precisione utile del geojson semplificato, meta' del peso. Il template la ricostruisce.
    out, px, py = [], 0, 0
    for lon, lat in anello:
        x, y = int(round(lon * 1e5)), int(round(lat * 1e5))
        out += [x - px, y - py]
        px, py = x, y
    return out


def compatta_feature_collection(geojson):
    # Ogni feature diventa [properties, poligoni] (sempre MultiPolygon): le properties
    # arrivano gia' dalla whitelist, qui cambia solo la scrittura della geometria.
    compatte = []
    for f in geojson["features"]:
        g = f["geometry"]
        if g["type"] == "Polygon":
            poligoni = [g["coordinates"]]
        elif g["type"] == "MultiPolygon":
            poligoni = g["coordinates"]
        else:
            raise SystemExit("Errore: geometria non prevista (" + str(g["type"]) + ") nei quartieri.")
        compatte.append([f["properties"], [[anello_a_delta(a) for a in pol] for pol in poligoni]])
    return compatte


def semplifica(punti, tolleranza):
    # Douglas-Peucker iterativo su [(x, y), ...]: tiene primo e ultimo punto.
    if len(punti) < 3:
        return punti
    tieni = [False] * len(punti)
    tieni[0] = tieni[-1] = True
    pila = [(0, len(punti) - 1)]
    while pila:
        a, b = pila.pop()
        (ax, ay), (bx, by) = punti[a], punti[b]
        dx, dy = bx - ax, by - ay
        lung = math.hypot(dx, dy) or 1e-9
        peggiore, indice = 0.0, None
        for i in range(a + 1, b):
            px, py = punti[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / lung
            if d > peggiore:
                peggiore, indice = d, i
        if indice is not None and peggiore > tolleranza:
            tieni[indice] = True
            pila += [(a, indice), (indice, b)]
    return [q for q, k in zip(punti, tieni) if k]


def contorno_unione(municipi_geojson):
    # Contorno di Roma come unione dei 15 municipi, in gradi (lon, lat), senza i confini
    # interni. Niente shapely: i confini dei municipi coincidono vertice per vertice (con
    # qualche scheggia), quindi basta lavorare sugli spigoli. Ogni anello e' orientato
    # (esterni antiorari, buchi orari) e i suoi spigoli diventano spigoli orientati; uno
    # spigolo condiviso fra due municipi compare due volte, una per verso, e le due copie
    # si annullano: restano solo gli spigoli del bordo. Si concatenano in anelli e, ai nodi
    # con piu' uscite (dove due pezzi si toccano in un punto), si prende la svolta piu' a
    # destra rispetto allo spigolo d'arrivo: gli anelli escono separati, mai incrociati.
    # Si tengono gli anelli antiorari piu' grandi di una scheggia: il contorno principale
    # e l'isola amministrativa del Municipio XV; il buco del Vaticano e le schegge cadono.
    def arrotonda(c):
        return (round(c[0], 6), round(c[1], 6))

    def area_con_segno(pts):
        return sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                   for i in range(len(pts))) / 2.0

    spigoli = {}
    for f in municipi_geojson["features"]:
        g = f["geometry"]
        poligoni = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for pol in poligoni:
            for n_anello, anello in enumerate(pol):
                pts = []
                for c in anello:
                    p = arrotonda(c)
                    if not pts or p != pts[-1]:
                        pts.append(p)
                if len(pts) > 1 and pts[0] == pts[-1]:
                    pts.pop()
                if len(pts) < 3:
                    continue
                if (area_con_segno(pts) > 0) != (n_anello == 0):
                    pts.reverse()
                for i in range(len(pts)):
                    a, b = pts[i], pts[(i + 1) % len(pts)]
                    if spigoli.get((b, a), 0) > 0:
                        spigoli[(b, a)] -= 1
                    else:
                        spigoli[(a, b)] = spigoli.get((a, b), 0) + 1

    uscite = {}
    for (a, b), n in spigoli.items():
        for _ in range(n):
            uscite.setdefault(a, []).append(b)

    anelli = []
    while uscite:
        inizio = next(iter(uscite))
        anello, prec, cur = [inizio], None, inizio
        while True:
            cand = uscite.get(cur)
            if not cand:
                break
            if len(cand) == 1 or prec is None:
                nxt = cand[0]
            else:
                # svolta piu' a destra = angolo con segno minimo fra spigolo d'arrivo e d'uscita
                din = (cur[0] - prec[0], cur[1] - prec[1])
                nxt = min(cand, key=lambda c: math.atan2(din[0] * (c[1] - cur[1]) - din[1] * (c[0] - cur[0]),
                                                         din[0] * (c[0] - cur[0]) + din[1] * (c[1] - cur[1])))
            cand.remove(nxt)
            if not cand:
                del uscite[cur]
            prec, cur = cur, nxt
            if cur == inizio:
                break
            anello.append(cur)
        if len(anello) >= 3 and area_con_segno(anello) > 1e-4:
            anelli.append(anello)
    anelli.sort(key=lambda a: -area_con_segno(a))
    return anelli


# Dove parte il tratto dell'intro: la foce del Tevere (Ostia).
FOCE_TEVERE = (12.2385, 41.7300)


def costruisci_intro_svg(municipi_geojson, larghezza=1000):
    # Contorno di Roma (unione dei 15 municipi, un tratto solo) per l'intro animata, gia'
    # proiettato in Web Mercator (la stessa proiezione di Leaflet e della 3D): cosi' il
    # disegno si posa esatto sulla mappa vera. Il riquadro e' quello dei municipi, che
    # coincide con quello dell'unione. Resta dentro il primo pezzo del body, prima dei
    # dati: leggere ~3 KB non ritarda nulla e l'intro parte mentre il resto del file si
    # carica.
    def proietta(lon, lat):
        return lon, math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))

    anelli = [[proietta(*p) for p in anello] for anello in contorno_unione(municipi_geojson)]
    tutti = []
    for f in municipi_geojson["features"]:
        g = f["geometry"]
        poligoni = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        tutti += [proietta(*c[:2]) for pol in poligoni for anello in pol for c in anello]
    minx, maxx = min(p[0] for p in tutti), max(p[0] for p in tutti)
    miny, maxy = min(p[1] for p in tutti), max(p[1] for p in tutti)
    scala = larghezza / (maxx - minx)
    altezza = int(math.ceil((maxy - miny) * scala))

    def numero(v):
        # un decimale (un'unita' del viewBox sono ~40 m: il tratto resta liscio anche grande)
        s = "%.1f" % v
        return s[:-2] if s.endswith(".0") else s

    foce = proietta(*FOCE_TEVERE)
    d = []
    lunghezze = []
    for anello in anelli:
        pts = [((x - minx) * scala, (maxy - y) * scala) for x, y in anello]
        if anello is anelli[0]:
            # il tratto parte dalla foce del Tevere: il vertice piu' vicino diventa il primo
            fx, fy = (foce[0] - minx) * scala, (maxy - foce[1]) * scala
            k = min(range(len(pts)), key=lambda i: (pts[i][0] - fx) ** 2 + (pts[i][1] - fy) ** 2)
            pts = pts[k:] + pts[:k]
        # Anello chiuso: si semplifica in due meta' (primo e ultimo punto coincidono, quindi
        # altrimenti il segmento di riferimento e' nullo); primo punto e meta' restano.
        pts = pts + [pts[0]]
        meta = len(pts) // 2
        pts = semplifica(pts[:meta + 1], 1.6) + semplifica(pts[meta:], 1.6)[1:]
        if len(pts) < 4:
            continue
        d.append("M" + "L".join("%s %s" % (numero(x), numero(y)) for x, y in pts[:-1]) + "Z")
        lunghezze.append(sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)))

    def lat(y):
        return math.degrees(2 * math.atan(math.exp(math.radians(y))) - math.pi / 2)

    # Quota dell'anello principale sulla lunghezza totale: il tratteggio dell'intro riparte a ogni
    # sottopercorso, quindi il disegno scorre su quella lunghezza (vedi --L nel template).
    anello_quota = lunghezze[0] / sum(lunghezze)
    return ('<svg id="intro-contorno" viewBox="0 0 %d %d" data-ovest="%.6f" data-est="%.6f" '
            'data-nord="%.6f" data-sud="%.6f" data-anello="%.4f" aria-hidden="true" focusable="false">'
            '<path id="intro-tratto" pathLength="1" d="%s"/></svg>'
            % (larghezza, altezza, minx, maxx, lat(maxy), lat(miny), anello_quota, "".join(d)))


def hash_corto(files):
    h = hashlib.sha1()
    for f in sorted(files):
        h.update(f.name.encode("utf-8"))
        h.update(f.read_bytes())
    return h.hexdigest()[:10]


def statistiche_id():
    # L'ID del sito in Umami ("" = statistiche spente); la variabile d'ambiente vince.
    valore = os.environ.get("MAPPA_STATISTICHE_ID", STATISTICHE_WEBSITE_ID).strip()
    if valore and not _RE_UUID.match(valore):
        raise SystemExit("Errore: l'ID delle statistiche non e' un UUID (" + valore + ").")
    return valore


def statistiche_link():
    # Il link pubblico alle statistiche ("" = niente link nel pannello).
    valore = os.environ.get("MAPPA_STATISTICHE_LINK", STATISTICHE_LINK_PUBBLICO).strip()
    if valore and not re.match(r"^https://[^\s\"'<>]+$", valore):
        raise SystemExit("Errore: il link delle statistiche deve essere un indirizzo https (" + valore + ").")
    return valore


def tag_statistiche():
    # Lo script di Umami (attributi letti dalla 3.4), solo con l'ID. async e non defer: un
    # defer su un altro host terrebbe fermo il DOMContentLoaded (e l'intro, che lo aspetta)
    # finche' il server risponde. auto-track spento, e non solo auto-pageview: la mappa
    # riscrive l'hash a ogni scelta (replaceState, pushState entrando in 3D) e con auto-track
    # acceso il tracker aggancerebbe comunque la cronologia, dove a ogni replaceState sposta
    # anche il referrer sulla pagina stessa, oltre a un ascoltatore dei clic che qui non
    # serve. La pagina vista e gli eventi li manda MAPPA_TRACCIA nel template, con l'URL
    # ridotto al percorso; exclude-search ed exclude-hash restano come seconda rete.
    sito = statistiche_id()
    if not sito:
        return ""
    attributi = [
        ("id", "rq-statistiche"),
        ("src", STATISTICHE_HOST.rstrip("/") + "/script.js"),
        ("data-website-id", sito),
        ("data-domains", STATISTICHE_DOMINI),
        ("data-auto-track", "false"),
        ("data-do-not-track", "true"),
        ("data-exclude-search", "true"),
        ("data-exclude-hash", "true"),
    ]
    sri = os.environ.get("MAPPA_STATISTICHE_SRI", STATISTICHE_SRI).strip()
    if sri:
        if not re.match(r"^sha(256|384|512)-[A-Za-z0-9+/]+={0,2}$", sri):
            raise SystemExit("Errore: STATISTICHE_SRI non e' un hash sha256/384/512 in base64 (" + sri + ").")
        attributi += [("integrity", sri), ("crossorigin", "anonymous")]
    return "<script async " + " ".join(k + '="' + html_escape(v, quote=True) + '"' for k, v in attributi) + "></script>"


def applica_statistiche(html):
    # Tag in testa (o niente) e blocco del link nel pannello "Cos'e'" (o niente). La pagina dei
    # 15 minuti non ha il pannello: senza i due marker del link cambia solo il tag.
    html = html.replace(MARKER_STATISTICHE_TAG, tag_statistiche())
    if MARKER_STATISTICHE_LINK not in html and MARKER_STATISTICHE_LINK_FINE not in html:
        return html
    i, j = html.index(MARKER_STATISTICHE_LINK), html.index(MARKER_STATISTICHE_LINK_FINE)
    link = statistiche_link()
    blocco = html[i + len(MARKER_STATISTICHE_LINK):j].replace(MARKER_STATISTICHE_URL, html_escape(link, quote=True)) if link else ""
    return html[:i] + blocco + html[j + len(MARKER_STATISTICHE_LINK_FINE):]


def csp_report_only():
    # CSP in sola segnalazione: pagina con script e stili inline, font in data:, tile
    # OpenStreetMap (immagini e fetch), worker blob: di MapLibre, e l'host delle statistiche
    # (script e invio) solo se sono accese. Niente frame-ancestors: la mappa si puo'
    # incorniciare in altre pagine. Se le tile cambiano fornitore, va cambiato anche l'host qui:
    # la 2D usa le tile raster di OpenStreetMap, la 3D le vettoriali e lo sprite di OpenFreeMap.
    stat = (" " + STATISTICHE_HOST.rstrip("/")) if statistiche_id() else ""
    return (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' blob:" + stat + "; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob: https://tile.openstreetmap.org " + OPENFREEMAP_HOST + "; "
        "font-src 'self' data:; "
        "connect-src 'self' https://tile.openstreetmap.org " + OPENFREEMAP_HOST + stat + "; "
        "worker-src 'self' blob:; "
        "object-src 'none'; base-uri 'self'; form-action 'self'"
    )


def config_vercel(produzione=False):
    # dist/ e' la cartella pubblicata: i dati cambiano nome (?v=) quando cambiano, quindi
    # possono restare in cache per un anno; index.html si rivalida sempre. Il noindex sta
    # anche qui come header (per i JSON che non hanno il meta), tranne in produzione.
    immutabile = [{"key": "Cache-Control", "value": "public, max-age=31536000, immutable"}]
    rivalida = [{"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"}]
    con_v = [{"type": "query", "key": "v"}]
    generale = [
        {"key": "X-Content-Type-Options", "value": "nosniff"},
        {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"},
        {"key": "Content-Security-Policy-Report-Only", "value": csp_report_only()},
    ]
    if not produzione:
        generale.insert(0, {"key": "X-Robots-Tag", "value": "noindex, nofollow"})
    # La pagina dei 15 minuti sta in dist/15-minuti/index.html: il rewrite la serve anche su
    # /15-minuti senza la barra finale, e si rivalida sempre come la mappa.
    return {
        "rewrites": [{"source": "/15-minuti", "destination": "/15-minuti/index.html"},
                     {"source": "/ciclabili", "destination": "/ciclabili/index.html"}],
        "headers": [
            {"source": "/(.*)", "headers": generale},
            {"source": "/", "headers": rivalida},
            {"source": "/index.html", "headers": rivalida},
            {"source": "/15-minuti", "headers": rivalida},
            {"source": "/15-minuti/index.html", "headers": rivalida},
            {"source": "/ciclabili", "headers": rivalida},
            {"source": "/ciclabili/index.html", "headers": rivalida},
            # Cache di un anno solo con ?v=<hash>: ogni richiesta di questi gruppi lo porta
            # (conVersione, conV, glifi). Senza (un 404, un link a mano, le licenze in /3d/)
            # niente immutable, cosi' un errore non resta in cache per un anno.
            {"source": "/strade/(.*)", "has": con_v, "headers": immutabile},
            {"source": "/rete/(.*)", "has": con_v, "headers": immutabile},
            {"source": "/rete-bici/(.*)", "has": con_v, "headers": immutabile},
            {"source": "/piste/(.*)", "has": con_v, "headers": immutabile},
            {"source": "/copertura/(.*)", "has": con_v, "headers": immutabile},
            {"source": "/servizi/(.*)", "has": con_v, "headers": immutabile},
            {"source": "/3d/(.*)", "has": con_v, "headers": immutabile},
            # Antenne (beta): la pagina si rivalida sempre, i due file di dati hanno ?v=<hash>.
            {"source": "/antenne", "headers": [{"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"}]},
            {"source": "/antenne/", "headers": [{"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"}]},
            {"source": "/antenne/index.html", "headers": [{"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"}]},
            {"source": "/antenne/antenne.json", "headers": immutabile},
            {"source": "/antenne/civici.json", "headers": immutabile},
        ]
    }


def scrivi_vercel_json(produzione=False):
    VERCEL_OUT.write_text(json.dumps(config_vercel(produzione), indent=2) + "\n", encoding="utf-8")


def senza_noindex(html):
    # Versione indicizzabile: toglie il meta robots dall'output (il template resta noindex).
    if META_NOINDEX not in html:
        raise SystemExit("Errore: meta noindex non trovato nel template, impossibile toglierlo.")
    return html.replace(META_NOINDEX + "\n", "", 1).replace(META_NOINDEX, "", 1)


def copia_licenze_e_og():
    # Testi di licenza di Leaflet e Montserrat accanto al bundle; l'anteprima social si
    # copia solo se c'e'.
    for src, out in ((LEAFLET_LICENSE_SRC, LEAFLET_LICENSE_OUT), (OFL_SRC, OFL_OUT)):
        if not src.exists():
            raise SystemExit("Errore: licenza mancante " + str(src) + ".")
        shutil.copyfile(src, out)
    if OG_SRC.exists():
        shutil.copyfile(OG_SRC, OG_OUT)
    elif OG_OUT.exists():
        OG_OUT.unlink()


def leggi_input_obbligatorio(path):
    if not path.exists():
        raise SystemExit(
            "Errore: input mancante " + str(path) + ". Il builder non puo' "
            "procedere (nessun fallback su altri dati)."
        )
    return path.read_text(encoding="utf-8")


def leggi_binario_obbligatorio(path):
    if not path.exists():
        raise SystemExit("Errore: asset mancante " + str(path) + ".")
    return path.read_bytes()


def data_uri_png(path):
    b = leggi_binario_obbligatorio(path)
    return "data:image/png;base64," + base64.b64encode(b).decode("ascii")


def costruisci_fonts_css():
    # Montserrat come font variabile (asse peso 100-900), subset latin, inlinato
    # in base64: nessun fetch a Google a runtime (self-contained reale + niente
    # IP dei visitatori a Google, che in UE e' stato giudicato violazione GDPR).
    b = leggi_binario_obbligatorio(MONTSERRAT_FONT_PATH)
    b64 = base64.b64encode(b).decode("ascii")
    return (
        "@font-face{font-family:'Montserrat';font-style:normal;"
        "font-weight:100 900;font-display:swap;"
        "src:url('data:font/woff2;base64," + b64 + "') format('woff2');}"
    )


def escava_chiusura_script(testo):
    # Il parser HTML chiude lo <script> su "</script" in modo case-insensitive:
    # neutralizziamo ogni variante di maiuscole/minuscole, non solo i due casi estremi.
    return re.sub(r"</(script)", r"<\\/\1", testo, flags=re.IGNORECASE)


def dump_json_sicuro(dati):
    testo = json.dumps(dati, ensure_ascii=False, separators=(",", ":"))
    return testo.replace("</", "<\\/")


def copia_strade():
    # Le vie viaggiano come file a parte (4 MB, troppi da inlinare): la mappa li
    # chiede con fetch alla prima ricerca. Si riscrivono campo per campo, cosi'
    # in dist/ non arriva nulla oltre a nome, aree, metri e tracciato.
    if not (STRADE_SRC / "indice.json").exists():
        raise SystemExit("Errore: input mancante " + str(STRADE_SRC / "indice.json") + ".")
    if STRADE_OUT.exists():
        shutil.rmtree(STRADE_OUT)
    STRADE_OUT.mkdir(parents=True)
    indice = json.loads((STRADE_SRC / "indice.json").read_text(encoding="utf-8"))
    vie = [[str(nome), [str(c) for c in aree]] for nome, aree in indice["vie"]]
    (STRADE_OUT / "indice.json").write_text(dump_json_sicuro({"vie": vie}), encoding="utf-8")
    for f in sorted(STRADE_SRC.glob("m*.json")):
        dati = json.loads(f.read_text(encoding="utf-8"))
        quartieri = {
            str(cod): [[str(r[0]), int(r[1]), r[2]] for r in righe]
            for cod, righe in dati["quartieri"].items()
        }
        (STRADE_OUT / f.name).write_text(dump_json_sicuro({"quartieri": quartieri}), encoding="utf-8")
    for f in sorted(STRADE_OUT.glob("*.json")):
        if check_zero_footprint(f, strade=True) != 0:
            raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("Strade: " + str(len(vie)) + " vie, gate OK su "
          + str(len(list(STRADE_OUT.glob("*.json")))) + " file.")
    return hash_corto(list(STRADE_OUT.glob("*.json")))


def costruisci_icone_servizi():
    # Un SVG per categoria, letto cosi' com'e' (niente binario, niente base64: e' solo
    # markup e un <title> in italiano, il gate lo attraversa come il resto del bundle).
    icone = {}
    for categoria, nomefile in CATEGORIA_ICONA.items():
        path = ICONE_SRC / nomefile
        if not path.exists():
            raise SystemExit("Errore: icona mancante " + str(path) + ".")
        icone[categoria] = path.read_text(encoding="utf-8").strip()
    return icone


# Campo 9 delle righe dei servizi (scheda del servizio): chiavi note e tipi, niente altro.
# m codici meccanografici, w siti web, ic istituto di riferimento, p posti, z sezioni, l chiuso per lavori.
_RE_CODICE_MIM = re.compile(r"^[A-Za-z0-9]{6,12}$")


def data_it(iso):
    a, m, g = iso.split("-")
    if not (len(a) == 4 and len(m) == 2 and len(g) == 2 and (a + m + g).isdigit()):
        raise ValueError("data non valida: " + iso)
    return g + "/" + m + "/" + a


def costruisci_municipi_cifre(path=MUNICIPI_CIFRE_PATH):
    # Dal file di prepara_municipi_in_cifre.py tiene solo quello che la scheda mostra:
    # per municipio la spesa per abitante e la sua posizione fra i 15, il numero dei progetti,
    # quanti senza importo e la somma; poi la riga della fonte e il link al sito dei conti.
    try:
        d = json.loads(leggi_input_obbligatorio(path))
        spesa = d["indicatori"]["spesa_per_abitante"]
        prog = d["indicatori"]["progetti_pnrr_giubileo"]
        if sorted(d["municipi"], key=int) != [str(n) for n in range(1, 16)]:
            raise ValueError("servono i municipi da 1 a 15")
        m = {}
        for n in range(1, 16):
            r = d["municipi"][str(n)]
            s, pos, num, senza, imp = (r["spesa_per_abitante_euro"], r["spesa_per_abitante_posizione"],
                                       r["progetti"], r["progetti_senza_importo"], r["progetti_importo_euro"])
            if not (isinstance(s, (int, float)) and s > 0 and isinstance(pos, int) and 1 <= pos <= 15
                    and isinstance(num, int) and isinstance(senza, int) and 0 <= senza <= num
                    and isinstance(imp, (int, float)) and imp >= 0 and isinstance(r["romano"], str)):
                raise ValueError("cifre non valide per il municipio " + str(n))
            m[str(n)] = {"r": r["romano"], "s": s, "p": pos, "n": num, "nn": senza, "e": imp}
        if sorted(x["p"] for x in m.values()) != list(range(1, 16)):
            raise ValueError("le posizioni della spesa per abitante non vanno da 1 a 15")
        letto_s, letto_p = data_it(spesa["data_lettura"]), data_it(prog["data_lettura"])
        if letto_s == letto_p:
            riga = spesa["fonte_breve"] + " e " + prog["fonte_breve"] + ", lette il " + letto_s
        else:
            riga = spesa["fonte_breve"] + " (letto il " + letto_s + ") e " + prog["fonte_breve"] + " (lette il " + letto_p + ")"
        dettaglio = ("Spesa per abitante: " + spesa["fonte"] + "; " + spesa["periodo"] + ". "
                     "Progetti: " + prog["fonte"] + ". " + prog["non_misura"])
    except (KeyError, TypeError, ValueError, AttributeError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(path) + " non valido (" + str(exc) + ").")
    return {
        "sito": dict(SITO_CONTI),
        "fonte": "Fonte: Roma Capitale, " + riga,
        "dettaglio": dettaglio,
        "m": m,
    }


def info_servizio_valida(info, riga):
    def errore(perche):
        raise SystemExit("Errore: info non valida (" + perche + ") in servizi.json: " + str(riga)[:120])
    if not isinstance(info, dict):
        errore("non e' un oggetto")
    pulita = {}
    for k, v in info.items():
        if k == "m":
            if not isinstance(v, list) or not all(isinstance(x, str) and _RE_CODICE_MIM.match(x) for x in v):
                errore("m")
            if v: pulita["m"] = list(v)
        elif k == "w":
            if not isinstance(v, list) or not all(isinstance(x, str) and re.match(r"^https?://\S+$", x) for x in v):
                errore("w")
            if v: pulita["w"] = list(v)
        elif k == "ic":
            if not isinstance(v, str):
                errore("ic")
            if v.strip(): pulita["ic"] = v.strip()
        elif k in ("p", "z"):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                errore(k)
            if v: pulita[k] = v
        elif k == "l":
            if isinstance(v, bool) or v not in (0, 1):
                errore("l")
            if v: pulita["l"] = 1
        else:
            errore("chiave sconosciuta " + str(k))
    return pulita


def copia_servizi():
    # Stessa logica di copia_strade(): i punti dei servizi non entrano nel bundle, la
    # mappa li chiede con fetch al primo focus o alla prima citta' dei 15 minuti (un solo
    # file per le due modalita'). Formato a righe {c: [categorie], p: [[indice categoria,
    # nome, codice area, municipio, lat, lon, (indirizzo, dettaglio, "prevista", info)]]},
    # riscritto campo per campo: nient'altro arriva in dist/.
    servizi_path = SERVIZI_SRC / "servizi.json"
    if not servizi_path.exists():
        raise SystemExit("Errore: input mancante " + str(servizi_path) + " (python3 importa_servizi.py).")
    try:
        dati = json.loads(servizi_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit("Errore: " + str(servizi_path) + " non valido (" + str(exc) + ").")
    categorie = [str(c) for c in dati["c"]]
    fuori = [c for c in categorie if c not in CATEGORIA_ICONA]
    if fuori:
        raise SystemExit("Errore: categorie senza icona in " + str(servizi_path) + ": " + ", ".join(fuori))
    punti = []
    for r in dati["p"]:
        if not (6 <= len(r) <= 10) or not (0 <= int(r[0]) < len(categorie)) or (len(r) >= 9 and r[8] not in ("", "prevista")):
            raise SystemExit("Errore: riga non valida in " + str(servizi_path) + ": " + str(r)[:120])
        # campi 6-8 testo; campo 9 = info, oggetto facoltativo che passa com'e' ma validato
        riga = [int(r[0]), str(r[1]), str(r[2]), str(r[3]), round(float(r[4]), 5), round(float(r[5]), 5)] + [str(x) for x in r[6:9]]
        if len(r) == 10:
            info = info_servizio_valida(r[9], r)
            if info:
                riga += [""] * (9 - len(riga)) + [info]
        punti.append(riga)

    if SERVIZI_OUT.exists():
        shutil.rmtree(SERVIZI_OUT)
    SERVIZI_OUT.mkdir(parents=True)
    out_servizi = SERVIZI_OUT / "servizi.json"
    out_servizi.write_text(dump_json_sicuro({"c": categorie, "p": punti}), encoding="utf-8")
    # Gate in modalita' servizi (nomi omonimi) e strade (indirizzi sulle vie omonime).
    if check_zero_footprint(out_servizi, strade=True, servizi=True) != 0:
        raise SystemExit("Errore: il gate ha trovato footprint in " + str(out_servizi) + ". Build FALLITA.")
    print("Servizi: " + str(len(punti)) + " punti in " + str(len(categorie)) + " categorie, gate OK.")
    out_parchi = copia_parchi_bordo()
    return hash_corto([out_servizi, out_parchi])


def copia_parchi_bordo():
    # Parchi e ville col perimetro, per misurare i 15 minuti dal bordo (prepara_parchi_bordo.py):
    # {fonte, licenza, scaricato, passo_m, p: [[nome, lat0, lon0, delta...]]}, riscritto campo per
    # campo. Per il gate e' un file di servizi (nomi di parchi omonimi di piazze, vedi servizi.json).
    path = SERVIZI_SRC / "parchi-bordo.json"
    if not path.exists():
        raise SystemExit("Errore: input mancante " + str(path) + " (python3 prepara_parchi_bordo.py).")
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(d, dict) or not all(k in d for k in ("fonte", "licenza", "scaricato", "passo_m", "p")):
            raise ValueError("campi mancanti")
        if not all(isinstance(d[k], str) and d[k] for k in ("fonte", "licenza", "scaricato")):
            raise ValueError("fonte, licenza e data devono essere testo")
        if not _intero(d["passo_m"]) or d["passo_m"] < 1:
            raise ValueError("passo_m")
        if not isinstance(d["p"], list) or not d["p"]:
            raise ValueError("p")
        parchi = []
        for r in d["p"]:
            if (not isinstance(r, list) or len(r) < 5 or not isinstance(r[0], str) or not r[0]
                    or not all(_intero(x) for x in r[1:]) or len(r) % 2 == 0):
                raise ValueError("parco non valido: " + str(r)[:80])
            parchi.append(list(r))
        out = {"fonte": d["fonte"], "licenza": d["licenza"], "scaricato": d["scaricato"],
               "passo_m": d["passo_m"], "p": parchi}
    except (ValueError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(path) + " non valido (" + str(exc) + ").")
    f = SERVIZI_OUT / "parchi-bordo.json"
    f.write_text(dump_json_sicuro(out), encoding="utf-8")
    if check_zero_footprint(f, strade=True, servizi=True) != 0:
        raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("Parchi dal bordo: " + str(len(parchi)) + " parchi, gate OK.")
    return f


def copia_rete(produzione=False):
    # Citta' dei 15 minuti: la rete pedonale (solo geometria, ~20 MB in 1.175 riquadri,
    # fuori da git: si rifa' con prepara_rete_pedonale.py). Senza rete la build di
    # anteprima non si ferma: avvisa e la mappa esce senza "A piedi in 15 minuti" (versione a None).
    if RETE_OUT.exists():
        shutil.rmtree(RETE_OUT)
    if QUINDICI_VECCHIO_OUT.exists():
        QUINDICI_VECCHIO_OUT.unlink()
    if not (RETE_SRC / "indice.json").exists():
        if produzione:
            raise SystemExit("Errore: manca la rete pedonale " + str(RETE_SRC) + ": la build di produzione "
                             "non esce senza \"A piedi in 15 minuti\" (python3 prepara_rete_pedonale.py).")
        print("ATTENZIONE: manca la rete pedonale " + str(RETE_SRC) + ": la mappa esce SENZA "
              "\"A piedi in 15 minuti\". Per riaverla vedi README, sezione citta' dei 15 minuti.")
        return None
    shutil.copytree(RETE_SRC, RETE_OUT)
    # La rete passa dal gate, file per file: e' solo geometria, ma dist/ si pubblica
    # tutta. In silenzio sui file puliti (sono 1.176), a voce sul primo sporco.
    file_rete = sorted(RETE_OUT.glob("*.json"))
    for f in file_rete:
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            esito = check_zero_footprint(f)
        if esito != 0:
            print(uscita.getvalue())
            raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("15 minuti: " + str(len(list(RETE_OUT.glob("r*.json")))) + " riquadri di rete, gate OK su "
          + str(len(file_rete)) + " file.")
    return hash_corto(file_rete)


def copia_rete_bici(produzione=False, senza_bici=False):
    # 15 minuti in bici: stesso formato della rete pedonale, coi metri equivalenti a
    # 15 km/h (prepara_rete_bici.py). In produzione e' obbligatoria, come la rete
    # pedonale, cosi' un deploy non perde la bici senza accorgersene; --senza-bici la
    # toglie per scelta. In anteprima, senza, la mappa esce col solo "a piedi".
    if RETE_BICI_OUT.exists():
        shutil.rmtree(RETE_BICI_OUT)
    if senza_bici:
        print("Rete bici lasciata fuori (--senza-bici): la mappa esce col solo \"a piedi\".")
        return None
    if not (RETE_BICI_SRC / "indice.json").exists():
        if produzione:
            raise SystemExit("Errore: manca la rete bici " + str(RETE_BICI_SRC) + ": la build di "
                             "produzione non esce senza i 15 minuti in bici (python3 prepara_rete_bici.py, "
                             "oppure --senza-bici per uscire apposta col solo \"a piedi\").")
        print("ATTENZIONE: manca la rete bici " + str(RETE_BICI_SRC) + ": la mappa esce senza "
              "i 15 minuti in bici (python3 prepara_rete_bici.py).")
        return None
    shutil.copytree(RETE_BICI_SRC, RETE_BICI_OUT)
    file_rete = sorted(RETE_BICI_OUT.glob("*.json"))
    for f in file_rete:
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            esito = check_zero_footprint(f)
        if esito != 0:
            print(uscita.getvalue())
            raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("15 minuti in bici: " + str(len(list(RETE_BICI_OUT.glob("r*.json")))) + " riquadri, gate OK.")
    return hash_corto(file_rete)


def copia_ciclabili():
    # Piste e corsie ciclabili, riscritte campo per campo (tipo 0/1 e interi): solo geometria.
    f = PISTE_OUT / "ciclabili.json"
    if f.exists():
        f.unlink()
    if not CICLABILI_SRC.exists():
        print("ATTENZIONE: manca " + str(CICLABILI_SRC) + ": la mappa esce senza piste ciclabili.")
        return None
    try:
        d = json.loads(CICLABILI_SRC.read_text(encoding="utf-8"))
        linee = [[int(t), [int(x) for x in flat]] for t, flat in d["l"]]
        if any(t not in (0, 1) or len(flat) < 4 or len(flat) % 2 for t, flat in linee):
            raise ValueError("tratti non validi")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(CICLABILI_SRC) + " non valido (" + str(exc) + ").")
    PISTE_OUT.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"l": linee}, separators=(",", ":")), encoding="utf-8")
    if check_zero_footprint(f) != 0:
        raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("Piste ciclabili: " + str(len(linee)) + " tratti, gate OK.")
    return hash_corto([f])


def _ok_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _ok_flat(flat):
    return isinstance(flat, list) and len(flat) >= 4 and len(flat) % 2 == 0 and all(_ok_int(x) for x in flat)


def _ok_str(x):
    return isinstance(x, str)


def _ok_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _biciplan_pulito(d):
    # Riscrive campo per campo e valida forma e tipi; ValueError se qualcosa non torna.
    def chiedi(cond, cosa):
        if not cond:
            raise ValueError(cosa)

    chiedi(isinstance(d, dict), "radice")
    chiedi(_ok_str(d["fonte"]) and _ok_str(d["data_biciplan"]), "fonte")
    stati = d["stati"]
    chiedi(isinstance(stati, list) and len(stati) == 8 and all(_ok_str(x) for x in stati), "stati")
    tratte = []
    for t in d["t"]:
        chiedi(all(_ok_int(t[k]) for k in ("i", "s", "g", "p", "k", "l", "v")), "tratta")
        chiedi(_ok_str(t["n"]) and 0 <= t["s"] <= 7 and 0 <= t["g"] <= 2 and t["p"] in (0, 1)
               and 0 <= t["l"] <= 6 and t["v"] in (0, 1) and t["k"] >= 0, "valori tratta")
        chiedi(isinstance(t["m"], list) and all(_ok_int(x) for x in t["m"]), "municipi")
        chiedi(isinstance(t["c"], list) and all(_ok_flat(f) for f in t["c"]), "geometria tratta")
        tratte.append({"i": t["i"], "n": t["n"], "s": t["s"], "g": t["g"], "p": t["p"], "k": t["k"],
                       "m": list(t["m"]), "l": t["l"], "v": t["v"], "c": [list(f) for f in t["c"]]})
    anni = []
    for a in d["a"]:
        chiedi(_ok_int(a["y"]) and _ok_int(a["k"]) and _ok_str(a["n"]) and _ok_str(a["da"])
               and _ok_str(a["a"]), "anno")
        chiedi(isinstance(a["c"], list) and all(_ok_flat(f) for f in a["c"]), "geometria anno")
        voce = {"y": a["y"], "n": a["n"], "da": a["da"], "a": a["a"], "k": a["k"], "c": [list(f) for f in a["c"]]}
        if "osm" in a:   # timeline 2023-2025 da OpenStreetMap: km presenti a fine anno in centesimi
            chiedi(a["osm"] == 1 and _ok_int(a["osm"]) and _ok_int(a.get("km_osm")) and a["km_osm"] >= 0, "anno osm")
            voce["osm"], voce["km_osm"] = 1, a["km_osm"]
        anni.append(voce)
    serie = {}
    for chiave in ("istat", "stima"):
        voci = d[chiave]
        chiedi(isinstance(voci, list) and all(isinstance(v, list) and len(v) == 2 and _ok_int(v[0])
                                              and _ok_num(v[1]) for v in voci), chiave)
        serie[chiave] = [[v[0], v[1]] for v in voci]
    osm = d["osm_km"]
    chiedi(isinstance(osm, dict) and _ok_int(osm["pista"]) and _ok_int(osm["corsia"]), "osm_km")
    grab = d["grab"]
    chiedi(isinstance(grab, dict) and _ok_str(grab["aggiornato"]) and isinstance(grab["lotti"], list), "grab")
    lotti = []
    for lo in grab["lotti"]:
        chiedi(_ok_int(lo["n"]) and _ok_str(lo["tratta"]) and _ok_num(lo["km"]) and _ok_str(lo["stato"]), "lotto")
        lotti.append({"n": lo["n"], "tratta": lo["tratta"], "km": lo["km"], "stato": lo["stato"]})
    return {"fonte": d["fonte"], "data_biciplan": d["data_biciplan"], "stati": list(stati), "t": tratte,
            "a": anni, "istat": serie["istat"], "stima": serie["stima"],
            "osm_km": {"pista": osm["pista"], "corsia": osm["corsia"]},
            "grab": {"aggiornato": grab["aggiornato"], "lotti": lotti}}


def copia_biciplan():
    # Biciplan di Roma (prepara_biciplan.py): riscritto campo per campo, gate in modalita' strade
    # (contiene nomi di vie, omonimi ammessi in zero_footprint_termini.json). Ritorna l'hash.
    f = PISTE_OUT / "biciplan.json"
    if f.exists():
        f.unlink()
    if not BICIPLAN_SRC.exists():
        print("ATTENZIONE: manca " + str(BICIPLAN_SRC) + ": la lente Ciclabili esce senza Biciplan.")
        return None
    try:
        pulito = _biciplan_pulito(json.loads(BICIPLAN_SRC.read_text(encoding="utf-8")))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(BICIPLAN_SRC) + " non valido (" + str(exc) + ").")
    PISTE_OUT.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(pulito, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    if check_zero_footprint(f, strade=True) != 0:
        raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("Biciplan: " + str(len(pulito["t"])) + " tratte, gate OK.")
    return hash_corto([f])


def _intero(x):
    # Un intero vero: niente bool, niente float anche se tondo (nel JSON "120.0" non e' un conteggio).
    return isinstance(x, int) and not isinstance(x, bool)


def copertura_valida(d):
    # Formato v2 (prepara_copertura_15_minuti.py), controllato campo per campo; restituisce
    # solo i campi pubblicabili, nient'altro arriva in dist/. ValueError con il motivo.
    def numero(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)

    if not isinstance(d, dict):
        raise ValueError("non e' un oggetto")
    for campo in ("versione", "esagono", "categorie", "conta", "unita", "vel", "soglia_m", "oltre_m",
                  "abitanti_min", "estratto_osm", "licenza", "attribuzione", "riepilogo", "celle"):
        if campo not in d:
            raise ValueError("manca " + campo)
    if d["versione"] != 2 or not _intero(d["versione"]):
        raise ValueError("versione " + str(d["versione"]) + " al posto di 2")
    e = d["esagono"]
    if not isinstance(e, dict) or not all(k in e and numero(e[k]) for k in ("lato", "lat0", "lon0", "kx", "ky")):
        raise ValueError("esagono")
    esagono = {k: float(e[k]) for k in ("lato", "lat0", "lon0", "kx", "ky")}
    categorie = d["categorie"]
    if not isinstance(categorie, list) or not categorie or not all(isinstance(c, str) and c for c in categorie):
        raise ValueError("categorie")
    conta = d["conta"]
    if not isinstance(conta, list) or not conta or not all(c in categorie for c in conta):
        raise ValueError("conta fuori dalle categorie")
    if d["unita"] != "metri":
        raise ValueError("unita")
    if not _intero(d["vel"]) or d["vel"] < 1:
        raise ValueError("vel")
    if d["soglia_m"] != 1200 or not _intero(d["soglia_m"]):
        raise ValueError("soglia_m " + str(d["soglia_m"]) + " al posto di 1200")
    oltre = d["oltre_m"]
    if not _intero(oltre) or oltre <= d["soglia_m"]:
        raise ValueError("oltre_m")
    if not _intero(d["abitanti_min"]) or d["abitanti_min"] < 1:
        raise ValueError("abitanti_min")
    if not isinstance(d["estratto_osm"], str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", d["estratto_osm"]):
        raise ValueError("estratto_osm")
    if d["licenza"] != "ODbL-1.0":
        raise ValueError("licenza " + str(d["licenza"]) + " al posto di ODbL-1.0")
    if not isinstance(d["attribuzione"], str) or "OpenStreetMap" not in d["attribuzione"]:
        raise ValueError("attribuzione senza OpenStreetMap")
    r = d["riepilogo"]
    if (not isinstance(r, dict)
            or not all(k in r and numero(r[k]) for k in ("abitanti", "toccati", "quota", "toccati_lento",
                                                         "quota_lento", "media_unica"))
            or not isinstance(r.get("per_categoria"), dict)
            or set(r["per_categoria"]) != set(categorie)
            or not all(numero(v) for v in r["per_categoria"].values())):
        raise ValueError("riepilogo")
    riepilogo = {k: r[k] for k in ("abitanti", "toccati", "quota", "toccati_lento", "quota_lento", "media_unica")}
    riepilogo["per_categoria"] = {c: r["per_categoria"][c] for c in categorie}
    celle = d["celle"]
    passo = 5 + len(categorie)
    if not isinstance(celle, list) or not celle or len(celle) % passo:
        raise ValueError("celle non coerenti con le categorie")
    if not all(_intero(x) for x in celle):
        raise ValueError("celle non intere")
    for i in range(0, len(celle), passo):
        if celle[i + 2] < 1:
            raise ValueError("abitanti a 0 nella cella " + str(i // passo))
        if any(m < 1 or m > oltre for m in celle[i + 5:i + passo]):
            raise ValueError("metri fuori da 1.." + str(oltre) + " nella cella " + str(i // passo))
    return {"versione": 2, "esagono": esagono, "categorie": list(categorie), "conta": list(conta),
            "unita": "metri", "vel": d["vel"], "soglia_m": d["soglia_m"], "oltre_m": oltre,
            "abitanti_min": d["abitanti_min"], "estratto_osm": d["estratto_osm"], "licenza": d["licenza"],
            "attribuzione": d["attribuzione"], "riepilogo": riepilogo, "celle": list(celle)}


def copia_copertura(produzione=False):
    # Esagoni abitati coi metri a piedi per categoria essenziale, riscritti campo per
    # campo (solo numeri, licenza e attribuzione): nient'altro arriva in dist/. Si copia
    # sempre, anche con la copertura spenta nella mappa (COPERTURA_NEL_RILASCIO): la usa la
    # pagina dei 15 minuti. Ritorna l'hash corto del file, o None se il file non c'e'
    # (in anteprima la build avanti, in produzione e' un errore).
    if COPERTURA_OUT.exists():
        shutil.rmtree(COPERTURA_OUT)
    if not COPERTURA_SRC.exists():
        if produzione:
            raise SystemExit("Errore: manca " + str(COPERTURA_SRC) + ": la build di produzione non esce "
                             "senza la copertura dei 15 minuti (python3 prepara_copertura_15_minuti.py).")
        print("ATTENZIONE: manca " + str(COPERTURA_SRC) + ": la pagina dei 15 minuti esce senza dati "
              "(python3 prepara_copertura_15_minuti.py).")
        return None
    try:
        out = copertura_valida(json.loads(COPERTURA_SRC.read_text(encoding="utf-8")))
    except (ValueError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(COPERTURA_SRC) + " non valido (" + str(exc) + ").")
    COPERTURA_OUT.mkdir(parents=True)
    f = COPERTURA_OUT / "copertura.json"
    f.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    if check_zero_footprint(f) != 0:
        raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("Copertura dei 15 minuti: " + str(len(out["celle"]) // (5 + len(out["categorie"]))) + " esagoni, gate OK"
          + ("" if COPERTURA_NEL_RILASCIO else " (nella mappa lo strato resta spento, la usa la pagina)") + ".")
    return hash_corto([f])


def anelli_municipi(municipi_geojson, romani=MUNICIPI_ANTENNE):
    # Solo il contorno esterno dei municipi che servono (II e V), come [lat, lon] a 5 decimali.
    out = {}
    for f in municipi_geojson["features"]:
        romano = (f.get("properties") or {}).get("romano")
        if romano not in romani:
            continue
        g = f["geometry"]
        poligoni = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        anello = max((pol[0] for pol in poligoni), key=len)
        out[romano] = {"anello": [[round(c[1], 5), round(c[0], 5)] for c in anello]}
    mancanti = [r for r in romani if r not in out]
    if mancanti:
        raise SystemExit("Errore: municipi mancanti per le antenne: " + ", ".join(mancanti) + ".")
    return out


def icona_e_colore(template_principale):
    # L'icona del browser e il colore della barra sono quelli della mappa dei quartieri: si prendono dal suo
    # template (un solo punto da cambiare), cosi' le due pagine non possono divergere.
    link = re.search(r'<link rel="icon"[^>]*>', template_principale)
    colore = re.search(r'<meta name="theme-color"[^>]*>', template_principale)
    if not (link and colore):
        raise SystemExit("Errore: icona o theme-color non trovati in " + TEMPLATE_PATH.name + ".")
    return link.group(0) + "\n" + colore.group(0)


def valida_antenne(d):
    # Controlli di struttura sul file dei dati: chiavi, tipi, riferimenti fra siti e pratiche.
    def errore(perche):
        raise SystemExit("Errore: antenne.json non valido (" + perche + ").")
    for k in ("generato", "raggio_m", "avvertenza", "gruppi_sensibili", "fonti", "siti", "pratiche", "controlli"):
        if k not in d:
            errore("manca " + k)
    if not isinstance(d["raggio_m"], int) or not 50 <= d["raggio_m"] <= 1000:
        errore("raggio_m")
    ids_p = {p["id"] for p in d["pratiche"]}
    ids_s = set()
    for s in d["siti"]:
        for k in ("id", "municipio", "indirizzo", "lat", "lon", "qualita", "gestori", "pratiche", "stato", "vicini", "vicino_min_m"):
            if k not in s:
                errore("sito senza " + k)
        if s["id"] in ids_s:
            errore("sito doppio " + s["id"])
        ids_s.add(s["id"])
        if s["stato"] not in ("esistente", "nuova_richiesta", "dismissione_richiesta"):
            errore("stato " + str(s["stato"]))
        if not (41 < s["lat"] < 43 and 11.5 < s["lon"] < 13.5):
            errore("coordinate fuori Roma in " + s["id"])
        if any(i not in ids_p for i in s["pratiche"]):
            errore("pratica mancante in " + s["id"])
    fonti = {f["id"] for f in d["fonti"]}
    for p in d["pratiche"]:
        if p["fonte"]["id"] not in fonti or (p.get("sito") and p["sito"] not in ids_s):
            errore("riferimento rotto in " + p["id"])
    return d


def valida_civici(d):
    try:
        vie = [[str(n), str(m), [[str(c[0]), round(float(c[1]), 5), round(float(c[2]), 5)] for c in civ]] for n, m, civ in d["vie"]]
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise SystemExit("Errore: civici.json non valido (" + str(exc) + ").")
    if not vie:
        raise SystemExit("Errore: civici.json senza vie.")
    return {"vie": vie}


def copia_antenne(produzione, municipi_geojson, icone_servizi, urbe_logo, hash_servizi):
    # Pagina delle antenne (beta). Con l'interruttore spento o senza i dati non si ferma e non
    # scrive niente (dist/antenne/ si toglie se c'era): ritorna None e la mappa dei quartieri
    # esce senza pagina. I due file di dati passano dal gate, e la pagina porta gli hash per ?v=.
    if ANTENNE_OUT.exists():
        shutil.rmtree(ANTENNE_OUT)
    if not ANTENNE_NEL_RILASCIO:
        print("Antenne spente (ANTENNE_NEL_RILASCIO): niente pagina dist/antenne/.")
        return None
    src_a, src_c = ANTENNE_SRC / "antenne.json", ANTENNE_SRC / "civici.json"
    if not (src_a.exists() and src_c.exists()):
        print("ATTENZIONE: mancano i dati in " + str(ANTENNE_SRC) + " (python3 prepara_antenne.py): la build esce senza antenne.")
        return None
    try:
        antenne = valida_antenne(json.loads(src_a.read_text(encoding="utf-8")))
        civici = valida_civici(json.loads(src_c.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise SystemExit("Errore: dati delle antenne non validi (" + str(exc) + ").")
    template = leggi_input_obbligatorio(ANTENNE_TEMPLATE_PATH)
    marker = (MARKER_FONTS_CSS, MARKER_LEAFLET_CSS, MARKER_LEAFLET_JS, MARKER_MUNICIPI_ANTENNE, MARKER_URBE_LOGO,
              MARKER_ICONE_SERVIZI, MARKER_VERSIONI, MARKER_ICONA)
    for m in marker + (META_NOINDEX,):
        if template.count(m) != 1:
            raise SystemExit("Errore: " + m + " atteso 1 volta, trovato " + str(template.count(m)) + " in " + ANTENNE_TEMPLATE_PATH.name + ".")
    ANTENNE_OUT.mkdir(parents=True)
    out_a, out_c = ANTENNE_OUT / "antenne.json", ANTENNE_OUT / "civici.json"
    out_a.write_text(dump_json_sicuro(antenne), encoding="utf-8")
    out_c.write_text(dump_json_sicuro(civici), encoding="utf-8")
    for f in (out_a, out_c):
        if check_zero_footprint(f, strade=True, servizi=True) != 0:
            raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    versioni = {"antenne": hash_corto([out_a]), "civici": hash_corto([out_c]), "servizi": hash_servizi}
    categorie = sorted({c for cats in antenne["gruppi_sensibili"].values() for c in cats})
    mancanti = [c for c in categorie if c not in icone_servizi]
    if mancanti:
        raise SystemExit("Errore: categorie sensibili senza icona: " + ", ".join(mancanti) + ".")
    html = senza_noindex(template) if produzione else template
    html = html.replace(MARKER_ICONA, icona_e_colore(leggi_input_obbligatorio(TEMPLATE_PATH)))
    html = html.replace(MARKER_FONTS_CSS, costruisci_fonts_css())
    html = html.replace(MARKER_LEAFLET_CSS, leggi_input_obbligatorio(LEAFLET_CSS_PATH))
    html = html.replace(MARKER_LEAFLET_JS, escava_chiusura_script(leggi_input_obbligatorio(LEAFLET_JS_PATH)))
    html = html.replace(MARKER_MUNICIPI_ANTENNE, dump_json_sicuro(anelli_municipi(municipi_geojson)))
    html = html.replace(MARKER_ICONE_SERVIZI, dump_json_sicuro({c: icone_servizi[c] for c in categorie}))
    html = html.replace(MARKER_VERSIONI, dump_json_sicuro(versioni))
    html = html.replace(MARKER_URBE_LOGO, urbe_logo)
    page = ANTENNE_OUT / "index.html"
    page.write_text(html, encoding="utf-8")
    if check_zero_footprint(page) != 0:
        raise SystemExit("Errore: il gate ha trovato footprint in " + str(page) + ". Build FALLITA.")
    print("Antenne (beta): " + str(len(antenne["siti"])) + " siti, " + str(len(antenne["pratiche"]))
          + " pratiche, " + str(len(civici["vie"])) + " vie, gate OK su 3 file.")
    return versioni


# Layer di Liberty che la 3D non usa: rilievo Natural Earth (un'altra sorgente), nomi di
# localita' e di quartiere di OpenStreetMap (i nomi delle aree sono i nostri, del Comune),
# confini (quelli che contano sono del Comune), scudi stradali americani, la pianta piatta
# degli edifici (in 3D solo il rilievo).
BASE3D_VIA = re.compile(r"^(natural_earth|label_.*|boundary_.*|highway-shield.*|road_shield_us|building)$")
BASE3D_FONT = {"Noto Sans Regular": "Montserrat Medium", "Noto Sans Italic": "Montserrat Medium",
               "Noto Sans Bold": "Montserrat Bold"}


def stile_base_3d(fondo="#EDE8E1"):
    # Liberty adattato per la 3D: nomi in italiano (name:it, poi name) e in Montserrat, i nomi
    # delle vie minori da zoom 14 (non 15), fontane e laghetti solo da vicino, niente fermate
    # dei bus fra i POI (stazioni e metro restano), edifici in rilievo con l'altezza di
    # OpenStreetMap ("edifici-3d", da zoom 13), fondo crema della 3D. glyphs lo scrive il
    # modulo (dipende dall'indirizzo della pagina); sprite e tile restano su OpenFreeMap.
    st = json.loads(leggi_input_obbligatorio(BASE3D_STILE))
    st["sources"].pop("ne2_shaded", None)
    om = st["sources"]["openmaptiles"]

    def chiedi(cond, cosa):
        if not cond:
            raise SystemExit("Errore: stile della base 3D, " + cosa + ".")
    chiedi(om.get("url") == OPENFREEMAP_HOST + "/planet", "sorgente openmaptiles")
    om.pop("attribution", None)
    nome = ["coalesce", ["get", "name:it"], ["get", "name"]]
    layers = []
    for l in st["layers"]:
        if BASE3D_VIA.match(l["id"]):
            continue
        lay, pa = l.setdefault("layout", {}), l.setdefault("paint", {})
        if "text-font" in lay:
            lay["text-font"] = [BASE3D_FONT.get(f, "Montserrat Medium") for f in lay["text-font"]]
        if "text-field" in lay:
            lay["text-field"] = nome
        if l["id"] == "highway-name-minor":
            l["minzoom"] = 14
        if l["id"] == "water_name_point_label":
            l["minzoom"] = 16
        if l["id"] == "poi_transit":
            l["filter"] = ["all", l["filter"], ["!=", ["get", "class"], "bus"]]
        if l["id"] == "background":
            pa["background-color"] = fondo
        if l["id"] == "building-3d":
            l["id"], l["minzoom"] = "edifici-3d", 13
            l.pop("maxzoom", None)
            # opachi: con l'opacita' sotto 1 MapLibre disegna le estrusioni in due passate
            # (profondita' e colore); #E7E0D8 pieno e' il tono di #E6DFD7 al 90% sul fondo #EDE8E1
            pa.update({"fill-extrusion-color": "#E7E0D8", "fill-extrusion-opacity": 1,
                       "fill-extrusion-height": ["coalesce", ["get", "render_height"], 8],
                       "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0]})
        layers.append(l)
    # La vista 3D mette i suoi strati (tessere alzate comprese) prima del primo nome o degli
    # edifici: tutto quello che li segue si disegna sopra le estrusioni. In Liberty i ponti
    # (bridge_*) vengono dopo la prima freccia dei sensi unici e finivano sui tetti come
    # tratti gialli: suolo, strade e ponti tutti prima, nomi ed edifici dopo, ordine interno uguale.
    sopra = lambda l: l["type"] == "symbol" or l["id"] == "edifici-3d"
    layers = [l for l in layers if not sopra(l)] + [l for l in layers if sopra(l)]
    ids = [l["id"] for l in layers]
    chiedi("edifici-3d" in ids and "highway-name-minor" in ids and "poi_transit" in ids, "layer attesi")
    chiedi(not [l for l in layers if l.get("source") not in (None, "openmaptiles")], "sorgenti")
    fonts = set(f for l in layers for f in l["layout"].get("text-font", []))
    chiedi(fonts <= set(p.name for p in BASE3D_GLIFI.iterdir() if p.is_dir()), "glifi mancanti per " + ", ".join(sorted(fonts)))
    st["layers"] = layers
    st.pop("glyphs", None)
    st.pop("name", None)
    st.pop("metadata", None)
    return st


def copia_vista_3d():
    # MapLibre GL 4.7.1 (BSD-3, licenza accanto) e il modulo della vista 3D. Il gate passa
    # su ogni file. Nel MapLibre minificato quattro accessi "p.d" (polylabel) possono
    # somigliare a un termine dell'elenco: si riscrivono p["d"], identico per JavaScript; il conteggio
    # esatto fa fallire il build se una nuova versione cambia il codice.
    if VISTA3D_OUT.exists():
        shutil.rmtree(VISTA3D_OUT)
    VISTA3D_OUT.mkdir(parents=True)
    js = leggi_input_obbligatorio(MAPLIBRE_DIR / "maplibre-gl.js")
    js, n = re.subn(r"\bp\.d\b", 'p["d"]', js)
    if n != 4:
        raise SystemExit("Errore: attesi 4 accessi p.d in maplibre-gl.js, trovati " + str(n) + ".")
    js = re.sub(r"\n//# sourceMappingURL=\S+\s*$", "\n", js)   # la .map non si pubblica
    (VISTA3D_OUT / "maplibre-gl.js").write_text(js, encoding="utf-8")
    for src, nome in ((MAPLIBRE_DIR / "maplibre-gl.css", "maplibre-gl.css"),
                      (MAPLIBRE_DIR / "LICENSE.txt", "LICENSE-maplibre-gl.txt"),
                      (BASE3D_STILE.parent / "LICENSE.md", "LICENSE-base-3d.md"),
                      (VISTA3D_SRC / "vista-3d.css", "vista-3d.css")):
        (VISTA3D_OUT / nome).write_text(leggi_input_obbligatorio(src), encoding="utf-8")
    # i glifi (binari, fuori dal gate: solo forme di lettere) e il loro hash nell'indirizzo
    glifi = sorted(p for p in BASE3D_GLIFI.rglob("*.pbf"))
    if not glifi:
        raise SystemExit("Errore: mancano i glifi della base 3D in " + str(BASE3D_GLIFI) + ".")
    for p in glifi:
        dest = VISTA3D_OUT / "glifi" / p.relative_to(BASE3D_GLIFI)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    v_glifi = hash_corto(glifi)
    # lo stile della base dentro il modulo: niente richiesta in piu' all'apertura della 3D
    modulo = leggi_input_obbligatorio(VISTA3D_SRC / "vista-3d.js")
    if modulo.count(MARKER_BASE_3D) != 1:
        raise SystemExit("Errore: in vista-3d.js serve esattamente un " + MARKER_BASE_3D + ".")
    base = {"stile": stile_base_3d(), "glifi": "3d/glifi/{fontstack}/{range}.pbf?v=" + v_glifi}
    modulo = modulo.replace(MARKER_BASE_3D, json.dumps(base, ensure_ascii=False, separators=(",", ":")))
    (VISTA3D_OUT / "vista-3d.js").write_text(modulo, encoding="utf-8")
    file_3d = sorted(f for f in VISTA3D_OUT.iterdir() if f.is_file())
    for f in file_3d:
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            esito = check_zero_footprint(f)
        if esito != 0:
            print(uscita.getvalue())
            raise SystemExit("Errore: il gate ha trovato footprint in " + str(f) + ". Build FALLITA.")
    print("Vista 3D: " + str(len(file_3d)) + " file e " + str(len(glifi)) + " glifi in dist/3d/, gate OK.")
    # Due versioni: MapLibre (800 KB, cambia di rado) e il modulo. Un ritocco al modulo non
    # fa riscaricare MapLibre a chi l'ha gia' in cache (aggancio.js, carica).
    return {"3d": hash_corto([VISTA3D_OUT / "vista-3d.js", VISTA3D_OUT / "vista-3d.css"]),
            "maplibre": hash_corto([VISTA3D_OUT / "maplibre-gl.js", VISTA3D_OUT / "maplibre-gl.css"])}


def _riga_classifica(r, sezione):
    # Una riga della classifica, validata campo per campo: nome, municipio, persone toccate,
    # cosa manca e la nota degli audit. Tocco: l'area sulla mappa (/#<codice>, come "Condividi").
    if (not isinstance(r, dict) or not isinstance(r.get("codice"), str) or not _RE_CODICE_AREA.match(r["codice"])
            or not isinstance(r.get("nome"), str) or not r["nome"].strip()
            or not isinstance(r.get("municipio"), str) or not _RE_MUNICIPIO.match(r["municipio"])
            or not _intero(r.get("persone")) or r["persone"] < 1
            or not isinstance(r.get("mancano"), list) or not r["mancano"]
            or not all(k in CLASSIFICA_NOMI for k in r["mancano"])
            or not isinstance(r.get("nota", ""), str)):
        raise ValueError("riga non valida: " + str(r)[:100])
    # Spazi non separabili attorno al punto: un nome lungo va a capo dentro il nome, mai "· / XIII".
    persone = "{:,}".format(r["persone"]).replace(",", ".")
    nota = r.get("nota", "").strip()
    return ('<li><a class="cl-riga" href="/#' + r["codice"] + '" data-sezione="' + sezione + '">'
            '<span class="cl-nome">' + html_escape(r["nome"]) + " ·\u00a0" + r["municipio"] + "</span>"
            '<span class="cl-n">' + persone + "</span>"
            '<span class="cl-manca">' + html_escape(", ".join(CLASSIFICA_NOMI[k] for k in r["mancano"])) + "</span>"
            + ('<span class="cl-nota">' + html_escape(nota) + "</span>" if nota else "")
            + '<svg class="cl-freccia" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            '<path d="M9 5l7 7-7 7"/></svg></a></li>')


def righe_classifica():
    # Le tre liste della pagina, gia' in HTML: {sezione: "<li>..."}. SystemExit col motivo.
    try:
        d = json.loads(leggi_input_obbligatorio(CLASSIFICA_SRC))
        if not isinstance(d, dict) or d.get("soglia_m") != 1200:
            raise ValueError("soglia_m")
        out = {}
        for sezione in MARKER_CLASSIFICA:
            righe = d.get(sezione)
            if not isinstance(righe, list) or not righe:
                raise ValueError("sezione " + sezione + " vuota o assente")
            out[sezione] = "".join(_riga_classifica(r, sezione) for r in righe)
        return out
    except (ValueError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(CLASSIFICA_SRC) + " non valido (" + str(exc) + ").")


def costruisci_pagina_15_minuti(produzione=False, versione_copertura=None):
    # La pagina "La Roma dei 15 minuti" (dist/15-minuti/index.html): stessi font, Leaflet e
    # statistiche della mappa, la classifica scritta nell'HTML e la versione del file della
    # copertura (None = file assente: la pagina dice che i dati non si sono caricati). Passa dal
    # gate come la mappa; se il gate trova qualcosa la pagina si toglie e la build fallisce.
    template = leggi_input_obbligatorio(QUINDICI_TEMPLATE_PATH)
    marker = [MARKER_FONTS_CSS, MARKER_LEAFLET_CSS, MARKER_LEAFLET_JS, MARKER_TRACCIA_JS, MARKER_VERSIONI,
              MARKER_STATISTICHE_TAG] + list(MARKER_CLASSIFICA.values())
    for m in marker:
        n = template.count(m)
        if n != 1:
            raise SystemExit("Errore: marker " + m + " atteso esattamente 1 volta, trovato " + str(n)
                             + " nel template della pagina dei 15 minuti.")
    righe = righe_classifica()
    output = senza_noindex(template) if produzione else template
    output = applica_statistiche(output)
    output = output.replace(MARKER_FONTS_CSS, costruisci_fonts_css())
    output = output.replace(MARKER_LEAFLET_CSS, leggi_input_obbligatorio(LEAFLET_CSS_PATH))
    output = output.replace(MARKER_LEAFLET_JS, escava_chiusura_script(leggi_input_obbligatorio(LEAFLET_JS_PATH)))
    output = output.replace(MARKER_TRACCIA_JS, escava_chiusura_script(leggi_input_obbligatorio(TRACCIA_JS_PATH)))
    output = output.replace(MARKER_VERSIONI, dump_json_sicuro({"copertura": versione_copertura}))
    for sezione, m in MARKER_CLASSIFICA.items():
        output = output.replace(m, righe[sezione])
    QUINDICI_OUT.parent.mkdir(parents=True, exist_ok=True)
    QUINDICI_OUT.write_text(output, encoding="utf-8")
    if check_zero_footprint(QUINDICI_OUT) != 0:
        QUINDICI_OUT.unlink()
        raise SystemExit("Errore: il gate zero-footprint ha trovato footprint nella pagina dei 15 minuti ("
                         + str(QUINDICI_OUT) + "). Pagina tolta, build FALLITA.")
    if OG_15_SRC.exists():
        shutil.copyfile(OG_15_SRC, OG_15_OUT)
    elif OG_15_OUT.exists():
        OG_15_OUT.unlink()
    print("Pagina dei 15 minuti: scritta " + str(QUINDICI_OUT) + " (" + str(len(output)) + " caratteri), gate OK"
          + ("" if versione_copertura else ", SENZA dati della copertura") + ".")


def _it(x, dec=0):
    # Numero all'italiana: punto per le migliaia, virgola per i decimali (1.115, 328,1).
    return ("{:,.%df}" % dec).format(x).replace(",", "X").replace(".", ",").replace("X", ".")


def _km(x):
    # Come la lente: al massimo un decimale, ",0" tolto (328,1; 231,2; 354,1; 1.115).
    return ("{:,.1f}".format(round(x, 1))).replace(",", "X").replace(".", ",").replace("X", ".").removesuffix(",0")


# Data dell'estratto OpenStreetMap delle piste (ciclabili.json non porta una data): un posto solo.
ESTRATTO_OSM = "inizio novembre 2026"


def numeri_pagina_ciclabili(d):
    # I numeri della pagina /ciclabili, letti dal file gia' validato: marcatore -> testo.
    km = lambda tratte: sum(t["k"] for t in tratte) / 100
    istat = dict((int(a), k) for a, k in d["istat"])
    osm_anni = dict((a["y"], a["km_osm"]) for a in d["a"] if a.get("osm"))
    for anno in (2023, 2024, 2025):
        if anno not in osm_anni:
            raise SystemExit("Errore: biciplan.json senza i km OpenStreetMap del " + str(anno) + ".")
    data = datetime.date.fromisoformat(d["data_biciplan"])
    mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
            "ottobre", "novembre", "dicembre"]
    promosse = [t for t in d["t"] if t["p"]]
    return {
        "KM_OSM_OGGI": _km(round(d["osm_km"]["pista"] / 100, 1) + round(d["osm_km"]["corsia"] / 100, 1)),
        "KM_OSM_PISTE": _km(d["osm_km"]["pista"] / 100),
        "KM_OSM_CORSIE": _km(d["osm_km"]["corsia"] / 100),
        "KM_BP_ESISTENTI": _km(km([t for t in d["t"] if t["s"] == 0])),
        "KM_BP_CORSO": _km(km([t for t in d["t"] if 1 <= t["s"] <= 5])),
        "KM_BP_PREVISTE": _km(km([t for t in d["t"] if t["s"] >= 6])),
        "N_PROMOSSE": _it(len(promosse)),
        "KM_PROMOSSE": _km(km(promosse)),
        "KM_ISTAT": _km(istat[2024]),
        "KM_ISTAT_2023": _km(istat[2023]),
        "KM_OSM_2023": _km(osm_anni[2023] / 100),
        "KM_OSM_2024": _km(osm_anni[2024] / 100),
        "KM_OSM_2025": _km(osm_anni[2025] / 100),
                "ESTRATTO_OSM": ESTRATTO_OSM,
        "DATA_BICIPLAN": str(data.day) + " " + mesi[data.month - 1] + " " + str(data.year),
        "KM_GRAB": _it(sum(l["km"] for l in d["grab"]["lotti"]), 1),
        "GRAB_AGGIORNATO": mesi[int(d["grab"]["aggiornato"][5:7]) - 1] + " " + d["grab"]["aggiornato"][:4],
    }


def _lotti_html(d):
    righe = []
    for l in d["grab"]["lotti"]:
        fonti = []
        for nome, url in GRAB_FONTI.get(l["n"], []):
            fonti.append('<a href="' + html_escape(url, quote=True) + '" target="_blank" rel="noopener">'
                         + html_escape(nome) + "</a>" if url else html_escape(nome))
        righe.append(
            '      <li data-lotto="' + str(l["n"]) + '"><p class="l-testa"><span>Lotto ' + str(l["n"])
            + '</span><span class="l-km">' + _it(l["km"], 1) + " km</span></p>"
            '<p class="l-tratta">' + html_escape(l["tratta"]) + "</p>"
            '<p class="l-stato">' + html_escape(l["stato"]) + "</p>"
            '<p class="l-fonti">Fonti: ' + "; ".join(fonti) + "</p></li>")
    return "\n".join(righe)


def _inaugurazioni_html(d):
    # L'elenco delle inaugurazioni usate per la stima: solo se chi cura il progetto l'ha approvato nel file
    # (letto direttamente, "approvato" non si tocca). L'elenco e le barre di stima di biciplan.json
    # vanno insieme: approvato con stima vuota, o non approvato con stima piena, ferma la build.
    approvato = False
    voci = []
    if INAUGURAZIONI_SRC.exists():
        try:
            f = json.loads(INAUGURAZIONI_SRC.read_text(encoding="utf-8"))
            approvato = f.get("approvato") is True
            if approvato:
                for v in f["voci"]:
                    anno, mese, giorno = v["data"].split("-")
                    url = v["fonte_url"]
                    if not (isinstance(url, str) and re.match(r"^https?://\S+$", url)):
                        raise ValueError("fonte_url non http(s)")
                    voci.append("      <li><strong>" + html_escape(str(v["nome"])) + "</strong>, " + giorno + "/" + mese + "/"
                                + anno + ": " + _it(float(v["km"]), 1) + ' km. <a href="' + html_escape(url, quote=True)
                                + '" target="_blank" rel="noopener">Fonte</a></li>')
        except (KeyError, TypeError, ValueError, AttributeError, json.JSONDecodeError) as exc:
            raise SystemExit("Errore: " + str(INAUGURAZIONI_SRC) + " non valido (" + repr(exc) + ").")
    if approvato != bool(d["stima"]):
        raise SystemExit("Errore: " + str(INAUGURAZIONI_SRC) + " e la stima di " + str(BICIPLAN_SRC)
                         + " non coincidono (approvato " + str(approvato).lower() + ", stima "
                         + ("piena" if d["stima"] else "vuota") + "): rigenera biciplan.json con prepara_biciplan.py.")
    if not approvato:
        return ""
    if not voci:
        raise SystemExit("Errore: " + str(INAUGURAZIONI_SRC) + " approvato ma senza voci.")
    return ('    <h3>Le inaugurazioni usate per la stima</h3>\n'
            "    <p>Le barre di stima del grafico per " + _anni_stima(d) + " sono i km ISTAT del 2024 più quelli di queste "
            "inaugurazioni verificate, ciascuna con data e fonte.</p>\n    <ul>\n" + "\n".join(voci) + "\n    </ul>")


def _anni_stima(d):
    """Gli anni delle barre di stima, dal file: "il 2025", "il 2025 e il 2026", "il 2025, il 2026 e il 2027"."""
    anni = ["il %d" % int(r[0]) for r in d["stima"]]
    return anni[0] if len(anni) == 1 else ", ".join(anni[:-1]) + " e " + anni[-1]


def costruisci_pagina_ciclabili(produzione=False, versione_biciplan=None):
    # La pagina /ciclabili (dist/ciclabili/index.html): metodo, fonti, numeri, GRAB e timeline. I numeri
    # si leggono da data/ciclabili/biciplan.json a build. Senza Biciplan (versione None) la pagina non
    # esce e una vecchia si toglie. Passa dal gate come le altre; se il gate trova qualcosa, si toglie.
    # In dist/ciclabili/ resta solo la pagina (i dati delle piste stanno in dist/piste/).
    cartella = CICLABILI_PAGINA_OUT.parent
    if cartella.is_dir():
        for resto in cartella.iterdir():
            if resto.is_file():
                resto.unlink()
    if versione_biciplan is None or not BICIPLAN_SRC.exists():
        print("ATTENZIONE: senza biciplan.json la pagina /ciclabili non esce.")
        return
    template = leggi_input_obbligatorio(CICLABILI_PAGINA_TEMPLATE_PATH)
    for m in (MARKER_FONTS_CSS, MARKER_TRACCIA_JS, MARKER_STATISTICHE_TAG, MARKER_CICL_LOTTI,
              MARKER_CICL_INAUGURAZIONI, MARKER_CICL_ISTAT_STIME):
        n = template.count(m)
        if n != 1:
            raise SystemExit("Errore: marker " + m + " atteso esattamente 1 volta, trovato " + str(n)
                             + " nel template della pagina delle ciclabili.")
    try:
        d = _biciplan_pulito(json.loads(BICIPLAN_SRC.read_text(encoding="utf-8")))
        numeri = numeri_pagina_ciclabili(d)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit("Errore: " + str(BICIPLAN_SRC) + " non valido (" + str(exc) + ").")
    output = senza_noindex(template) if produzione else template
    output = applica_statistiche(output)
    output = output.replace(MARKER_FONTS_CSS, costruisci_fonts_css())
    output = output.replace(MARKER_TRACCIA_JS, escava_chiusura_script(leggi_input_obbligatorio(TRACCIA_JS_PATH)))
    output = output.replace(MARKER_CICL_LOTTI, _lotti_html(d))
    output = output.replace(MARKER_CICL_INAUGURAZIONI, _inaugurazioni_html(d))
    # la nota sulle stime nostre compare solo quando le barre di stima ci sono (stessa condizione dell'elenco)
    output = output.replace(MARKER_CICL_ISTAT_STIME, "; le barre di stima per " + _anni_stima(d) + " sono un nostro calcolo" if d["stima"] else "")
    for nome, valore in numeri.items():
        output = output.replace("@@" + nome + "@@", html_escape(valore))
    if "@@" in output:
        raise SystemExit("Errore: segnaposto non sostituiti nella pagina delle ciclabili: "
                         + ", ".join(sorted(set(re.findall(r"@@[A-Z0-9_]+@@", output)))))
    CICLABILI_PAGINA_OUT.parent.mkdir(parents=True, exist_ok=True)
    CICLABILI_PAGINA_OUT.write_text(output, encoding="utf-8")
    if check_zero_footprint(CICLABILI_PAGINA_OUT) != 0:
        CICLABILI_PAGINA_OUT.unlink()
        raise SystemExit("Errore: il gate zero-footprint ha trovato footprint nella pagina delle ciclabili ("
                         + str(CICLABILI_PAGINA_OUT) + "). Pagina tolta, build FALLITA.")
    print("Pagina delle ciclabili: scritta " + str(CICLABILI_PAGINA_OUT) + " (" + str(len(output)) + " caratteri), gate OK.")


def main(argv=None):
    argomenti = sys.argv[1:] if argv is None else argv
    produzione = "--produzione" in argomenti
    senza_bici = "--senza-bici" in argomenti
    print("Mappa Quartieri di Roma 2026: avvio build" + (" di produzione." if produzione else "."))

    # Le due pagine di un build precedente (magari in un'altra modalita') non devono restare
    # in dist/ se questo build si ferma prima di riscriverle.
    for vecchia in (OUTPUT_PATH, QUINDICI_OUT, CICLABILI_PAGINA_OUT):
        if vecchia.exists():
            vecchia.unlink()

    template = leggi_input_obbligatorio(TEMPLATE_PATH)
    leaflet_css = leggi_input_obbligatorio(LEAFLET_CSS_PATH)
    leaflet_js = leggi_input_obbligatorio(LEAFLET_JS_PATH)
    quartieri_raw = leggi_input_obbligatorio(QUARTIERI_PATH)
    municipi_raw = leggi_input_obbligatorio(MUNICIPI_PATH)

    try:
        quartieri_geojson = json.loads(quartieri_raw)
    except json.JSONDecodeError as exc:
        raise SystemExit("Errore: " + str(QUARTIERI_PATH) + " non valido (" + str(exc) + ").")
    try:
        municipi_geojson = json.loads(municipi_raw)
    except json.JSONDecodeError as exc:
        raise SystemExit("Errore: " + str(MUNICIPI_PATH) + " non valido (" + str(exc) + ").")

    n_quartieri = len(quartieri_geojson.get("features", []))
    n_municipi = len(municipi_geojson.get("features", []))
    print("Letti " + str(n_quartieri) + " quartieri/rioni/zone funzionali.")
    print("Letti " + str(n_municipi) + " confini di municipio.")

    quartieri_geojson = whitelist_feature_collection(quartieri_geojson, QUARTIERI_PROPERTIES_WHITELIST)
    quartieri_geojson = normalizza_denominazioni(quartieri_geojson)
    municipi_geojson = whitelist_feature_collection(municipi_geojson, MUNICIPI_PROPERTIES_WHITELIST)
    print("Properties ricostruite con whitelist.")

    urbe_logo = data_uri_png(URBE_LOGO_PATH)
    icone_servizi = costruisci_icone_servizi()
    municipi_cifre = costruisci_municipi_cifre()
    print("Il municipio in cifre: 15 municipi, link a " + SITO_CONTI["url"] + ".")
    print("Icone servizi: " + str(len(icone_servizi)) + " categorie inlinate.")

    # Prima i dati a parte (gate compreso), poi il bundle: index.html porta l'hash di
    # ciascun gruppo di file e chiede ?v=<hash>, cosi' la cache lunga non serve mai
    # un file vecchio.
    versioni = {
        "strade": copia_strade(),
        "servizi": copia_servizi(),
        "rete": copia_rete(produzione),
        "bici": copia_rete_bici(produzione, senza_bici),
        "ciclabili": copia_ciclabili(),
        "biciplan": copia_biciplan(),
        "copertura": None,
        **copia_vista_3d(),   # "3d" (modulo) e "maplibre"
    }
    # La copertura si copia sempre (la pagina dei 15 minuti la legge); nella mappa il suo hash
    # entra solo con COPERTURA_NEL_RILASCIO, altrimenti la 2D non carica lo strato.
    versione_copertura = copia_copertura(produzione)
    if COPERTURA_NEL_RILASCIO:
        versioni["copertura"] = versione_copertura
    copia_antenne(produzione, municipi_geojson, icone_servizi, urbe_logo, versioni["servizi"])
    scrivi_vercel_json(produzione)
    copia_licenze_e_og()

    for marker in (MARKER_FONTS_CSS, MARKER_LEAFLET_CSS, MARKER_LEAFLET_JS, MARKER_QUARTIERI,
                   MARKER_MUNICIPI, MARKER_ROMA_CONTORNO, MARKER_MUNICIPI_CIFRE, MARKER_URBE_LOGO, MARKER_ICONE_SERVIZI, MARKER_VERSIONI,
                   MARKER_VISTA3D_CSS, MARKER_VISTA3D_JS, MARKER_INTRO_SVG, MARKER_STATISTICHE_TAG, MARKER_TRACCIA_JS,
                   MARKER_STATISTICHE_LINK, MARKER_STATISTICHE_LINK_FINE, MARKER_STATISTICHE_URL):
        occorrenze = template.count(marker)
        if occorrenze != 1:
            raise SystemExit(
                "Errore: marker " + marker + " atteso esattamente 1 volta, trovato "
                + str(occorrenze) + " nel template."
            )

    output = senza_noindex(template) if produzione else template
    output = applica_statistiche(output)
    print("Statistiche: " + ("accese (" + STATISTICHE_HOST + ", solo su " + STATISTICHE_DOMINI + ")" if statistiche_id() else "spente (manca l'ID del sito)")
          + ", link pubblico " + ("nel pannello." if statistiche_link() else "assente."))
    output = output.replace(MARKER_TRACCIA_JS, escava_chiusura_script(leggi_input_obbligatorio(TRACCIA_JS_PATH)))
    output = output.replace(MARKER_FONTS_CSS, costruisci_fonts_css())
    output = output.replace(MARKER_LEAFLET_CSS, leaflet_css)
    output = output.replace(MARKER_LEAFLET_JS, escava_chiusura_script(leaflet_js))
    output = output.replace(MARKER_QUARTIERI, dump_json_sicuro(compatta_feature_collection(quartieri_geojson)))
    output = output.replace(MARKER_MUNICIPI, dump_json_sicuro(municipi_geojson))
    output = output.replace(MARKER_ROMA_CONTORNO, dump_json_sicuro(
        [[list(p) for p in a] + [list(a[0])] for a in contorno_unione(municipi_geojson)]))
    output = output.replace(MARKER_MUNICIPI_CIFRE, dump_json_sicuro(municipi_cifre))
    output = output.replace(MARKER_URBE_LOGO, urbe_logo)
    output = output.replace(MARKER_INTRO_SVG, costruisci_intro_svg(municipi_geojson))
    output = output.replace(MARKER_ICONE_SERVIZI, dump_json_sicuro(icone_servizi))
    output = output.replace(MARKER_VERSIONI, dump_json_sicuro(versioni))
    output = output.replace(MARKER_VISTA3D_CSS, leggi_input_obbligatorio(VISTA3D_SRC / "aggancio.css"))
    output = output.replace(MARKER_VISTA3D_JS, escava_chiusura_script(leggi_input_obbligatorio(VISTA3D_SRC / "aggancio.js")))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(output, encoding="utf-8")
    print("Scritto " + str(OUTPUT_PATH) + " (" + str(len(output)) + " caratteri).")

    esito_gate = check_zero_footprint(OUTPUT_PATH)
    if esito_gate != 0:
        raise SystemExit(
            "Errore: il gate zero-footprint ha trovato footprint nel bundle "
            "(" + str(OUTPUT_PATH) + "). Build FALLITA, output NON pubblicabile."
        )
    print("Gate zero-footprint: OK, nessun footprint nel bundle.")
    costruisci_pagina_15_minuti(produzione, versione_copertura)
    costruisci_pagina_ciclabili(produzione, versioni["biciplan"])
    print("Build completata.")


if __name__ == "__main__":
    main()
