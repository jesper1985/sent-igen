#!/usr/bin/env python3
"""
Hämtar tåg från Trafikverkets öppna API för linjerna i LINJER nedan
(Öresundståg Helsingborg C–Malmö C och genomgående Pågatåg Ystad–Helsingborg C),
räknar ut förseningen vid ankomst och sparar resultatet i data/ (en fil per månad).

Användning:
    TRAFIKVERKET_API_KEY=din-nyckel python3 hamta.py                 # idag
    TRAFIKVERKET_API_KEY=din-nyckel python3 hamta.py 2026-11-28      # ett visst datum
    TRAFIKVERKET_API_KEY=din-nyckel python3 hamta.py --dagar 3       # idag + 2 dagar bakåt
    python3 hamta.py 2026-11-30 --mock exempel/svar.json             # testa utan API

Bara Pythons standardbibliotek används, inga paket behöver installeras.
"""
import argparse
import json
import os
import sys
import unicodedata
import urllib.request
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------- inställningar
API_URL = "https://api.trafikinfo.trafikverket.se/v2/data.json"
TZ = ZoneInfo("Europe/Stockholm")

# Trafikverkets stationssignaturer
STATIONER = {"Hb": "Helsingborg C", "Mc": "Malmö C", "Y": "Ystad"}

# Linjer som bevakas. Båda riktningarna tas med automatiskt.
# Bara tåg som går hela sträckan utan byte (samma tågnummer) räknas.
LINJER = [
    {"produkt": "Öresundståg", "stationer": ("Hb", "Mc")},
    {"produkt": "Pågatåg",     "stationer": ("Y", "Hb")},
]

# Tidsfönster för AVGÅNG från startstationen (lokal tid, båda gränserna inkluderade)
TIDSFONSTER = [(time(7, 0), time(10, 0)), (time(15, 0), time(19, 0))]

# Datan sparas en fil per månad (data/2026-11.json) så att sidorna bara laddar det de behöver.
# data/index.json listar månaderna och när datan senast hämtades.
DATAMAPP = Path(__file__).parent / "data"
INDEXFIL = DATAMAPP / "index.json"
GAMMAL_FIL = DATAMAPP / "forseningar.json"   # äldre format med allt i en fil
GAMMAL_STATUS = DATAMAPP / "status.json"


# ---------------------------------------------------------------- API
def bygg_fraga(nyckel: str, dag: date) -> str:
    """XML-fråga: alla annonserade tåghändelser på de bevakade stationerna under dagen."""
    start = datetime.combine(dag, time(5, 0), TZ).isoformat(timespec="milliseconds")
    slut = datetime.combine(dag, time(23, 0), TZ).isoformat(timespec="milliseconds")
    falt = [
        "AdvertisedTrainIdent", "ActivityType", "LocationSignature",
        "AdvertisedTimeAtLocation", "EstimatedTimeAtLocation", "TimeAtLocation",
        "Canceled", "Deviation", "ProductInformation", "ScheduledDepartureDateTime",
        "ToLocation",
    ]
    include = "".join(f"<INCLUDE>{f}</INCLUDE>" for f in falt)
    signaturer = sorted({s for l in LINJER for s in l["stationer"]})
    stationsfilter = "".join(f'<EQ name="LocationSignature" value="{s}" />' for s in signaturer)
    return f"""<REQUEST>
  <LOGIN authenticationkey="{nyckel}" />
  <QUERY objecttype="TrainAnnouncement" schemaversion="1.9" orderby="AdvertisedTimeAtLocation">
    <FILTER>
      <AND>
        <OR>{stationsfilter}</OR>
        <EQ name="Advertised" value="true" />
        <GT name="AdvertisedTimeAtLocation" value="{start}" />
        <LT name="AdvertisedTimeAtLocation" value="{slut}" />
      </AND>
    </FILTER>
    {include}
  </QUERY>
</REQUEST>"""


def hamta_fran_api(nyckel: str, dag: date) -> list[dict]:
    req = urllib.request.Request(
        API_URL,
        data=bygg_fraga(nyckel, dag).encode("utf-8"),
        headers={"Content-Type": "text/xml; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as svar:
        data = json.load(svar)
    return data["RESPONSE"]["RESULT"][0].get("TrainAnnouncement", [])


# ---------------------------------------------------------------- bearbetning
def tid(s):
    return datetime.fromisoformat(s).astimezone(TZ) if s else None


def norm(s) -> str:
    """Jämförbar text: samma unicode-form, små bokstäver."""
    return unicodedata.normalize("NFC", str(s or "")).casefold()


def produkter(a: dict) -> list[str]:
    ut = []
    for p in (a or {}).get("ProductInformation") or []:
        ut.append(p.get("Description") if isinstance(p, dict) else p)
    return [str(x) for x in ut if x]


def ar_produkt(a: dict, produkt: str) -> bool:
    return any(norm(produkt) in norm(p) for p in produkter(a))


def i_tidsfonster(t: datetime) -> bool:
    k = t.time()
    return any(fran <= k <= till for fran, till in TIDSFONSTER)


def ersattning(forsening, installt):
    """Skånetrafikens prisavdrag: 50 % vid 20–39 min, 75 % vid 40–59, 100 % vid 60+.
    För inställda tåg är forsening den beräknade förseningen med nästa tåg."""
    if forsening is None:
        return "Möjlig" if installt else None   # inställt men nästa tåg inte framme än
    if installt and forsening < 20:
        return None
    if forsening >= 60:
        return "100 %"
    if forsening >= 40:
        return "75 %"
    if forsening >= 20:
        return "50 %"
    return None


def avvikelser(*annonser):
    texter = []
    for a in annonser:
        for d in (a or {}).get("Deviation") or []:
            t = d.get("Description") if isinstance(d, dict) else d  # äldre schema: strängar
            if t and t not in texter:
                texter.append(t)
    return texter


# Tåg som gäller på Skånetrafikens biljetter och kan vara alternativ när ett tåg ställs in
ALTERNATIV_PRODUKTER = ("Öresundståg", "Pågatåg")


def hitta_alternativ(index: dict, fran: str, till: str, efter: datetime, utom: str):
    """Nästa tåg som faktiskt gick fran → till för den som stod på perrongen vid 'efter'.
    Returnerar det som kom fram tidigast, eller None om inget hunnit fram än."""
    bast = None
    for (tagnr, _), h in index.items():
        if tagnr == utom:
            continue
        avg, ank = h.get((fran, "Avgang")), h.get((till, "Ankomst"))
        if not avg or not ank or avg.get("Canceled") or ank.get("Canceled"):
            continue
        if not any(ar_produkt(avg, p) for p in ALTERNATIV_PRODUKTER):
            continue
        plan_avg, plan_ank = tid(avg["AdvertisedTimeAtLocation"]), tid(ank["AdvertisedTimeAtLocation"])
        if plan_ank <= plan_avg:
            continue
        gick = tid(avg.get("TimeAtLocation")) or plan_avg
        if gick < efter or plan_avg > efter + timedelta(hours=3):
            continue
        kom = tid(ank.get("TimeAtLocation"))
        if not kom:
            continue
        if bast is None or kom < bast[0]:
            bast = (kom, tagnr, avg, plan_avg)
    if not bast:
        return None
    kom, tagnr, avg, plan_avg = bast
    return {"tag": tagnr, "produkt": next((p for p in ALTERNATIV_PRODUKTER if ar_produkt(avg, p)), ""),
            "avgang": plan_avg.strftime("%H:%M"), "ankomst": kom.strftime("%H:%M"), "_kom": kom}


def bearbeta(annonser: list[dict], dag: date) -> list[dict]:
    """Paret ihop avgång vid startstation med ankomst vid slutstation för varje tåg."""
    # index[(tågnr, avgångsdatum)][(station, aktivitet)] = annons
    index: dict = {}
    for a in annonser:
        nyckel = (a["AdvertisedTrainIdent"], a.get("ScheduledDepartureDateTime", "")[:10])
        index.setdefault(nyckel, {})[(a["LocationSignature"], a["ActivityType"])] = a

    # varje linje i båda riktningarna: (linje, från, till)
    riktningar = [(l, f, t) for l in LINJER for f, t in (l["stationer"], l["stationer"][::-1])]

    resor = []
    for (tagnr, _), h in index.items():
        for linje, fran, till in riktningar:
            avg = h.get((fran, "Avgang"))
            ank = h.get((till, "Ankomst"))
            if not avg or not ank or not ar_produkt(avg, linje["produkt"]):
                continue
            plan_avg, plan_ank = tid(avg["AdvertisedTimeAtLocation"]), tid(ank["AdvertisedTimeAtLocation"])
            if plan_ank <= plan_avg:          # fel riktning
                continue
            if plan_avg.date() != dag or not i_tidsfonster(plan_avg):
                continue

            faktisk_avg, faktisk_ank = tid(avg.get("TimeAtLocation")), tid(ank.get("TimeAtLocation"))
            installt = bool(avg.get("Canceled") or ank.get("Canceled"))
            if not installt and not faktisk_ank and plan_ank > datetime.now(TZ):
                continue   # tåget har inte kommit fram än – hämtas vid nästa körning
            forsening = None
            if faktisk_ank and not installt:
                forsening = int((faktisk_ank - plan_ank).total_seconds() // 60)

            # Inställt: räkna förseningen med nästa tåg som faktiskt gick samma sträcka
            alternativ, beraknad = None, None
            if installt:
                alternativ = hitta_alternativ(index, fran, till, plan_avg, tagnr)
                if alternativ:
                    beraknad = max(0, int((alternativ.pop("_kom") - plan_ank).total_seconds() // 60))

            if installt:
                status = "inställt"
            elif forsening is None:
                status = "uppgift saknas"
            else:
                status = "ankommet"

            resor.append({
                "id": f"{dag.isoformat()}_{tagnr}_{fran}-{till}",
                "datum": dag.isoformat(),
                "produkt": linje["produkt"],
                "tag": tagnr,
                "fran": STATIONER[fran],
                "till": STATIONER[till],
                "planerad_avgang": plan_avg.strftime("%H:%M"),
                "faktisk_avgang": faktisk_avg.strftime("%H:%M") if faktisk_avg else None,
                "planerad_ankomst": plan_ank.strftime("%H:%M"),
                "faktisk_ankomst": faktisk_ank.strftime("%H:%M") if faktisk_ank else None,
                "forsening_min": forsening,
                "installt": installt,
                "status": status,
                "ersattning": ersattning(beraknad if installt else forsening, installt),
                "avvikelser": avvikelser(avg, ank),
                "alternativ": alternativ,                  # nästa tåg vid inställt
                "beraknad_forsening_min": beraknad,        # försening med det tåget
            })
    return sorted(resor, key=lambda r: (r["fran"], r["planerad_avgang"]))


# ---------------------------------------------------------------- lagring
def manadsfil(manad: str) -> Path:
    return DATAMAPP / f"{manad}.json"


def las(fil: Path) -> list[dict]:
    return json.loads(fil.read_text("utf-8")) if fil.exists() else []


def skriv(fil: Path, lista: list[dict]) -> None:
    lista = sorted(lista, key=lambda r: (r["datum"], r["planerad_avgang"]), reverse=True)
    # tomma fält (None, [], False) sparas inte – sidorna tolkar saknat fält som tomt
    lista = [{k: v for k, v in r.items() if not (v is None or v is False or v == [])} for r in lista]
    fil.write_text(json.dumps(lista, ensure_ascii=False, separators=(",", ":")), "utf-8")


def migrera() -> None:
    """Flytta data från den gamla filen (allt i en) till en fil per månad."""
    if not GAMMAL_FIL.exists():
        return
    per_manad: dict = {}
    for r in las(GAMMAL_FIL):
        per_manad.setdefault(r["datum"][:7], []).append(r)
    for manad, rader in per_manad.items():
        alla = {r["id"]: r for r in las(manadsfil(manad))}
        for r in rader:
            alla.setdefault(r["id"], r)
        skriv(manadsfil(manad), list(alla.values()))
    GAMMAL_FIL.unlink()
    GAMMAL_STATUS.unlink(missing_ok=True)
    print(f"Migrerade {sum(len(v) for v in per_manad.values())} resor till {len(per_manad)} månadsfiler")


def spara(nya: list[dict]) -> tuple[int, int]:
    DATAMAPP.mkdir(parents=True, exist_ok=True)
    per_manad: dict = {}
    for r in nya:
        per_manad.setdefault(r["datum"][:7], []).append(r)
    tillagda = 0
    for manad, rader in per_manad.items():
        alla = {r["id"]: r for r in las(manadsfil(manad))}
        tillagda += sum(1 for r in rader if r["id"] not in alla)
        for r in rader:
            alla[r["id"]] = r          # nyare körning skriver över (t.ex. senare ankomsttid)
        skriv(manadsfil(manad), list(alla.values()))
    totalt = sum(len(las(f)) for f in DATAMAPP.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9].json"))
    return tillagda, totalt


def skriv_index() -> None:
    manader = sorted(f.stem for f in DATAMAPP.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9].json"))
    INDEXFIL.write_text(json.dumps({"manader": manader, "uppdaterad": datetime.now(TZ).isoformat(timespec="seconds")}), "utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("datum", nargs="?", help="ÅÅÅÅ-MM-DD (standard: idag)")
    p.add_argument("--dagar", type=int, default=1, help="antal dagar bakåt från datum, inklusive datum")
    p.add_argument("--mock", help="läs API-svar från fil i stället för att anropa Trafikverket")
    args = p.parse_args()

    slutdag = date.fromisoformat(args.datum) if args.datum else datetime.now(TZ).date()
    nyckel = os.environ.get("TRAFIKVERKET_API_KEY")
    if not args.mock and not nyckel:
        sys.exit("Sätt miljövariabeln TRAFIKVERKET_API_KEY (eller använd --mock).")

    migrera()
    for i in range(args.dagar - 1, -1, -1):
        dag = slutdag - timedelta(days=i)
        if args.mock:
            data = json.loads(Path(args.mock).read_text("utf-8"))
            annonser = data["RESPONSE"]["RESULT"][0].get("TrainAnnouncement", [])
        else:
            annonser = hamta_fran_api(nyckel, dag)
        if annonser:   # diagnos i loggen: vilka tågtyper finns på stationerna
            typer = Counter(p for a in annonser if a.get("ActivityType") == "Avgang" for p in produkter(a))
            print(f"  tågtyper (avgångar): {dict(typer.most_common(8))}")
        resor = bearbeta(annonser, dag)
        tillagda, totalt = spara(resor)
        sena = sum(1 for r in resor if r["ersattning"])
        print(f"{dag}: {len(annonser)} annonser → {len(resor)} resor "
              f"({sena} med möjlig ersättning), {tillagda} nya. Totalt i databasen: {totalt}")

    skriv_index()


if __name__ == "__main__":
    main()
