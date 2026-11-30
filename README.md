# Sent igen? – förseningskoll för pendlare i Skåne

En liten, gratis webbsida som sparar förseningar och inställda tåg i rusningstid
(avgång 07–10 och 15–19) och visar vilka som kan ge förseningsersättning från Skånetrafiken:

- **Öresundståg** Helsingborg C ⇄ Malmö C
- **Pågatåg** Ystad ⇄ Helsingborg C (bara genomgående tåg, utan byte i Malmö)

Allt körs gratis på GitHub: en schemalagd körning (GitHub Actions) hämtar data
varje timme kl. 07–21 och sidan visas via GitHub Pages. Ingen server behövs.

```
hamta.py                     hämtar och räknar ut förseningar (bara Python, inga paket)
index.html                   startsidan: din resa, avgångar per dag, hjälp att ansöka
statistik.html               statistik: punktlighet, orsaker, värsta tågen, vecka för vecka
tag.html                     ett enskilt tåg: tag.html?tag=1016
om.html                      om sidan: källa, metod, integritet
gemensam.js                  gemensam kod för alla sidor (datum, laddning av data, RT+5)
data/ÅÅÅÅ-MM.json            datan, en fil per månad (skapas automatiskt)
data/index.json              lista över månadsfilerna + när datan senast hämtades
manifest.webmanifest, icon-* app-ikon för "Lägg till på hemskärmen"
.github/workflows/hamta.yml  körs varje timme kl. 07–21
```

## Kom igång (ca 20 minuter)

1. **Skaffa en API-nyckel hos Trafikverket.** Registrera dig på
   https://api.trafikinfo.trafikverket.se/ (gratis), verifiera e-posten och skapa en nyckel.

2. **Testa lokalt** (valfritt men rekommenderat):
   ```bash
   export TRAFIKVERKET_API_KEY=din-nyckel
   python3 hamta.py                # hämtar idag
   python3 hamta.py --dagar 7      # försök hämta en vecka bakåt
   python3 -m http.server          # öppna http://localhost:8000
   ```
   (Sidan måste öppnas via en webbserver – dubbelklick på index.html kan inte läsa JSON-filen.)

3. **Lägg upp på GitHub.** Skapa ett nytt **publikt** repo och ladda upp alla filer, inklusive
   mappen `.github`. (GitHub Pages är gratis för publika repon.)

4. **Lägg in nyckeln som hemlighet.** I repot: *Settings → Secrets and variables → Actions →
   New repository secret*. Namn: `TRAFIKVERKET_API_KEY`, värde: din nyckel.
   Nyckeln syns aldrig publikt, även om repot är publikt.

5. **Slå på GitHub Pages.** *Settings → Pages → Deploy from a branch → main / (root)*.
   Sidan hamnar på `https://ditt-namn.github.io/repo-namn/`.

6. **Kör första gången manuellt.** *Actions → Hämta förseningar → Run workflow*.
   Sätt t.ex. `dagar` till 14 för att fylla på bakåt så långt Trafikverket har kvar data.

7. **Byt ansökningslänken.** Överst i `<script>` i `index.html`: sätt `ANSOKAN_URL` till
   den exakta adressen till Skånetrafikens formulär för förseningsersättning.

## Dela med kollegor

Sidan är en vanlig webbsida. Kollegorna behöver inget konto någonstans, varken hos
GitHub, Claude eller Trafikverket.

- **Skicka länken** `https://ditt-namn.github.io/repo-namn/` via mejl, Teams eller Slack.
  Den fungerar i alla webbläsare och på mobilen.
- **Lägg den på hemskärmen:** på mobilen, öppna länken och välj *Lägg till på hemskärmen*.
  Då fungerar den som en app.
- **Snyggare adress** (valfritt): köp en domän (ca 100–200 kr/år) och koppla den under
  *Settings → Pages → Custom domain*.
- **Vill en kollega bevaka en egen sträcka?** Hen kan göra en kopia av repot (*Fork*), skaffa en
  egen API-nyckel och ändra `LINJER` i `hamta.py`.

## Anpassa

Allt finns överst i `hamta.py`:

- `LINJER` – vilka tåg och sträckor som bevakas. Varje rad har en produkt (`Öresundståg`,
  `Pågatåg`) och två stationer. Båda riktningarna tas med automatiskt.
- `STATIONER` – namn för stationssignaturerna. Lägger du till en station, kontrollera
  signaturen via objekttypen `TrainStation` i API:t (t.ex. `Lu` för Lund C).
- `TIDSFONSTER` – vilka avgångstider som tas med.

Om du lägger till en ny linje: lägg också till den i listan "Sträcka" i `index.html`.

## Bra att veta

- **Hur långt bakåt?** Trafikverkets API är gjort för aktuell trafik och sparar bara
  historik en kort tid. Därför körs skriptet varje timme och sparar allt i `data/`.
  Det är själva poängen med sidan.
- **Pågatåg Ystad–Helsingborg:** bara tåg som går hela vägen med samma tågnummer räknas.
  Resor med byte i Malmö syns inte. Det går att bygga till, men det är mer komplicerat.
- **Försening** räknas som faktisk minus planerad ankomsttid vid slutstationen.
- **"Uppgift saknas"** betyder att Trafikverket inte rapporterat någon ankomsttid. Det ska
  inte tolkas som "i tid".
- **Inställda tåg** markeras som "Möjlig" ersättning. Nivån beror på när resenären
  kom fram med nästa tåg.
- Sidan är en vägledning. Skånetrafiken prövar varje ansökan, och förseningen räknas
  till resenärens slutdestination, inklusive byten.
