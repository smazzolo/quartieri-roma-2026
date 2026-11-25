#!/usr/bin/env python3
"""
Indice dei trasporti per area: quanto e' servita dal trasporto pubblico ognuna delle 457 aree
della delibera (quartieri, rioni, zone funzionali). Serve alla pagina /trasporti (numero di
testa, mappetta, classifica, metodo) e alla riga sui trasporti nella scheda di ogni area.
Solo libreria standard, funziona con python3 -I. Riproducibile: stessi dati, stesso file.

Uso:
    python3 prepara_indice_trasporti.py [--tpl <cartella>] [--out <file>] [--parziale]

Codici d'uscita: 0 scritto; 1 una verifica bloccante fallita; 2 dati incompleti (verifica 0),
niente scritto. Con --parziale (solo per studio) l'indice si calcola anche su dati incompleti e va
in <tpl>/indice-parziale.json, con "v": "3-parziale" e "parziale": {"motivi": [...]} in testa:
build.py legge solo indice.json e vuole "v": 3, quindi non lo usa nemmeno se rinominato. Non si
rigenera di notte: si rifa' a mano quando si prepara una pubblicazione del sito.

Legge (contratto in data/tpl/FORMATO.md): <tpl>/manifest.json, linee.json, fermate.json, i file
di linea <tpl>/linee/<id>.json, <tpl>/ferrovie.json (formato nel docstring di
prepara_ferrovie.py); poi, sempre dal repo, data/copertura/copertura.json (esagoni da 250 m con
gli abitanti GHS-POP e il punto di misura), data/quartieri-2026.simplified.geojson (le 457 aree) e
data/copertura/classifica-giudizi.json (solo le aree escluse col motivo "dati-da-riverificare":
le altre esclusioni riguardano parchi e sopralluoghi dei 15 minuti e qui non valgono).
Scrive <tpl>/indice.json (default data/tpl/indice.json) solo se tutte le verifiche passano;
altrimenti esce con errore e lascia il file di prima.

La misura, una sola
    Un esagono abitato e' SERVITO se il suo punto di misura (il baricentro pesato sugli
    abitanti, lo stesso della pagina dei 15 minuti) sta:
      - entro RAGGIO_SUPERFICIE_M (400 m) in linea d'aria da una fermata di superficie (bus,
        tram, Cotral: ogni tipo che non e' in TIPI_FERRO) con almeno PASSAGGI_MIN (6) passaggi
        all'ora nella FASCIA (7-10) del giorno delle frequenze, sommando le linee della palina;
      - oppure entro RAGGIO_FERRO_M (800 m) da una fermata di metro o di treno (TIPI_FERRO) con
        almeno PASSAGGI_MIN passaggi all'ora IN UN VERSO nella stessa fascia (STAZIONI_PER_VERSO).
    I passaggi si contano dai file di linea come in FORMATO.md (orario mostrato al minuto,
    dentro [7:00, 10:00) del giorno di servizio, l'ultima fermata di una corsa non conta salvo
    quando la corsa prosegue oltre il tratto scritto, "ap" [.., 1]; un percorso di una fermata
    sola ha l'orario della partenza; un anello conta due volte) e si dividono per le ore della fascia. Ogni passaggio va al gruppo
    della sua linea (superficie o ferro): una palina con bus e metro insieme (oggi nessuna) ha
    due conti separati. Il totale per fermata deve coincidere con fermate.json (verifica).
    Perche' "in un verso" per le stazioni: nel GTFS di Roma ogni banchina della metro e' una
    fermata a se' (un verso, e la somma delle sue linee: MEB e MEB1 sul tronco comune), mentre
    nel GTFS ferroviario di Cotral una stazione e' una fermata sola coi due versi insieme
    (Metromare: 8 passaggi all'ora sommati, 4 per verso, un treno ogni 15 minuti). Contare il
    verso piu' servito tiene vera la frase "un mezzo ogni 10 minuti" e non cambia niente per la
    metro. Per la superficie i versi non si separano fra linee diverse (direction_id e' di ogni
    linea): resta la somma della palina. La quota di Roma con la regola dei due versi sommati
    sta in roma.quota_stazioni_altra_regola.
    Le stazioni dei treni senza orari (FL e Leonardo Express, da ferrovie.json) non entrano nel
    conto: compaiono solo come "ha una stazione". Metromare e Roma-Viterbo entrano solo se il
    feed con orari le porta in fermate.json come linee di tipo "treno".
    Distanza in linea d'aria come metri_in_linea_d_aria di prepara_gtfs.py: piano locale con
    111.320 m per grado di longitudine per il coseno della latitudine media e 110.540 m per
    grado di latitudine. "Entro" comprende il limite (400 m esatti e' servito).

Assegnazione alle aree
    - Esagoni: con assegna_aree di prepara_classifica_15_minuti.py (importata), cioe' l'area
      che contiene il punto di misura, la prima nell'ordine del GeoJSON: i poligoni semplificati
      si sovrappongono di qualche metro e un punto puo' cadere in due aree (oggi 2 esagoni, 6
      abitanti, scritti negli avvisi). Un esagono che non cade in nessuna area conta solo nel
      totale di Roma.
    - Fermate e stazioni: l'area che contiene il punto (stessa regola pari-dispari); se nessuna
      lo contiene, l'area piu' vicina entro AREA_VICINA_M (50 m, come trova_area_vicina di
      importa_servizi.py: le fessure della semplificazione dei poligoni); altrimenti nessuna.
      Ogni fermata va a una sola area o a nessuna. Le fermate senza area (fuori Roma, per i feed
      extraurbani) contano comunque per gli esagoni vicini.
    - Stazioni di metro e tram: le fermate del tipo raggruppate in stazioni (due fermate dello
      stesso tipo nella stessa stazione se a meno di STESSA_STAZIONE_M, 250 m, e, per i tipi
      che non sono in TIPI_FERRO, con lo stesso nome: per la metro basta la distanza, perche'
      le banchine di "S. Giovanni" e "San Giovanni" hanno nomi diversi). Una stazione va
      all'area dove ha piu' fermate (a parita', quella della fermata con l'id minore).
    - Stazioni dei treni: da ferrovie.json, solo quelle con stato "attiva".

Stato di un'area (campo "stato")
    - "dati_in_dubbio": l'area e' fra le escluse di classifica-giudizi.json col motivo
      "dati-da-riverificare" (abitanti da ricontrollare). Resta nel file e nel totale di Roma,
      ma non si nomina in nessuna lista.
    - "non_misurata": almeno QUOTA_RESIDENTI_TRENO (10%) dei suoi residenti sta entro
      RAGGIO_FERRO_M (800 m) da una stazione attiva di una linea su ferro senza orari
      pubblicati (FL, Leonardo Express: le linee di ferrovie.json il cui id, e il cui
      orari_da, non sono fra le linee di linee.json; i residenti vicini a piu' stazioni contano
      una volta), e meno del 90% dei residenti e' servito (SOGLIA_NON_MISURATA). Forse e'
      servita e non lo sappiamo: non entra nella lista delle meno servite, sta nella lista a
      parte "non_misurate". Dal 90% in su resta "misurata": il treno cambierebbe poco il giudizio.
    - "misurata": tutte le altre.
    Le aree "non_misurata" e "dati_in_dubbio" sono fuori dal confronto: nel file non hanno ne'
    quota ne' serviti (null), ne' nelle voci ne' nelle liste; la quota resta interna, serve solo
    alla regola del 90%. Dai totali di Roma si ricava al massimo la somma dei serviti di tutte le
    aree nascoste insieme agli abitanti senza area, mai quella di un'area.

Lista delle meno servite e stabilita'
    Le dieci meno servite si scelgono fra le ammesse "misurata" (quartiere o rione, almeno
    5.000 abitanti) per quota crescente, a parita' prima chi ha piu' non serviti, poi il codice.
    La stessa scelta si rifa' per ognuna delle 9 varianti della sensibilita' (raggio di
    superficie 300, 400, 500 m per 4, 6, 8 passaggi all'ora, la stessa soglia anche per le
    stazioni; gli stati restano quelli della variante base). Delle dieci della variante base
    (400 m, 6 passaggi) restano in "meno_servite" quelle che stanno fra le dieci in almeno
    STABILITA_MIN (7) varianti su 9; le altre vanno in "al_limite", col numero di varianti.

Tipi di linea: non c'e' un elenco cablato. I tipi si leggono dal campo "t" delle linee di
linee.json; TIPI_FERRO dice solo quali usano il raggio lungo. Un tipo nuovo che non e' fra
TIPI_ATTESI (quelli di FORMATO.md piu' "treno") si tratta come superficie (raggio corto, la
scelta prudente) e si scrive in "avvisi".

Verifiche bloccanti (lo script esce con errore e non scrive):
  0. dati completi (controlla_completezza, prima di tutto, codice 2): nel giorno misurato ogni
     feed del manifest e' "ok", nessun feed chiesto e' stato saltato, ogni gestore ha dati
     (manifest.feed[fo].gestori non prima del giorno), le linee col giorno in "nd", o con una
     notte incerta ("ni") del giorno che finisce dopo l'inizio della fascia, non sono piu'
     dell'1% (MAX_LINEE_SENZA_DATI). Un feed non chiesto (assente dal manifest e dai saltati) non
     blocca: l'indice e' calcolato sui feed che ci sono, scritti in "feed";
  1. manifest, linee.json, fermate.json e i file di linea hanno v = 2, lo stesso rif e lo
     stesso gen;
  2. ogni id di fermata dei file di linea esiste in fermate.json; ogni indice di linea di
     fermate.json esiste in linee.json; ogni linea ha il suo file;
  3. i passaggi della fascia ricalcolati dai file di linea coincidono, fermata per fermata,
     con quelli di fermate.json (stesso arrotondamento a un decimale);
  4. ogni fermata in una sola area o in nessuna: somma per area piu' fermate senza area uguale
     al totale; lo stesso per le stazioni;
  5. somma degli abitanti delle aree uguale agli abitanti degli esagoni assegnati, e questi piu'
     quelli senza area uguale al totale di copertura.json;
  6. nessuna area con piu' serviti che abitanti; nessuna quota fuori da [0, 1];
  7. quota di Roma dentro QUOTA_ROMA_PLAUSIBILE (0,40-0,98);
  8. controllo indipendente (verifica_indipendente): la quota di Roma e quella di almeno 15
     aree (le cinque piu' servite fra le ammesse, le prime cinque meno servite, le prime tre
     non misurate, le prime tre al limite, una ogni 38 nell'ordine del GeoJSON, le aree senza
     abitanti) ricalcolate con un secondo codice (esagoni per area con punto_in_geometria di
     importa_servizi, alla prima area che li contiene come nello script, fermate frequenti
     prese da fermate.json e dalla maschera dei tipi invece che dai file di linea, distanze a scansione completa per le aree e dalla parte delle
     fermate per Roma) devono coincidere;
  9. il file scritto sotto i 2 MB;
 10. nessuna quota o serviti scritti per le aree fuori dal confronto (voci, ammesse, liste);
 11. le fermate frequenti ricalcolate dal dettaglio per tipo coincidono con quelle dei passaggi.

Formato di data/tpl/indice.json (JSON compatto, UTF-8, chiavi in quest'ordine)

    {
      "v": 3,                              versione del formato (3 dal 2026-11-11: al_limite e
                                           varianti, conteggi, quote nascoste, per_tipo,
                                           avvisi_pagina, linee col giorno misurato)
      "rif": "2026-11-11",                 rif della generazione dei dati di tpl/ (manifest)
      "gen": "20261111100421",             identificativo di generazione dei dati letti: quello
                                           del manifest, uguale (verificato) in linee.json,
                                           fermate.json e in ogni file di linea; "" se il
                                           manifest non lo ha
      "generato": "2026-11-11T02:32:07+01:00",  il "generato" del manifest (non l'ora di questo
                                           script: cosi' due giri danno lo stesso file)
      "giorno": "2026-11-11",              giorno di servizio dei passaggi (manifest.frequenze.giorno)
      "ripiego": false,                    come manifest.frequenze.ripiego: true va detto a schermo
      "feed": {"roma": {"fonte": "...", "licenza": "CC BY-SA", "data": "2026-11-10",
               "stato": "ok"}},           i feed del manifest usati; "stato" e' lo stato del giorno
                                           (solo "ok" porta passaggi)
      "fonti": {"abitanti": "...", "ferrovie": "OpenStreetMap ... del 2026-11-02",
                "aree": "delibera 150/2026, quartieri-2026.simplified.geojson"},
      "parametri": {"raggio_superficie_m": 400, "raggio_ferro_m": 800, "passaggi_min": 6,
                    "fascia": [7, 10], "tipi_ferro": ["metro", "treno"], "stazioni_per_verso": true,
                    "quota_residenti_treno": 0.1, "soglia_non_misurata": 0.9, "stabilita_min": 7,
                    "varianti": 9, "tipi_classifica": ["QUARTIERE", "RIONE"],
                    "abitanti_min_classifica": 5000, "area_vicina_m": 50, "stessa_stazione_m": 250},
      "definizione": "Un esagono abitato e' servito se ...",   la frase da mostrare nel metodo
      "tipi": ["metro", "tram", "bus"],    tipi di linea presenti nei dati, nell'ordine di linee.json
      "roma": {
        "abitanti": 2781404,               tutti gli esagoni di copertura.json
        "serviti": 2368333,                abitanti degli esagoni serviti
        "quota": 0.8515,                   serviti / abitanti, 4 decimali
        "abitanti_senza_area": 7529,       esagoni il cui punto non cade in nessuna area
        "quota_stazioni_altra_regola": 0.8679,  la quota con l'altra regola delle stazioni (se
                                           stazioni_per_verso e' true: i due versi sommati)
        "per_via": {"superficie": 0.8312, "ferro": 0.3347, "solo_ferro": 0.0203},
                                           quota servita da una fermata di superficie, da una
                                           stazione, e solo da una stazione
        "fermate": 8914, "fermate_frequenti": 3858, "fermate_senza_area": 24,
        "stazioni_treno_attive": 72, "stazioni_treno_senza_area": 0,
        "per_tipo": {                      un tipo per ognuno di "tipi"
          "metro": {"stazioni_sopra_soglia": 74, "residenti_in_piu": 56531},
          "bus": {"fermate_sopra_soglia": 3642, "residenti_in_piu": 1345018}, ...
        }                                  tipi su ferro: stazioni (fermate raggruppate come in
                                           "stazioni") con almeno una fermata sopra la soglia
                                           contando solo le linee di quel tipo, per verso; altri
                                           tipi: fermate sopra la soglia contando solo le linee di
                                           quel tipo. "residenti_in_piu": quanti residenti non
                                           sarebbero serviti senza le linee di quel tipo (il suo
                                           contributo che nessun altro mezzo copre). Un tipo con
                                           0 sopra soglia non va nominato fra i mezzi che servono
      },
      "sensibilita": [                     9 righe, raggio di superficie poi soglia
        {"raggio_superficie_m": 300, "passaggi_min": 4, "quota": 0.8835,
         "quota_stazioni_base": 0.8765, "stazioni_sopra_soglia": {"metro": 74, "treno": 28}}, ...
      ],                                   quota: stessa soglia per superficie e stazioni (ferro
                                           sempre a 800 m); quota_stazioni_base: la soglia cambia
                                           solo per la superficie, le stazioni restano a
                                           passaggi_min; stazioni_sopra_soglia: per tipo su ferro
                                           presente, stazioni sopra la soglia della riga
      "aree": {                            una voce per ognuna delle 457 aree, chiave il codice
        "R.I": {
          "abitanti": 16900,               esatti (somma degli esagoni)
          "serviti": 16900,                esatti; null se l'area e' fuori dal confronto
          "quota": 1.0,                    4 decimali; null se l'area non ha abitanti o e' fuori
                                           dal confronto (stato diverso da "misurata")
          "fermate": {"bus": 60, "tram": 4, "metro": 4},   fermate dentro l'area per tipo (una
                                           palina con bus e tram conta in tutti e due); solo i
                                           tipi presenti; {} se nessuna
          "fermate_totale": 66,            fermate distinte dentro l'area
          "fermate_frequenti": 40,         quante hanno almeno passaggi_min nella fascia
          "linee": {"bus": 45, "tram": 2, "metro": 2},  linee distinte (una volta sola) che
                                           fermano nell'area e hanno corse nel giorno misurato,
                                           per tipo, solo i tipi presenti
          "linee_senza_corse": 3,          solo se c'e': linee che fermano nell'area (da
                                           fermate.json) senza corse nel giorno misurato (tram
                                           sospesi, linee festive, linee che partono dopo)
          "corse_ora": 312.3,              corse distinte che fermano nell'area (una fermata che
                                           non sia l'ultima della corsa) con orario nella fascia,
                                           diviso le ore della fascia, un decimale
          "corse_ora_tipo": {"bus": 280.0, "metro": 32.3},  lo stesso per tipo di linea
          "stazioni": {"metro": 2, "tram": 1, "treno": 0},  stazioni su ferro dentro l'area:
                                           metro e tram dalle fermate raggruppate, treno dalle
                                           stazioni attive di ferrovie.json; sempre tutte e tre
          "nomi_stazioni": {"metro": ["Cavour"]}  nomi per la scheda, in ordine; solo i tipi
                                           (metro, treno) con almeno una stazione; {} se nessuna
          "stato": "misurata",             "misurata", "non_misurata" o "dati_in_dubbio" (sopra)
          "treni_senza_orari": [{"stazione": "Vigna Clara", "linee": ["FL3"], "residenti": 8307}]
                                           solo se almeno quota_residenti_treno dei residenti
                                           dell'area sta entro raggio_ferro da stazioni attive di
                                           linee senza orari: tutte quelle che ne raggiungono
                                           qualcuno, "residenti" dell'area entro raggio_ferro da
                                           ognuna, per residenti decrescenti
          "residenti_treni_senza_orari": 8307,  con il campo sopra: residenti dell'area entro
                                           raggio_ferro da almeno una di quelle stazioni
          "ferro_sotto_soglia": [{"linea": "fer-metromare", "nome": "Metromare", "ogni_min": 15,
                                  "stazione": "Vitinia", "residenti": 4720}]
                                           solo se c'e': linee su ferro con orari e stazioni sotto
                                           la soglia (nel verso piu' servito meno di passaggi_min
                                           all'ora) entro raggio_ferro dal punto di misura di
                                           almeno un esagono abitato dell'area, anche se la
                                           stazione e' fuori dall'area. Una voce per linea, con
                                           la stazione che raggiunge piu' residenti dell'area
                                           ("residenti": quanti, esatti, entro raggio_ferro), e
                                           solo se sono almeno quota_residenti_treno (10%) degli
                                           abitanti dell'area: sotto, la voce non c'e';
                                           ogni_min = 60 x ore della fascia / corse della linea
                                           in quella stazione nel verso piu' servito, al minuto.
                                           Voci per residenti decrescenti. "nome" e' la sigla di
                                           ferrovie.json, "Metro X" per la metro, se no l'id
          "varianti_meno_servite": 9       solo se piu' di 0: in quante varianti su 9 l'area sta
                                           fra le dieci meno servite (solo aree "misurata")
        }, ...
      },
      "classifica": {
        "conteggi": {"ammesse": 180, "misurate": 169, "non_misurate": 7, "dati_in_dubbio": 4,
                     "tutte_servite": 80, "oltre_90": 123},
                                           ammesse: quartiere o rione con almeno 5.000 abitanti,
                                           divise per stato; tutte_servite (quota 1) e oltre_90
                                           (sopra il 90%, strettamente) contano solo le misurate
        "meno_servite": [riga, ...],       delle dieci meno servite della variante base, quelle
                                           con almeno stabilita_min varianti su 9, nell'ordine
        "al_limite": [riga, ...],          delle stesse dieci, quelle con meno varianti
        "non_misurate": [riga_nm, ...],    tutte le ammesse "non_misurata", per abitanti decrescenti
        "ammesse": [["Q.I.1", 0.9871, "misurata"], ["Q.XV.2", null, "non_misurata"], ...]
                                           tutte le ammesse con quota (null fuori dal confronto) e
                                           stato, in ordine di codice: per colorare la mappetta
      },
      "avvisi_pagina": {"feed_non_ok": [], "abitanti_fuori_aree": 7529},
                                           per i limiti della pagina: i feed il cui giorno misurato
                                           non e' "ok" ({"feed", "stato"}; "saltato" se il feed e'
                                           fra i saltati del manifest e manca), e gli abitanti stimati
                                           che non cadono in nessuna area (contano solo per Roma)
      "avvisi": []                         frasi per chi mantiene i dati (tipi nuovi, feed senza
                                           orari nel giorno, fermate senza area); vuoto se niente
    }

    riga = {"codice": "QU.XV.22", "nome": "Cesano", "municipio": "XV", "abitanti": 6900,
            "serviti": 0, "non_serviti": 6900, "quota": 0.0, "varianti": 9,
            "ferro_sotto_soglia": []}
    riga_nm = {"codice": "QU.XIV.06", "nome": "Monte Mario", "municipio": "XIV", "abitanti": 18400,
               "treni_senza_orari": [...]}       senza quota, serviti e non serviti
    Le persone delle righe sono arrotondate al centinaio, ognuna per conto suo (non e' detto
    che serviti + non_serviti faccia abitanti); la quota e' quella esatta a 4 decimali.
"""

import argparse
import json
import math
import os
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # anche con python3 -I

from importa_servizi import distanza_a_geometria_metri, punto_in_geometria  # noqa: E402
from prepara_classifica_15_minuti import (_anelli, _dentro, assegna_aree, baricentro,  # noqa: E402
                                          centinaio, nome_leggibile)

BASE = Path(__file__).resolve().parent
TPL = BASE / "data" / "tpl"
COPERTURA = BASE / "data" / "copertura" / "copertura.json"
QUARTIERI = BASE / "data" / "quartieri-2026.simplified.geojson"
GIUDIZI = BASE / "data" / "copertura" / "classifica-giudizi.json"

# ---------- parametri della misura ----------
RAGGIO_SUPERFICIE_M = 400        # fermata di superficie con passaggi frequenti: entro 400 m
RAGGIO_FERRO_M = 800             # stazione di metro o treno con passaggi frequenti: entro 800 m
PASSAGGI_MIN = 6                 # passaggi all'ora nella fascia: uno ogni 10 minuti
FASCIA = (7, 10)                 # ore del giorno di servizio, [inizio, fine)
TIPI_FERRO = ("metro", "treno")  # i tipi col raggio lungo; tutti gli altri sono superficie
STAZIONI_PER_VERSO = True        # stazioni: passaggi del verso piu' servito, non dei due insieme (valore_ferro)
TIPI_ATTESI = ("metro", "tram", "bus", "cotral", "treno")  # solo per avvisare dei tipi nuovi
SENSIBILITA_RAGGI = (300, 400, 500)
SENSIBILITA_PASSAGGI = (4, 6, 8)
# ---------- classifica ----------
TIPI_CLASSIFICA = ("QUARTIERE", "RIONE")   # condizione 1 di prepara_classifica_15_minuti
ABITANTI_MIN = 5000                        # condizione 2
N_CLASSIFICA = 10
MISURATA, NON_MISURATA, DATI_IN_DUBBIO = "misurata", "non_misurata", "dati_in_dubbio"
QUOTA_RESIDENTI_TRENO = 0.1  # ferro_sotto_soglia solo se la stazione raggiunge almeno il 10% dei residenti dell'area
STABILITA_MIN = 7           # meno_servite: fra le dieci nella base e in almeno 7 delle 9 varianti
SOGLIA_NON_MISURATA = 0.9   # con una stazione FL e almeno il 90% dei residenti serviti l'area resta misurata
MOTIVO_DATI_IN_DUBBIO = "dati-da-riverificare"   # l'unico motivo di classifica-giudizi.json che vale qui
# ---------- assegnazione ----------
AREA_VICINA_M = 50.0             # come importa_servizi.SOGLIA_AREA_VICINA_METRI
STESSA_STAZIONE_M = 250.0        # come prepara_ferrovie.STESSA_STAZIONE_M
# ---------- verifiche ----------
QUOTA_ROMA_PLAUSIBILE = (0.40, 0.98)
MAX_LINEE_SENZA_DATI = 0.01      # oltre l'1% di linee senza dati o incerte nel giorno misurato: dati incompleti
FILE_PARZIALE = "indice-parziale.json"   # --parziale scrive qui, mai in indice.json
AREE_CONTROLLO_MIN = 15
PESO_MAX = 2_000_000
PESO_ATTESO = 200_000            # solo un avviso: oggi circa 151 kB (21 kB con gzip)
VERSIONE = 3                     # 3: al_limite, varianti, conteggi, quote nascoste, per_tipo, avvisi_pagina

DEFINIZIONE = ("Un esagono abitato e' servito se il punto da cui si misura (dove abita la sua gente) "
               "sta entro {rs} m in linea d'aria da una fermata di autobus, tram o Cotral con almeno "
               "{p} passaggi all'ora fra le {a} e le {b} di un giorno feriale, sommando le linee della "
               "fermata, oppure entro {rf} m da una stazione della metro o di un treno con almeno {p} "
               "passaggi all'ora in un verso nella stessa fascia. Le stazioni dei treni senza orari pubblicati "
               "non entrano nel conto.")


class Errore(Exception):
    """Una verifica bloccante fallita."""


class DatiIncompleti(Errore):
    """I dati di tpl/ non bastano a un indice pubblicabile (controlla_completezza)."""


# ---------- utilita' ----------

def metri(lat1, lon1, lat2, lon2):
    """Metri in linea d'aria, come metri_in_linea_d_aria di prepara_gtfs."""
    kx = 111320 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot((lon2 - lon1) * kx, (lat2 - lat1) * 110540)


def ricostruisci_orari(m, tp, partenza, delta):
    """Orario in secondi di ogni fermata di una corsa dai timepoint (FORMATO.md, "L'orario a una
    fermata"). Stessa regola di prepara_gtfs.ricostruisci_orari: test_indice_trasporti ne
    prova la parita'."""
    t = [partenza * 60]
    for d in delta:
        t.append(t[-1] + d * 60)
    out = [float(t[0])] * len(m)    # un percorso di una fermata: l'orario e' la partenza
    for j in range(len(tp) - 1):
        a, b = tp[j], tp[j + 1]
        ma, mb = m[a], m[b]
        for i in range(a, b + 1):
            if mb > ma:
                f = (m[i] - ma) / (mb - ma)
            else:
                f = 1.0 if i == b else 0.0
            out[i] = t[j] + (t[j + 1] - t[j]) * f
    return out


def minuti(secondi):
    """Al minuto, mezzo minuto per eccesso: floor(s / 60 + 0.5)."""
    return int(math.floor(secondi / 60 + 0.5))


def fermate_di_partenza(p):
    """Quante fermate del percorso, dalla prima, sono partenze (FORMATO.md, passaggi all'ora): tutte
    tranne l'ultima, dove si scende e basta; anche l'ultima se la corsa prosegue oltre il tratto
    scritto ("ap" [.., 1], Cotral tagliato al confine di Roma)."""
    return len(p["f"]) if (p.get("ap") or (0, 0))[1] else len(p["f"]) - 1


def per_ora(n, ore):
    """Conteggio nella fascia -> all'ora, un decimale, intero se tondo (come prepara_gtfs.per_ora)."""
    v = round(n / ore, 1)
    return int(v) if v == int(v) else v


def abbastanza(passaggi_ora, soglia):
    """Passaggi all'ora sufficienti: almeno la soglia (6 passa, 5,9 no)."""
    return passaggi_ora >= soglia - 1e-9


def gruppo(tipo):
    return "ferro" if tipo in TIPI_FERRO else "superficie"


def quota(serviti, abitanti, cifre=4):
    return round(serviti / abitanti, cifre) if abitanti else None


def leggi_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


# ---------- aree ----------

class Aree:
    """Le aree del GeoJSON pronte per assegnare punti: contenimento pari-dispari (lo stesso
    degli esagoni), poi l'area piu' vicina entro AREA_VICINA_M."""

    def __init__(self, quartieri, area_vicina_m=AREA_VICINA_M):
        self.features = quartieri["features"]
        self.codici = [f["properties"]["codice"] for f in self.features]
        self.pronte = []
        for f in self.features:
            anelli = _anelli(f["geometry"])
            xs = [p[0] for a in anelli for p in a]
            ys = [p[1] for a in anelli for p in a]
            self.pronte.append((min(xs), min(ys), max(xs), max(ys), anelli))
        self.area_vicina_m = area_vicina_m
        self.vicine = 0          # punti assegnati dal ripiego "piu' vicina"

    def contiene(self, lat, lon):
        for k, (x0, y0, x1, y1, anelli) in enumerate(self.pronte):
            if x0 <= lon <= x1 and y0 <= lat <= y1 and _dentro(lon, lat, anelli):
                return k
        return None

    def entro(self, lat, lon, m=None):
        """Indici di tutte le aree che contengono il punto o ne distano al massimo m metri
        (default area_vicina_m), in ordine."""
        m = self.area_vicina_m if m is None else m
        margine = m / 80000.0
        out = []
        for k, (x0, y0, x1, y1, anelli) in enumerate(self.pronte):
            if not (x0 - margine <= lon <= x1 + margine and y0 - margine <= lat <= y1 + margine):
                continue
            if _dentro(lon, lat, anelli) or distanza_a_geometria_metri(lon, lat, self.features[k]["geometry"]) <= m:
                out.append(k)
        return out

    def assegna(self, lat, lon):
        k = self.contiene(lat, lon)
        if k is not None:
            return k
        margine = self.area_vicina_m / 80000.0
        migliore, md = None, None
        for k, (x0, y0, x1, y1, _) in enumerate(self.pronte):
            if x0 - margine <= lon <= x1 + margine and y0 - margine <= lat <= y1 + margine:
                d = distanza_a_geometria_metri(lon, lat, self.features[k]["geometry"])
                if md is None or d < md:
                    migliore, md = k, d
        if migliore is not None and md <= self.area_vicina_m:
            self.vicine += 1
            return migliore
        return None


# ---------- lettura dei dati di tpl/ ----------

def leggi_tpl(cartella):
    cartella = Path(cartella)
    manifest = leggi_json(cartella / "manifest.json")
    linee = leggi_json(cartella / "linee.json")
    fermate = leggi_json(cartella / "fermate.json")
    ferrovie = leggi_json(cartella / "ferrovie.json") if (cartella / "ferrovie.json").exists() else None
    cache = {}

    def file_linea(lid):
        if lid not in cache:
            p = cartella / "linee" / f"{lid}.json"
            if not p.exists():
                raise Errore(f"manca il file di linea linee/{lid}.json")
            cache.clear()   # un file alla volta: si leggono in ordine e non servono di nuovo
            cache[lid] = leggi_json(p)
        return cache[lid]
    return manifest, linee, fermate, ferrovie, file_linea


def controlla_versioni(manifest, linee, fermate):
    """v = 2, stesso rif e stesso gen (identificativo di generazione) in manifest e indici. Senza
    gen nel manifest (dati di una versione precedente) si controlla solo rif."""
    for nome, d in (("manifest.json", manifest), ("linee.json", linee), ("fermate.json", fermate)):
        if d.get("v") != 2:
            raise Errore(f"{nome}: versione {d.get('v')!r}, attesa 2")
        if d.get("rif") != manifest["rif"]:
            raise Errore(f"{nome}: rif {d.get('rif')} diverso dal manifest ({manifest['rif']})")
        if d.get("gen") != manifest.get("gen"):
            raise Errore(f"{nome}: gen {d.get('gen')} diverso dal manifest ({manifest.get('gen')})")


# ---------- passaggi e corse dai file di linea ----------

def conta_dai_file(manifest, linee, fermate, file_linea, area_fermata, fascia=FASCIA):
    """Dal blocco del giorno delle frequenze di ogni linea: passaggi per fermata nella fascia,
    e corse distinte per area e tipo. I passaggi di una fermata sono un Counter con la chiave
    "superficie" e, per le linee di TIPI_FERRO, una chiave ("ferro", direzione) per verso
    (vedi valore_ferro). Ritorna (passaggi {id: Counter}, corse {area: Counter(tipo -> n)}, avvisi,
    linea_verso {id: Counter((linea, direzione) -> n)} delle sole linee su ferro)."""
    giorno = manifest["frequenze"]["giorno"]
    a, b = fascia[0] * 60, fascia[1] * 60
    ids = {f[0] for f in fermate["f"]}
    passaggi = defaultdict(Counter)
    corse = defaultdict(Counter)
    linea_verso = defaultdict(Counter)   # fermata -> (linea, direzione) -> passaggi, solo ferro
    dettaglio = defaultdict(Counter)     # fermata -> (tipo, direzione) -> passaggi, tutte le linee
    avvisi = []
    senza_orari = set()
    for l in linee["l"]:
        stato = manifest["feed"].get(l["fo"], {}).get("date", {}).get(giorno)
        if stato != "ok":
            senza_orari.add(l["fo"])
            continue
        f = file_linea(l["id"])
        if (f.get("v") != 2 or f.get("rif") != manifest["rif"] or f.get("id") != l["id"]
                or f.get("gen") != manifest.get("gen")):
            raise Errore(f"linee/{l['id']}.json: v, rif, gen o id non tornano")
        if giorno not in f["bd"]:
            continue
        g = gruppo(l["t"])
        for riga in f["b"][f["bd"][giorno]]:
            p = f["p"][riga[0]]
            chiave = ("ferro", p["d"]) if g == "ferro" else "superficie"
            orari = ricostruisci_orari(p["m"], p["tp"], riga[1], riga[2:])
            aree_corsa = set()
            for k in range(fermate_di_partenza(p)):   # l'ultima non conta, salvo ap [.., 1]
                mn = minuti(orari[k])
                if a <= mn < b:
                    sid = p["f"][k]
                    if sid not in ids:
                        raise Errore(f"linee/{l['id']}.json: fermata {sid} assente da fermate.json")
                    passaggi[sid][chiave] += 1
                    dettaglio[sid][(l["t"], p["d"])] += 1
                    if g == "ferro":
                        linea_verso[sid][(l["id"], p["d"])] += 1
                    ar = area_fermata.get(sid)
                    if ar is not None:
                        aree_corsa.add(ar)
            for ar in aree_corsa:
                corse[ar][l["t"]] += 1
    for fo in sorted(senza_orari):
        avvisi.append(f"il feed {fo} non ha orari nel giorno {giorno}: le sue linee non contano")
    return passaggi, corse, avvisi, linea_verso, dettaglio


def verifica_passaggi(manifest, fermate, passaggi, fascia=FASCIA):
    """Verifica 3: i passaggi ricalcolati coincidono con il settimo elemento di fermate.json."""
    fasce = [tuple(x) for x in manifest["frequenze"]["fasce"]]
    if tuple(fascia) not in fasce:
        return f"la fascia {fascia} non e' fra quelle del manifest: passaggi non confrontati"
    i = fasce.index(tuple(fascia))
    ore = fascia[1] - fascia[0]
    diverse = [(f[0], f[6][i], per_ora(sum(passaggi.get(f[0], {}).values()), ore))
               for f in fermate["f"]
               if f[6][i] != per_ora(sum(passaggi.get(f[0], {}).values()), ore)]
    if diverse:
        raise Errore(f"passaggi della fascia diversi da fermate.json in {len(diverse)} fermate: {diverse[:5]}")
    return None


# ---------- stazioni ----------

def _unione(n):
    """Union-find su n elementi: (padre, radice)."""
    padre = list(range(n))

    def radice(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x
    return padre, radice


def gruppi_stazioni(fermate, tipi_fermata, tipo, solo_distanza):
    """Le fermate di un tipo raggruppate in stazioni (vedi stazioni_per_area): lista di liste di
    id di fermata, ognuna in ordine di id, le liste in ordine del primo id."""
    elenco, gruppi = _raggruppa(fermate, tipi_fermata, tipo, solo_distanza)
    return [[elenco[i][0] for i in gruppi[r]] for r in sorted(gruppi)]


def stazioni_per_area(fermate, tipi_fermata, area_fermata, tipo, solo_distanza):
    """Le fermate di un tipo raggruppate in stazioni: due fermate stanno nella stessa se a meno
    di STESSA_STAZIONE_M e (se non solo_distanza) con lo stesso nome. Ritorna
    ({area: [nome della stazione]}, stazioni senza area, stazioni in tutto)."""
    elenco, gruppi = _raggruppa(fermate, tipi_fermata, tipo, solo_distanza)
    out = defaultdict(list)     # area -> [nome]
    senza = 0
    for r in sorted(gruppi):
        membri = gruppi[r]
        conti = Counter(area_fermata.get(elenco[i][0]) for i in membri)
        conti.pop(None, None)
        if not conti:
            senza += 1
            continue
        massimo = max(conti.values())
        area = next(area_fermata[elenco[i][0]] for i in membri
                    if area_fermata.get(elenco[i][0]) is not None and conti[area_fermata[elenco[i][0]]] == massimo)
        out[area].append(elenco[membri[0]][1])
    return out, senza, len(gruppi)


def _raggruppa(fermate, tipi_fermata, tipo, solo_distanza):
    elenco = [(f[0], f[1], f[2] / 1e5, f[3] / 1e5) for f in fermate["f"] if tipo in tipi_fermata[f[0]]]
    elenco.sort(key=lambda x: x[0])
    padre, radice = _unione(len(elenco))
    per_lat = sorted(range(len(elenco)), key=lambda i: elenco[i][2])
    lats = [elenco[i][2] for i in per_lat]
    dlat = STESSA_STAZIONE_M / 110540
    for i, (_, nome, lat, lon) in enumerate(elenco):
        for jj in range(bisect_left(lats, lat - dlat), bisect_right(lats, lat + dlat)):
            j = per_lat[jj]
            if j <= i:
                continue
            if metri(lat, lon, elenco[j][2], elenco[j][3]) < STESSA_STAZIONE_M and (
                    solo_distanza or elenco[j][1] == nome):
                ri, rj = radice(i), radice(j)
                if ri != rj:
                    padre[max(ri, rj)] = min(ri, rj)
    gruppi = defaultdict(list)
    for i in range(len(elenco)):
        gruppi[radice(i)].append(i)
    return elenco, gruppi


# ---------- servizio degli esagoni ----------

def punti_esagoni(copertura):
    passo = 5 + len(copertura["categorie"])
    celle = copertura["celle"]
    es = copertura["esagono"]
    out = []
    for i in range(0, len(celle), passo):
        lat, lon = baricentro(celle[i], celle[i + 1], celle[i + 3], celle[i + 4], es)
        out.append((lat, lon, celle[i + 2]))
    return out, passo


class Griglia:
    """Punti in celle quadrate di lato fisso (metri nel piano locale), per cercare i vicini."""

    def __init__(self, punti, lato=400.0):
        self.lato = lato
        self.kx = 111320 * math.cos(math.radians(41.9))
        self.celle = defaultdict(list)
        for lat, lon in punti:
            self.celle[self._cella(lat, lon)].append((lat, lon))

    def _cella(self, lat, lon):
        return (int(math.floor(lon * self.kx / self.lato)), int(math.floor(lat * 110540 / self.lato)))

    def minima(self, lat, lon, limite):
        """Distanza minima in metri da un punto della griglia, o None se oltre il limite."""
        cx, cy = self._cella(lat, lon)
        n = int(math.ceil(limite * 1.01 / self.lato)) + 1
        best = None
        for dx in range(-n, n + 1):
            for dy in range(-n, n + 1):
                for plat, plon in self.celle.get((cx + dx, cy + dy), ()):
                    d = metri(lat, lon, plat, plon)
                    if d <= limite and (best is None or d < best):
                        best = d
        return best


def distanze_esagoni(esagoni, fermate, passaggi, ore, soglie, raggio_sup_max, raggio_ferro,
                     per_verso=None):
    """Per ogni esagono e soglia: distanza dalla fermata di superficie frequente piu' vicina
    (fino a raggio_sup_max) e dalla stazione frequente piu' vicina (fino a raggio_ferro)."""
    pos = {f[0]: (f[2] / 1e5, f[3] / 1e5) for f in fermate["f"]}
    griglie = {}
    for s in soglie:
        fr = {sid: frequente(passaggi[sid], ore, s, per_verso) for sid in sorted(passaggi)}
        sup = [pos[sid] for sid in sorted(fr) if fr[sid][0]]
        fer = [pos[sid] for sid in sorted(fr) if fr[sid][1]]
        griglie[s] = (Griglia(sup), Griglia(fer), len(sup), len(fer))
    out = []
    for lat, lon, _ in esagoni:
        out.append({s: (g[0].minima(lat, lon, raggio_sup_max), g[1].minima(lat, lon, raggio_ferro))
                    for s, g in griglie.items()})
    return out, {s: (g[2], g[3]) for s, g in griglie.items()}


def valore_ferro(c, per_verso=None):
    """Passaggi su ferro di una fermata nella fascia (conteggio, non all'ora). Per verso: il
    massimo, fra i valori della direzione (direction_id), della somma delle linee su ferro in
    quel verso. Una banchina della metro di Roma ha un verso solo: e' la somma delle sue linee
    (MEB e MEB1 sul tronco comune). Una stazione del GTFS ferroviario di Cotral ha i due versi
    nella stessa fermata: vale quello piu' servito, non la somma (un treno ogni 15 minuti per
    verso non e' "uno ogni 10 minuti"). Con per_verso False, la somma di tutti i versi."""
    per_verso = STAZIONI_PER_VERSO if per_verso is None else per_verso
    versi = [n for k, n in c.items() if isinstance(k, tuple) and k[0] == "ferro"]
    if not versi:
        return 0
    return max(versi) if per_verso else sum(versi)


def frequente(c, ore, soglia, per_verso=None):
    """(superficie frequente, ferro frequente) per i passaggi c di una fermata."""
    return (abbastanza(c.get("superficie", 0) / ore, soglia),
            abbastanza(valore_ferro(c, per_verso) / ore, soglia))


def frequenti_dettaglio(dettaglio, ore, soglia, escludi=None, solo=None, per_verso=None):
    """Dal dettaglio {fermata: Counter((tipo, direzione) -> passaggi)}: (fermate di superficie
    frequenti, fermate su ferro frequenti), come insiemi di id. escludi: un tipo da non contare;
    solo: contare solo quel tipo. Stessa regola di frequente(): superficie = somma della palina,
    ferro = verso piu' servito (o somma dei versi con per_verso False)."""
    per_verso = STAZIONI_PER_VERSO if per_verso is None else per_verso
    sup, fer = set(), set()
    for sid, c in dettaglio.items():
        n_sup = 0
        versi = Counter()
        for (t, d), n in c.items():
            if t == escludi or (solo is not None and t != solo):
                continue
            if gruppo(t) == "ferro":
                versi[d] += n
            else:
                n_sup += n
        if abbastanza(n_sup / ore, soglia):
            sup.add(sid)
        v = (max(versi.values()) if per_verso else sum(versi.values())) if versi else 0
        if abbastanza(v / ore, soglia):
            fer.add(sid)
    return sup, fer


def serviti_da(esagoni, pos, sup, fer, raggio_sup, raggio_ferro):
    """Per ogni esagono, True se servito dalle fermate sup (entro raggio_sup) o fer (entro
    raggio_ferro); pos: {id: (lat, lon)}."""
    gs = Griglia([pos[s] for s in sorted(sup)])
    gf = Griglia([pos[s] for s in sorted(fer)])
    return [gs.minima(lat, lon, raggio_sup) is not None or gf.minima(lat, lon, raggio_ferro) is not None
            for lat, lon, _ in esagoni]


def servito(dist, soglia, raggio_sup, raggio_ferro):
    ds, df = dist[soglia]
    return (ds is not None and ds <= raggio_sup) or (df is not None and df <= raggio_ferro)


# ---------- classifica ----------

def _chiave_quota(a):
    return Fraction(a["serviti"], a["abitanti"])


def classifica(aree_righe, n_varianti=1):
    """aree_righe: [{"codice", "nome", "tipo", "municipio", "abitanti", "serviti", "stato",
    "treni_senza_orari", "ferro_sotto_soglia", "varianti"}] (gli ultimi quattro facoltativi;
    "varianti": in quante varianti della sensibilita' l'area sta fra le dieci meno servite).
    Ammesse: tipo in TIPI_CLASSIFICA e almeno ABITANTI_MIN abitanti. Le dieci meno servite si
    scelgono fra le ammesse "misurata" (quota crescente, a parita' piu' non serviti, poi il
    codice); restano in meno_servite quelle con almeno STABILITA_MIN varianti, le altre vanno in
    al_limite (con un'unica variante, cioe' senza sensibilita', vanno tutte in meno_servite).
    Le righe delle aree fuori dal confronto non hanno ne' quota ne' serviti."""
    ammesse = [a for a in aree_righe if a["tipo"] in TIPI_CLASSIFICA and a["abitanti"] >= ABITANTI_MIN]

    def ordine(a):
        return (_chiave_quota(a), -(a["abitanti"] - a["serviti"]), a["codice"])
    misurate = [a for a in ammesse if a.get("stato", MISURATA) == MISURATA]
    dieci = sorted(misurate, key=ordine)[:N_CLASSIFICA]
    minimo = STABILITA_MIN if n_varianti > 1 else 1
    non_misurate = sorted((a for a in ammesse if a.get("stato") == NON_MISURATA),
                          key=lambda a: (-a["abitanti"], a["codice"]))

    def riga(a):
        return {"codice": a["codice"], "nome": a["nome"], "municipio": a["municipio"],
                "abitanti": centinaio(a["abitanti"]), "serviti": centinaio(a["serviti"]),
                "non_serviti": centinaio(a["abitanti"] - a["serviti"]),
                "quota": quota(a["serviti"], a["abitanti"]),
                "varianti": a.get("varianti", 1), "ferro_sotto_soglia": a.get("ferro_sotto_soglia", [])}

    def riga_non_misurata(a):
        return {"codice": a["codice"], "nome": a["nome"], "municipio": a["municipio"],
                "abitanti": centinaio(a["abitanti"]), "treni_senza_orari": a.get("treni_senza_orari", [])}

    def visibile(a):
        return quota(a["serviti"], a["abitanti"]) if a.get("stato", MISURATA) == MISURATA else None
    return {"conteggi": {"ammesse": len(ammesse), "misurate": len(misurate),
                         "non_misurate": sum(1 for a in ammesse if a.get("stato") == NON_MISURATA),
                         "dati_in_dubbio": sum(1 for a in ammesse if a.get("stato") == DATI_IN_DUBBIO),
                         "tutte_servite": sum(1 for a in misurate if a["serviti"] == a["abitanti"]),
                         "oltre_90": sum(1 for a in misurate if _chiave_quota(a) > Fraction(9, 10))},
            "meno_servite": [riga(a) for a in dieci if a.get("varianti", 1) >= minimo],
            "al_limite": [riga(a) for a in dieci if a.get("varianti", 1) < minimo],
            "non_misurate": [riga_non_misurata(a) for a in non_misurate],
            "ammesse": [[a["codice"], visibile(a), a.get("stato", MISURATA)]
                        for a in sorted(ammesse, key=lambda a: a["codice"])]}


def dieci_meno_servite(righe, serviti):
    """Codici delle dieci meno servite fra le ammesse "misurata" con i serviti dati
    ({codice: serviti}), stesso ordine di classifica()."""
    ammesse = [a for a in righe if a["tipo"] in TIPI_CLASSIFICA and a["abitanti"] >= ABITANTI_MIN
               and a.get("stato", MISURATA) == MISURATA]
    ordine = sorted(ammesse, key=lambda a: (Fraction(serviti[a["codice"]], a["abitanti"]),
                                            -(a["abitanti"] - serviti[a["codice"]]), a["codice"]))
    return [a["codice"] for a in ordine[:N_CLASSIFICA]]


# ---------- calcolo ----------

def calcola(manifest, linee, fermate, ferrovie, file_linea, copertura, quartieri,
            raggio_sup=RAGGIO_SUPERFICIE_M, raggio_ferro=RAGGIO_FERRO_M, soglia=PASSAGGI_MIN,
            fascia=FASCIA, log=print, giudizi=None):
    """Tutto il calcolo in memoria. giudizi: il contenuto di classifica-giudizi.json (o None).
    Ritorna (indice, interno): interno serve alle verifiche."""
    controlla_versioni(manifest, linee, fermate)
    avvisi = []
    ore = fascia[1] - fascia[0]
    nl = len(linee["l"])
    tipi = []
    for l in linee["l"]:
        if l["t"] not in tipi:
            tipi.append(l["t"])
    for t in tipi:
        if t not in TIPI_ATTESI:
            avvisi.append(f"tipo di linea nuovo {t!r}: trattato come superficie (raggio {raggio_sup} m)")

    # tipi di ogni fermata, dalle sue linee
    tipi_fermata = {}
    for f in fermate["f"]:
        for i in f[4]:
            if not (0 <= i < nl):
                raise Errore(f"fermata {f[0]}: indice di linea {i} fuori da linee.json")
        tipi_fermata[f[0]] = {linee["l"][i]["t"] for i in f[4]}

    # aree
    aree = Aree(quartieri)
    area_fermata = {}
    for f in sorted(fermate["f"], key=lambda f: f[0]):
        area_fermata[f[0]] = aree.assegna(f[2] / 1e5, f[3] / 1e5)
    fermate_vicine = aree.vicine

    # passaggi e corse
    passaggi, corse, av, linea_verso, dettaglio = conta_dai_file(manifest, linee, fermate, file_linea,
                                                                 area_fermata, fascia)
    avvisi += av
    msg = verifica_passaggi(manifest, fermate, passaggi, fascia)
    if msg:
        avvisi.append(msg)

    # esagoni
    esagoni, passo = punti_esagoni(copertura)
    area_esagono = assegna_aree(copertura["celle"], copertura["esagono"],
                                [f["geometry"] for f in quartieri["features"]], passo)
    soglie = sorted(set(SENSIBILITA_PASSAGGI) | {soglia})
    raggi = sorted(set(SENSIBILITA_RAGGI) | {raggio_sup})
    dist, n_frequenti = distanze_esagoni(esagoni, fermate, passaggi, ore, soglie, max(raggi), raggio_ferro)
    # la stessa misura contando le stazioni coi due versi sommati (regola letterale), per confronto
    dist_due, _ = distanze_esagoni(esagoni, fermate, passaggi, ore, [soglia], raggio_sup, raggio_ferro,
                                   per_verso=not STAZIONI_PER_VERSO)
    serv_alt = sum(e[2] for e, d in zip(esagoni, dist_due) if servito(d, soglia, raggio_sup, raggio_ferro))

    na = len(quartieri["features"])
    ab = [0] * na
    serv = [0] * na
    tot_ab = tot_serv = senza_area = 0
    via_sup = via_fer = solo_fer = 0
    for (lat, lon, abit), d, k in zip(esagoni, dist, area_esagono):
        s = servito(d, soglia, raggio_sup, raggio_ferro)
        tot_ab += abit
        if s:
            tot_serv += abit
        ds, df = d[soglia]
        sup_ok = ds is not None and ds <= raggio_sup
        fer_ok = df is not None and df <= raggio_ferro
        via_sup += abit if sup_ok else 0
        via_fer += abit if fer_ok else 0
        solo_fer += abit if (fer_ok and not sup_ok) else 0
        if k is None:
            senza_area += abit
        else:
            ab[k] += abit
            if s:
                serv[k] += abit

    # tipi su ferro presenti e loro stazioni (fermate raggruppate), per i conteggi sopra soglia
    tipi_ferro_presenti = [t for t in tipi if t in TIPI_FERRO]
    gruppi_ferro = {t: gruppi_stazioni(fermate, tipi_fermata, t, solo_distanza=True) for t in tipi_ferro_presenti}

    def stazioni_sopra(s_min):
        out = {}
        for t in tipi_ferro_presenti:
            _, fer_t = frequenti_dettaglio(dettaglio, ore, s_min, solo=t)
            out[t] = sum(1 for g in gruppi_ferro[t] if any(sid in fer_t for sid in g))
        return out

    # varianti della sensibilita': quota di Roma, la stessa con le stazioni sempre alla soglia
    # base, stazioni sopra soglia per tipo, e i serviti per area (per la stabilita' della lista)
    sensibilita = []
    serviti_varianti = []
    for r in SENSIBILITA_RAGGI:
        for s in SENSIBILITA_PASSAGGI:
            n = n_base = 0
            per_area = [0] * len(quartieri["features"])
            for e, d, k in zip(esagoni, dist, area_esagono):
                if servito(d, s, r, raggio_ferro):
                    n += e[2]
                    if k is not None:
                        per_area[k] += e[2]
                ds, df_base = d[s][0], d[soglia][1]
                if (ds is not None and ds <= r) or (df_base is not None and df_base <= raggio_ferro):
                    n_base += e[2]
            sensibilita.append({"raggio_superficie_m": r, "passaggi_min": s, "quota": quota(n, tot_ab),
                                "quota_stazioni_base": quota(n_base, tot_ab),
                                "stazioni_sopra_soglia": stazioni_sopra(s)})
            serviti_varianti.append(per_area)

    # fermate, linee, stazioni per area
    fermate_area = [Counter() for _ in range(na)]
    totale_area = [0] * na
    frequenti_area = [0] * na
    linee_area = [defaultdict(set) for _ in range(na)]
    linee_ferme_area = [set() for _ in range(na)]    # linee senza corse nel giorno misurato
    senza_area_f = 0
    for f in fermate["f"]:
        k = area_fermata[f[0]]
        if k is None:
            senza_area_f += 1
            continue
        totale_area[k] += 1
        for t in tipi_fermata[f[0]]:
            fermate_area[k][t] += 1
        if any(frequente(passaggi.get(f[0], Counter()), ore, soglia)):
            frequenti_area[k] += 1
        for i in f[4]:
            if linee["l"][i].get("k", {}).get(manifest["frequenze"]["giorno"], 0) > 0:
                linee_area[k][linee["l"][i]["t"]].add(i)
            else:
                linee_ferme_area[k].add(i)
    tot_frequenti = sum(1 for f in fermate["f"] if any(frequente(passaggi.get(f[0], Counter()), ore, soglia)))

    stazioni = {}
    stazioni_senza = {}
    stazioni_totali = {}
    for t in ("metro", "tram"):
        stazioni[t], stazioni_senza[t], stazioni_totali[t] = stazioni_per_area(
            fermate, tipi_fermata, area_fermata, t, solo_distanza=t in TIPI_FERRO)
    treni = defaultdict(list)
    treni_attivi = treni_senza = 0
    for s in sorted((ferrovie or {}).get("stazioni", []), key=lambda s: s["id"]):
        if s.get("stato") != "attiva":
            continue
        treni_attivi += 1
        k = aree.assegna(s["lat"], s["lon"])
        if k is None:
            treni_senza += 1
        else:
            treni[k].append(s["nome"])
    stazioni["treno"] = treni

    # stazioni attive di linee senza orari (FL, Leonardo Express): le aree che le hanno dentro o
    # entro area_vicina_m. Una linea di ferrovie.json ha orari se il suo id, o il suo orari_da,
    # e' fra le linee di linee.json.
    ids_linee = {l["id"] for l in linee["l"]}
    fer_linee = {l["id"]: l for l in (ferrovie or {}).get("linee", [])}

    def senza_orari(lid):
        fl = fer_linee.get(lid)
        return (fl is not None and fl.get("stato") == "attiva" and lid not in ids_linee
                and (fl.get("orari_da") or "") not in ids_linee)
    # Per ogni stazione attiva di una linea senza orari: i residenti di ogni area entro
    # raggio_ferro dal punto di misura. Per area: quanti residenti stanno entro raggio_ferro da
    # almeno una di queste stazioni (senza contarli due volte).
    per_lat = sorted(range(len(esagoni)), key=lambda j: esagoni[j][0])
    lat_esagoni = [esagoni[j][0] for j in per_lat]
    dl = raggio_ferro / 110540 + 1e-6

    def esagoni_entro(lat, lon):
        for jj in range(bisect_left(lat_esagoni, lat - dl), bisect_right(lat_esagoni, lat + dl)):
            j = per_lat[jj]
            if metri(esagoni[j][0], esagoni[j][1], lat, lon) <= raggio_ferro:
                yield j
    stazioni_fl = defaultdict(list)     # area -> [{"stazione", "linee", "residenti"}]
    vicini_fl = set()                   # esagoni entro raggio_ferro da una stazione senza orari
    for st in sorted((ferrovie or {}).get("stazioni", []), key=lambda x: (x["nome"], x["id"])):
        if st.get("stato") != "attiva":
            continue
        sigle = [fer_linee[lid].get("sigla", lid) for lid in st.get("linee", []) if senza_orari(lid)]
        if not sigle:
            continue
        residenti = Counter()
        for j in esagoni_entro(st["lat"], st["lon"]):
            vicini_fl.add(j)
            if area_esagono[j] is not None:
                residenti[area_esagono[j]] += esagoni[j][2]
        for k, r in residenti.items():
            stazioni_fl[k].append({"stazione": st["nome"], "linee": sigle, "residenti": r})
    residenti_fl = [0] * na
    for j in vicini_fl:
        if area_esagono[j] is not None:
            residenti_fl[area_esagono[j]] += esagoni[j][2]
    treni_senza_orari = {}
    for k, v in stazioni_fl.items():
        if ab[k] and residenti_fl[k] >= QUOTA_RESIDENTI_TRENO * ab[k]:
            treni_senza_orari[k] = sorted(v, key=lambda x: (-x["residenti"], x["stazione"]))

    # stazioni con orari ma sotto la soglia, per area: linea e ogni quanti minuti passa nel
    # verso piu' servito
    nome_fermata = {f[0]: f[1] for f in fermate["f"]}
    tipo_linea = {l["id"]: l["t"] for l in linee["l"]}
    sigla_da = {}
    for fl in fer_linee.values():
        sigla_da[fl["id"]] = fl.get("sigla", fl["id"])
        if fl.get("orari_da"):
            sigla_da[fl["orari_da"]] = fl.get("sigla", fl["id"])

    def nome_linea(lid):
        if lid in sigla_da:
            return sigla_da[lid]
        if tipo_linea.get(lid) == "metro" and lid.startswith("ME") and len(lid) > 2:
            return "Metro " + lid[2:]
        return lid
    # Una stazione sotto soglia vale per un'area se sta entro raggio_ferro dal punto di misura di
    # almeno un suo esagono abitato; per ogni linea si tiene la stazione che ne raggiunge di piu'
    # (residenti dell'area entro raggio_ferro), a parita' quella con meno minuti, poi il nome.
    pos_fermata = {f[0]: (f[2] / 1e5, f[3] / 1e5) for f in fermate["f"]}
    candidati = defaultdict(dict)    # area -> linea -> (residenti, ogni_min, nome stazione)
    for sid in sorted(linea_verso):
        if frequente(passaggi[sid], ore, soglia)[1]:
            continue
        slat, slon = pos_fermata[sid]
        residenti = Counter()
        for jj in range(bisect_left(lat_esagoni, slat - dl), bisect_right(lat_esagoni, slat + dl)):
            j = per_lat[jj]
            k = area_esagono[j]
            if k is not None and metri(esagoni[j][0], esagoni[j][1], slat, slon) <= raggio_ferro:
                residenti[k] += esagoni[j][2]
        per_linea = defaultdict(int)
        for (lid, _), n in linea_verso[sid].items():
            per_linea[lid] = max(per_linea[lid], n)
        for k, r in residenti.items():
            for lid, n in per_linea.items():
                ogni = int(math.floor(60 * ore / n + 0.5))
                nuovo = (r, ogni, nome_fermata[sid])
                vecchio = candidati[k].get(lid)
                if vecchio is None or (-nuovo[0], nuovo[1], nuovo[2]) < (-vecchio[0], vecchio[1], vecchio[2]):
                    candidati[k][lid] = nuovo
    sotto = {}
    for k, v in candidati.items():
        voci_k = [{"linea": lid, "nome": nome_linea(lid), "ogni_min": c[1], "stazione": c[2], "residenti": c[0]}
                  for lid, c in sorted(v.items(), key=lambda x: (-x[1][0], x[0]))
                  if c[0] >= QUOTA_RESIDENTI_TRENO * ab[k]]
        if voci_k:
            sotto[k] = voci_k

    dubbi = {c for c, motivo in ((giudizi or {}).get("escluse", {})).items() if motivo == MOTIVO_DATI_IN_DUBBIO}
    if ferrovie is None:
        avvisi.append("ferrovie.json assente: nessuna stazione dei treni")
    if senza_area_f:
        avvisi.append(f"{senza_area_f} fermate fuori da tutte le aree (contano per gli esagoni vicini)")
    if treni_senza:
        avvisi.append(f"{treni_senza} stazioni dei treni attive fuori da tutte le aree")

    # esagoni il cui punto cade in piu' di un'area: contano nella prima (assegna_aree)
    anelli_aree = [_anelli(f["geometry"]) for f in quartieri["features"]]
    bbox_aree = [(min(p[0] for a in an for p in a), min(p[1] for a in an for p in a),
                  max(p[0] for a in an for p in a), max(p[1] for a in an for p in a)) for an in anelli_aree]
    doppi = doppi_ab = 0
    for (lat, lon, abit), k in zip(esagoni, area_esagono):
        if k is None:
            continue
        if any(bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3] and _dentro(lon, lat, an)
               for kk, (bb, an) in enumerate(zip(bbox_aree, anelli_aree)) if kk != k):
            doppi += 1
            doppi_ab += abit
    if doppi:
        avvisi.append(f"{doppi} esagoni ({doppi_ab} abitanti) cadono in piu' di un'area (poligoni "
                      f"sovrapposti): contano nella prima del GeoJSON")
    codici_aree = {f["properties"]["codice"] for f in quartieri["features"]}
    for c in sorted(dubbi - codici_aree):
        avvisi.append(f"classifica-giudizi.json: area {c} sconosciuta")
    ordine_tipi = {t: i for i, t in enumerate(tipi)}

    def per_tipo(c):
        return {t: c[t] for t in sorted(c, key=lambda t: (ordine_tipi.get(t, 99), t)) if c[t]}

    voci = {}
    righe = []
    for k, f in enumerate(quartieri["features"]):
        p = f["properties"]
        c = corse.get(k, Counter())
        voci[p["codice"]] = {
            "abitanti": ab[k], "serviti": serv[k], "quota": quota(serv[k], ab[k]),
            "fermate": per_tipo(fermate_area[k]), "fermate_totale": totale_area[k],
            "fermate_frequenti": frequenti_area[k],
            "linee": per_tipo(Counter({t: len(v) for t, v in linee_area[k].items()})),
            "linee_senza_corse": len(linee_ferme_area[k]),
            "corse_ora": per_ora(sum(c.values()), ore),
            "corse_ora_tipo": {t: per_ora(n, ore) for t, n in per_tipo(c).items()},
            "stazioni": {t: len(stazioni[t].get(k, [])) for t in ("metro", "tram", "treno")},
            "nomi_stazioni": {t: sorted(stazioni[t][k]) for t in ("metro", "treno") if stazioni[t].get(k)},
        }
        if p["codice"] in dubbi:
            stato = DATI_IN_DUBBIO
        elif k in treni_senza_orari and serv[k] < SOGLIA_NON_MISURATA * ab[k]:
            stato = NON_MISURATA
        else:
            stato = MISURATA
        voce = voci[p["codice"]]
        if not voce["linee_senza_corse"]:
            del voce["linee_senza_corse"]
        voce["stato"] = stato
        if stato != MISURATA:              # fuori dal confronto: nessun numero da cui ricavarla
            voce["serviti"] = None
            voce["quota"] = None
        if k in treni_senza_orari:
            voce["treni_senza_orari"] = treni_senza_orari[k]
            voce["residenti_treni_senza_orari"] = residenti_fl[k]
        fss = sotto.get(k, [])
        if fss:
            voce["ferro_sotto_soglia"] = fss
        righe.append({"codice": p["codice"], "nome": nome_leggibile(p["denominazione"]), "tipo": p["tipo"],
                      "municipio": p["municipio"], "abitanti": ab[k], "serviti": serv[k], "stato": stato,
                      "treni_senza_orari": voce.get("treni_senza_orari", []),
                      "residenti_treni_senza_orari": residenti_fl[k],
                      "ferro_sotto_soglia": fss})

    # stabilita' della lista: in quante delle varianti della sensibilita' ogni area sta fra le
    # dieci meno servite (gli stati restano quelli della variante base)
    fra_le_dieci = Counter()
    for per_area in serviti_varianti:
        for c in dieci_meno_servite(righe, {r["codice"]: per_area[k] for k, r in enumerate(righe)}):
            fra_le_dieci[c] += 1
    for r in righe:
        r["varianti"] = fra_le_dieci[r["codice"]]
        if fra_le_dieci[r["codice"]]:
            voci[r["codice"]]["varianti_meno_servite"] = fra_le_dieci[r["codice"]]

    # per tipo di mezzo: quante fermate (superficie) o stazioni (ferro) passano la soglia da
    # sole, e quanti residenti perderebbero il servizio senza quel tipo
    sup_base, fer_base = frequenti_dettaglio(dettaglio, ore, soglia)
    controllo = {sid for sid in passaggi if frequente(passaggi[sid], ore, soglia)[0]}, \
        {sid for sid in passaggi if frequente(passaggi[sid], ore, soglia)[1]}
    if (sup_base, fer_base) != controllo:
        raise Errore("fermate frequenti dal dettaglio per tipo diverse da quelle dei passaggi")
    serviti_base = [servito(d, soglia, raggio_sup, raggio_ferro) for d in dist]
    per_tipo_roma = {}
    stazioni_base = stazioni_sopra(soglia)
    for t in tipi:
        sup_t, fer_t = frequenti_dettaglio(dettaglio, ore, soglia, escludi=t)
        senza_t = serviti_da(esagoni, pos_fermata, sup_t, fer_t, raggio_sup, raggio_ferro)
        in_piu = sum(e[2] for e, a, b in zip(esagoni, serviti_base, senza_t) if a and not b)
        if t in TIPI_FERRO:
            per_tipo_roma[t] = {"stazioni_sopra_soglia": stazioni_base[t], "residenti_in_piu": in_piu}
        else:
            solo_sup, _ = frequenti_dettaglio(dettaglio, ore, soglia, solo=t)
            per_tipo_roma[t] = {"fermate_sopra_soglia": len(solo_sup), "residenti_in_piu": in_piu}

    fr = manifest["frequenze"]
    giorno = fr["giorno"]
    feed = {fo: {"fonte": d.get("fonte", ""), "licenza": d.get("licenza", ""), "data": d.get("data", ""),
                 "stato": d.get("date", {}).get(giorno, "assente")}
            for fo, d in manifest["feed"].items()}
    fonte_fer = (ferrovie or {}).get("fonte", "")
    if ferrovie and ferrovie.get("estratto") and ferrovie["estratto"] not in fonte_fer:
        fonte_fer += f" (estratto del {ferrovie['estratto']})"
    fonti = {"abitanti": copertura.get("attribuzione", ""), "ferrovie": fonte_fer,
             "aree": "Roma Capitale, delibera 150/2026 (quartieri-2026.simplified.geojson)"}
    indice = {
        "v": VERSIONE, "rif": manifest["rif"], "gen": manifest.get("gen", ""),
        "generato": manifest.get("generato", ""),
        "giorno": giorno, "ripiego": bool(fr.get("ripiego", False)), "feed": feed, "fonti": fonti,
        "parametri": {"raggio_superficie_m": raggio_sup, "raggio_ferro_m": raggio_ferro,
                      "passaggi_min": soglia, "fascia": list(fascia), "tipi_ferro": list(TIPI_FERRO),
                      "stazioni_per_verso": STAZIONI_PER_VERSO,
                      "quota_residenti_treno": QUOTA_RESIDENTI_TRENO,
                      "soglia_non_misurata": SOGLIA_NON_MISURATA, "stabilita_min": STABILITA_MIN,
                      "varianti": len(SENSIBILITA_RAGGI) * len(SENSIBILITA_PASSAGGI),
                      "tipi_classifica": list(TIPI_CLASSIFICA), "abitanti_min_classifica": ABITANTI_MIN,
                      "area_vicina_m": AREA_VICINA_M, "stessa_stazione_m": STESSA_STAZIONE_M},
        "definizione": DEFINIZIONE.format(rs=raggio_sup, rf=raggio_ferro, p=soglia, a=fascia[0], b=fascia[1]),
        "tipi": tipi,
        "roma": {"abitanti": tot_ab, "serviti": tot_serv, "quota": quota(tot_serv, tot_ab),
                 "abitanti_senza_area": senza_area,
                 "quota_stazioni_altra_regola": quota(serv_alt, tot_ab),
                 "per_via": {"superficie": quota(via_sup, tot_ab), "ferro": quota(via_fer, tot_ab),
                             "solo_ferro": quota(solo_fer, tot_ab)},
                 "fermate": len(fermate["f"]), "fermate_frequenti": tot_frequenti,
                 "fermate_senza_area": senza_area_f,
                 "stazioni_treno_attive": treni_attivi, "stazioni_treno_senza_area": treni_senza,
                 "per_tipo": per_tipo_roma},
        "sensibilita": sensibilita,
        "aree": voci,
        "classifica": classifica(righe, n_varianti=len(serviti_varianti)),
        "avvisi_pagina": {"feed_non_ok": sorted([{"feed": fo, "stato": d["stato"]} for fo, d in feed.items()
                                                 if d["stato"] != "ok"] +
                                                [{"feed": fo, "stato": "saltato"} for fo in manifest.get("saltati", {})
                                                 if fo not in feed], key=lambda x: x["feed"]),
                          "abitanti_fuori_aree": senza_area},
        "avvisi": avvisi,
    }
    interno = {"esagoni": esagoni, "area_esagono": area_esagono, "area_fermata": area_fermata,
               "passaggi": passaggi, "righe": righe, "copertura_abitanti": copertura.get("riepilogo", {}).get("abitanti"),
               "fermate_vicine": fermate_vicine, "n_frequenti": n_frequenti, "stazioni": stazioni,
               "stazioni_senza": stazioni_senza, "stazioni_totali": stazioni_totali, "fascia": fascia,
               "soglia": soglia, "raggio_sup": raggio_sup, "raggio_ferro": raggio_ferro}
    return indice, interno


# ---------- verifiche ----------

def verifica_coerenza(indice, interno, fermate):
    """Verifiche 4-7."""
    aree = indice["aree"]
    roma = indice["roma"]
    # 4. fermate e stazioni in una sola area o in nessuna
    if sum(a["fermate_totale"] for a in aree.values()) + roma["fermate_senza_area"] != len(fermate["f"]):
        raise Errore("fermate per area + senza area diverso dal totale")
    if sum(a["stazioni"]["treno"] for a in aree.values()) + roma["stazioni_treno_senza_area"] != roma["stazioni_treno_attive"]:
        raise Errore("stazioni dei treni per area + senza area diverso dalle attive")
    for t in ("metro", "tram"):
        if sum(a["stazioni"][t] for a in aree.values()) + interno["stazioni_senza"][t] != interno["stazioni_totali"][t]:
            raise Errore(f"stazioni {t} per area + senza area diverso dal totale")
    # 5. abitanti
    assegnati = sum(e[2] for e, k in zip(interno["esagoni"], interno["area_esagono"]) if k is not None)
    if sum(a["abitanti"] for a in aree.values()) != assegnati:
        raise Errore("somma degli abitanti delle aree diversa dagli esagoni assegnati")
    if assegnati + roma["abitanti_senza_area"] != roma["abitanti"]:
        raise Errore("abitanti assegnati + senza area diverso dal totale")
    if interno["copertura_abitanti"] is not None and roma["abitanti"] != interno["copertura_abitanti"]:
        raise Errore("totale degli abitanti diverso dal riepilogo di copertura.json")
    # 6. serviti (dai valori interni, anche per le aree fuori dal confronto)
    for r in interno["righe"]:
        if r["serviti"] > r["abitanti"] or r["serviti"] < 0:
            raise Errore(f"area {r['codice']}: {r['serviti']} serviti su {r['abitanti']} abitanti")
    for c, a in aree.items():
        if a["quota"] is not None and not (0 <= a["quota"] <= 1):
            raise Errore(f"area {c}: quota {a['quota']}")
        # 6b. le aree fuori dal confronto non hanno numeri da cui ricavare la quota
        if a["stato"] != MISURATA and (a["quota"] is not None or a["serviti"] is not None):
            raise Errore(f"area {c} ({a['stato']}): quota o serviti scritti")
    nascoste = {c for c, a in aree.items() if a["stato"] != MISURATA}
    cl = indice["classifica"]
    for x in cl["ammesse"]:
        if x[0] in nascoste and x[1] is not None:
            raise Errore(f"area {x[0]}: quota scritta nelle ammesse")
    for r in cl["meno_servite"] + cl["al_limite"]:
        if r["codice"] in nascoste:
            raise Errore(f"area {r['codice']} fuori dal confronto nella lista")
    for r in cl["non_misurate"]:
        if any(k in r for k in ("quota", "serviti", "non_serviti")):
            raise Errore(f"area non misurata {r['codice']} con numeri di servizio")
    if roma["serviti"] > roma["abitanti"]:
        raise Errore("Roma: piu' serviti che abitanti")


def verifica_plausibile(indice):
    """Verifica 7."""
    q = indice["roma"]["quota"]
    lo, hi = QUOTA_ROMA_PLAUSIBILE
    if q is None or not (lo <= q <= hi):
        raise Errore(f"quota di Roma {q} fuori dall'intervallo plausibile {QUOTA_ROMA_PLAUSIBILE}")


# Bit della maschera dei tipi di fermate.json (FORMATO.md e prepara_gtfs.MASCHERA_TIPO): qui
# servono solo al controllo indipendente, che non legge i tipi dalle linee.
BIT_FERRO = 1 | 32       # metro, treno: una fermata con solo questi bit e' una stazione


def _orario_alla_fermata(p, riga, k):
    """Orario in minuti (con decimali) della fermata k di una corsa, calcolato da solo: il
    timepoint prima e quello dopo con bisect, i tempi sommando i delta. Scritto apposta in modo
    diverso da ricostruisci_orari, per il controllo indipendente."""
    tp = p["tp"]
    j = bisect_right(tp, k) - 1
    t0 = riga[1] + sum(riga[2:2 + j])
    if tp[j] == k or j + 1 >= len(tp):
        return t0
    t1 = t0 + riga[2 + j]
    ma, mb, mk = p["m"][tp[j]], p["m"][tp[j + 1]], p["m"][k]
    return t0 + (t1 - t0) * (mk - ma) / (mb - ma) if mb > ma else t0


def ferro_per_verso_indipendente(manifest, linee, file_linea, fascia):
    """{fermata: {direzione: passaggi nella fascia}} delle linee su ferro, ricontati con
    _orario_alla_fermata."""
    giorno = manifest["frequenze"]["giorno"]
    out = defaultdict(Counter)
    for l in linee["l"]:
        if l["t"] not in TIPI_FERRO or manifest["feed"].get(l["fo"], {}).get("date", {}).get(giorno) != "ok":
            continue
        f = file_linea(l["id"])
        if giorno not in f["bd"]:
            continue
        for riga in f["b"][f["bd"][giorno]]:
            p = f["p"][riga[0]]
            n = len(p["f"]) - (0 if p.get("ap") and p["ap"][1] == 1 else 1)
            for k in range(n):
                mn = math.floor(_orario_alla_fermata(p, riga, k) + 0.5)
                if fascia[0] * 60 <= mn < fascia[1] * 60:
                    out[p["f"][k]][p["d"]] += 1
    return out


def verifica_indipendente(indice, interno, manifest, fermate, quartieri, linee=None, file_linea=None, log=print):
    """Verifica 8: un secondo calcolo, scritto in altro modo, di Roma e di almeno
    AREE_CONTROLLO_MIN aree. Ritorna le righe del confronto."""
    fasce = [tuple(x) for x in manifest["frequenze"]["fasce"]]
    fascia, soglia = tuple(interno["fascia"]), interno["soglia"]
    rs, rf = interno["raggio_sup"], interno["raggio_ferro"]
    if fascia not in fasce:
        log("  controllo indipendente saltato: fascia non nel manifest")
        return []
    i = fasce.index(fascia)
    # fermate frequenti: superficie da fermate.json, gruppo dalla maschera; le stazioni (solo bit
    # di ferro) col conto per verso rifatto da capo, se la regola e' per verso
    ore = fascia[1] - fascia[0]
    versi = ferro_per_verso_indipendente(manifest, linee, file_linea, fascia) if (
        STAZIONI_PER_VERSO and linee is not None) else None
    sup, fer = [], []
    for f in fermate["f"]:
        punto = (f[2] / 1e5, f[3] / 1e5)
        solo_ferro = (f[5] & BIT_FERRO) and not (f[5] & ~BIT_FERRO)
        if solo_ferro and versi is not None:
            if max(versi.get(f[0], {0: 0}).values()) >= soglia * ore:
                fer.append(punto)
        elif f[6][i] >= soglia:
            (fer if solo_ferro else sup).append(punto)

    def d(a, b):
        latm = math.radians((a[0] + b[0]) / 2)
        return math.sqrt(((b[1] - a[1]) * 111320 * math.cos(latm)) ** 2 + ((b[0] - a[0]) * 110540) ** 2)

    def servito_scansione(p):
        return any(d(p, q) <= rs for q in sup) or any(d(p, q) <= rf for q in fer)

    esagoni = interno["esagoni"]
    # Roma, dalla parte delle fermate: ogni fermata frequente marca gli esagoni vicini
    ordine = sorted(range(len(esagoni)), key=lambda j: esagoni[j][0])
    lats = [esagoni[j][0] for j in ordine]
    marcati = set()
    for punti, r in ((sup, rs), (fer, rf)):
        dl = r / 110540 + 1e-6
        for q in punti:
            for jj in range(bisect_left(lats, q[0] - dl), bisect_right(lats, q[0] + dl)):
                j = ordine[jj]
                if j not in marcati and d((esagoni[j][0], esagoni[j][1]), q) <= r:
                    marcati.add(j)
    tot = sum(e[2] for e in esagoni)
    serv = sum(esagoni[j][2] for j in marcati)
    righe = [("Roma", tot, serv, indice["roma"]["abitanti"], indice["roma"]["serviti"])]
    esatti = {r["codice"]: r for r in interno["righe"]}

    # aree di controllo: le prime e le ultime cinque della classifica, poi una ogni passo
    codici = [f["properties"]["codice"] for f in quartieri["features"]]
    ammesse = sorted((x for x in indice["classifica"]["ammesse"] if x[1] is not None), key=lambda x: (-x[1], x[0]))
    scelte = [x[0] for x in ammesse[:5]]
    scelte += [r["codice"] for r in indice["classifica"]["meno_servite"][:5]]
    scelte += [r["codice"] for r in indice["classifica"]["al_limite"][:3]]
    scelte += [r["codice"] for r in indice["classifica"]["non_misurate"][:3]]
    passo = max(1, len(codici) // 12)
    scelte += codici[::passo]
    vuote = [c for c in codici if indice["aree"][c]["abitanti"] == 0][:2]
    scelte += vuote
    scelte = list(dict.fromkeys(scelte))
    # Un punto dentro piu' aree (i poligoni semplificati si sovrappongono di qualche metro) va
    # alla prima nell'ordine del GeoJSON, come in assegna_aree: qui la stessa regola, scritta con
    # punto_in_geometria e senza le strutture dello script.
    geometrie = [f["geometry"] for f in quartieri["features"]]
    riquadri = []
    for g in geometrie:
        xs = [x for pol in g["coordinates"] for an in pol for x, _ in an]
        ys = [y for pol in g["coordinates"] for an in pol for _, y in an]
        riquadri.append((min(xs), min(ys), max(xs), max(ys)))

    def contiene(k, e):
        x0, y0, x1, y1 = riquadri[k]
        return x0 <= e[1] <= x1 and y0 <= e[0] <= y1 and punto_in_geometria(e[1], e[0], geometrie[k])
    for c in scelte:
        kc = codici.index(c)
        dentro = [e for e in esagoni if contiene(kc, e) and not any(contiene(k, e) for k in range(kc))]
        ab = sum(e[2] for e in dentro)
        sv = sum(e[2] for e in dentro if servito_scansione((e[0], e[1])))
        righe.append((c, ab, sv, esatti[c]["abitanti"], esatti[c]["serviti"]))
    if len(righe) - 1 < AREE_CONTROLLO_MIN:
        raise Errore(f"controllo indipendente su {len(righe) - 1} aree, ne servono {AREE_CONTROLLO_MIN}")
    diverse = [r for r in righe if (r[1], r[2]) != (r[3], r[4])]
    log(f"Controllo indipendente: Roma e {len(righe) - 1} aree, {len(diverse)} diverse")
    if diverse:
        raise Errore(f"controllo indipendente diverso in {len(diverse)} casi (codice, abitanti e serviti "
                     f"del controllo, poi dello script): {diverse[:5]}")
    return righe


# ---------- completezza dei dati ----------

def controlla_completezza(manifest, linee):
    """Verifica 0, prima di tutto: i dati bastano a un indice da pubblicare? Ritorna i motivi per
    cui no ([] se si'). Nel giorno misurato: ogni feed del manifest e' "ok"; nessun feed chiesto
    e' stato saltato (manifest.saltati); ogni gestore ha dati (manifest.feed[fo].gestori: l'ultima
    data con corse di una sua linea, non prima del giorno); le linee col giorno in "nd" (dati
    assenti o incerti) non sono piu' di MAX_LINEE_SENZA_DATI del totale. Un feed che non e' nel
    manifest e non e' fra i saltati non e' stato chiesto: non e' un motivo (l'indice dice su
    quali feed e' calcolato)."""
    giorno = manifest["frequenze"]["giorno"]
    motivi = []
    for fo, d in sorted(manifest.get("feed", {}).items()):
        stato = d.get("date", {}).get(giorno, "assente")
        if stato != "ok":
            motivi.append(f"il feed {fo} e' {stato!r} nel giorno misurato {giorno}")
        for g, ultima in sorted((d.get("gestori") or {}).items()):
            if ultima < giorno:
                motivi.append(f"il gestore {g} ({fo}) ha dati solo fino al {ultima}, prima del giorno misurato {giorno}")
    for fo, info in sorted((manifest.get("saltati") or {}).items()):
        motivo = info.get("motivo", "") if isinstance(info, dict) else str(info)
        motivi.append(f"il feed {fo} e' stato saltato ({motivo})")
    senza = Counter(l["nd"][giorno] for l in linee["l"] if giorno in (l.get("nd") or {}))
    # una notte incerta sul giorno misurato che arriva oltre l'inizio della fascia toglie passaggi
    # alla fascia (i file non li contengono): conta come una linea senza dati
    for l in linee["l"]:
        ni = (l.get("ni") or {}).get(giorno)
        if ni and giorno not in (l.get("nd") or {}) and ni[0] > FASCIA[0] * 60:
            senza["notte incerta oltre le %d" % FASCIA[0]] += 1
    n = sum(senza.values())
    if linee["l"] and n > MAX_LINEE_SENZA_DATI * len(linee["l"]):
        dettaglio = ", ".join(f"{v} {k}" for k, v in sorted(senza.items()))
        motivi.append(f"{n} linee su {len(linee['l'])} senza dati nel giorno misurato {giorno} ({dettaglio}), "
                      f"oltre il {100 * MAX_LINEE_SENZA_DATI:g}%")
    return motivi


# ---------- ingresso ----------

def json_compatto(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def prepara(tpl=None, out=None, copertura_path=None, quartieri_path=None, log=print, giudizi_path=None,
            parziale=False):
    """Legge i dati dei trasporti da tpl (default data/tpl/) e scrive indice.json li' (o in out).
    Copertura e confini delle aree vengono sempre dal repo, salvo copertura_path e quartieri_path.
    Con dati incompleti (controlla_completezza) solleva DatiIncompleti e non scrive niente; con
    parziale=True calcola lo stesso e scrive FILE_PARZIALE (o out, ma mai un indice.json) con
    "v": "3-parziale" e i motivi: un file che il build non legge e non accetterebbe."""
    tpl = Path(tpl if tpl is not None else TPL)
    copertura_path = copertura_path if copertura_path is not None else COPERTURA
    quartieri_path = quartieri_path if quartieri_path is not None else QUARTIERI
    giudizi_path = Path(giudizi_path if giudizi_path is not None else GIUDIZI)
    out = Path(out) if out else tpl / (FILE_PARZIALE if parziale else "indice.json")
    if parziale and out.name == "indice.json":
        raise Errore("con --parziale il file non puo' chiamarsi indice.json")
    manifest, linee, fermate, ferrovie, file_linea = leggi_tpl(tpl)
    controlla_versioni(manifest, linee, fermate)
    motivi = controlla_completezza(manifest, linee)
    if motivi and not parziale:
        raise DatiIncompleti("dati incompleti, indice non scritto: " + "; ".join(motivi))
    copertura = leggi_json(copertura_path)
    quartieri = leggi_json(quartieri_path)
    giudizi = leggi_json(giudizi_path) if giudizi_path.exists() else None
    indice, interno = calcola(manifest, linee, fermate, ferrovie, file_linea, copertura, quartieri, log=log,
                              giudizi=giudizi)
    if giudizi is None:
        indice["avvisi"].append(f"{giudizi_path.name} assente: nessuna area marcata con dati in dubbio")
    if parziale:
        indice = {"v": f"{VERSIONE}-parziale", "parziale": {"motivi": motivi},
                  **{k: v for k, v in indice.items() if k != "v"}}
        log("PARZIALE: " + ("; ".join(motivi) if motivi else "nessun motivo, ma scritto come parziale"))
    verifica_coerenza(indice, interno, fermate)
    verifica_plausibile(indice)
    verifica_indipendente(indice, interno, manifest, fermate, quartieri, linee, file_linea, log=log)
    testo = json_compatto(indice) + "\n"
    peso = len(testo.encode("utf-8"))
    if peso > PESO_MAX:
        raise Errore(f"indice.json pesa {peso} byte, oltre {PESO_MAX}")
    if peso > PESO_ATTESO:
        log(f"Attenzione: indice.json pesa {peso} byte, oltre i {PESO_ATTESO} attesi")
    appoggio = out.with_name(out.name + ".nuovo")
    appoggio.write_text(testo, encoding="utf-8")
    os.replace(appoggio, out)
    stampa(indice, interno, peso, out, log)
    return indice


def stampa(indice, interno, peso, out, log=print):
    r = indice["roma"]
    log(f"Feed: {', '.join(sorted(indice['feed']))}; giorno {indice['giorno']} (rif {indice['rif']}); tipi {indice['tipi']}")
    log(f"Roma: {r['serviti']} serviti su {r['abitanti']} abitanti, quota {100 * r['quota']:.1f}% "
        f"(superficie {100 * r['per_via']['superficie']:.1f}%, ferro {100 * r['per_via']['ferro']:.1f}%, "
        f"solo ferro {100 * r['per_via']['solo_ferro']:.1f}%); senza area {r['abitanti_senza_area']} abitanti")
    log(f"Fermate {r['fermate']} (frequenti {r['fermate_frequenti']}, senza area {r['fermate_senza_area']}, "
        f"assegnate per vicinanza {interno['fermate_vicine']}); stazioni treno attive {r['stazioni_treno_attive']} "
        f"(senza area {r['stazioni_treno_senza_area']})")
    log("Sensibilita' (quota di Roma):")
    for s in indice["sensibilita"]:
        log(f"  {s['raggio_superficie_m']} m, {s['passaggi_min']}/h: {100 * s['quota']:.1f}%")
    c = indice["classifica"]
    log(f"Conteggi: {c['conteggi']}")
    log(f"Per tipo: {r['per_tipo']}")
    for nome in ("meno_servite", "al_limite"):
        log(nome + ":")
        for x in c[nome]:
            treni = "; ".join(f"{v['nome']} ogni {v['ogni_min']} min" for v in x["ferro_sotto_soglia"])
            log(f"  {x['nome']:<28} {x['municipio']:<5} {x['abitanti']:>7} {x['non_serviti']:>7} "
                f"{100 * x['quota']:6.1f}%  {x['varianti']}/9  {treni}")
    log("non_misurate:")
    for x in c["non_misurate"]:
        a = indice["aree"][x["codice"]]
        treni = "; ".join(f"{v['stazione']} ({', '.join(v['linee'])}, {v['residenti']})" for v in x["treni_senza_orari"])
        log(f"  {x['nome']:<28} {x['municipio']:<5} {x['abitanti']:>7} vicini {a['residenti_treni_senza_orari']}  {treni}")
    log(f"Avvisi: {indice['avvisi']}")
    log(f"Scritto {out} ({peso} byte)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tpl", default=None,
                    help="cartella da cui leggere manifest.json, linee.json, fermate.json, linee/ e "
                         "ferrovie.json, e dove scrivere indice.json (default data/tpl)")
    ap.add_argument("--out", default=None, help="file da scrivere (default <tpl>/indice.json)")
    ap.add_argument("--parziale", action="store_true",
                    help="calcola anche con dati incompleti, per studio: scrive <tpl>/" + FILE_PARZIALE +
                         " con v \"3-parziale\" e i motivi, mai indice.json (il build non lo usa)")
    a = ap.parse_args(argv)
    try:
        prepara(a.tpl, a.out, parziale=a.parziale)
    except DatiIncompleti as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 2
    except Errore as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
