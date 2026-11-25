#!/usr/bin/env python3
"""
Aggiornamento dei dati della lente Trasporti: l'unico ingresso, usato dal workflow notturno
(.github/workflows/aggiorna-trasporti.yml) e a mano. Solo libreria standard, funziona con python3 -I.

Uso:
    python3 aggiorna_trasporti.py --grezzi <cartella> [--scarica] [--feed roma,cotral,cotral-ferro]
                                  [--out <cartella>] [--aggiorna-copia] [--data AAAA-MM-GG]
                                  [--precedente <url o cartella>] [--senza-confronto]
                                  [--riepilogo <file>] [--ultimo-commit AAAA-MM-GG]

Cosa fa, in ordine:
1. con --scarica, scarica lo zip di ogni feed scelto nella sua sottocartella di --grezzi (roma/,
   cotral/, cotral-ferro/), con piu' tentativi; senza, usa gli zip gia' presenti. Un feed che non
   si scarica o non c'e' resta fuori (feed saltato), tranne il primo (roma), senza il quale non si
   pubblica;
2. lancia prepara_gtfs.py sui feed scelti (un feed senza zip lo salta lui e lo scrive in manifest.saltati;
   uno che non si e' scaricato ma ha uno zip vecchio nella cartella non si passa), per la data di oggi a Roma (o --data), in una
   cartella di appoggio;
3. copia accanto ferrovie.json cosi' com'e' in data/tpl/ (viene da OpenStreetMap, non si rigenera
   di notte);
4. fa i suoi controlli (vedi sotto) e il confronto con la generazione pubblicata in precedenza;
5. scrive accanto, dai dati nuovi, quello che la lente legge oltre agli orari: indice.json (lancia
   prepara_indice_trasporti.py) e rete.json (formato 3, con prepara_rete_sito di build.py, lo stesso
   file che il build mette nel sito). Se lo script dell'indice si ferma (per esempio perche' un feed e'
   saltato e i dati sono incompleti) non si pubblica: la copia remota deve essere completa e tutta della
   stessa generazione, e un indice su dati incompleti uscirebbe falsato;
6. controlla la cartella intera: solo i file attesi, e manifest.json, linee.json, fermate.json, rete.json,
   indice.json e ogni file di linea con lo stesso gen e lo stesso rif;
7. solo se tutto torna: sposta la cartella di appoggio in --out, che diventa la cartella da
   pubblicare: manifest.json, rete.json, indice.json, linee/ (quello che legge la lente), piu'
   linee.json, fermate.json e ferrovie.json (servono al confronto della notte dopo e a chi riusa i dati);
8. con --aggiorna-copia (per chi prepara una pubblicazione del sito) aggiorna anche la copia interna
   data/tpl/ (linee/, linee.json, fermate.json, indice.json, manifest.json; rete.json no: lo scrive il
   build).
   Se qualcosa non torna, --out e data/tpl/ restano come erano: mai una pubblicazione a meta'.

Di default non tocca data/tpl/: scrive solo in --out. Serve almeno una fra --out e --aggiorna-copia.

Controlli propri, oltre a quelli bloccanti di prepara_gtfs.py (e di prepara_indice_trasporti.py, con
--aggiorna-copia):
- nella cartella da pubblicare ci sono solo i file attesi: i quattro JSON, linee/ e in linee/ un file per ogni
  linea di linee.json, niente altro (nemmeno file nascosti);
- ogni file sotto PESO_MAX_FILE, ogni file JSON leggibile; v = 2 e lo stesso rif (e, se il manifest lo
  ha, lo stesso gen, l'identificativo del giro) in manifest, linee.json, fermate.json e in ogni file di
  linea; ferrovie.json identico a quello del repo; nessun elenco chiuso di campi: un campo nuovo passa;
- rif e' oggi, oggi e' fra le date del manifest e il primo feed ha gli orari di oggi ("ok"); un
  altro feed senza orari oggi e' un avviso;
- confronto con la generazione precedente (--precedente: l'URL della cartella tpl/ pubblicata, o una
  cartella; se l'URL non risponde, la copia interna data/tpl/; default la copia interna). Per ogni
  feed presente in tutte e due: linee e fermate non calano piu' di CALO_MAX_LINEE e CALO_MAX_FERMATE;
  in ogni data che le due generazioni hanno in comune (stato "ok" in tutte e due) le corse del feed
  non calano piu' di CALO_MAX_CORSE e quelle di ogni tipo di linea e di ogni gestore (con almeno
  MIN_CORSE_GRUPPO corse prima) non calano piu' di CALO_MAX_GRUPPO. Le corse si contano solo sulle
  linee che in quella data hanno dati in tutte e due le generazioni: una linea con la data in nd
  (gestore oltre il suo orizzonte, linea-data incerta, o un altro stato futuro) resta fuori dalle due
  parti, e cosi' un gestore oltre l'orizzonte di manifest.feed[fo].gestori. Una generazione con rif
  piu' vecchio di quella pubblicata non si pubblica. Con --senza-confronto il confronto si salta (lo
  decide una persona, dall'avvio a mano).
- quando le corse non si possono confrontare (la pubblicata non risponde e si ripiega sulla copia
  interna, nessuna data in comune, linee.json precedente mancante, nessuna generazione precedente,
  --senza-confronto) l'esito non e' mai 0: e' un avviso (3), e il riepilogo dice perche'.
- se non si pubblica, il riepilogo dice fino a quale giorno arrivano gli orari della generazione che
  resta online e quanti giorni restano; se a fermare e' il confronto, dice anche che il blocco si
  ripete ogni notte e come si rilancia senza confronto.
- con --ultimo-commit (il workflow passa la data dell'ultimo commit del ramo predefinito) il riepilogo
  dice da quanti giorni il repository e' senza commit, e da AVVISO_INATTIVITA_GIORNI avvisa (3): a 60
  giorni senza attivita' GitHub spegne le corse programmate di un repository pubblico.

Codici d'uscita (il workflow pubblica solo con 0 o 3):
    0  tutto bene: pubblicabile;
    3  pubblicabile, con un avviso: un feed chiesto e' rimasto fuori (non scaricato, saltato, assente)
       o non ha gli orari di oggi, le corse non si sono potute confrontare, o il repository si avvicina
       ai 60 giorni senza attivita': si pubblica e si avvisa;
    1  non pubblicabile: un passo o un controllo e' fallito (anche un errore imprevisto dello script);
    2  uso sbagliato (opzioni, cartella d'uscita non adatta).
In ogni caso stampa su stdout un riepilogo leggibile (markdown), e con --riepilogo lo scrive anche in
un file: e' il testo della issue che apre il workflow.

Soglie, scelte sui dati veri (feed di Roma del 9 e del 10/11/2026, Cotral del 9/11, ferro dell'8/11):
fra due feed di Roma consecutivi linee (434) e fermate (8.333) non cambiano; le corse della stessa
data fra un giorno feriale e l'altro variano al piu' del 2% (37.247-38.002), il sabato ha il 14% di
corse in meno del feriale e la domenica il 36%. CALO_MAX_CORSE al 25% lascia passare un orario
ridotto (feste, estate) e ferma un giorno feriale scritto come domenica o un feed tagliato a meta'.
Per tipo di linea e per gestore (generazione dell'11/11, rif 2026-11-11): tram 355 corse al giorno
(l'1% di Roma: sparirebbero tutti senza toccare il 25% del feed), metro 1.269-1.379, Tuscia 574, BIS
3.170, Troiani 2.350, ATR 1.494, Cotral ferro 291; fra un feriale e l'altro un gruppo varia al piu' del
3,3% (Atac 28.710-29.686), la domenica fino al -69% (Cotral) sul feriale, ma il confronto e' sempre sulla
stessa data. CALO_MAX_GRUPPO al 50% ferma un tipo o un gestore dimezzato o sparito e lascia passare le
variazioni normali; i cambi veri noti non lo toccano: i tram 2, 3, 5 e 14 che ripartono il 23/11 sono un
aumento, il tram 8 incerto il 16 e il 17/11 ha quelle date in nd, i gestori privati oltre il loro
orizzonte (Troiani dal 30/11) hanno le linee in nd "assente". MIN_CORSE_GRUPPO a 100 tiene fuori i
gruppi troppo piccoli per una percentuale (oggi nessuno: il piu' piccolo, Cotral ferro la domenica, ne
ha 204). Quando una soglia ferma un cambio vero, il workflow non pubblica e apre la issue: una persona
controlla e rilancia a mano con il confronto saltato.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # anche con python3 -I

import prepara_gtfs as pg  # noqa: E402  (registro dei feed, scaricamento, ora di Roma)

BASE = Path(__file__).resolve().parent
TPL_INTERNA = BASE / "data" / "tpl"
FERROVIE = TPL_INTERNA / "ferrovie.json"
PREPARA_GTFS = BASE / "prepara_gtfs.py"
PREPARA_INDICE = BASE / "prepara_indice_trasporti.py"

# Codici d'uscita
OK = 0
NON_PUBBLICABILE = 1
USO = 2
FEED_SALTATO = 3

# Soglie (vedi il docstring per come sono scelte)
CALO_MAX_LINEE = 0.10    # linee di un feed: oltre il 10% in meno della generazione precedente non si pubblica
CALO_MAX_FERMATE = 0.10  # fermate di un feed: idem
CALO_MAX_CORSE = 0.25    # corse di un feed in una data in comune: oltre il 25% in meno non si pubblica
CALO_MAX_GRUPPO = 0.50   # corse di un tipo di linea o di un gestore in una data in comune: oltre la meta' in meno no
MIN_CORSE_GRUPPO = 100   # un tipo o un gestore con meno corse di cosi' nella precedente non si confronta (troppo piccolo)
AVVISO_INATTIVITA_GIORNI = 45  # giorni dall'ultimo commit: da qui si avvisa (GitHub spegne le corse programmate a 60)
INATTIVITA_MAX_GIORNI = 60
PESO_MAX_FILE = 2_000_000  # byte, per ogni file (il piu' severo fra i due script)
PESO_MAX_RETE = 4_000_000  # byte, rete.json: lo stesso limite di build.py

TENTATIVI_SCARICO = 3
PAUSE_SCARICO_S = (30, 90)  # attese fra un tentativo e l'altro
TIMEOUT_PRECEDENTE_S = 30
RIGHE_CODA = 40             # righe di log di un passo fallito riportate nel riepilogo

GTFS_CON_SALTATI = getattr(pg, "USCITA_CON_SALTATI", 3)  # codice di prepara_gtfs.py: dati scritti, un feed saltato

FILE_FISSI = ("manifest.json", "linee.json", "fermate.json", "ferrovie.json")  # prepara_gtfs.py e ferrovie, prima dei controlli
FILE_SITO = ("rete.json", "indice.json")  # scritti dopo i controlli: la base di rete e fermate della lente e l'indice
FILE_PUBBLICATI = FILE_FISSI + FILE_SITO  # la cartella pubblicata, con linee/
FILE_COPIA_INTERNA = ("linee.json", "fermate.json", "indice.json", "manifest.json")  # il manifest per ultimo
FILE_DATI_V2 = ("manifest.json", "linee.json", "fermate.json")
USER_AGENT = "aggiorna_trasporti/1"
ESITI = {OK: "pubblicabile", FEED_SALTATO: "pubblicabile, con un avviso sui feed", NON_PUBBLICABILE: "non pubblicabile",
         USO: "uso sbagliato"}


class NonPubblicabile(Exception):
    pass


class Uso(Exception):
    pass


class Riepilogo:
    def __init__(self):
        self.righe_feed = []
        self.saltati = {}      # feed -> motivo
        self.nomi = {}         # feed -> nome breve da mostrare (dal manifest, o dal registro dei feed)
        self.avvisi = []
        self.problemi = []
        self.confronto = []
        self.note = []
        self.coda = None       # (passo, righe) del passo fallito
        self.testa = {}
        self.online = []       # cosa resta online se non si pubblica (scadenza della generazione pubblicata)
        self.blocco_confronto = False

    def testo(self, codice):
        r = [f"## Aggiornamento dei trasporti: {ESITI.get(codice, 'non pubblicabile')}", ""]
        r.append(f"- Esito: {ESITI.get(codice, 'non pubblicabile')} (codice {codice})")
        for k, v in self.testa.items():
            r.append(f"- {k}: {v}")
        if self.righe_feed:
            r += ["", "| Feed | Data del feed | Linee | Fermate | Orari di oggi |", "|---|---|---|---|---|"]
            r += self.righe_feed
        if self.saltati:
            r += ["", "Feed rimasti fuori:"] + [f"- {self.nomi.get(f) or nome_feed(f)} ({f}): {m}" for f, m in self.saltati.items()]
        if self.problemi:
            r += ["", "Perche' non si pubblica:"] + [f"- {p}" for p in self.problemi]
            if self.online:
                r += ["", "Cosa resta online:"] + [f"- {o}" for o in self.online]
            if self.blocco_confronto:
                r += ["", "Il blocco non si risolve da solo: la notte dopo il confronto e' ancora con la generazione "
                      "pubblicata, quindi si ferma di nuovo. Se il cambio e' vero (controllato a mano sul feed), si "
                      "pubblica rilanciando a mano senza confronto: nel repository, Actions > aggiorna-trasporti > "
                      "Run workflow con \"Salta il confronto\"; in locale, l'opzione --senza-confronto."]
        if self.avvisi:
            r += ["", "Avvisi:"] + [f"- {a}" for a in self.avvisi]
        if self.confronto:
            r += ["", "Confronto con la generazione precedente:"] + [f"- {c}" for c in self.confronto]
        if self.note:
            r += ["", "Note:"] + [f"- {n}" for n in self.note]
        if self.coda:
            passo, righe = self.coda
            r += ["", f"Ultime righe di {passo}:", "", "```"] + righe + ["```"]
        return "\n".join(r) + "\n"


def nome_feed(n):
    """Il nome breve di un feed dal registro di prepara_gtfs.py (per esempio "Cotral"), o la sua chiave."""
    return getattr(pg.FEED.get(n), "nome_breve", None) or n


def voci_saltati(man):
    """manifest.saltati come {feed: (nome, motivo)}. Forma attuale {feed: {"nome", "motivo"}}; si legge anche quella
    di prima, {feed: motivo} (e la chiave ancora piu' vecchia "esclusi"), per le generazioni gia' pubblicate."""
    voci = man.get("saltati") or man.get("esclusi") or {}
    return {f: (v.get("nome") or nome_feed(f), str(v.get("motivo", ""))) if isinstance(v, dict) else (nome_feed(f), str(v))
            for f, v in voci.items()}


def stampa(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- passi


def esegui(passo, comando, log=stampa):
    """Lancia un comando, ne riporta l'output riga per riga e tiene le ultime righe. Ritorna (codice, coda)."""
    coda = deque(maxlen=RIGHE_CODA)
    log(f"[{passo}] {' '.join(str(c) for c in comando)}")
    p = subprocess.Popen([str(c) for c in comando], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", cwd=str(BASE))
    for riga in p.stdout:
        riga = riga.rstrip("\n")
        coda.append(riga)
        log(f"[{passo}] {riga}")
    return p.wait(), list(coda)


def scarica(url, dest):
    """Lo scaricamento di prepara_gtfs.py: file .part, controllo dello zip, poi sostituzione."""
    return pg.scarica(url, dest)


def scarica_feed(nome, grezzi, log=stampa):
    """Scarica un feed nella sua sottocartella, con TENTATIVI_SCARICO tentativi. Ritorna None o il motivo del fallimento."""
    ad = pg.FEED[nome]
    dest = Path(grezzi) / nome / ad.nome_zip
    ultimo = ""
    for n in range(TENTATIVI_SCARICO):
        try:
            log(f"[scarico] {nome}: {ad.url} (tentativo {n + 1})")
            scarica(ad.url, dest)
            log(f"[scarico] {nome}: {dest.stat().st_size} byte")
            return None
        except (Exception, SystemExit) as e:  # noqa: BLE001 - ogni errore di rete o di zip vale un tentativo
            ultimo = f"{type(e).__name__}: {e}"
            log(f"[scarico] {nome}: fallito ({ultimo})")
            if n < TENTATIVI_SCARICO - 1:
                time.sleep(PAUSE_SCARICO_S[min(n, len(PAUSE_SCARICO_S) - 1)])
    parte = Path(str(dest) + ".part")
    if parte.exists():
        parte.unlink()
    return f"non scaricato dopo {TENTATIVI_SCARICO} tentativi ({ultimo})"


def passo_gtfs(grezzi, feed, oggi, cartella, log=stampa):
    codice, coda = esegui("gtfs", [sys.executable, "-I", PREPARA_GTFS, grezzi, "--feed", ",".join(feed),
                                   "--data", oggi.isoformat(), "--out", cartella], log)
    if codice not in (0, GTFS_CON_SALTATI):  # 3: scritto, con un feed saltato (manifest.saltati)
        raise NonPubblicabile(("prepara_gtfs.py", coda, f"prepara_gtfs.py e' uscito con codice {codice}"))


def controlla_indice(cartella, man):
    """indice.json della stessa generazione del manifest: leggibile, sotto PESO_MAX_FILE, stesso rif e, se c'e',
    stesso generato. Altrimenti il giro fallisce (il build rifiuta un indice con un rif diverso)."""
    p = Path(cartella) / "indice.json"
    motivo = None
    try:
        if p.stat().st_size > PESO_MAX_FILE:
            motivo = f"indice.json pesa {p.stat().st_size} byte, oltre {PESO_MAX_FILE}"
        else:
            ind = leggi_json(p)
            if ind.get("rif") != man.get("rif"):
                motivo = f"indice.json ha rif {ind.get('rif')!r}, il manifest {man.get('rif')!r}"
            elif "generato" in ind and ind["generato"] != man.get("generato"):
                motivo = f"indice.json ha generato {ind.get('generato')!r}, il manifest {man.get('generato')!r}"
            elif "gen" in ind and ind["gen"] != man.get("gen"):
                motivo = f"indice.json ha gen {ind.get('gen')!r}, il manifest {man.get('gen')!r}"
    except (OSError, ValueError, UnicodeDecodeError, AttributeError) as e:
        motivo = f"indice.json illeggibile ({e})"
    if motivo:
        raise NonPubblicabile((None, None, motivo + ": niente pubblicato e copia interna non aggiornata"))


def passo_indice(cartella, log=stampa):
    codice, coda = esegui("indice", [sys.executable, "-I", PREPARA_INDICE, "--tpl", cartella], log)
    if codice != 0:
        raise NonPubblicabile(("prepara_indice_trasporti.py", coda, f"prepara_indice_trasporti.py e' uscito con codice "
                               f"{codice}: niente pubblicato e copia interna non aggiornata (dati e indice restano della "
                               "generazione di prima)"))


def passo_rete(cartella, log=stampa):
    """rete.json (formato 3) dai dati della cartella, con prepara_rete_sito di build.py: lo stesso file che il build
    mette nel sito, cosi' la copia remota e quella nel sito si leggono allo stesso modo."""
    import build  # solo qui: serve solo a questo passo
    try:
        rete = build.prepara_rete_sito(Path(cartella))
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        raise NonPubblicabile((None, None, f"rete.json non si scrive: dati non validi per la lente ({type(e).__name__}: {e})"))
    p = Path(cartella) / "rete.json"
    p.write_text(json.dumps(rete, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    log(f"[rete] rete.json: {len(rete['l'])} linee, {len(rete['f'])} fermate raggruppate, {p.stat().st_size} byte")


# ---------------------------------------------------------------- controlli


def leggi_json(p):
    return json.loads(Path(p).read_bytes().decode("utf-8"))


def controlla_cartella(cartella, oggi, primo_feed, riep):
    """I controlli propri sulla cartella composta. Ritorna (manifest, linee) e riempie riep.problemi e riep.avvisi."""
    c = Path(cartella)
    problemi = riep.problemi
    attesi = set(FILE_FISSI) | {"linee"}
    presenti = {p.name for p in c.iterdir()}
    for nome in sorted(presenti - attesi):
        problemi.append(f"file non atteso nella cartella: {nome}")
    for nome in sorted(attesi - presenti):
        problemi.append(f"manca {nome}")
    if problemi:
        return None, None
    dati = {}
    for p in sorted(c.rglob("*")):
        rel = p.relative_to(c).as_posix()
        if p.is_dir():
            if rel != "linee":
                problemi.append(f"cartella non attesa: {rel}")
            continue
        peso = p.stat().st_size
        if peso > PESO_MAX_FILE:
            problemi.append(f"{rel} pesa {peso} byte, oltre {PESO_MAX_FILE}")
        if not rel.endswith(".json"):
            problemi.append(f"file non JSON: {rel}")
            continue
        try:
            dati[rel] = leggi_json(p)
        except (ValueError, UnicodeDecodeError) as e:
            problemi.append(f"{rel} non e' un JSON leggibile ({e})")
    if problemi:
        return None, None
    man, linee, fermate = dati["manifest.json"], dati["linee.json"], dati["fermate.json"]
    ids = [L["id"] for L in linee.get("l", [])]
    file_linee = {rel[len("linee/"):-len(".json")] for rel in dati if rel.startswith("linee/")}
    for i in sorted(set(ids) - file_linee)[:10]:
        problemi.append(f"manca il file della linea {i}")
    for i in sorted(file_linee - set(ids))[:10]:
        problemi.append(f"file di linea non atteso: linee/{i}.json")
    if len(ids) != len(set(ids)):
        problemi.append("id di linea ripetuti in linee.json")
    rif, gen = man.get("rif"), man.get("gen")
    for rel, d in dati.items():
        if rel in FILE_DATI_V2 or rel.startswith("linee/"):
            if d.get("v") != 2:
                problemi.append(f"{rel}: v = {d.get('v')!r}, atteso 2")
            if d.get("rif") != rif:
                problemi.append(f"{rel}: rif {d.get('rif')!r} diverso dal manifest ({rif!r})")
            if gen is not None and d.get("gen") != gen:  # identificativo del giro (FORMATO.md), se il manifest lo ha
                problemi.append(f"{rel}: gen {d.get('gen')!r} diverso dal manifest ({gen!r})")
    if linee.get("date") != man.get("date"):
        problemi.append("le date di linee.json non sono quelle del manifest")
    if Path(c / "ferrovie.json").read_bytes() != FERROVIE.read_bytes():
        problemi.append("ferrovie.json diverso da quello del repo")
    o = oggi.isoformat()
    if rif != o:
        problemi.append(f"rif {rif} non e' oggi ({o})")
    if o not in man.get("date", []):
        problemi.append(f"oggi ({o}) non e' fra le date del manifest")
    feed = man.get("feed", {})
    if primo_feed not in feed:
        problemi.append(f"il feed {primo_feed} non e' nel manifest")
    else:
        stato = feed[primo_feed].get("date", {}).get(o)
        if stato != "ok":
            problemi.append(f"il feed {primo_feed} non ha gli orari di oggi (stato {stato!r})")
    for nome, f in feed.items():
        stato = f.get("date", {}).get(o)
        riep.righe_feed.append(f"| {nome} | {f.get('data')} | {f.get('linee')} | {f.get('fermate')} | {stato} |")
        if nome != primo_feed and stato != "ok":
            riep.avvisi.append(f"il feed {nome} non ha gli orari di oggi (stato {stato!r})")
    if not fermate.get("f"):
        problemi.append("fermate.json senza fermate")
    return man, linee


def controlla_pubblicazione(cartella, riep):
    """La cartella da pubblicare, intera: solo i file attesi (FILE_PUBBLICATI e linee/), pesi, versioni, e la stessa
    generazione dappertutto: manifest, linee.json, fermate.json, rete.json, indice.json e ogni file di linea con lo
    stesso gen (obbligatorio) e lo stesso rif. La lente non mischia file di generazioni diverse: una copia remota
    a meta' la farebbe ripiegare sulla copia nel sito, quindi non si pubblica. Ritorna True se tutto torna."""
    c = Path(cartella)
    problemi = []
    attesi = set(FILE_PUBBLICATI) | {"linee"}
    presenti = {p.name for p in c.iterdir()}
    problemi += [f"file non atteso nella cartella da pubblicare: {n}" for n in sorted(presenti - attesi)]
    problemi += [f"manca {n} nella cartella da pubblicare" for n in sorted(attesi - presenti)]
    if not problemi:
        man = leggi_json(c / "manifest.json")
        gen, rif = man.get("gen"), man.get("rif")
        if not (isinstance(gen, str) and len(gen) == 14 and gen.isdigit()):
            problemi.append(f"manifest.json senza gen valido ({gen!r})")
        for nome, v in (("rete.json", 3), ("indice.json", 3)):
            d = leggi_json(c / nome)
            peso = (c / nome).stat().st_size
            if d.get("v") != v:
                problemi.append(f"{nome}: v = {d.get('v')!r}, atteso {v}")
            if peso > (PESO_MAX_RETE if nome == "rete.json" else PESO_MAX_FILE):
                problemi.append(f"{nome} pesa {peso} byte, troppo")
        ids = [L["id"] for L in leggi_json(c / "linee.json").get("l", [])]
        file_linee = sorted(p.stem for p in (c / "linee").iterdir())
        if file_linee != sorted(ids):
            problemi.append("i file di linea non sono uno per ogni linea di linee.json")
        for rel in ["manifest.json", "linee.json", "fermate.json", "rete.json", "indice.json"] + [f"linee/{i}.json" for i in file_linee]:
            d = leggi_json(c / rel)
            if d.get("gen") != gen:
                problemi.append(f"{rel}: gen {d.get('gen')!r} diverso dal manifest ({gen!r})")
            if d.get("rif") != rif:
                problemi.append(f"{rel}: rif {d.get('rif')!r} diverso dal manifest ({rif!r})")
            if len(problemi) > 20:
                break
    riep.problemi += problemi[:20]
    return not problemi


# ---------------------------------------------------------------- confronto con la generazione precedente


def gruppi_corse(plinee, nlinee, d):
    """Corse della data d nelle due generazioni, per feed, per tipo di linea e per gestore:
    {(feed, "feed" | "tipo" | "gestore", valore): [prima, dopo]}. Contano solo le linee che in d hanno dati in
    tutte e due le generazioni: una linea con d in nd (dati assenti, per esempio il gestore oltre il suo orizzonte,
    o incerti) non entra da nessuna delle due parti, quindi non sembra un crollo. Una linea sparita conta zero
    dopo; una linea nuova conta zero prima."""
    P = {(L.get("fo"), L.get("id")): L for L in plinee.get("l", [])}
    N = {(L.get("fo"), L.get("id")): L for L in nlinee.get("l", [])}
    out = {}
    for chiave in sorted(set(P) | set(N), key=str):
        lp, ln = P.get(chiave), N.get(chiave)
        if any(L is not None and d in (L.get("nd") or {}) for L in (lp, ln)):
            continue
        prima = (lp.get("k") or {}).get(d, 0) if lp else 0
        dopo = (ln.get("k") or {}).get(d, 0) if ln else 0
        L = ln or lp
        for g in (("feed", ""), ("tipo", L.get("t")), ("gestore", L.get("a"))):
            v = out.setdefault((chiave[0],) + g, [0, 0])
            v[0] += prima
            v[1] += dopo
    return out


def scarica_json(url):
    r = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(r, timeout=TIMEOUT_PRECEDENTE_S) as risposta:
        return json.loads(risposta.read().decode("utf-8"))


def carica_precedente(spec, riep, log=stampa):
    """La generazione con cui confrontare: {"man", "linee" (o None), "come", "pubblicata", "ripiego"}, o None.
    pubblicata: e' quella chiesta con --precedente (di notte: quella online). ripiego: l'URL non ha risposto e
    si usa la copia interna (lo si dice con un avviso)."""
    def da_cartella(cartella, come, pubblicata, ripiego=False):
        cartella = Path(cartella)
        if not (cartella / "manifest.json").exists():
            return None
        try:
            man = leggi_json(cartella / "manifest.json")
        except (ValueError, UnicodeDecodeError):
            riep.avvisi.append(f"manifest di {come} illeggibile: niente confronto")
            return None
        try:
            linee = leggi_json(cartella / "linee.json")
        except (OSError, ValueError, UnicodeDecodeError):
            linee = None
        return {"man": man, "linee": linee, "come": come, "pubblicata": pubblicata, "ripiego": ripiego}

    if spec and urllib.parse.urlparse(str(spec)).scheme in ("http", "https"):
        base = str(spec) if str(spec).endswith("/") else str(spec) + "/"
        try:
            man = scarica_json(base + "manifest.json")
            if not isinstance(man, dict):
                raise ValueError("il manifest non e' un oggetto")
        except (urllib.error.URLError, OSError, ValueError) as e:
            riep.avvisi.append(f"la generazione pubblicata non risponde ({base}manifest.json: {e}): il confronto e' "
                               "fatto con la copia interna del repository, che puo' essere vecchia")
            log(f"[confronto] {base}manifest.json non raggiungibile: {e}")
            return da_cartella(TPL_INTERNA, "la copia interna data/tpl/", False, ripiego=True)
        try:
            linee = scarica_json(base + "linee.json?g=" + urllib.parse.quote(str(man.get("generato", ""))))
        except (urllib.error.URLError, OSError, ValueError) as e:
            riep.avvisi.append(f"linee.json pubblicato non risponde ({e}): corse confrontate solo sui totali")
            linee = None
        return {"man": man, "linee": linee, "come": f"la generazione pubblicata ({base})", "pubblicata": True,
                "ripiego": False}
    if spec:
        return da_cartella(spec, f"la cartella {spec}", True)
    return da_cartella(TPL_INTERNA, "la copia interna data/tpl/", True)


def calo(prima, dopo):
    return (prima - dopo) / prima if prima else 0.0


def percento(x):
    return f"{100 * x + 0.0:+.1f}%".replace(".", ",").replace("-0,0%", "+0,0%")


def ultima_data_con_orari(man):
    """L'ultima data con orari del primo feed della generazione (di norma roma), o None."""
    feed = man.get("feed") or {}
    if not feed:
        return None
    stati = next(iter(feed.values())).get("date") or {}
    ok = sorted(d for d, s in stati.items() if s == "ok")
    return ok[-1] if ok else None


def scadenza(prec, oggi, riep):
    """Fino a quando arrivano gli orari della generazione che resta online se non si pubblica."""
    if prec is None:
        riep.online.append("nessuna generazione precedente nota: non so cosa c'e' online")
        return
    man = prec["man"]
    ultima = ultima_data_con_orari(man)
    nome = next(iter(man.get("feed") or {"?": 0}))
    if prec["ripiego"]:
        riep.online.append("la generazione pubblicata non risponde: non so fino a quando ha orari. La copia interna "
                           f"del repository ha orari di {nome} fino al {ultima}")
        return
    chi = "la generazione pubblicata" if prec["pubblicata"] else prec["come"]
    if ultima is None:
        riep.online.append(f"{chi} (rif {man.get('rif')}) non ha date con orari")
        return
    giorni = (datetime.date.fromisoformat(ultima) - oggi).days + 1
    if giorni > 0:
        riep.online.append(f"{chi} (rif {man.get('rif')}, generata {man.get('generato')}) ha orari di {nome} fino al "
                           f"{ultima} compreso: restano {giorni} giorni, oggi compreso; dopo, la lente nasconde gli orari")
    else:
        riep.online.append(f"{chi} (rif {man.get('rif')}) ha orari di {nome} solo fino al {ultima}: gli orari sono "
                           "gia' scaduti e la lente li nasconde")


def confronta(prec, man, linee, riep):
    """Aggiunge a riep i problemi (crolli), le righe del confronto e un avviso quando le corse non si possono
    confrontare (allora l'esito non e' mai 0)."""
    pman, plinee, come = prec["man"], prec["linee"], prec["come"]
    n_problemi = len(riep.problemi)
    riep.confronto.append(f"generazione di confronto, {come}: rif {pman.get('rif')}, generata {pman.get('generato')}")
    if pman.get("v") != man.get("v"):
        riep.confronto.append(f"formato diverso (v {pman.get('v')} contro {man.get('v')}): confronto saltato")
        riep.avvisi.append("generazione precedente di un altro formato: corse non confrontate")
        return
    if str(man.get("rif")) < str(pman.get("rif")):
        riep.problemi.append(f"la generazione nuova (rif {man.get('rif')}) e' piu' vecchia di quella precedente "
                             f"(rif {pman.get('rif')})")
    pfeed, nfeed = pman.get("feed", {}), man.get("feed", {})
    for nome in pfeed:
        if nome not in nfeed:
            riep.confronto.append(f"{nome}: c'era nella generazione precedente, in questa no")
    comuni = [n for n in nfeed if n in pfeed]
    for nome in comuni:
        perse = [d for d in man.get("date", []) if pfeed[nome].get("date", {}).get(d) == "ok"
                 and nfeed[nome].get("date", {}).get(d) != "ok"]
        if perse:
            riep.avvisi.append(f"{nome}: senza orari in date che prima li avevano ({', '.join(perse)})")
        for chiave, soglia in (("linee", CALO_MAX_LINEE), ("fermate", CALO_MAX_FERMATE)):
            a, b = int(pfeed[nome].get(chiave) or 0), int(nfeed[nome].get(chiave) or 0)
            riep.confronto.append(f"{nome}, {chiave}: {a} -> {b} ({percento(-calo(a, b))})")
            if calo(a, b) > soglia:
                riep.problemi.append(f"{nome}: {chiave} da {a} a {b}, calo oltre il {round(100 * soglia)}%")
    if plinee is not None:
        per_data = {}
        for nome in comuni:
            date = [d for d in man.get("date", []) if pfeed[nome].get("date", {}).get(d) == "ok"
                    and nfeed[nome].get("date", {}).get(d) == "ok"]
            if not date:
                riep.confronto.append(f"{nome}, corse: nessuna data in comune con orari")
                riep.avvisi.append(f"{nome}: nessuna data con orari in comune con la generazione precedente, corse non confrontate")
                continue
            orizzonte = nfeed[nome].get("gestori") or {}
            peggiore = {"feed": None, "gruppo": None}
            for d in date:
                if d not in per_data:
                    per_data[d] = gruppi_corse(plinee, linee, d)
                for (fo, tipo, valore), (a, b) in sorted(per_data[d].items(), key=str):
                    if fo != nome:
                        continue
                    if tipo == "feed":
                        soglia, etichetta = CALO_MAX_CORSE, nome
                    else:
                        if a < MIN_CORSE_GRUPPO or (tipo == "gestore" and orizzonte.get(valore, d) < d):
                            continue
                        soglia, etichetta = CALO_MAX_GRUPPO, f"{nome}, {tipo} {valore}"
                    quale = "feed" if tipo == "feed" else "gruppo"
                    if peggiore[quale] is None or calo(a, b) > peggiore[quale][0]:
                        peggiore[quale] = (calo(a, b), d, a, b, etichetta)
                    if calo(a, b) > soglia:
                        riep.problemi.append(f"{etichetta}: corse del {d} da {a} a {b}, calo oltre il {round(100 * soglia)}%")
            for quale, testo in (("feed", "corse"), ("gruppo", "corse per tipo e gestore")):
                w = peggiore[quale]
                if w:
                    riep.confronto.append(f"{nome}, {testo}: {len(date)} date in comune, la variazione peggiore "
                                          f"{'' if quale == 'feed' else w[4].split(', ', 1)[1] + ' '}il {w[1]} ({w[2]} -> {w[3]}, {percento(-w[0])})")
    elif set(pfeed) == set(nfeed):
        pt, nt = pman.get("conteggi", {}).get("corse", {}), man.get("conteggi", {}).get("corse", {})
        date = [d for d in man.get("date", []) if d in pt and d in nt
                and all(pfeed[n].get("date", {}).get(d) == "ok" and nfeed[n].get("date", {}).get(d) == "ok" for n in nfeed)]
        for d in date:
            if calo(pt[d], nt[d]) > CALO_MAX_CORSE:
                riep.problemi.append(f"corse del {d} da {pt[d]} a {nt[d]}, calo oltre il {round(100 * CALO_MAX_CORSE)}%")
        riep.confronto.append(f"corse confrontate solo sui totali ({len(date)} date in comune)")
        if not date:
            riep.avvisi.append("nessuna data con orari in comune con la generazione precedente: corse non confrontate")
        else:
            riep.avvisi.append("linee.json della generazione precedente non disponibile: corse confrontate solo sui "
                               "totali, non per feed, tipo e gestore")
    else:
        riep.confronto.append("corse non confrontate: linee.json precedente non disponibile e feed diversi")
        riep.avvisi.append("corse non confrontate con la generazione precedente (linee.json non disponibile)")
    if len(riep.problemi) > n_problemi:
        riep.blocco_confronto = True


# ---------------------------------------------------------------- uscita


def sostituisci_cartella(nuova, out):
    """Mette la cartella nuova al posto di out: prima si sposta via quella vecchia, poi si rinomina la nuova."""
    out = Path(out)
    vecchia = out.parent / f".{out.name}.vecchia"
    if vecchia.exists():
        shutil.rmtree(vecchia)
    if out.exists():
        out.rename(vecchia)
    Path(nuova).rename(out)
    if vecchia.exists():
        shutil.rmtree(vecchia)


def aggiorna_copia_interna(cartella, tpl=None):
    """Aggiorna data/tpl/: linee/, linee.json, fermate.json, indice.json, poi manifest.json. Non tocca
    ferrovie.json (e' gia' identico) ne' FORMATO.md."""
    tpl = Path(tpl or TPL_INTERNA)
    cartella = Path(cartella)
    nuova = tpl / ".linee-nuova"
    vecchia = tpl / ".linee-vecchia"
    for d in (nuova, vecchia):
        if d.exists():
            shutil.rmtree(d)
    shutil.copytree(cartella / "linee", nuova)
    tmp = {}
    for nome in FILE_COPIA_INTERNA:
        t = tpl / f".{nome}.nuovo"
        shutil.copyfile(cartella / nome, t)
        tmp[nome] = t
    if (tpl / "linee").exists():
        (tpl / "linee").rename(vecchia)
    nuova.rename(tpl / "linee")
    for nome in FILE_COPIA_INTERNA:
        os.replace(tmp[nome], tpl / nome)
    if vecchia.exists():
        shutil.rmtree(vecchia)


def inattivita(ultimo, oggi, riep):
    """Giorni dall'ultimo commit sul ramo predefinito: GitHub spegne le corse programmate di un repository pubblico
    dopo 60 giorni senza attivita'. Il commit e' l'attivita' sicura (cos'altro conti, la documentazione non lo dice)."""
    giorni = (oggi - ultimo).days
    entro = ultimo + datetime.timedelta(days=INATTIVITA_MAX_GIORNI)
    riep.note.append(f"ultimo commit sul ramo predefinito: {ultimo}, {giorni} giorni fa")
    if giorni >= AVVISO_INATTIVITA_GIORNI:
        riep.avvisi.append(f"il repository e' senza commit da {giorni} giorni: a {INATTIVITA_MAX_GIORNI} giorni senza "
                           f"attivita' GitHub spegne l'aggiornamento notturno, senza avvisare qui. Serve un commit sul ramo "
                           f"predefinito entro il {entro}; se e' gia' spento, riattivarlo da Actions > aggiorna-trasporti > "
                           "Enable workflow")


def controlla_out(out):
    out = Path(out).resolve()
    tpl = TPL_INTERNA.resolve()
    if out == tpl or out in tpl.parents or tpl in out.parents:
        raise Uso(f"--out {out} tocca la copia interna {tpl}: per aggiornarla c'e' --aggiorna-copia")
    if out.exists() and (not out.is_dir() or (any(out.iterdir()) and not (out / "manifest.json").exists())):
        raise Uso(f"--out {out} esiste e non e' un'uscita di questo script (manca manifest.json): scegline un'altra")
    return out


# ---------------------------------------------------------------- ingresso


def aggiorna(a, riep, log=stampa):
    """Il lavoro. Ritorna il codice d'uscita; solleva NonPubblicabile o Uso."""
    nomi = [n.strip() for n in a.feed.split(",") if n.strip()]
    ignoti = [n for n in nomi if n not in pg.FEED]
    if not nomi or ignoti:
        raise Uso(f"feed sconosciuti {ignoti}: quelli registrati sono {', '.join(pg.FEED)}")
    nomi = [n for n in pg.FEED if n in nomi]  # ordine di registrazione: il primo non si salta mai
    primo = nomi[0]
    out = controlla_out(a.out) if a.out else None
    if not out and not a.aggiorna_copia:
        raise Uso("serve --out <cartella> (la cartella da pubblicare) o --aggiorna-copia")
    adesso = pg.ora_di_roma()
    oggi = datetime.date.fromisoformat(a.data) if a.data else adesso.date()
    riep.testa["Data di riferimento"] = oggi.isoformat() + ("" if not a.data else " (da --data)")
    riep.testa["Avviato"] = adesso.isoformat()
    riep.testa["Feed chiesti"] = ", ".join(nomi)
    if a.data and oggi != adesso.date():
        riep.note.append(f"data forzata con --data: {oggi}, oggi a Roma e' {adesso.date()}")
    if a.ultimo_commit:
        inattivita(datetime.date.fromisoformat(a.ultimo_commit), oggi, riep)
    prec = carica_precedente(a.precedente, riep, log)  # prima di tutto: serve anche a dire quando scade cio' che e' online
    scadenza(prec, oggi, riep)
    grezzi = Path(a.grezzi)
    disponibili = []  # i feed passati a prepara_gtfs.py
    for n in nomi:
        if a.scarica:
            motivo = scarica_feed(n, grezzi, log)
        else:
            motivo = None if pg.ha_feed(grezzi / n) else f"nessuno zip in {grezzi / n}"
        if motivo:
            riep.saltati[n] = motivo
            if n == primo:
                raise NonPubblicabile((None, None, f"il feed {n} manca ({motivo}): senza non si pubblica"))
            if pg.ha_feed(grezzi / n):
                # scaricamento fallito ma c'e' uno zip vecchio: prepara_gtfs.py lo leggerebbe, quindi il feed non si passa
                continue
        # un feed senza zip si passa lo stesso: prepara_gtfs.py lo salta e lo scrive in manifest.saltati
        disponibili.append(n)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        appoggio = out.parent / f".{out.name}.nuova"
        if appoggio.exists():
            shutil.rmtree(appoggio)
        appoggio.mkdir()
    else:
        appoggio = Path(tempfile.mkdtemp(prefix="aggiorna_trasporti-"))
    try:
        passo_gtfs(grezzi, disponibili, oggi, appoggio, log)
        shutil.copyfile(FERROVIE, appoggio / "ferrovie.json")
        man, linee = controlla_cartella(appoggio, oggi, primo, riep)
        if man is not None:
            riep.testa["Generato"] = man.get("generato")
            for n, (nome, motivo) in voci_saltati(man).items():
                riep.nomi[n] = nome
                riep.saltati.setdefault(n, f"saltato da prepara_gtfs.py: {motivo}")
            for n in disponibili:
                if n not in man.get("feed", {}) and n not in riep.saltati:
                    riep.saltati[n] = "chiesto ma assente dal manifest"
            if a.senza_confronto:
                riep.confronto.append("saltato su richiesta (--senza-confronto)")
                riep.avvisi.append("pubblicato senza confronto con la generazione precedente (--senza-confronto)")
            elif prec is None:
                riep.confronto.append("nessuna generazione precedente: confronto saltato")
                riep.avvisi.append("nessuna generazione precedente con cui confrontare: corse non confrontate")
            else:
                confronta(prec, man, linee, riep)
        if riep.problemi:
            return NON_PUBBLICABILE
        # indice e rete dai dati nuovi; se uno dei due si ferma non si scrive niente da nessuna parte
        passo_indice(appoggio, log)
        controlla_indice(appoggio, man)
        passo_rete(appoggio, log)
        if not controlla_pubblicazione(appoggio, riep):
            return NON_PUBBLICABILE
        riep.note.append(f"generazione {man.get('gen')}: manifest, rete.json, indice.json e {len(linee.get('l', []))} file di linea")
        if a.aggiorna_copia:
            aggiorna_copia_interna(appoggio)
            riep.note.append("copia interna data/tpl/ aggiornata, con l'indice per quartiere rigenerato")
        if out:
            sostituisci_cartella(appoggio, out)
            riep.note.append(f"cartella da pubblicare: {out}")
        return FEED_SALTATO if (riep.saltati or riep.avvisi) else OK
    finally:
        if appoggio.exists():
            shutil.rmtree(appoggio)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Aggiorna i dati della lente Trasporti (vedi il docstring per controlli e codici d'uscita)")
    ap.add_argument("--grezzi", required=True, help="cartella dei feed: una sottocartella per feed con lo zip")
    ap.add_argument("--scarica", action="store_true", help="scarica i feed nella cartella dei grezzi (senza: usa quelli presenti)")
    ap.add_argument("--feed", default=",".join(pg.FEED), help=f"feed da generare, separati da virgola (default: {','.join(pg.FEED)})")
    ap.add_argument("--out", help="cartella da pubblicare (viene sostituita solo se tutto torna)")
    ap.add_argument("--aggiorna-copia", action="store_true", help="aggiorna anche la copia interna data/tpl/")
    ap.add_argument("--data", help="data di riferimento AAAA-MM-GG (default: oggi a Roma)")
    ap.add_argument("--precedente", help="URL della cartella tpl/ pubblicata, o una cartella (default: data/tpl/)")
    ap.add_argument("--senza-confronto", action="store_true", help="non confrontare con la generazione precedente")
    ap.add_argument("--riepilogo", help="scrive il riepilogo anche in questo file")
    ap.add_argument("--ultimo-commit", help="data AAAA-MM-GG dell'ultimo commit sul ramo predefinito: avvisa quando si "
                                            f"avvicinano i {INATTIVITA_MAX_GIORNI} giorni senza attivita'")
    a = ap.parse_args(argv)
    riep = Riepilogo()
    try:
        codice = aggiorna(a, riep)
    except Uso as e:
        riep.problemi.append(str(e))
        codice = USO
    except NonPubblicabile as e:
        passo, coda, motivo = e.args[0]
        riep.problemi.append(motivo)
        if coda:
            riep.coda = (passo, coda)
        codice = NON_PUBBLICABILE
    except Exception as e:  # noqa: BLE001 - un errore imprevisto non pubblica, ma il riepilogo esce lo stesso
        riep.problemi.append(f"errore imprevisto: {type(e).__name__}: {e}")
        codice = NON_PUBBLICABILE
    testo = riep.testo(codice)
    stampa("")
    stampa(testo)
    if a.riepilogo:
        Path(a.riepilogo).write_text(testo, encoding="utf-8")
    return codice


if __name__ == "__main__":
    sys.exit(main())
