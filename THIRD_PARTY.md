# Materiali di terzi

La licenza MIT di questo repository (`LICENSE`) copre solo il codice sorgente: gli script di build e di preparazione dei dati, il template HTML, il JavaScript e il CSS scritti per questo progetto e i test. Non copre:

- i dati in `data/` e le reti a piedi e in bici ricavate da quei dati, che vengono da terzi con le loro condizioni
- le librerie e i font in `vendor/`, che tengono le proprie licenze
- il nome "Urbe Hub" e il suo logo (`brand/urbe-hub-donor.png`, anche dentro `brand/og.png`), che non sono concessi per il riuso

Le condizioni di ciascun materiale sono qui sotto.

## Dati

| Dato | Dove | Fonte | Condizioni |
|---|---|---|---|
| Aree della deliberazione n. 150/2026 (quartieri, rioni, zone funzionali), stradario, Piano dei Servizi, servizi educativi, numeri civici | `data/` | Roma Capitale, geoportale GeoRoma (`geoportale.comune.roma.it`) | Dati aperti ai sensi dell'art. 52, comma 2, del Codice dell'amministrazione digitale (d.lgs. 82/2005), con fonte Roma Capitale. La licenza CC BY 4.0 vale solo per gli strati che la dichiarano espressamente. Per gli altri non c'è una licenza dichiarata sul geoportale |
| Spesa del municipio per abitante e progetti PNRR e Giubileo 2025 per municipio ("Il Municipio X in cifre" nel riquadro del municipio) | `data/municipi-in-cifre.json` | Roma Capitale: PEG 2026-2028, Allegato A (DGC 110/2026); Annuario statistico 2025, Tab. 1.2 (residenti al 31/12/2025); pagine progetti PNRR e Giubileo 2025 (elenco letto il 13/11/2026). Cifre calcolate da `prepara_municipi_in_cifre.py` sugli snapshot di Roma in chiaro, il sito dei conti dei municipi | Documenti pubblicati da Roma Capitale. Riuso con citazione della fonte ai sensi dell'art. 7 del d.lgs. 33/2013 e dell'art. 52, comma 2, del Codice dell'amministrazione digitale (d.lgs. 82/2005) |
| Confini dei municipi, reti dei 15 minuti a piedi e in bici, piste ciclabili, stazioni della metro, fermate del tram, stazioni dei treni e posizione di alcuni pronto soccorso | `data/municipi-roma.geojson` (admin_level=9), `data/rete/` e `data/rete-bici/` (non nel repository), `data/ciclabili/ciclabili.json`, `data/ciclabili/biciplan.json` (stato aggiornato e piste 2023-2025), `data/servizi-15-minuti.json`, `data/servizi/servizi.json` | OpenStreetMap | Open Database License (ODbL) 1.0, © OpenStreetMap contributors. Dati derivati: vanno mantenuti con la stessa licenza e la stessa attribuzione. In `biciplan.json` sono derivati da OpenStreetMap il campo `p` (le tratte del Biciplan promosse a percorribili perché OpenStreetMap le copre per oltre l'80%), le piste nuove di ogni anno dal 2023 al 2025 (`a`, con `osm` e `km_osm`) e `osm_km`. Il metodo per rifarli è in `prepara_rete_pedonale.py`, `prepara_rete_bici.py`, `prepara_biciplan.py` e `prepara_trasporti.py` |
| Biciplan: tratte con stato di avanzamento (esistente, appaltata, in realizzazione, finanziata, programmata, pianificata), stato a febbraio 2025 (dato del 27/02/2025) | `data/ciclabili/biciplan.json` | Roma Servizi per la Mobilità (RSM), strato "Biciplan" (`BICIPLAN_GEN2025_2`) | Licenza non dichiarata sullo strato. Usato con attribuzione a Roma Servizi per la Mobilità e con la data del dato; il piano non risulta ancora approvato con una delibera. Non c'è una conferma scritta sulla licenza. Il progetto non ripubblica il KML del GRAB e non è un servizio di RSM |
| Piste ciclabili con anno di realizzazione (fino al 2022), stato a gennaio 2023 | `data/ciclabili/biciplan.json` | Roma Servizi per la Mobilità, "Piste ciclabili gennaio 2023" (`Piste_ciclabili_RC___gen_2023`) | Creative Commons Attribution 4.0 (CC BY 4.0) come dichiarata nell'item dello strato, con indicazione della fonte; la pagina di RSM che lo ospita riporta CC BY 3.0 IT. Dati rielaborati: geometrie semplificate e raggruppate |
| Chilometri di rete ciclabile al 31/12, 2008-2024 | `data/ciclabili/biciplan.json` | ISTAT, "Dati ambientali nelle città" | Creative Commons Attribuzione 4.0 (CC BY 4.0) per i contenuti del sito, come da note legali di ISTAT (`istat.it/note-legali`, verificate il 08/11/2026): serve la menzione di paternità e di dire se i dati sono stati modificati. Licenza: `creativecommons.org/licenses/by/4.0/deed.it`. Numeri senza modifiche; eventuali stime sono indicate come nostre, non di ISTAT, il cui nome non suggerisce un avallo |
| Piste ciclabili in OpenStreetMap, istantanee del 1° gennaio 2023, 2024, 2025 e 2026 (le ultime tre danno i passi 2023, 2024 e 2025 della timeline, la prima è il punto di partenza del 2023) | `data/ciclabili/biciplan.json` | OpenStreetMap, estratte con Overpass (query "attic" con `[date:...]`) | Open Database License (ODbL) 1.0, © OpenStreetMap contributors. Sono le voci `a` con `osm` e `km_osm` e i campi `p` e `osm_km`. Dati derivati dalle istantanee: vanno mantenuti con la stessa licenza e la stessa attribuzione. Le istantanee grezze e le query non sono nel repository: i file attesi e la query "attic" sono descritti all'inizio di `prepara_biciplan.py` |
| Lotti del GRAB (tratta, km, stato dei cantieri) e inaugurazioni verificate delle piste | `data/ciclabili/grab_lotti.json`, `data/ciclabili/inaugurazioni.json` | Compilazione del progetto da fonti pubbliche citate nella pagina `/ciclabili` (Roma Servizi per la Mobilità, Roma Capitale, Ministero delle Infrastrutture e dei Trasporti, notizie di stampa) | Nessun dato di terzi copiato in blocco: sono fatti riassunti a mano, con la fonte di ogni lotto o inaugurazione. Le inaugurazioni compaiono sulla pagina solo con `approvato: true` |
| Anagrafe delle scuole statali e paritarie (a.s. 2026/27) | `data/scuole.json`, `data/scuole-dettagli.json`, `data/servizi/servizi.json` | Ministero dell'Istruzione e del Merito, dati aperti | Italian Open Data License 2.0 (IODL 2.0), con indicazione della fonte |
| Farmacie attive (anagrafe al 30/10/2026) | `data/servizi/servizi.json` | Ministero della Salute, dati aperti (`dati.salute.gov.it`), con posizioni dai numeri civici di Roma Capitale | Italian Open Data License 2.0 (IODL 2.0), con indicazione della fonte. Si mostrano solo tipo e indirizzo, non la ragione sociale |
| Case della Comunità | `data/servizi-15-minuti.json`, `data/servizi/servizi.json` | AGENAS | Dati pubblicati dall'ente. Nessuna licenza dichiarata: si indica la fonte |
| Pronto soccorso | `data/servizi-15-minuti.json`, `data/servizi/servizi.json` | Regione Lazio, con posizioni da OpenStreetMap (ODbL) | Dati pubblicati dall'ente. Nessuna licenza dichiarata per la parte regionale: si indica la fonte |
| Abitanti per esagono nella copertura dei 15 minuti | `data/copertura/copertura.json` | GHS-POP R2023A, epoca 2025, Commissione europea, Joint Research Centre (GHSL) | Creative Commons Attribution 4.0 (CC BY 4.0), con indicazione della fonte. I tempi a piedi dello stesso file sono calcolati sulla rete pedonale OpenStreetMap: per quella parte vale l'ODbL come sopra |
| Pratiche per antenne di telefonia mobile dei Municipi II e V (elenchi di installazioni, modifiche, adeguamenti e dismissioni di stazioni radio base) e numeri civici per la ricerca degli indirizzi | `data/antenne/antenne.json`, `data/antenne/civici.json`, `fonti-antenne/` | Pratiche pubblicate dai Municipi II e V di Roma Capitale sul sito di Roma Capitale; numeri civici: Roma Capitale, geoportale GeoRoma | Dati pubblicati dagli enti. Nessuna licenza dichiarata: si indica la fonte. I numeri civici seguono le condizioni di GeoRoma indicate sopra. Pagina in beta, non un censimento degli impianti attivi |
| Mappa di base della 2D | caricata dal browser | OpenStreetMap, `tile.openstreetmap.org` | © OpenStreetMap contributors (ODbL), con la policy d'uso delle tile di OpenStreetMap Foundation |
| Mappa di base della 3D: tessere vettoriali e icone | caricate dal browser | OpenFreeMap, `tiles.openfreemap.org` (schema OpenMapTiles, dati OpenStreetMap) | Dati © OpenStreetMap contributors (ODbL); © OpenMapTiles; servizio gratuito senza chiave di OpenFreeMap. Icone Maki dello sprite di OpenFreeMap: CC0 1.0 |

## Librerie e font

| Componente | Dove | Licenza |
|---|---|---|
| Leaflet | `vendor/leaflet.js`, `vendor/leaflet.css`, licenza in `vendor/leaflet/LICENSE` | BSD 2-Clause |
| MapLibre GL JS 4.7.1 | `vendor/maplibre-gl/`, licenza in `vendor/maplibre-gl/LICENSE.txt` | BSD 3-Clause |
| Stile "Liberty" di OpenFreeMap (fork di OSM Liberty e OSM Bright), adattato dal build per la 3D | `vendor/openfreemap/liberty.json`, note in `vendor/openfreemap/LICENSE.md` | Codice BSD 3-Clause, disegno CC BY 4.0; stili OpenFreeMap MIT |
| Glifi Montserrat Medium e Bold per le etichette della 3D | `vendor/glifi/`, come sono fatti in `vendor/glifi/LEGGIMI.md` | SIL Open Font License 1.1 (dal font in `vendor/fonts/`) |
| Montserrat | `vendor/fonts/montserrat-latin.woff2`, licenza in `vendor/fonts/OFL.txt` | SIL Open Font License 1.1 |
| Umami (script delle statistiche) | non nel repository: caricato dal browser da `statistiche.romaquartieri.it`, server di Urbe Hub, solo se il build ha l'ID del sito (vedi README, "Statistiche") | MIT |

## Marchi

Il nome e il logo di Urbe Hub (`brand/urbe-hub-donor.png`, e dentro l'immagine per i social `brand/og.png`) sono esclusi dalla licenza MIT. Si possono usare per citare il progetto, non per altri scopi senza permesso.

Il progetto non usa il marchio, lo stemma o il logo di Roma Capitale e non è un servizio di Roma Capitale.
