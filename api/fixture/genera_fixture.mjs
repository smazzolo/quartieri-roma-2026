// Ritaglia i tre feed GTFS-RT veri in fixture piccole per i test (sotto 60 KB in tutto).
//
//   node api/fixture/genera_fixture.mjs <cartella con i .pb scaricati> [cartella di uscita]
//
// La cartella d'ingresso deve avere vehicle_positions.pb, trip_updates.pb e
// service_alerts.pb (scaricati da romamobilita.it, vedi api/README.md). Le fixture si
// scrivono in api/fixture/ (o nella cartella indicata) con lo stesso nome.
//
// Non si ricodifica niente: dal FeedMessage si copiano i byte dell'header e delle entita'
// scelte cosi' come sono, quindi le fixture sono protobuf veri della fonte. Scelta:
//   - mezzi delle linee LINEE (bus 64 e 451, tram 8), i primi 2 senza linea, i primi 3 con
//     bearing, e le corse che hanno due mezzi (la stessa corsa su due vetture);
//   - le corse (trip_updates) di quei mezzi;
//   - gli avvisi su LINEE, piu' altri fino a AVVISI_MAX.
// Dopo, rifare il riferimento con api/fixture/riferimento.py (vedi il suo commento).
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { _interni: I } = require("../vivo.js");

const LINEE = new Set(["64", "451", "8"]);
const AVVISI_MAX = 12;

const [, , ingresso, uscitaArg] = process.argv;
if (!ingresso) {
  console.error("uso: node api/fixture/genera_fixture.mjs <cartella .pb> [uscita]");
  process.exit(2);
}
const uscita = uscitaArg || dirname(fileURLToPath(import.meta.url));
mkdirSync(uscita, { recursive: true });

// Divide un FeedMessage in header (byte grezzi) ed entita' (byte grezzi, tag compreso).
function dividi(buf) {
  const r = new I.Lettore(buf);
  let header = null;
  const entita = [];
  while (r.p < buf.length) {
    const inizio = r.p;
    const tag = r.varint();
    const n = Math.floor(tag / 8), tipo = tag & 7;
    r.salta(tipo);
    const pezzo = buf.subarray(inizio, r.p);
    if (n === 1) header = pezzo;
    else if (n === 2) entita.push(pezzo);
  }
  return { header, entita };
}

function scrivi(nome, header, pezzi) {
  const out = Buffer.concat([header, ...pezzi]);
  writeFileSync(join(uscita, nome), out);
  console.log(nome, pezzi.length, "entita'", out.length, "byte");
}

const vp = dividi(readFileSync(join(ingresso, "vehicle_positions.pb")));
const tu = dividi(readFileSync(join(ingresso, "trip_updates.pb")));
const sa = dividi(readFileSync(join(ingresso, "service_alerts.pb")));

// Ogni pezzo e' gia' un FeedMessage valido con una sola entita': si decodifica cosi'.
const mezzoDi = (p) => I.decodificaPosizioni(p).mezzi[0];
const corsaDi = (p) => I.decodificaCorse(p).corse[0];
const avvisoDi = (p) => I.decodificaAvvisi(p).avvisi[0];

const perCorsa = new Map();
for (const p of vp.entita) {
  const m = mezzoDi(p);
  if (m && m.corsa) perCorsa.set(m.corsa, (perCorsa.get(m.corsa) || 0) + 1);
}
let senzaLinea = 0, conBearing = 0;
const sceltiVp = [], corse = new Set();
for (const p of vp.entita) {
  const m = mezzoDi(p);
  if (!m) continue;
  let prendi = LINEE.has(m.linea) || perCorsa.get(m.corsa) > 1;
  if (!m.linea && senzaLinea < 2) { prendi = true; senzaLinea++; }
  if (!prendi && m.bearing !== null && conBearing < 3) { prendi = true; conBearing++; }
  if (prendi) { sceltiVp.push(p); if (m.corsa) corse.add(m.corsa); }
}
const sceltiTu = tu.entita.filter((p) => { const c = corsaDi(p); return c && corse.has(c.corsa); });
const sceltiSa = [];
for (const p of sa.entita) { const a = avvisoDi(p); if (a && a.linee.some((l) => LINEE.has(l))) sceltiSa.push(p); }
for (const p of sa.entita) { if (sceltiSa.length >= AVVISI_MAX) break; if (!sceltiSa.includes(p)) sceltiSa.push(p); }

scrivi("vehicle_positions.pb", vp.header, sceltiVp);
scrivi("trip_updates.pb", tu.header, sceltiTu);
scrivi("service_alerts.pb", sa.header, sceltiSa);
