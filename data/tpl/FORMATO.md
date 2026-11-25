# Formato dei dati della lente Trasporti, versione 2

Questo file è il contratto fra `prepara_gtfs.py`, che scrive i dati, e chi li legge: la lente
Trasporti nel template, `build.py` che li valida e li copia in `dist/tpl/`, gli script che ci
costruiscono sopra (indice per quartiere, automazione). Basta da solo: se un campo non è qui, non
esiste. `ferrovie.json` (scritto da `prepara_ferrovie.py`) ha un formato suo e non è descritto qui.

I feed, nell'ordine in cui compaiono: `roma` (Roma Servizi per la Mobilità: bus, tram e metro),
`cotral` (autobus regionali Cotral, solo il tratto dentro Roma Capitale) e `cotral-ferro`
(Metromare e Roma-Viterbo, dal GTFS ferroviario di Cotral). Ogni generazione può contenerne solo
alcuni: quelli scritti sono le chiavi di `manifest.feed`. I due di Cotral non hanno una licenza
dichiarata dal titolare: una generazione da pubblicare può essere fatta senza (`--feed roma`).

I file:

| File | Cosa | Quando si legge |
|------|------|-----------------|
| `manifest.json` | versione, generazione, feed, le 8 date, giorno delle frequenze, conteggi, pesi | per primo, sempre |
| `linee.json` | tutte le linee: tipo, nome, gestore, corse per data, frequenze, tracciato principale | all'apertura della lente |
| `fermate.json` | tutte le fermate: nome, posizione, linee, tipi, passaggi all'ora | all'apertura della lente |
| `linee/<id>.json` | una linea: percorsi e orari | quando si apre la linea, o una fermata dove passa |

Ogni file pesa meno di 2 MB. Oggi (generazione dell'11/11/2026 coi tre feed): manifest 3 KB,
`linee.json` 901 KB (252 KB con gzip), `fermate.json` 702 KB (199 KB), 665 file di linea per
4,4 MB in tutto (1,1 MB), il più grande 45 KB. Senza Cotral (solo `roma`): `linee.json` 690 KB,
`fermate.json` 640 KB, 434 file di linea.

## Regole comuni

- JSON compatto, UTF-8. Chiavi sempre nell'ordine scritto qui sotto.
- `v` vale `2` in ogni file. Un file con un altro `v` non si legge.
- `rif` (data di riferimento, `AAAA-MM-GG`) è lo stesso in `manifest.json`, `linee.json`,
  `fermate.json` e in ogni file di linea della stessa generazione.
- `gen` (identificativo di generazione, dopo `rif`): l'ora di generazione a cifre, `AAAAMMGGhhmmss` in
  ora di Roma (`"20261111023207"`), uguale in `manifest.json`, `linee.json`, `fermate.json` e in ogni
  file di linea dello stesso giro. Due giri dello stesso giorno hanno lo stesso `rif` ma `gen` diversi.
  **La lente confronta `gen`, non solo `rif`**: file con `gen` diversi vengono da generazioni diverse
  e non si mischiano (gli indici di `fermate.json` puntano a `linee.json` dello stesso giro); se non
  tornano, si scartano tutti e si usa l'altra copia.
- Date: `AAAA-MM-GG`, sempre date di **servizio**. Il giorno di servizio D comincia la mattina di D e
  finisce la notte dopo: le corse dopo mezzanotte appartengono a D, con orari oltre le 24:00.
- Orari: **minuti dalla mezzanotte del giorno di servizio**, interi, possono superare 1440 (il feed di
  Roma arriva a 31:04, cioè 1864). 1461 è l'1:21 della notte fra D e D+1. Nei due giorni del cambio
  d'ora (ultima domenica di marzo e di ottobre) GTFS conta gli orari da "mezzogiorno meno 12 ore",
  che non è la mezzanotte: i file riportano gli orari del feed così come sono, e la lente li mostra
  come ore del giorno (un'ora di scarto possibile solo per le corse fra mezzanotte e le 3 di quei due
  giorni). Prossimo cambio: 28/03/2027.
- Coordinate: latitudine e longitudine per 1e5, intere (41,90100 diventa 4190100).
- Geometria (`g`): una polilinea come lista piatta di interi. I primi due sono latitudine e
  longitudine del primo punto per 1e5; poi, a coppie, la differenza dal punto precedente. È la
  codifica di `biciplan.json`. Lista vuota se manca il tracciato.
- Id di linea: solo lettere, cifre, `-` e `_`, unico anche senza maiuscole: sta in un nome di file
  e in un hash. Il file di una linea è `linee/<id>.json`.
  - `roma`: la sigla del feed (`64`, `MEA`, `nMB1`, `19L`). Mai un trattino.
  - `cotral`: `co-` più i due capolinea del nome della linea, senza accenti, in minuscolo e in
    ordine alfabetico (`co-rocca-priora-roma-anagnina`, `co-roma-ponte-mammolo-tivoli`); un anello
    ha un capolinea solo (`co-roma-anagnina`). Non è una sigla da mostrare: Cotral non ha numeri di
    linea (vedi `n`).
  - `cotral-ferro`: `fer-metromare` e `fer-roma-viterbo`, gli stessi id delle due linee in
    `ferrovie.json` (lì senza orari, qui con gli orari).
- Id di fermata: lo `stop_id` del feed, col prefisso del feed se non è Roma: a Roma coincide col
  numero di palina (`70101`); Cotral `co-f3583`; ferrovie `fer-RL_ACILIA`, `fer-RN_S.ORESTE` (può
  avere un punto). Lo stesso id compare in `fermate.json` e nei percorsi dei file di linea. Gli id
  delle stazioni di `ferrovie.json` (`fer-acilia`) sono un'altra cosa: minuscoli e senza `_`, non
  coincidono mai con questi.
- Tipi di linea, in quest'ordine: `metro`, `tram`, `bus`, `cotral`, `treno`. In `linee.json` il
  tipo `treno` c'è solo per le linee su ferro con gli orari (oggi Metromare e Roma-Viterbo, dal feed
  `cotral-ferro`); le altre (FL, Leonardo Express, Termini-Centocelle) stanno solo in
  `ferrovie.json`. Per il colore di una linea `treno` vale quello della linea con lo stesso id in
  `ferrovie.json`.

## `manifest.json`

```json
{"v":2,"generato":"2026-11-11T02:32:07+01:00","rif":"2026-11-11","gen":"20261111023207",
 "date":["2026-11-10","2026-11-11","2026-11-12","2026-11-13","2026-11-14","2026-11-15","2026-11-16","2026-11-17"],
 "frequenze":{"giorno":"2026-11-11","ripiego":false,"fasce":[[7,10],[10,16],[16,20],[20,24]]},
 "feed":{"roma":{"nome":"Roma Servizi per la Mobilità","fonte":"Roma Servizi per la Mobilità / Roma Capitale, GTFS, CC BY-SA 4.0",
   "licenza":"CC BY-SA 4.0","pagina":"https://dati.comune.roma.it/catalog/dataset/c_h501-d-9000",
   "url":"https://romamobilita.it/sites/default/files/rome_static_gtfs.zip","data":"2026-11-10",
   "calendario":["2026-10-21","2026-12-16"],"servizio":["2026-10-21","2026-12-16"],
   "date":{"2026-11-10":"ok","2026-11-11":"ok","2026-11-12":"ok","2026-11-13":"ok","2026-11-14":"ok","2026-11-15":"ok","2026-11-16":"ok","2026-11-17":"ok"},
   "gestori":{"ATR Mobility":"2026-12-06","Atac":"2026-12-16","BIS":"2026-12-06","Troiani":"2026-11-30","Tuscia":"2026-12-06"},
   "linee":434,"fermate":8333,
   "incerte":[["3L","2026-11-16"],["3L","2026-11-17"],["3NAV","2026-11-16"],["3NAV","2026-11-17"],["8","2026-11-16"],["8","2026-11-17"]],
   "notti":[["3L","2026-11-17",154,"dopo-incerto"],["nMB","2026-11-16",375,"divergente"],["...","...",0,"..."]]},
  "cotral":{"nome":"Cotral","fonte":"Fonte: Cotral S.p.A., dati GTFS pubblicati su cotralspa.it/open-data. Licenza non dichiarata dal titolare. Dati rielaborati.",
   "licenza":"non dichiarata","pagina":"https://cotralspa.it/open-data/",
   "url":"http://travel.mob.cotralspa.it:7777/GTFS/GTFS_COTRAL.zip","data":"2026-11-09",
   "calendario":["2026-11-08","2026-12-09"],"servizio":["2026-11-08","2026-11-26"],"date":{"...":"ok"},
   "gestori":{"Cotral":"2026-11-26"},"linee":"...","fermate":"...","incerte":[],"notti":[]},
  "cotral-ferro":{"...":"..."}},
 "saltati":{},
 "conteggi":{"linee":{"metro":4,"tram":5,"bus":425,"cotral":215,"treno":2},"fermate":8914,
   "corse":{"2026-11-10":37247,"2026-11-11":37247,"...":0},"senza_corse":6},
 "pesi":{"linee.json":[707230,220208],"fermate.json":[656789,189687],"linee":[434,3779502,886170],"massimo":["linee/546.json",45735]}}
```

- `generato`: data e ora della generazione, ora di Roma con lo scarto da UTC.
- `rif`: data di riferimento (di norma il giorno della generazione, a Roma).
- `date`: le 8 date di servizio scritte nei file, da `rif` meno 1 a `rif` più 6, in ordine. Ieri
  serve alle corse dopo mezzanotte.
- `frequenze.giorno`: il giorno su cui sono calcolate tutte le frequenze (in `linee.json` e
  `fermate.json`): il primo martedì, mercoledì o giovedì idoneo con orari in tutti i feed, cercato da
  `rif` in avanti fino a `rif` più 6, e solo per ultimo ieri. Idoneo: non festivo (festivi nazionali,
  29 giugno, lunedì di Pasqua) e non il 24 o il 31 dicembre. `ripiego` è `true` se non ce n'era
  nessuno e si è preso il primo lunedì-venerdì idoneo, nello stesso ordine: va detto a schermo. Se un
  feed non ha nessun giorno in comune con Roma, quel feed si salta (`saltati`). `fasce`: le fasce orarie, in ore del giorno di
  servizio, `[inizio, fine)`: 7-10, 10-16, 16-20, 20-24. Fuori fascia (prima delle 7, dalle 24) le
  corse non entrano nelle frequenze.
- `feed`: un oggetto per feed letto, con la chiave che compare in `fo` delle linee.
  - `nome`: il nome breve del feed, da mostrare nella riga di attribuzione e dove serve citare la fonte
    in poche parole: `"Roma Servizi per la Mobilità"`, `"Cotral"`, `"Cotral, ferrovie"`.
  - `fonte`: la riga di attribuzione completa da mostrare. `licenza`.
  - `pagina`: la pagina ufficiale della fonte, sempre in https (Roma: il dataset su
    `dati.comune.roma.it`; Cotral: `https://cotralspa.it/open-data/`). È il link da mettere nella
    pagina pubblica: `url` (da dove si scarica lo zip) per Cotral è solo in http e non va linkato.
  - `url`: da dove lo script scarica lo zip.
  - `data`: data di produzione del feed (l'ultima modifica dei file nello zip). È la data da mostrare
    come "orari del feed del ...".
  - `calendario`: prima e ultima data del calendario del feed (quello che il feed dichiara).
  - `servizio`: prima e ultima data con almeno una corsa. Può finire prima del calendario: il feed
    Cotral del 9/11/2026 dichiara servizi fino al 9/12 ma ha corse solo fino al 26/11. Le date senza
    corse sono `"assente"`.
  - `date`: per ognuna delle 8 date, `"ok"` (ci sono gli orari), `"stub"` (il feed ha solo un
    servizio di prova: meno del 35% delle corse della data più ricca dello stesso tipo di giorno in
    tutto il feed; i tipi di giorno sono quattro: lunedì-giovedì, venerdì, sabato, domenica e festivi;
    niente orari) o `"assente"` (nessuna corsa del feed in quella data; niente orari). Solo le date
    `"ok"` hanno orari nei file. Lo stato è per feed: una data può essere `"ok"` per Roma e
    `"assente"` per Cotral (il feed Cotral del 9/11 ha corse fino al 26/11). In quella data le linee di
    quel feed non hanno orari: la lente lo sa da qui (e `bd` delle linee di quel feed non ha la data),
    e lo dice ("Cotral: orari non disponibili per questa data"), senza confonderlo con "la linea non
    passa".
  - `gestori`: per ogni gestore del feed, l'ultima data con corse di una sua linea (l'orizzonte del
    gestore). Il calendario del feed di Roma finisce a date diverse per gestore (Troiani 30/11, BIS, ATR
    Mobility e Tuscia 6/12, Atac 16/12 nel feed del 10/11): oltre il suo orizzonte un gestore non ha
    dati, e le sue linee in quelle date sono `"assente"` in `nd` (vedi `linee.json`), non "non passa".
  - `linee`, `fermate`: quante ne vengono da quel feed.
  - `incerte`: le coppie `[linea, data]` della finestra in cui il feed ha due orari alternativi attivi
    lo stesso giorno (vedi "Linee-data incerte" in fondo). Di norma `[]`.
  - `notti`: le notti incerte della finestra, `[linea, giorno di calendario, minuto di fine, motivo]`
    (vedi `ni` in `linee.json`). Di norma `[]`, salvo le notti dopo un giorno incerto.
- `saltati`: feed chiesti ma saltati per intero in questa generazione, `{feed: {"nome": nome breve,
  "motivo": testo}}`, per esempio `{"cotral": {"nome": "Cotral", "motivo": "Feed cotral: nessuna data
  della finestra 2026-12-07 / 2026-12-14 ha orari"}}`. Il nome è quello di `feed[fo].nome`, da mostrare
  al posto della chiave. Motivi: nessuna data
  con orari nella finestra (feed scaduto o non ancora valido), feed mancante o scaricamento fallito,
  troppe corse scartate per orari o righe rotte, nessun giorno delle frequenze in comune con Roma, o
  una sua verifica bloccante fallita (vedi in fondo). Il primo feed (`roma`) non si salta mai: lo
  script si ferma e restano i file di prima. Di norma `{}`. Un feed saltato non ha voce in `feed` né
  linee o fermate nei file: la lente può dire "Cotral: orari non disponibili". Lo script esce con 0 se
  `saltati` è vuoto, con 3 se ha scritto i file ma con almeno un feed saltato.
- `conteggi`: linee per tipo, fermate, corse per data (somma su tutte le linee), linee senza corse
  nella finestra.
- `pesi`: byte grezzi e con gzip; `linee` è `[numero di file, byte grezzi, byte gzip]` della
  cartella `linee/`; `massimo` il file di linea più pesante.

## `linee.json`

```json
{"v":2,"rif":"2026-11-11","gen":"20261111023207","date":["2026-11-10","...","2026-11-17"],
 "l":[{"id":"10","t":"bus","s":[],"n":"Termini (MA-MB-FS) / Stazione Tiburtina (MB-FL1)","a":"Atac","fo":"roma","c":"",
       "k":{"2026-11-10":5,"2026-11-11":5,"2026-11-12":5,"2026-11-13":5,"2026-11-14":5,"2026-11-15":6,"2026-11-16":5,"2026-11-17":5},
       "fq":{"0":[0.7,0.2,0,0],"1":[0.3,0,0,0]},
       "g":[[4190100,1250000,200,300,1200,1200],["..."]]},
      {"id":"8","t":"tram","s":[],"n":"Venezia / Casaletto","a":"Atac","fo":"roma","c":"",
       "k":{"2026-11-10":355,"2026-11-11":355,"2026-11-12":355,"2026-11-13":355,"2026-11-14":355,"2026-11-15":279},
       "fq":{"0":[11.3,10.5,11,4.8],"1":[11.3,10.8,10.2,3]},"g":[["..."],["..."]],
       "nd":{"2026-11-16":"incerto","2026-11-17":"incerto"}},
      {"id":"2","t":"tram","s":[],"n":"Mancini / Flaminio","a":"Atac","fo":"roma","c":"","k":{},
       "fq":{"0":[0,0,0,0],"1":[0,0,0,0]},"g":[["..."],["..."]],"dal":"2026-11-23"}]}
```

Con `--data 2026-12-03` una linea di Troiani (orizzonte 30/11) ha `"k":{}`, `"fq":{}` e
`"nd":{"2026-12-02":"assente","2026-12-03":"assente",...,"2026-12-09":"assente"}`.

```text
(esempio di una data per ognuno dei tre stati, per una linea L e una data D con orari nel manifest)
D in L.k                      -> orari presenti: le corse sono nel blocco bd[D] del file di linea
D in L.nd, valore "assente"   -> dati assenti: il feed o il gestore non ha dati per D ("Orari non disponibili")
D in L.nd, valore "incerto"   -> dati incerti: il feed ha due orari diversi per D ("Orario incerto, vedi il sito")
D ne' in L.k ne' in L.nd      -> nessuna corsa quel giorno, ed e' vero ("Oggi la linea non passa")
```

In più, per il giorno di calendario C, la notte incerta (`ni`), indipendente dai tre stati qui sopra:

```text
(esempi veri, generazione dell'11/11/2026)
nMB: "ni":{"2026-11-16":[375,"divergente"]}
     -> il 16/11 fra le 00:00 e le 06:15 l'orario della nMB e' incerto (la coda del 15 e la copia del 16
        dicono cose diverse): niente passaggi in quella finestra; dalle 06:15 il giorno 16 e' normale
3L:  "nd":{"2026-11-16":"incerto","2026-11-17":"incerto"}, "ni":{"2026-11-17":[154,"dopo-incerto"]}
     -> il 16 e il 17 orario incerto; in piu' la notte del 17 (la coda del 16) fino alle 02:34 non si
        conosce. Con --data 2026-11-19: "ni":{..., "2026-11-21":[...,"dopo-incerto"]}, la notte dopo
        l'ultimo giorno incerto
"dopo-assente": la notte dopo un giorno senza dati, fino alla fine della coda piu' lunga della linea
```

- `date`: le stesse 8 date del manifest.
- `l`: le linee in ordine: metro, tram, bus, cotral, treno; dentro il tipo, ordine naturale dell'id
  (`2`, `2F`, `8`, `10`, `19`, `081`, `C2`, `n11`; per Cotral è l'ordine alfabetico dei capolinea).
  L'indice di una linea in questa lista è quello usato da `fermate.json`.
- `id`: id della linea (vedi le regole comuni). `t`: tipo.
- `s`: sottotipi ricavati dai dati: `notturna` (sigla che comincia per `n` seguita da lettera o cifra:
  `n46`, `nMA`), `festiva` (tutte le date con corse, da `rif` in poi, sono domeniche o festivi).
- `n`: nome, i due capolinea (`A / B`) o uno solo per un anello. `a`: gestore (Atac, Troiani,
  Cotral, ...). Per Cotral `n` è il nome della linea da mostrare (non c'è un numero): i due capolinea
  del nome Cotral, prima quello dal lato di Roma (`Roma Anagnina / Rocca Priora`,
  `Prima Porta / Morlupo`). Sono i capolinea nominali: la destinazione vera di ogni corsa è `h` del
  percorso, che può essere diversa (Cotral ha capolinea alternativi nella stessa linea).
- `fo`: il feed da cui viene, chiave di `manifest.feed`. Fonte e licenza si leggono lì.
- `c`: colore del feed in esadecimale senza `#` (a Roma solo sulle metro), altrimenti `""`: il colore
  per tipo lo sceglie il template. Cotral e ferrovie: sempre `""`.
- `k`: corse per data, solo le date con almeno una corsa (dopo la pulizia delle notti e dei doppi:
  sono le corse davvero scritte nel file di linea). Una data che manca in `k` ma è `"ok"` nel
  manifest: quel giorno la linea non passa.
- `fq`: corse all'ora per direzione (`"0"`, `"1"`) e fascia, nel giorno `manifest.frequenze.giorno`.
  Conta le corse per orario di partenza dal capolinea (primo orario della corsa, al minuto). Quattro
  numeri, uno per fascia: all'ora, con un decimale, intero quando è tondo (`0.7`, `10`, `16.7`).
  Passa ogni `60 / valore` minuti. C'è una chiave per ogni direzione che la linea ha nei percorsi,
  anche con zeri; `{}` se la linea non ha percorsi. Una linea può avere una sola direzione, e può
  essere solo `"1"` (93 linee Cotral su 215: il ritorno ha un altro nome, quindi è un'altra linea).
  Direzioni Cotral: `"0"` dal primo capolinea di `n` (il lato di Roma) all'altro, `"1"` verso il
  primo; un anello ha solo `"0"`. Ferrovie: `"0"` verso Cristoforo Colombo e verso Montebello. Per
  Cotral e ferrovie la direzione viene dal nome della linea e dall'ordine delle fermate, mai da
  `direction_id`.
- `g`: tracciato del percorso principale (quello con più corse) per direzione, in ordine di
  direzione: `g[i]` è la direzione `i`-esima delle chiavi di `fq` in ordine numerico. Un solo
  elemento se la linea ha una sola direzione; `[]` se non ha percorsi.
- `nd` (facoltativo, dopo `g`): le date della finestra in cui la linea non ha dati, con il motivo:
  `"assente"` (il feed non ha orari quel giorno, `manifest.feed[fo].date[D]` non è `"ok"`; oppure la data
  è oltre l'orizzonte del gestore della linea, `manifest.feed[fo].gestori`) o `"incerto"` (il feed ha due
  orari alternativi per la linea quel giorno). Una data in `nd` non è mai in `k` né in `bd`. Ci sono
  quindi tre stati per data, che la lente legge dalla sola linea: orari presenti (data in `k`), dati
  assenti o incerti (data in `nd`), nessuna corsa quel giorno (in nessuno dei due). Assente se la linea
  ha dati in tutte e 8 le date. Una linea che finisce prima del suo gestore (per esempio un bus
  sostitutivo) non ha `nd`: dopo la sua ultima corsa "non passa", ed è vero. Se il giorno delle
  frequenze è in `nd`, le frequenze della linea non si possono calcolare: `fq` è `{}` (la lente lo dice,
  non mostra "non passa"), e i suoi passaggi mancano anche dalle fermate.
- `ni` (facoltativo, dopo `nd`): le **notti incerte** della linea, per giorno di calendario C della
  finestra (da `rif`): `{"C": [fine, motivo]}`. `fine` sono minuti dalla mezzanotte di C (375 =
  06:15): **i passaggi della linea fra la mezzanotte di C e `fine` non si danno, né guardando il blocco
  di C né guardando la coda del blocco di C-1** (gli orari da 1440 a 1440 + `fine`); i file non li
  contengono. A schermo: "fra mezzanotte e le 06:15 l'orario di questa linea è incerto, vale l'orario
  ufficiale del gestore". Dopo `fine` il giorno è normale. Motivi:
  - `"divergente"`: la notte di un cambio d'orario, quando la coda di C-1 e la copia di C si
    contraddicono (vedi "Notti scritte due volte"). `fine` è il minuto dopo l'ultimo passaggio in
    discussione (la coda di C-1 dopo mezzanotte e le copie di C unite a lei). Il giorno C non è in `nd`;
  - `"dopo-incerto"`: il giorno di servizio C-1 è `"incerto"` in `nd`, quindi la sua coda (la notte di
    C) non si conosce. `fine` è il minuto dopo l'ultimo passaggio di quella coda;
  - `"dopo-assente"`: il giorno di servizio C-1 è `"assente"` in `nd` (feed o gestore senza dati) e C
    no: la notte di C non si può dare per vuota. `fine` è il minuto dopo la fine della coda più lunga
    che la linea ha nei giorni della finestra con dati; una linea senza corse dopo mezzanotte non ha
    notti incerte.

  Una notte incerta può stare anche su un giorno C in `nd` (dice che nemmeno la coda di C-1 si
  conosce). Niente cascata: una notte incerta non rende incerto il giorno di servizio C. Se `fine`
  passa le 07:00 (le code di Roma arrivano a 31:xx), le frequenze di quel giorno contano meno passaggi
  nella prima fascia.
- `sg` (facoltativo, dopo `ni`): la sigla da mostrare sul bollino quando non è l'id: `Metromare`,
  `Roma-Viterbo` (stessa `sigla` di `ferrovie.json`). Assente: a Roma la sigla è l'id; per Cotral non
  c'è sigla (il bollino dice il tipo).
- `dal` (facoltativo): data della prima corsa da ieri in poi, scritta solo se la linea non ha corse
  nelle 8 date (`k` vuoto) ma ne ha dopo: "Orari dal ...". Con `k` vuoto e senza `dal` la linea non ha corse nel
  feed. Le linee Cotral e ferrovie senza nessun percorso scritto non ci sono proprio.

## `fermate.json`

```json
{"v":2,"rif":"2026-11-11","gen":"20261111023207",
 "f":[["S1","Termini (MA-MB-FS)",4190100,1250000,[0,1,3],13,[0.7,0.2,0,0]],
      ["70600","L.go Chigi",4190165,1248106,[81,83,85,95,97,106,116,120,121,135,144,146,152,212,345,395,399,405,409,412],12,[68.3,64.5,67,44.8]]]}
```

Ogni fermata è una lista di sette elementi, in ordine di id:

0. id della fermata;
1. nome normalizzato (da MAIUSCOLO a maiuscola iniziale, sigle come FS, MA, MB, FL lasciate
   maiuscole); per i segnaposto del feed `Fermata <id>`. Cotral: senza l'id dopo `#`, senza il
   comune se è Roma (`Anagnina (Metro A)`), con il comune davanti se è un altro
   (`Frascati, Via Lovanio`: alcune fermate dentro il confine portano il nome di un comune vicino).
   Nomi uguali con id diversi sono fermate diverse (arrivi e partenze di Anagnina, i due lati della
   strada): non si fondono;
2. latitudine per 1e5; 3. longitudine per 1e5;
4. indici in `linee.json` delle linee che ci passano (tutte le corse da ieri in avanti, non solo le 8
   date), in ordine crescente;
5. maschera dei tipi delle linee: 1 metro, 2 tram, 4 bus, 8 notturna, 16 cotral, 32 treno (somma
   dei bit);
6. passaggi all'ora per fascia, tutte le linee e le due direzioni insieme, nel giorno delle
   frequenze: le corse che a quella fermata hanno l'orario mostrato (al minuto) dentro la fascia,
   diviso le ore della fascia, un decimale. Non conta l'ultima fermata di una corsa (lì si scende e
   basta), salvo quando la corsa prosegue oltre il tratto scritto (`ap` `[.., 1]` del percorso: lì si
   sale); il capolinea di partenza sì. Una fermata toccata due volte dalla stessa corsa (anelli) conta
   due volte, tranne l'arrivo finale. È una misura della fermata, non l'attesa di una linea: 12
   passaggi all'ora possono essere due linee ogni 10 minuti nei due versi. A schermo va detto come
   passaggi ("12 passaggi all'ora", "un mezzo ogni 5 minuti, tutte le linee e i versi insieme"); il
   "passa ogni N min" di una linea si calcola da `fq` della linea.

## `linee/<id>.json`

```json
{"v":2,"id":"10","rif":"2026-11-11","gen":"20261111023207",
 "p":[{"d":0,"h":"Capolinea Uno","f":["S1","S2","S3","S4"],"m":[0,500,1500,2000],"tp":[0,3],"g":[4190100,1250000,200,300,1200,1200]},
      {"d":0,"h":"Capolinea Uno","f":["S1","S2","S3","S4"],"m":[0,500,1500,2000],"tp":[0,1,3],"g":["..."]},
      {"d":1,"h":"Termini","f":["S4","S3","S1"],"m":[0,400,2000],"tp":[0,2],"g":["..."]}],
 "b":[[[0,420,10],[0,480,10],[2,540,10],[1,600,10,10],[0,1461,10]],
      [[0,420,10],[0,480,10],[2,540,10],[1,600,10,10],[0,660,10],[0,1461,10]]],
 "bd":{"2026-11-10":0,"2026-11-11":0,"2026-11-12":0,"2026-11-13":0,"2026-11-14":0,"2026-11-15":1,"2026-11-16":0,"2026-11-17":0}}
```

- `p`: i percorsi della linea (sequenze di fermate con gli stessi timepoint), dal più usato nelle 8
  date. Ci sono anche i percorsi che girano solo dopo la finestra (nessuna corsa li usa nei blocchi).
  - `d`: direzione (0 o 1). `h`: destinazione mostrata. `f`: id delle fermate in ordine.
    Cotral: `h` è l'ultima fermata vera della corsa, anche fuori Roma (`Tivoli, Largo Saragat`),
    mentre `f` ha solo le fermate dentro Roma; due corse con le stesse fermate e destinazioni diverse
    sono due percorsi. Una corsa Cotral che esce da Roma e rientra ha un percorso per ogni tratto
    romano (almeno due fermate consecutive dentro Roma), con la stessa destinazione: nel blocco sono
    due corse, una per tratto.
  - `m`: metri cumulati lungo il percorso, da 0, crescenti (uguali fra due fermate è possibile).
    Cotral e ferrovie: in linea d'aria fra le fermate (non servono agli orari: ogni fermata è un
    timepoint).
  - `tp`: indici in `f` delle fermate con orario vero (timepoint); il primo è sempre 0, l'ultimo
    sempre l'ultima fermata.
  - Un percorso può avere **una fermata sola** (`f` lungo 1, `tp` `[0]`, `m` `[0]`; le sue corse sono
    `[percorso, partenza]`, senza minuti fra timepoint). L'orario a quella fermata è la partenza (o
    l'arrivo, se `ap` è `[1,0]`). Due casi: un frammento di una corsa della notte (vedi "Notti scritte
    due volte"; a Roma oggi 12 corse sulle 8 date, su 3 percorsi, tutte arrivi al capolinea, `[1,0]`), e
    il tratto Cotral di una sola fermata dentro Roma (una partenza da Roma verso fuori, per esempio
    Laurentina verso Latina, `[0,1]`, o un arrivo in Roma da fuori, `[1,0]`).
  - `g`: tracciato del percorso. Cotral: lo shape tagliato al confine di Roma attorno al tratto (dal
    confine, o dal capolinea se la corsa parte in Roma, al confine o al capolinea); fra la prima e
    l'ultima fermata del tratto si tiene tutto, anche un pezzo che sfiora il fuori. Se lo shape è
    lontano più di 1 km da una fermata, la spezzata delle fermate.
  - `ap` (facoltativo, dopo `g`): il percorso è un pezzo di una corsa più lunga, `[prima, dopo]` con 0
    o 1; c'è solo quando uno dei due vale 1. Lo portano i tratti tagliati al confine (Cotral; le
    ferrovie se un tratto fosse tagliato, oggi no) e i frammenti nati dal taglio delle notti, anche a
    Roma (vedi "Notti scritte due volte" e `ni`). Un percorso senza `ap` è una corsa intera.
    - `prima` = 1: la corsa arriva da fermate non scritte prima della prima fermata (fuori Roma, o
      prima di mezzanotte in un altro pezzo): la prima fermata non è un capolinea di partenza, e la
      partenza della corsa non è "dal capolinea";
    - `dopo` = 1: la corsa prosegue oltre l'ultima fermata scritta (fuori Roma, o dopo mezzanotte):
      all'ultima fermata si sale, è una partenza come le altre, non un solo arrivo; la destinazione è
      `h`;
    - `dopo` = 0 con `prima` = 1: l'ultima fermata è l'arrivo vero della corsa al capolinea. Un percorso
      di una fermata con `[1,0]` è solo un arrivo (non una partenza).

    Esempi: `[0,1]` parte da Laurentina e la fermata dopo è già fuori Roma (verso Latina); `[1,0]`
    arriva da fuori e finisce ad Anagnina; `[1,1]` attraversa Roma. A Roma: la nMA il 15/11 tagliata a
    mezzanotte dalla notte incerta del 16 finisce alla 74699 alle 23:59 con `[0,1]` (lì si sale);
    l'A10 della coda del 15 ridotta alla sola 71246 alle 05:32 ha `[1,0]` (arrivo al capolinea). Due
    corse con le stesse fermate e `ap` diverso sono due percorsi.
- `b`: i blocchi di orario. Un blocco è la lista delle corse di un giorno di servizio, in ordine di
  partenza. Le date con orari identici condividono lo stesso blocco: non ci sono due blocchi uguali.
  Una corsa è `[percorso, partenza, d1, d2, ...]`: indice in `p`, partenza in minuti dalla mezzanotte
  del giorno di servizio (può superare 1440), poi i minuti fra un timepoint e il successivo (tanti
  quanti `tp` meno uno).
- `bd`: per ogni data con corse, l'indice del blocco. Le chiavi sono solo date di `manifest.date`
  con stato `"ok"` per il feed della linea, e solo quelle in cui la linea ha corse.
- `nd` (facoltativo, dopo `bd`): lo stesso `nd` di `linee.json`.
- `ni` (facoltativo, dopo `nd`): lo stesso `ni` di `linee.json`.

## Come si legge un orario

**Il blocco di una data D.** Se D è in `nd` della linea, per D non ci sono orari di quella linea
("assente": dati non disponibili; "incerto": orario incerto): lo si dice e non si mostra niente di
inventato. `nd` ha già dentro le date non `"ok"` del feed. Altrimenti: con `D` fra le chiavi di `bd`,
le corse sono `b[bd[D]]`; senza, quel giorno la linea non passa.

**L'orario a una fermata.** Per la corsa `[r, partenza, d1, ..., dn]` sul percorso `P = p[r]`:

1. orari dei timepoint, in minuti: `T0 = partenza`, `T1 = T0 + d1`, ..., `Tn = T(n-1) + dn`;
   `Tj` è l'orario della fermata `P.tp[j]`. Con un timepoint solo (percorso di una fermata) l'orario è
   `T0`;
2. la fermata `i` sta fra due timepoint consecutivi `a = P.tp[j]` e `b = P.tp[j+1]` (`a <= i <= b`):
   se `P.m[b] > P.m[a]`, orario `Tj + (T(j+1) - Tj) * (P.m[i] - P.m[a]) / (P.m[b] - P.m[a])`;
   se i metri sono uguali, `Tj` (e `T(j+1)` per la fermata `b` stessa);
3. arrotondamento al minuto: `Math.floor(minuti_con_decimali + 0.5)` (nello script si lavora in
   secondi: `floor(s / 60 + 0.5)`). Mai i secondi a schermo.
4. a schermo: minuti `M` mostrati come `M div 60` e `M mod 60`; da 1440 in su è la notte dopo D,
   cioè `(M - 1440)` del giorno di calendario D+1 ("00:21", "dopo mezzanotte").

È la stessa interpolazione con cui il feed riempie gli orari delle fermate senza timepoint: lo script
la rifà dai file scritti e la confronta con ogni riga del feed (vedi in fondo).

**Le prossime partenze all'ora reale.** All'ora `X` (minuti dalla mezzanotte, ora di Roma) del giorno
di calendario C, le prossime partenze a una fermata sono l'unione di:

- le corse del blocco di C con orario alla fermata `>= X`;
- le corse del blocco di C-1 con orario alla fermata `>= X + 1440` (la notte del giorno di servizio di
  ieri, che il feed di Roma porta fino alle 7 circa).

Il blocco di ieri serve sempre, non solo di notte: per questo la finestra comincia da ieri. Fra le
due liste non c'è la stessa corsa due volte: la notte che il feed scrive due volte è già tenuta una
volta sola (vedi sotto), quindi la lente non deve togliere niente. Restano invece i doppi che sono già
nel feed: due corse diverse alla stessa fermata e allo stesso minuto (circa 950 passaggi al giorno
feriale in tutta Roma, Cotral circa 200; per esempio due linee Cotral che arrivano insieme ad
Anagnina). Si vedono due volte. I due orari alternativi del tram 8, 3L e 3NAV dal 16 al 20/11/2026 non
sono fra questi: sono linee-data incerte, senza orari (vedi sotto).

**Dopo l'ultima corsa.** Se nelle due liste non resta niente (la sera dopo l'ultima corsa del giorno),
la lente guarda anche il blocco di C+1, se C+1 è fra le date `"ok"` del feed: le sue corse prima
delle 24:00 sono "domani alle 05:30". Se C+1 non ha orari si dice che non ci sono altre corse note.

**La notte.** Fra mezzanotte e le 7 di C le corse sono quasi tutte nel blocco di C, con orari
0-420: della notte scritta due volte resta la copia del giorno di servizio C (vedi sotto). La coda
del blocco di C-1 (orari da 1440) porta solo i passaggi che C non ha: le corse partite prima di
mezzanotte e ancora in giro, e i passaggi che solo l'orario di ieri dà (per esempio la notte di un
cambio d'orario). Se ieri non ha orari (stato non `"ok"` o fuori finestra, o ieri in `nd` della
linea), i passaggi di quella coda non si conoscono: la linea ha allora una notte incerta su C (`ni`),
e la lente lo dice con l'ora di fine. Il modo giusto di mostrare
un giorno è il giorno di calendario: per una tabella di tutti gli orari di C, il blocco di C prima
delle 24:00 più la coda di C-1, come per le prossime partenze. La coda del blocco di C dalle 24:00 è
la notte dopo C (giorno di calendario C+1) e ci va solo se C+1 non ha orari.

**Il blocco di ieri.** Il blocco della prima data (`rif` meno 1) serve per la sua coda, che è la notte
di oggi. La sua parte prima delle 24:00 è il giorno di ieri, che la lente non mostra; e non ha la
notte che arriva dal giorno prima (il blocco di `rif` meno 2 non c'è): la lente non lo usa per ieri.

**Scadenza.** Oggi (data di calendario a Roma) ha orari se è in `manifest.date` e il suo stato è
`"ok"`. Altrimenti gli orari si nascondono (restano rete, fermate e frequenze) e la lente dice
"Orari non aggiornati dal ..." con `manifest.feed[fo].data`. Con una generazione al giorno le date
coprono fino a `rif` più 6.

## Cosa è già stato fatto sui dati (la lente non lo rifà)

- **Corse identiche.** Nello stesso giorno di servizio, due corse con stessa linea, direzione,
  fermate e orari al secondo (e stessa destinazione, per Cotral) sono una: ne resta una. Anche con
  `trip_short_name` diversi (probabilmente vetture diverse): gli orari mostrati restano giusti, cambia
  il conto delle corse e delle frequenze (per esempio G40 il 15/11 alla 81152 alle 05:33: tre corse
  nel feed, due nei file).
- **Notti scritte due volte.** Il feed di Roma scrive la notte due volte: come 24:xx-31:xx del giorno
  di servizio D-1 (la coda) e come 00:xx-07:xx del giorno D. Una regola sola, uguale per tutte le
  linee e presa da un lato solo, fermata per fermata. Per ogni coppia di date D-1, D tutte e due
  `"ok"`:
  - la copia di D resta sempre intera;
  - i passaggi della coda di D-1 dalle 24:00 si confrontano coi passaggi di D prima delle 24:00, per
    linea, direzione e fermata, al minuto (`floor(secondi / 60 + 0.5)`, la coda meno 1440), in tre
    giri per distanza: prima si uniscono i passaggi allo stesso minuto, poi quelli a 1 minuto, poi a
    2; in ogni giro i passaggi della coda vanno in ordine di minuto e prendono il passaggio di D
    ancora libero più presto (prima `x - d`, poi `x + d`). Un passaggio unito si toglie dalla coda.
    I giri servono a non far "rubare" la copia esatta di un autobus a quello che passa un minuto
    prima;
  - una corsa della coda senza passaggi rimasti si toglie; con passaggi rimasti resta coi soli tratti
    contigui rimasti, un frammento per tratto (anche di una fermata sola), con la stessa destinazione;
  - **orari della notte divergenti**: se nella coda, fra le corse che D ricopia (almeno metà dei loro
    passaggi dopo mezzanotte si uniscono), restano almeno **10 passaggi** che D non ha, e la notte
    (00:00-07:00) è almeno **un quarto dei passaggi della linea in D** (una linea della notte, non una
    diurna con qualche corsa all'alba), i due orari della stessa notte si contraddicono (la notte di un
    cambio d'orario). Non si sceglie e non si somma: la **notte** del giorno di calendario D è
    incerta (`ni` `"divergente"`), dalla mezzanotte al minuto dopo l'ultimo passaggio in discussione;
    in quella finestra spariscono sia la coda di D-1 sia la copia del mattino di D, e il resto del
    giorno D resta (la sera del 16/11 la nMA parte regolarmente). Sotto le soglie vale l'unione qui
    sopra. Sul feed del 10/11/2026, nella finestra dell'11/11: nMB, nMA, n46 e n3d il 16/11 (107, 48,
    32 e 16 passaggi; la notte è il 36-47% dei loro passaggi). A10 il 16/11 ha 10 passaggi divergenti,
    ma la notte è il 14% dei suoi passaggi: resta l'unione.

  Così ogni giorno di calendario ha i passaggi che il feed dà per quel giorno, una volta sola, salvo
  le linee-data in `nd` e le notti incerte (`ni`), che non hanno orari. Se D non ha orari (fuori dal feed, stub, incerta o ultima
  data della finestra) la coda di D-1 resta intera; se D-1 non ha orari, D resta intero (lo è sempre).
- **Linee-data incerte.** Per ogni linea e data, le corse si raggruppano per famiglia di servizi (il
  `service_id` fino al primo `-`: `1#39-4767` è della famiglia `1#39`). Se due famiglie attive lo
  stesso giorno si sovrappongono, cioè la più piccola ha almeno 10 corse e almeno il 30% delle sue
  corse (e almeno 10) ha una "sorella" nell'altra (stesso verso e prima fermata, partenza entro 2
  minuti, ma non identica, e con un altro `trip_short_name` se il feed lo dà), il feed ha due orari
  alternativi e la somma è certamente falsa: quella linea in quella data non ha orari (niente blocco,
  data in `nd` come `"incerto"`, elenco in `manifest.feed[fo].incerte` e nel log). Per le date vicine
  vale come una data senza orari: la coda del giorno prima resta intera, e la sua coda (la notte del
  giorno dopo) non c'è, quindi la notte dopo è incerta (`ni` `"dopo-incerto"`). Sul feed del 10/11/2026: tram
  8 (famiglie `1#46` e `1#39`), 3L e 3NAV (`1#49` e `1#55`) dal 16 al 20/11; nella finestra dell'11/11
  sono 6. Le sovrapposizioni piccole (G07, G70, L01, G40: 2-9 sorelle) e i rinforzi senza sorelle (la
  domenica 15/11) restano. Cotral: 9 corse al giorno feriale identiche su due linee diverse, ognuna su
  una coppia di linee diversa: restano.
- **Corse scartate.** Le corse con orari mancanti, non crescenti o righe malformate si scartano e si
  contano (sul feed dell'11/11/2026 zero). Se sono più di 10 e più dello 0,5% delle corse della
  finestra, il feed si salta (Roma: lo script si ferma), col motivo e qualche esempio con file e riga.
- **Cotral, solo dentro Roma.** Confine: i 15 municipi di `data/municipi-roma.geojson` con la regola
  di `prepara_ferrovie.confine_da_geojson` (le fessure fra municipi vicini contano dentro). Limite: è
  il confine dei municipi semplificati, non quello comunale; sulle strade di confine lo scarto arriva
  a circa 20 m (rispetto al confine di Roma Capitale di OpenStreetMap, 10 fermate Cotral tenute dentro
  stanno appena fuori e 17 romane restano fuori, tutte entro 20 m dal bordo). Entrano le corse con
  almeno **una** fermata dentro Roma: anche un tratto di una fermata sola si scrive (una partenza dal
  capolinea romano quando la fermata dopo è già fuori, o un arrivo). Ogni tratto dice se la corsa
  arriva da fuori o prosegue fuori (`ap`); nei passaggi all'ora delle fermate l'ultima fermata di un
  tratto conta quando la corsa prosegue. Il confronto per giorno di calendario confronta ogni fermata
  di ogni corsa, ultima compresa. Le corse identiche
  del feed (stesso percorso e stessi orari al minuto) restano una. Il feed non dice dove si può solo
  scendere o solo salire (niente `pickup_type`/`drop_off_type`): i dati non lo dicono e la lente non
  lo inventa. Orari a ogni fermata: quelli del feed (partenza).

## Aggiunte per Cotral e ferrovie (sempre versione 2)

Aggiunte, nessun campo cambiato di significato: chi legge la versione 2 di Roma continua a leggere.

- Feed nuovi `cotral` e `cotral-ferro` in `manifest.feed`, con `licenza` `"non dichiarata"`; per
  `roma` la licenza è ora `"CC BY-SA 4.0"`.
- `manifest.feed[fo].servizio` (prima e ultima data con corse) e `manifest.saltati`.
- Notti: resta la copia del giorno di servizio D, non più la coda di D-1 per le notturne; la coda
  porta solo i passaggi che D non ha. Percorsi di una fermata sola possibili (frammenti della notte).
- Giorno delle frequenze cercato da `rif` in avanti; 24 e 31 dicembre non idonei.
- `ap` nei percorsi tagliati al confine; `manifest.saltati` con nome e motivo;
- `gen` in tutti i file (la lente confronta `gen`); `manifest.feed[fo].pagina` e `notti`; `ni` (notti
  incerte) in `linee.json` e nei file di linea; la notte divergente rende incerta la notte, non il
  giorno; Cotral: basta una fermata dentro Roma.
- `manifest.feed[fo]`: `nome` (nome breve), `gestori` (orizzonte per gestore), `incerte`.
- `nd` in `linee.json` e nei file di linea: date senza dati ("assente") o incerte ("incerto"); `fq`
  `{}` se il giorno delle frequenze è fra quelle.
- Tipo `treno` in `linee.json` (dopo `cotral`), bit 32 nella maschera delle fermate.
- Campo facoltativo `sg` in `linee.json` (sigla da mostrare quando non è l'id).
- Id Cotral `co-...` (capolinea) e ferrovie `fer-metromare`, `fer-roma-viterbo`; fermate `co-...`,
  `fer-...`.
- Percorsi Cotral: `h` per corsa (destinazione vera), tratti spezzati al confine.

## Cosa cambia dalla versione 1

- Nuovo `manifest.json`, da leggere per primo.
- `v` vale 2 dappertutto. Al posto di `feed` (data) c'è `rif` (data di riferimento) in tutti i file;
  la data del feed sta in `manifest.feed[fo].data`.
- Via i quattro giorni tipo: in `linee.json` spariscono `giorni` e le chiavi `fer`, `ven`, `sab`, `fes`;
  arriva `date` (le 8 date). Nel file di linea spariscono `o` e `gd`; arrivano `b` (blocchi) e `bd`
  (data -> blocco). Le righe delle corse dentro un blocco hanno la stessa forma di prima.
- `k` diventa un oggetto data -> corse, solo per le date con corse.
- Nuovi campi in `linee.json`: `fo` (feed) dopo `a`, `fq` (frequenze) dopo `k`.
- `dal` ora vuol dire "nessuna corsa nelle 8 date" (prima: nei 7 giorni dalla data del feed).
- `fermate.json`: un settimo elemento per fermata, i passaggi all'ora per fascia; bit 16 per Cotral
  nella maschera; l'id è lo `stop_id` col prefisso del feed (a Roma uguale a prima).
- Tipo nuovo `cotral` (dopo `bus`). La scelta del giorno a schermo è su date vere, non più su tipi di
  giorno.

## Verifiche bloccanti dello script

`prepara_gtfs.py` scrive in una cartella di appoggio e sostituisce i file di prima solo se tutte
passano. Quelle per feed, se falliscono per un feed che non è il primo, saltano quel feed (scritto in
`manifest.saltati`) e lo script rifà i file senza; se falliscono per il primo, lo script si ferma.

- **confronto per giorno di calendario** (per feed): per ogni giorno di calendario C da `rif` a `rif`
  più 6 con orari, i passaggi che la lente mostra, letti dai file come dice questo contratto (blocco
  di C prima delle 24:00 più la coda del blocco di C-1), contro i passaggi del feed grezzo per C
  (corse di C prima di mezzanotte più corse di C-1 dalle 24:00, unite con la regola delle notti qui
  sopra, riscritta a parte), per linea, direzione, fermata e minuto. Ammesso un minuto di scarto.
  Passaggi persi: zero. Passaggi in più: zero. I doppi che sono già nel feed stanno da tutte e due le
  parti e si contano a parte. Un passaggio del feed può mancare a schermo solo se sta in una
  linea-data in `nd` (il giorno di servizio C, "giorno in nd") o dentro la finestra di una notte
  incerta (`ni`, "notte incerta"): sono fuori dal confronto, contati per motivo. Qualunque altro
  passaggio mancante, compresa una coda di C-1 tolta senza notte incerta, ferma lo script. Il confronto non passa dalla logica di scarto: legge le righe grezze di
  `stop_times`. Feed dell'11/11/2026, dall'11 al 17/11: Roma 7.209.748 passaggi, 0 persi, 0 in più,
  3.352 con un minuto di scarto, 5.556 doppi del feed, fuori dal confronto 58.770 per giorni in `nd` e
  13.580 per notti incerte; Cotral 123.975 passaggi, 0 e 0 (1.077 doppi del feed); ferrovie 27.768, 0
  e 0;
- ricostruzione (per feed): dai file riletti da disco, l'orario di ogni fermata di ogni corsa di
  ognuna delle 8 date sta entro 60 secondi da quello del feed in almeno il 99,5% delle righe, data per
  data;
- ogni data punta al blocco giusto e a nient'altro;
- parità (per feed): per ogni data, le corse del feed sono tutte nei file (anche a pezzi) o fra quelle
  tolte e scartate contate;
- frequenze: quelle in `linee.json` e `fermate.json` coincidono con quelle ricalcolate dai file di
  linea, e quelle dagli orari veri del feed stanno entro lo 0,5% per fascia su tutta la rete;
- corse scartate per orari o righe rotte entro la soglia (vedi sopra);
- linee-data incerte (per feed): non più del 2% delle coppie linea-data della finestra con corse (e non
  più di 20); oltre, il feed va guardato a mano: si salta (Roma: lo script si ferma);
- ogni file sotto i 2 MB;
- per Cotral e ferrovie: ogni percorso ha almeno una fermata, nessuna fermata scritta sta fuori dal
  confine di Roma (lo stesso confine che taglia: non vede lo scarto di 20 m descritto sopra).

Pubblicazione: i file verificati passano dalla cartella di appoggio all'uscita con tre rinomine
(`linee/` si scambia con quella di prima, poi `linee.json`, `fermate.json` e per ultimo
`manifest.json`). Non è atomica: per qualche millisecondo chi legge può trovare `linee/` nuova con gli
indici vecchi, o mancare `linee/`. La regola su `gen` (file con `gen` diversi non si mischiano) basta
a non mostrare niente di sbagliato: in quel caso si scarta tutto e si usa l'altra copia.

## Sul sito

Dal quarto giro (24/11/2026) la lente mostra di nuovo gli orari programmati. `build.py` scrive in
`dist/tpl/`, tutti della stessa generazione (`gen`):

- `manifest.json` e `linee/<id>.json`: formato 2 come sopra, riscritti campo per campo (un file per ogni
  linea di `linee.json`, oggi 669, 5,7 MB in tutto, circa 950 KB compressi). La lente scarica un file
  di linea solo quando apre la linea, e per una fermata quelli delle sue linee;
- `rete.json` (formato 3, sotto): la base di rete e fermate, al posto di `linee.json` e `fermate.json`,
  che sul sito non escono;
- `indice.json` (formato 3, docstring di `prepara_indice_trasporti.py`): la copertura per area.

Tutti con `?v=<VERSIONI.tpl>` (l'indice con `VERSIONI.indice`): un hash solo per `rete.json`, il
manifest e tutti i file di linea, che cambia se cambia uno qualunque.

**Stessa generazione.** `rete.json` si scrive solo se manifest, `linee.json` e `fermate.json` hanno lo
stesso `gen` (altrimenti il build si ferma), e prende le destinazioni solo dai file di linea con quel
`gen`. Manifest e file di linea escono solo se ogni linea di `linee.json` ha il suo file, con lo stesso
`gen` e lo stesso `rif` del manifest e di `rete.json`. Se non è così (un giro di `prepara_gtfs.py` a
metà, un file mancante) il build non si ferma: esce senza manifest e senza `linee/`, con rete e fermate,
lo dice con un `ATTENZIONE` e mette `VERSIONI.tplOrari` a `false`; la lente va avanti senza orari. Un
file della generazione giusta ma fatto male (campi, blocchi, date) invece ferma il build, come ogni altro
dato non valido. L'indice deve avere `gen`, `rif` e `generato` del manifest, o il build si ferma.

**La copia remota.** Il workflow `aggiorna-trasporti` (`aggiorna_trasporti.py`) pubblica ogni notte su
GitHub Pages una cartella `tpl/` con `manifest.json`, `rete.json` (scritto con la stessa
`prepara_rete_sito`), `indice.json` e `linee/`, più `linee.json`, `fermate.json` e `ferrovie.json`
(servono al confronto della notte dopo). Si pubblica solo se tutti hanno lo stesso `gen` e lo stesso
`rif`. Con `TPL_REMOTO` acceso nel build la lente chiede prima `manifest.json` remoto: lo usa se risponde
entro 4 secondi, è del formato atteso e non è più vecchio della copia nel sito; allora legge da lì anche
`rete.json` e i file di linea, con `?g=<gen>`. Altrimenti usa la copia nel sito. Mai file delle due
origini insieme.

### `tpl/rete.json` (formato 3)

`build.py` (`prepara_rete_sito`) legge i file qui sopra e scrive `dist/tpl/rete.json`, JSON compatto:

```json
{"v":3,"rif":"2026-11-23","gen":"20261122233458","generato":"2026-11-22T23:34:58+01:00",
 "feed":{"roma":{"nome":"Roma Servizi per la Mobilità","fonte":"...","licenza":"CC BY-SA 4.0","pagina":"https://...","data":"2026-11-19"}},
 "ferrovie":{"fonte":"OpenStreetMap (ODbL), ...","estratto":"2026-11-02"},
 "l":[{"id":"MEA","k":"metro","sg":"","n":"Anagnina / Battistini","a":"Atac","fo":"roma","c":"E27439","g":[[...]]},
      {"id":"fer-fl1","k":"treno","sg":"FL1","n":"Orte / Fiumicino Aeroporto","a":"Trenitalia","fo":"","c":"007663","url":"https://...","g":[[...]]}],
 "f":[["P.za Venezia",4189610,1248260,["70078","70079","..."],[[12,"Termini (MA-MB-FS)"],[13,"Stazione Monte Mario (FS-FL3)"]]],
      ["Tuscolana",4188000,1252000,["fer-tuscolana"],[[668,"Orte · Fiumicino Aeroporto"]],1]]}
```

- `feed`: i feed della generazione, con nome, fonte, licenza, pagina https e data del feed. `ferrovie`:
  fonte ed estratto di `ferrovie.json`, o `null` se manca.
- `l`: le linee con corse nella finestra o dopo (`k` o `dal` in `linee.json`); le altre non escono.
  `k` è la categoria a schermo: `metro`, `treno`, `tram`, `bus`, `nott` (le notturne, dal sottotipo) o
  `cotral`. `sg` la sigla quando non è l'id, `n` i capolinea, `a` il gestore, `fo` il feed (`""` per
  le ferrovie di OpenStreetMap), `c` il colore senza `#` (metro e treni), `g` i tracciati (codifica a
  delta delle regole comuni). Facoltativi: `dal` (prima corsa), `url` (pagina ufficiale degli orari,
  https), `st` (`sospesa` o `chiusa`) e `nota`. Le ferrovie di `ferrovie.json` entrano in coda, salvo
  quelle con la gemella con orari (stesso id), a cui prestano colore e `url`.
- `f`: le fermate raggruppate. Le paline con lo stesso nome (minuscole, senza accenti e punteggiatura)
  entro 250 m l'una dall'altra, a catena, sono una fermata; nomi diversi restano fermate diverse.
  Ogni riga: nome (il più frequente fra le paline), latitudine e longitudine per 1e5 (la media), le
  paline, e per ogni linea che passa `[indice in l, destinazioni]`. Le destinazioni sono le `h` dei
  percorsi della linea che a una di quelle paline fanno salire (l'ultima fermata di un percorso non
  conta, salvo `ap` `[.., 1]`), dal percorso più usato, al massimo due, unite da " · ". Le stazioni di
  `ferrovie.json` servite da linee senza gemella stanno in coda con un sesto elemento `1` e, se non
  attive, un settimo con lo stato; le loro destinazioni sono i due capolinea della linea.
