"""Tillfällig diagnos: stationssignaturer och ett Öresundstågs hela färdväg."""
import json, os, urllib.request
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

KEY = os.environ["TRAFIKVERKET_API_KEY"]
TZ = ZoneInfo("Europe/Stockholm")


def q(query):
    body = f'<REQUEST><LOGIN authenticationkey="{KEY}" />{query}</REQUEST>'
    req = urllib.request.Request("https://api.trafikinfo.trafikverket.se/v2/data.json",
                                 data=body.encode(), headers={"Content-Type": "text/xml"}, method="POST")
    return json.load(urllib.request.urlopen(req, timeout=60))["RESPONSE"]["RESULT"][0]


st = q('<QUERY objecttype="TrainStation" schemaversion="1.4"><INCLUDE>AdvertisedLocationName</INCLUDE>'
       '<INCLUDE>LocationSignature</INCLUDE><INCLUDE>Advertised</INCLUDE></QUERY>').get("TrainStation", [])
print("STATIONER:")
for s in st:
    n = s.get("AdvertisedLocationName", "")
    if any(x in n for x in ("Malmö", "Helsingborg", "Ystad")):
        print(f"  {s['LocationSignature']:6} {n}  advertised={s.get('Advertised')}")

d = date(2026, 11, 27)
s, e = (datetime.combine(d, time(h), TZ).isoformat(timespec="milliseconds") for h in (5, 23))
hb = q(f'<QUERY objecttype="TrainAnnouncement" schemaversion="1.9"><FILTER><AND>'
       f'<EQ name="LocationSignature" value="Hb"/><EQ name="ActivityType" value="Avgang"/>'
       f'<GT name="AdvertisedTimeAtLocation" value="{s}"/><LT name="AdvertisedTimeAtLocation" value="{e}"/>'
       f'</AND></FILTER><INCLUDE>AdvertisedTrainIdent</INCLUDE><INCLUDE>ProductInformation</INCLUDE>'
       f'<INCLUDE>AdvertisedTimeAtLocation</INCLUDE><INCLUDE>ToLocation</INCLUDE></QUERY>').get("TrainAnnouncement", [])
ore = [a for a in hb if any("resund" in (p.get("Description") or "") for p in a.get("ProductInformation") or [])]
print(f"\nÖRESUNDSTÅG FRÅN Hb {d}: {len(ore)} st")
for a in ore[:12]:
    print(" ", a["AdvertisedTrainIdent"], a["AdvertisedTimeAtLocation"][11:16], "mot", [t.get("LocationName") for t in a.get("ToLocation") or []])

for a in ore[8:10]:
    tn = a["AdvertisedTrainIdent"]
    rutt = q(f'<QUERY objecttype="TrainAnnouncement" schemaversion="1.9" orderby="AdvertisedTimeAtLocation"><FILTER><AND>'
             f'<EQ name="AdvertisedTrainIdent" value="{tn}"/>'
             f'<GT name="AdvertisedTimeAtLocation" value="{s}"/><LT name="AdvertisedTimeAtLocation" value="{e}"/>'
             f'</AND></FILTER><INCLUDE>LocationSignature</INCLUDE><INCLUDE>ActivityType</INCLUDE>'
             f'<INCLUDE>AdvertisedTimeAtLocation</INCLUDE><INCLUDE>Advertised</INCLUDE>'
             f'<INCLUDE>ScheduledDepartureDateTime</INCLUDE></QUERY>').get("TrainAnnouncement", [])
    print(f"\nRUTT TÅG {tn}:")
    for r in rutt:
        print("  ", r["LocationSignature"], r["ActivityType"], r["AdvertisedTimeAtLocation"][11:16],
              "adv" if r.get("Advertised") else "-", r.get("ScheduledDepartureDateTime", "")[:10])
