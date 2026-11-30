// Gemensamma hjälpfunktioner för alla sidor på Sent igen?
// Laddas med <script src="gemensam.js"></script> före sidans egen kod.
const SG = (() => {
  /* ---------- datum ---------- */
  const MAN = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
  const MAN_LANG = ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november", "december"];
  const VD = ["sön", "mån", "tis", "ons", "tor", "fre", "lör"];
  const VD_LANG = ["söndag", "måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag"];
  const idagISO = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm" }).format(new Date());
  const dObj = (iso) => new Date(iso + "T12:00");
  function flyttaDag(iso, n) { const d = dObj(iso); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }
  function dagText(iso) {
    const idag = idagISO();
    if (iso === idag) return "Idag";
    if (iso === flyttaDag(idag, -1)) return "Igår";
    const d = dObj(iso); return `${VD[d.getDay()]} ${d.getDate()} ${MAN[d.getMonth()]}`;
  }
  const dagLang = (iso) => { const d = dObj(iso); return `${VD_LANG[d.getDay()]} ${d.getDate()} ${MAN[d.getMonth()]}`; };
  const datumHelt = (iso) => { const d = dObj(iso); return `${VD_LANG[d.getDay()]} ${d.getDate()} ${MAN_LANG[d.getMonth()]} ${d.getFullYear()}`; };
  const datumKort = (iso) => { const d = dObj(iso); return `${d.getDate()}/${d.getMonth() + 1}`; };
  const veckodag = (iso) => VD[dObj(iso).getDay()];
  const minuter = (hm) => +hm.slice(0, 2) * 60 + +hm.slice(3, 5);

  /* ---------- text ---------- */
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const kort = (s) => ({ "Helsingborg C": "Hbg", "Malmö C": "Malmö" }[s] || s);
  const plural = (n, en, fler) => `${n} ${n === 1 ? en : fler}`;
  const prod = (r) => r.produkt || "Öresundståg";

  // Meddelanden från Trafikverket som är information, inte orsaker
  const INTE_ORSAK = new Set(["Inställt", "Spårändrat", "Nästa avgång", "Kort tåg", "Åter i trafik", "Ändrad avgångstid", "Ny tid", "Tåget går inte"]);
  const orsaker = (r) => (r.avvikelser || []).filter((a) => !INTE_ORSAK.has(a));

  /* ---------- branschmåttet RT+5 ---------- */
  // i tid = högst 5 min sent. Inställda räknas inte in i andelen i tid (som i Trafikverkets statistik).
  function utfall(r) {
    if (r.installt) return "inst";
    if (r.forsening_min == null) return null;
    if (r.forsening_min >= 20) return "sent";
    if (r.forsening_min > 5) return "lite";
    return "itid";
  }
  function rakna(rader) {
    const k = { antal: rader.length, itid: 0, lite: 0, sent: 0, inst: 0, kanda: 0, summa: 0 };
    rader.forEach((r) => {
      const u = utfall(r); if (u) k[u]++;
      if (!r.installt && r.forsening_min != null) { k.kanda++; k.summa += Math.max(0, r.forsening_min); }
    });
    k.andelItid = k.kanda ? (100 * k.itid) / k.kanda : null;            // ej avrundad
    k.snitt = k.kanda ? k.summa / k.kanda : null;
    return k;
  }
  const fmtPct = (v) => (v == null ? "–" : Math.round(v) + " %");
  const fmtMin = (v) => (v == null ? "–" : v.toFixed(1).replace(".", ",") + " min");

  // Länk till sidan för ett enskilt tåg
  const tagLank = (r) => `tag.html?tag=${encodeURIComponent(r.tag)}&fran=${encodeURIComponent(r.fran)}&till=${encodeURIComponent(r.till)}`;

  /* ---------- data: en fil per månad ---------- */
  let indexLöfte = null;
  const cache = new Map();
  function index() {
    if (!indexLöfte) indexLöfte = fetch("data/index.json", { cache: "no-cache" }).then((r) => {
      if (!r.ok) throw new Error("index saknas"); return r.json();
    });
    return indexLöfte;
  }
  // Ladda alla resor från och med ett datum (ÅÅÅÅ-MM-DD), eller allt om fran är null.
  async function ladda(fran) {
    const { manader } = await index();
    const behov = manader.filter((m) => !fran || m >= fran.slice(0, 7));
    const delar = await Promise.all(behov.map((m) => {
      if (!cache.has(m)) cache.set(m, fetch(`data/${m}.json`, { cache: "no-cache" }).then((r) => r.json()));
      return cache.get(m);
    }));
    const alla = delar.flat();
    return fran ? alla.filter((r) => r.datum >= fran) : alla;
  }
  async function uppdaterad() { try { return (await index()).uppdaterad || null; } catch { return null; } }
  // Första dagen med data – laddar bara den äldsta månadsfilen
  async function forstaDag() {
    const { manader } = await index(); if (!manader.length) return null;
    const m = manader[0];
    if (!cache.has(m)) cache.set(m, fetch(`data/${m}.json`, { cache: "no-cache" }).then((r) => r.json()));
    const d = (await cache.get(m)).map((r) => r.datum).sort()[0];
    return d || null;
  }

  // "Uppdaterad 13:07 · varje timme kl. 07–21" i ett element
  async function visaFarskhet(el) {
    const u = await uppdaterad(); if (!u || !el) return;
    const t = new Date(u);
    const klocka = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm", hour: "2-digit", minute: "2-digit" }).format(t);
    const dag = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm" }).format(t);
    el.textContent = `Uppdaterad ${dag === idagISO() ? "" : dagText(dag).toLowerCase() + " "}${klocka} · varje timme kl. 07–21`;
    el.classList.toggle("gammal", (Date.now() - t) / 36e5 > 14);
  }

  /* ---------- sparad resa ---------- */
  const NYCKEL_RESA = "sentigen.resa";
  const lagring = {
    hamta(k) { try { return localStorage.getItem(k); } catch { return null; } },
    spara(k, v) { try { localStorage.setItem(k, v); return true; } catch { return false; } },
  };

  return { MAN, VD, idagISO, dObj, flyttaDag, dagText, dagLang, datumHelt, datumKort, veckodag, minuter,
    esc, kort, plural, prod, INTE_ORSAK, orsaker, utfall, rakna, fmtPct, fmtMin, tagLank,
    ladda, uppdaterad, forstaDag, visaFarskhet, NYCKEL_RESA, lagring };
})();
