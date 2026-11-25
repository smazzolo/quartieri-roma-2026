"""Riferimento per i test del decoder: legge i tre .pb con la libreria ufficiale
gtfs-realtime-bindings e scrive, compressi, i soli campi che usa api/vivo.js.

    python3 -I api/fixture/riferimento.py api/fixture api/fixture/riferimento.json.gz

Serve un Python con `pip install gtfs-realtime-bindings` (non e' una dipendenza del sito:
si usa solo per rifare questo file quando cambiano le fixture). api/vivo.test.mjs confronta
il decoder scritto a mano con questo file, campo per campo.

Forma (liste compatte, un "assente" e' null; direction_id assente = -1):
  posizioni: {t, mezzi: [[corsa, linea, dir, lat, lon, bearing, ts, palina, seq, stato, vid, vettura]]}
  corse:     {t, corse: [[corsa, linea, dir, vid, vettura, ritardo,
                          [[seq, palina, arr_ritardo, arr_ora, par_ritardo, par_ora, rel]]]]}
  avvisi:    {t, avvisi: [[id, [[da, a]], linee, paline, causa, effetto, titolo, testo]]}
"""
import gzip
import json
import sys
from pathlib import Path

from google.transit import gtfs_realtime_pb2 as g


def leggi(cartella, nome):
    f = g.FeedMessage()
    f.ParseFromString((Path(cartella) / f"{nome}.pb").read_bytes())
    return f


def opz(msg, campo):
    return getattr(msg, campo) if msg.HasField(campo) else None


def corsa(td):
    return [td.trip_id, td.route_id, td.direction_id if td.HasField("direction_id") else -1]


def evento(msg, campo):
    if not msg.HasField(campo):
        return [None, None]
    e = getattr(msg, campo)
    return [opz(e, "delay"), opz(e, "time")]


def tradotto(ts):
    if not ts.translation:
        return None
    for t in ts.translation:
        if t.language.lower().startswith("it"):
            return t.text
    return ts.translation[0].text


def main(cartella, uscita):
    vp, tu, sa = (leggi(cartella, n) for n in ("vehicle_positions", "trip_updates", "service_alerts"))
    mezzi = []
    for e in vp.entity:
        if not e.HasField("vehicle") or e.is_deleted:
            continue
        v = e.vehicle
        p = v.position
        mezzi.append(corsa(v.trip) + [
            p.latitude if v.HasField("position") else None,
            p.longitude if v.HasField("position") else None,
            opz(p, "bearing") if v.HasField("position") else None,
            v.timestamp, v.stop_id, v.current_stop_sequence, v.current_status,
            v.vehicle.id, v.vehicle.label])
    corse = []
    for e in tu.entity:
        if not e.HasField("trip_update") or e.is_deleted:
            continue
        u = e.trip_update
        fermate = [[opz(s, "stop_sequence"), s.stop_id] + evento(s, "arrival") + evento(s, "departure")
                   + [s.schedule_relationship] for s in u.stop_time_update]
        corse.append(corsa(u.trip) + [u.vehicle.id, u.vehicle.label, opz(u, "delay"), fermate])
    avvisi = []
    for e in sa.entity:
        if not e.HasField("alert") or e.is_deleted:
            continue
        a = e.alert
        avvisi.append([
            e.id,
            [[p.start, p.end] for p in a.active_period],
            [i.route_id for i in a.informed_entity if i.HasField("route_id")],
            [i.stop_id for i in a.informed_entity if i.HasField("stop_id")],
            opz(a, "cause"), opz(a, "effect"),
            tradotto(a.header_text), tradotto(a.description_text)])
    dati = {
        "posizioni": {"t": vp.header.timestamp, "mezzi": mezzi},
        "corse": {"t": tu.header.timestamp, "corse": corse},
        "avvisi": {"t": sa.header.timestamp, "avvisi": avvisi},
    }
    testo = json.dumps(dati, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    Path(uscita).write_bytes(gzip.compress(testo, 9, mtime=0))
    print(uscita, len(mezzi), "mezzi,", len(corse), "corse,", len(avvisi), "avvisi")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("uso: python3 -I api/fixture/riferimento.py <cartella .pb> <uscita.json.gz>")
    main(sys.argv[1], sys.argv[2])
