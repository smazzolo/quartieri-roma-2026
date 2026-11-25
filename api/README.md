# Ponte dei mezzi dal vivo (`/api/vivo`)

Funzione Vercel (Node 20+, zero dipendenze) che legge i tre feed GTFS-RT di Roma Servizi per la
Mobilità e li restituisce in JSON alla lente Trasporti, dallo stesso dominio del sito
(`connect-src 'self'`). Sorgente: `api/vivo.js`; `build.py` la copia in `dist/api/vivo.js`
(solo quel file: test, fixture e server locale restano fuori dal bundle).

Fonte: `romamobilita.it/wp-content/uploads/shared/rome_rtgtfs_{vehicle_positions,trip_updates,service_alerts}_feed.pb`,
rifatti ogni ~30 s, senza chiave. L'indirizzo storico `sites/default/files/` oggi risponde con un 301
verso questo: il ponte va diretto (un giro in meno a ogni rinnovo) e torna allo storico solo se il
diretto dà 404.
Metro, treni e Cotral non sono tracciati.

## Contratto

Sempre `GET /api/vivo?v=...`. La lente aggiunge `&g=<agg diviso 10, intero>` a ogni richiesta: senza, il browser terrebbe la stessa copia per decine di secondi (`max-age` più `stale-while-revalidate`); con lo stesso `g` per tutti, la copia della CDN resta comune. Il ponte ignora i parametri che non conosce. In ogni risposta buona: `t` = timestamp dell'header del feed
(epoch s), `agg` = ora del server quando ha fatto la risposta (epoch s). Se la fonte non
risponde e si serve l'ultima copia buona (meno di 5 min), c'è anche `"vecchio": true`;
altrimenti la chiave manca.

### `v=mezzi`

```json
{"t":1795546630,"agg":1795546663,"m":[
  ["64",0,4190148,1249944,-1,1795546576,"77366",80,"3781",1,1]
]}
```

Ogni riga di `m`, in ordine:

| # | campo | note |
|---|---|---|
| 0 | linea | `route_id`, uguale all'id di linea dei file della lente (`"64"`, `"8"`, `"n201"`) |
| 1 | direzione | `direction_id`: 0, 1, oppure -1 se manca |
| 2 | lat × 1e5 | intero (`4190148` = 41.90148) |
| 3 | lon × 1e5 | intero |
| 4 | bearing | gradi interi 0-359, -1 se manca (oggi c'è nel 18% dei mezzi) |
| 5 | ts posizione | epoch s della posizione (di solito 30-90 s prima di `agg`) |
| 6 | palina | `stop_id` della prossima fermata (o di quella dove sta fermo) |
| 7 | ritardo | secondi, negativo = in anticipo; `null` se non c'è. È il ritardo della corsa (`TripUpdate.delay`) con lo stesso `trip_id` e la stessa vettura |
| 8 | vettura | numero vettura (`vehicle.label`, se manca `vehicle.id`) |
| 9 | stato | 0 in arrivo, 1 fermo alla palina, 2 in transito verso la palina |
| 10 | seq | `current_stop_sequence`: posizione della palina nella corsa |

Esclusi i mezzi senza linea. Se il feed delle corse non arriva, le posizioni escono lo stesso
con ritardo `null`. Peso oggi (24/11, sera): circa 1.230 mezzi, 79 KB, 25 KB in gzip, 19 KB in brotli.

### `v=fermata&p=70101,70102&l=64,40`

Fino a 40 paline, separate da virgola, solo lettere, cifre e `-` (max 20 caratteri l'una).
`l` (facoltativo): le linee della fermata, fino a 60, stesse regole.
Arrivi previsti fra 1 minuto fa e i prossimi 90 minuti, ordinati per arrivo:

```json
{"t":1795546630,"agg":1795546664,"a":[
  ["70042","30",0,1795546624,308,"0173",947,"20261125"]
],"x":[["64",1,931,"20261125"]]}
```

Riga di `a`: `[palina, linea, direzione (0|1|-1), arrivo (epoch s), ritardo_s o null, vettura,
inizio, data]`. `inizio` è la partenza della corsa (`start_time` del feed) in minuti dalla mezzanotte
del giorno di servizio `data` (`AAAAMMGG`, `start_date`), anche oltre 1440 per le corse della notte;
`-1` e `""` se il feed non li dà. È la partenza della corsa nei file della lente (il 25/11 tutte le
1.333 corse del feed la trovavano), quindi la lente riconosce la corsa esatta.

`x` (solo con `l`): le corse di quelle linee che nel feed non hanno più davanti nessuna delle paline
chieste, `[linea, direzione, inizio, data]`. Il feed elenca a ogni corsa le fermate che le restano:
una corsa che passa di qui e non le ha più è già passata, anche se il feed non ne ha dato l'arrivo.
La lente toglie dal tabellone la sua partenza programmata.
L'arrivo è `arrival.time` (se manca, `departure.time`); le fermate saltate (`SKIPPED`) non
ci sono. Arrivano solo le corse già in giro con un mezzo tracciato: gli orari programmati
restano quelli dei file della lente.

### `v=avvisi`

Solo gli avvisi attivi adesso:

```json
{"t":1795546501,"agg":1795546664,"a":[
  {"id":"39504","linee":["40","64"],"paline":[],"da":1767269100,"a":1806516000,
   "causa":"CONSTRUCTION","effetto":"DETOUR",
   "titolo":"PIAZZA VENEZIA: CANTIERI STAZIONE METRO C","testo":"In centro ..."}
]}
```

- `da` / `a`: il periodo attivo adesso (epoch s), `null` se aperto.
- `causa` / `effetto`: i nomi degli enum di GTFS-RT (`CONSTRUCTION`, `STRIKE`, `DETOUR`,
  `NO_SERVICE`, `MODIFIED_SERVICE`, `STOP_MOVED`, ...) o `null`; la lente li traduce.
- `titolo` / `testo`: la traduzione in italiano, altrimenti la prima; il testo può avere `\r\n`.

## Cache ed errori

- Ogni feed resta in memoria 20 s; una sola richiesta in volo per feed, chi arriva intanto
  aspetta quella. `v=mezzi` chiede posizioni e corse insieme, non una dopo l'altra. Risposte buone: `Cache-Control: public, max-age=10, s-maxage=20, stale-while-revalidate=20`.
- Verso la fonte: timeout 8 s, redirect seguiti. Dopo un errore non si richiama la fonte per 10 s.
- Fonte giù: ultima copia buona se ha meno di 5 min (`"vecchio": true`), altrimenti
  **503** `{"errore":"la fonte non risponde"}` (o il motivo: `la fonte risponde 500`, `protobuf troncato`).
- Parametri non validi: **400** `{"errore":"..."}`. Metodi diversi da GET e HEAD: **405** con `Allow: GET, HEAD`.
- Errori sempre con `Cache-Control: no-store`. Tutte le risposte: `Content-Type: application/json; charset=utf-8`,
  `X-Content-Type-Options: nosniff`.
- Nessun log delle richieste: né IP né user agent.

La lente: se riceve 503, o `vecchio` per più di qualche giro, dice che il dato dal vivo
manca e resta sugli orari programmati.

## Provare

```sh
node --test 'api/*.test.mjs'          # oppure: cd api && node --test
VIVO_FIXTURE=1 node api/serve_locale.mjs dist 8787   # fixture, niente rete, ripetibile
node api/serve_locale.mjs dist 8787                  # feed veri
curl -s 'http://127.0.0.1:8787/api/vivo?v=mezzi' | head -c 300
```

Su Node 22+ `node --test api/` non funziona (prende la cartella come modulo): serve il glob
o il `cd`. `serve_locale.mjs` ascolta solo su 127.0.0.1 e serve la cartella statica con le
stesse URL di Vercel.

Il test confronta il decoder con la libreria ufficiale `gtfs-realtime-bindings` tramite
`api/fixture/riferimento.json.gz`. Sui feed interi, se li hai:
`VIVO_PB_DIR=<cartella .pb> VIVO_RIF=<riferimento.json.gz> node --test 'api/*.test.mjs'`.

### Rifare le fixture

Le fixture (`api/fixture/*.pb`, circa 35 KB) sono i feed veri del 24/11/2026 19:48
ritagliati, byte per byte: linee 64, 451 e tram 8, due mezzi senza linea, tre con bearing,
le corse con due mezzi, 12 avvisi.

```sh
mkdir -p rt && for f in vehicle_positions trip_updates service_alerts; do
  curl -sL "https://romamobilita.it/sites/default/files/rome_rtgtfs_${f}_feed.pb" -o rt/$f.pb; done
node api/fixture/genera_fixture.mjs rt
python3 -m venv rt/v && rt/v/bin/pip install gtfs-realtime-bindings
rt/v/bin/python -I api/fixture/riferimento.py api/fixture api/fixture/riferimento.json.gz
```

Con fixture nuove i test sugli arrivi e sugli avvisi si adattano da soli (l'orologio parte
dall'ora dell'header delle fixture).
