/*
 * Karten von Family Sync für Dashboards in Home Assistant (docs/HOME-ASSISTANT.md Abschnitt 12.2).
 *
 *   custom:family-sync-kalender   Tag, Woche, Monat, Agenda, nur lesen
 *   custom:family-sync-einkauf    alle Einkaufslisten in einer Karte, abhaken und eintragen
 *
 * Kein Bauwerkzeug, keine fremden Dateien, kein Abruf außerhalb von Home Assistant. Text aus Family
 * Sync kommt nur als Textknoten in die Seite, nie als HTML, Farben nur nach Prüfung auf #rrggbb.
 * Das Rechnen steht oben, ohne Oberfläche, und läuft in Tests mit Node
 * (tests/karten.test.js). Wochen und Spuren rechnen wie sync/server/webapp/kalender/raster.js.
 */
(() => {
  "use strict";

  // ---------------------------------------------------------------- Texte

  const TEXTE = {
    de: {
      tag: "Tag", woche: "Woche", monat: "Monat", agenda: "Agenda", heute: "Heute", ansicht: "Ansicht",
      zurueck: "Zurück", vor: "Weiter", kw: "KW", ganztaegig: "ganztägig", bis: "bis", weitere: "weitere",
      nichts: "Nichts geplant", essen: "Essen", kalender: "Kalender", ort: "Ort", notiz: "Notiz", zeit: "Zeit",
      schliessen: "Schließen", ab: "ab", tage: "Tage", laedt: "Termine werden geladen", nochmal: "Erneut versuchen",
      fehler: "Nicht geladen: ", keinKalender: "Kein Kalender von Family Sync gefunden.",
      vorlaeufig: "vorläufig", termine: "Termine", termin: "Termin", ausgeblendet: "ausgeblendet",
      alleEinkaeufe: "Alle Einkäufe", kategorien: "Kategorien", listen: "Listen", sortierung: "Sortierung",
      offen: "offen", erledigt: "Erledigt", leer: "Alles eingekauft", eintragen: "Eintragen", wasFehlt: "Was fehlt?",
      auf: "Liste", keineListe: "Keine Einkaufslisten von Family Sync gefunden.", nichtDa: "Family Sync ist gerade nicht erreichbar.",
      sonstiges: "Sonstiges", stamm: "Stammartikel, bleibt stehen", dringend: "dringend", nurLesen: "nur lesen", gescheitert: "Das hat nicht geklappt.",
      gezaehlt: "Kauf gezählt", listeFehlt: "Diese Liste ist in Home Assistant ausgeschaltet.",
      abschnitte: { ansichten: "Ansichten", kopf: "Kopf", inhalt: "Inhalt", groesse: "Größe und Dichte" },
      f: { titel: "Überschrift", kalender: "Kalender (leer heißt alle)", ansicht: "Ansicht beim Öffnen", tage: "Tage in der Agenda",
        ansichten: "Angebotene Ansichten (leer heißt alle)", tage_woche: "Tage in der Woche", stunden_von: "Stunden von", stunden_bis: "Stunden bis",
        datum: "Datum", blaettern: "Blättern und Heute", auswahl: "Auswahl der Ansichten", legende: "Kalender zum Ein- und Ausblenden",
        dichte: "Dichte", kopf: "Überschrift und Anzahl", sortierung: "Auswahl Kategorien oder Listen",
        groesse: "Schriftgröße", essen: "Essen des Tages zeigen", wetter: "Wetter", notizen: "Notizen beim Antippen zeigen",
        entity: "Liste „Alle Einkäufe“ (leer heißt von selbst)", gruppen: "Sortierung beim Öffnen", eintragen: "Feld zum Eintragen",
        erledigte: "Erledigtes zeigen" },
      hilfe: { ansicht: "Wird sie nicht angeboten, gilt die erste angebotene.", tage_woche: "Leer heißt so viele, wie Platz haben. Weniger als 7 beginnen bei heute.",
        dichte: "Kleinere Knöpfe und Abstände, die Schrift bleibt.", auswahl: "Aus heißt: Die Karte zeigt nur die Ansicht beim Öffnen.", kopf: "Aus heißt: ohne Überschrift und ohne die Zahl der offenen Artikel.",
        stunden_von: "Leer heißt ab 7 Uhr, bei frühen Terminen früher.", stunden_bis: "Leer heißt bis 21 Uhr, bei späten Terminen später. Was außerhalb liegt, steht oben im Raster." },
      dichten: { normal: "Normal", kompakt: "Kompakt", sehr_kompakt: "Sehr kompakt" },
      groessen: { mini: "Sehr klein", klein: "Klein", normal: "Normal", gross: "Groß", wand: "Wand, lesbar aus zwei Metern" },
    },
    en: {
      tag: "Day", woche: "Week", monat: "Month", agenda: "Agenda", heute: "Today", ansicht: "View",
      zurueck: "Back", vor: "Forward", kw: "Week", ganztaegig: "all day", bis: "to", weitere: "more",
      nichts: "Nothing planned", essen: "Meals", kalender: "Calendar", ort: "Location", notiz: "Note", zeit: "Time",
      schliessen: "Close", ab: "from", tage: "days", laedt: "Loading events", nochmal: "Try again",
      fehler: "Not loaded: ", keinKalender: "No Family Sync calendar found.",
      vorlaeufig: "tentative", termine: "events", termin: "event", ausgeblendet: "hidden",
      alleEinkaeufe: "All shopping", kategorien: "Categories", listen: "Lists", sortierung: "Sort by",
      offen: "open", erledigt: "Done", leer: "Everything bought", eintragen: "Add", wasFehlt: "What is missing?",
      auf: "List", keineListe: "No Family Sync shopping lists found.", nichtDa: "Family Sync cannot be reached right now.",
      sonstiges: "Other", stamm: "staple, stays on the list", dringend: "urgent", nurLesen: "read only", gescheitert: "That did not work.",
      gezaehlt: "purchase counted", listeFehlt: "This list is disabled in Home Assistant.",
      abschnitte: { ansichten: "Views", kopf: "Header", inhalt: "Content", groesse: "Size and density" },
      f: { titel: "Heading", kalender: "Calendars (empty means all)", ansicht: "View when opened", tage: "Days in the agenda",
        ansichten: "Views offered (empty means all)", tage_woche: "Days in the week", stunden_von: "Hours from", stunden_bis: "Hours to",
        datum: "Date", blaettern: "Paging and today", auswahl: "View switcher", legende: "Calendars to show and hide",
        dichte: "Density", kopf: "Heading and count", sortierung: "Switcher for categories or lists",
        groesse: "Text size", essen: "Show meals of the day", wetter: "Weather", notizen: "Show notes when tapped",
        entity: "“All shopping” list (empty finds it)", gruppen: "Sorting when opened", eintragen: "Field to add items",
        erledigte: "Show done items" },
      hilfe: { ansicht: "If it is not offered, the first one offered applies.", tage_woche: "Empty means as many as fit. Fewer than 7 start today.",
        dichte: "Smaller buttons and spacing, the text size stays.", auswahl: "Off means the card only shows the view when opened.", kopf: "Off means no heading and no count of open items.",
        stunden_von: "Empty means from 7:00, earlier for early events.", stunden_bis: "Empty means until 21:00, later for late events. Events outside are listed above the grid." },
      dichten: { normal: "Normal", kompakt: "Compact", sehr_kompakt: "Very compact" },
      groessen: { mini: "Very small", klein: "Small", normal: "Normal", gross: "Large", wand: "Wall, readable from two metres" },
    },
  };
  const texte = (sprache) => (String(sprache || "").toLowerCase().startsWith("de") ? TEXTE.de : TEXTE.en);

  // ---------------------------------------------------------------- Rechnen: Tage

  const ANSICHTEN = ["tag", "woche", "monat", "agenda"];
  const GROESSEN = ["mini", "klein", "normal", "gross", "wand"];
  /** Je Dichte in em: Höhe einer Stunde, Breite eines Tages in Woche und Agenda, Rand einer Woche im Monat. */
  const DICHTEN = {
    normal: { stunde: 3, spalte: 6.5, agenda: 8.5, rand: 3.1 },
    kompakt: { stunde: 2.2, spalte: 5.6, agenda: 8, rand: 2.75 },
    sehr_kompakt: { stunde: 1.6, spalte: 5.2, agenda: 8, rand: 2.4 },
  };
  const EM = { mini: 12, klein: 14, normal: 16, gross: 19, wand: 26 };
  const TAG_MS = 86400000;
  const zwei = (n) => String(n).padStart(2, "0");
  /** Tage rechnen in Weltzeit, damit die Zeitumstellung nie einen Tag verschluckt. */
  const alsUtc = (t) => Date.UTC(+t.slice(0, 4), +t.slice(5, 7) - 1, +t.slice(8, 10));
  const ausUtc = (ms) => new Date(ms).toISOString().slice(0, 10);
  const plusTage = (t, n) => ausUtc(alsUtc(t) + n * TAG_MS);
  const tageZwischen = (a, b) => Math.round((alsUtc(b) - alsUtc(a)) / TAG_MS);
  /** 0 Montag bis 6 Sonntag. */
  const wochentag = (t) => (new Date(alsUtc(t)).getUTCDay() + 6) % 7;
  const wochenstart = (t, erster = 0) => plusTage(t, -((wochentag(t) - erster + 7) % 7));
  const minuten = (w) => +w.slice(11, 13) * 60 + +w.slice(14, 16);

  function plusMonate(t, n) {
    const m = +t.slice(0, 4) * 12 + +t.slice(5, 7) - 1 + n;
    return `${String(Math.floor(m / 12)).padStart(4, "0")}-${zwei((m % 12) + 1)}-01`;
  }

  /** Die Wochen eines Monats, mit den Tagen davor und danach. */
  function wochen(t, erster = 0) {
    const monat = t.slice(0, 7);
    const liste = [];
    for (let a = wochenstart(monat + "-01", erster); liste.length === 0 || a.slice(0, 7) === monat; a = plusTage(a, 7)) {
      liste.push(Array.from({ length: 7 }, (_, i) => plusTage(a, i)));
    }
    return liste;
  }

  /** Kalenderwoche nach ISO 8601. */
  function kalenderwoche(t) {
    const donnerstag = plusTage(t, 3 - wochentag(t));
    return 1 + Math.floor((alsUtc(donnerstag) - Date.UTC(+donnerstag.slice(0, 4), 0, 1)) / (7 * TAG_MS));
  }

  const formate = new Map();
  /** Ein Zeitpunkt als Wandzeit „JJJJ-MM-TTTHH:MM“ in einer Zone. */
  function wand(zeitpunkt, zone) {
    let f = formate.get(zone);
    if (!f) {
      f = new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
      formate.set(zone, f);
    }
    const p = {};
    for (const { type, value } of f.formatToParts(new Date(zeitpunkt))) p[type] = value;
    return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
  }

  /** Die Tage, die eine Ansicht zeigt. */
  function zeitraum(ansicht, anker, { tage = 5, erster = 0, spalten = 7 } = {}) {
    if (ansicht === "tag") return [anker];
    if (ansicht === "agenda") return Array.from({ length: tage }, (_, i) => plusTage(anker, i));
    if (ansicht === "monat") return wochen(anker, erster).flat();
    const start = spalten < 7 ? anker : wochenstart(anker, erster);
    return Array.from({ length: spalten }, (_, i) => plusTage(start, i));
  }

  function blaettern(ansicht, anker, richtung, { tage = 5, spalten = 7 } = {}) {
    if (ansicht === "monat") return plusMonate(anker, richtung);
    return plusTage(anker, richtung * (ansicht === "tag" ? 1 : ansicht === "agenda" ? tage : spalten));
  }

  /**
   * Wie viele Tage die Woche nebeneinander lesbar zeigt: 7, 5 oder 3, in engen Dichten auch 2.
   * Ein Wunsch gilt, soweit er lesbar bleibt.
   */
  function wochenspalten(breite, em, je = 6.5, wunsch = 0) {
    const n = Math.floor((breite / em - 3.4) / je);
    if (wunsch) return Math.max(2, Math.min(7, wunsch, Math.floor((breite / em - 3.4) / Math.min(je, 5.2))));
    return n >= 7 ? 7 : n >= 5 ? 5 : n < 2 && je < 6.5 ? 2 : 3;
  }

  /** Die angebotenen Ansichten in fester Folge und die beim Öffnen. Leer heißt alle. */
  function ansichtenwahl(angeboten, ansicht) {
    const liste = angeboten && angeboten.length ? ANSICHTEN.filter((a) => angeboten.includes(a)) : ANSICHTEN;
    const erste = ansicht || "woche";
    return { ansichten: liste, ansicht: liste.includes(erste) ? erste : liste[0] };
  }

  /** Spalten der Agenda: ab drei nebeneinander, sonst stehen die Tage untereinander. */
  function agendaspalten(breite, em, je = 8.5) {
    const n = Math.floor(breite / em / je);
    return n < 3 ? 1 : Math.min(7, n);
  }

  // ---------------------------------------------------------------- Rechnen: Termine

  const ZUSATZ = " (vorläufig)";

  /** Ein Termin aus `GET /api/calendars/…`. `ende` ist ganztägig der Tag nach dem letzten. */
  function termin(roh, kalender, zone) {
    const start = roh && roh.start, ende = roh && roh.end;
    if (!start || !ende) return null;
    let titel = String(roh.summary || "");
    const vorlaeufig = titel.endsWith(ZUSATZ);
    if (vorlaeufig) titel = titel.slice(0, -ZUSATZ.length);
    const t = {
      kalender, titel, vorlaeufig, ort: roh.location ? String(roh.location) : "", notiz: roh.description ? String(roh.description) : "",
      ganz: typeof start.date === "string", start: "", ende: "",
    };
    if (t.ganz) {
      t.start = start.date.slice(0, 10);
      t.ende = String(ende.date || "").slice(0, 10);
      if (!(t.ende > t.start)) t.ende = plusTage(t.start, 1);
    } else {
      const a = Date.parse(start.dateTime), b = Date.parse(ende.dateTime);
      if (Number.isNaN(a) || Number.isNaN(b)) return null;
      t.von = a;
      t.bis = Math.max(a, b);
      t.start = wand(a, zone);
      t.ende = wand(t.bis, zone);
    }
    t.schluessel = [kalender, roh.uid || titel, roh.recurrence_id || "", t.start].join("|");
    return t;
  }

  const ersterTag = (t) => t.start.slice(0, 10);
  /** Der letzte Tag, an dem der Termin zu sehen ist. Ende um Mitternacht zählt zum Tag davor. */
  function letzterTag(t) {
    if (t.ganz) return plusTage(t.ende, -1);
    const tag = t.ende.slice(0, 10);
    return tag > ersterTag(t) && t.ende.endsWith("T00:00") ? plusTage(tag, -1) : tag;
  }
  const amTag = (t, tag) => ersterTag(t) <= tag && tag <= letzterTag(t);
  /** Oben im Raster: ganztägig oder ein ganzer Tag und länger, nach der Wanduhr, auch bei der Zeitumstellung. */
  const oben = (t) => t.ganz || t.ende >= plusTage(ersterTag(t), 1) + t.start.slice(10);

  function reihe(a, b) {
    return Number(oben(b)) - Number(oben(a)) || (a.start < b.start ? -1 : a.start > b.start ? 1 : 0)
      || (a.ende > b.ende ? -1 : a.ende < b.ende ? 1 : 0) || a.titel.localeCompare(b.titel) || (a.schluessel < b.schluessel ? -1 : 1);
  }

  function lageAm(t, tag) {
    const von = ersterTag(t) < tag ? 0 : minuten(t.start);
    const bis = t.ende.slice(0, 10) > tag ? 1440 : minuten(t.ende);
    return { von, bis: Math.max(bis, von) };
  }

  /** Spuren für überlappende Termine, `mindest` ist die kürzeste gezeichnete Dauer in Minuten. */
  function spuren(liste, mindest = 30) {
    const fertig = [];
    let gruppe = [], ende = -1;
    const schliesse = () => {
      const n = Math.max(1, ...gruppe.map((x) => x.spur + 1));
      for (const x of gruppe) x.spuren = n;
      fertig.push(...gruppe);
      gruppe = [];
      ende = -1;
    };
    for (const x of [...liste].sort((a, b) => a.von - b.von || b.bis - a.bis)) {
      if (gruppe.length && x.von >= ende) schliesse();
      const belegt = gruppe.filter((g) => Math.max(g.bis, g.von + mindest) > x.von).map((g) => g.spur);
      let spur = 0;
      while (belegt.includes(spur)) spur++;
      gruppe.push({ ...x, spur, spuren: 1 });
      ende = Math.max(ende, x.bis, x.von + mindest);
    }
    if (gruppe.length) schliesse();
    return fertig;
  }

  /** Balken über Tage: je Termin erste Spalte, Breite und Zeile, die Enden offen, wo er weitergeht. */
  function balken(tage, termine) {
    const zeilen = [];
    const erster = tage[0], letzter = tage[tage.length - 1];
    return termine.filter((t) => ersterTag(t) <= letzter && letzterTag(t) >= erster).sort(reihe).map((t) => {
      const a = Math.max(0, tageZwischen(erster, ersterTag(t)));
      const b = Math.min(tage.length - 1, tageZwischen(erster, letzterTag(t)));
      let zeile = 0;
      while ((zeilen[zeile] || []).some((x) => x[0] <= b && x[1] >= a)) zeile++;
      (zeilen[zeile] = zeilen[zeile] || []).push([a, b]);
      return { t, spalte: a, breite: b - a + 1, zeile, vorher: ersterTag(t) < erster, nachher: letzterTag(t) > letzter };
    });
  }

  /** Was in `platz` Zeilen zu sehen ist und wie viele Termine je Tag fehlen. */
  function begrenzen(liste, anzahl, platz) {
    const mehr = Array.from({ length: anzahl }, () => 0);
    for (const b of liste) if (b.zeile >= platz) for (let i = b.spalte; i < b.spalte + b.breite; i++) mehr[i]++;
    return { sichtbar: liste.filter((b) => b.zeile < platz), mehr };
  }

  /**
   * Volle Stunden des Rasters: 7 bis 21 Uhr, weiter, wenn ein Termin früher oder später liegt.
   * Was eingestellt ist, bleibt fest.
   */
  function stundenfenster(lagen, fest = {}) {
    let von = 7, bis = 21;
    for (const l of lagen) {
      von = Math.min(von, Math.floor(l.von / 60));
      bis = Math.max(bis, Math.ceil(Math.max(l.bis, l.von + 30) / 60));
    }
    if (typeof fest.von === "number") von = fest.von;
    if (typeof fest.bis === "number") bis = fest.bis;
    bis = Math.min(24, bis);
    return von < bis ? { von, bis } : typeof fest.von === "number" ? { von, bis: Math.min(24, von + 1) } : { von: Math.max(0, bis - 1), bis };
  }

  /** Teilt Lagen am Fenster: `drin` passt ins Raster, `draussen` liegt ganz davor oder danach. */
  function zuschneiden(lagen, { von, bis }, mindest = 30) {
    const a = von * 60, b = bis * 60, drin = [], draussen = [];
    for (const l of lagen) {
      if ((l.von < a && l.bis <= a) || l.von >= b) draussen.push(l);
      else drin.push({ ...l, ab: l.von, von: Math.max(a, Math.min(l.von, b - mindest)), bis: Math.min(l.bis, b) });
    }
    return { drin, draussen };
  }

  // ---------------------------------------------------------------- Rechnen: Farben

  /** Die Farben der Kalender, hell zu dunkel, wie sync/server/webapp/kern/termine.js. */
  const DUNKEL = {
    "#26784b": "#3fa06a", "#e0a800": "#f2c230", "#2b62b8": "#5b8fe0", "#c0392b": "#e5675a",
    "#5b4b9a": "#b3a6f2", "#d35400": "#f0883e", "#16808a": "#3fb8c2", "#5f6670": "#a0a7b2",
  };
  function farbe(roh, dunkel) {
    const f = typeof roh === "string" && /^#[0-9a-f]{6}$/i.test(roh) ? roh.toLowerCase() : "#5f6670";
    return dunkel ? DUNKEL[f] || f : f;
  }
  const kanaele = (f) => [1, 3, 5].map((i) => parseInt(f.slice(i, i + 2), 16));
  const durchscheinend = (f, a) => `rgba(${kanaele(f).join(", ")}, ${a})`;
  function helligkeit(f) {
    const [r, g, b] = kanaele(f).map((k) => { const x = k / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  const kontrast = (a, b) => { const [x, y] = [helligkeit(a), helligkeit(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  /** Weiß oder fast Schwarz, was auf der Farbe besser zu lesen ist. */
  const schriftAuf = (f) => (kontrast(f, "#ffffff") >= kontrast(f, "#000000") ? "#ffffff" : "#000000");

  // ---------------------------------------------------------------- Rechnen: Einkauf

  /** Gruppen der Karte aus den Attributen von „Alle Einkäufe“. `eben` bleibt kurz an seinem Platz. */
  function einkaufsgruppen(attr, nach, eben = new Set()) {
    const artikel = Array.isArray(attr.artikel) ? attr.artikel : [];
    const listen = Array.isArray(attr.listen) ? attr.listen : [];
    const kategorien = Array.isArray(attr.kategorien) ? attr.kategorien : [];
    const hier = artikel.filter((a) => !a.erledigt || eben.has(a.uid));
    const folge = nach === "liste" ? listen.map((l) => [l.id, l.name, l]) : kategorien.map((k) => [k.key, k.name, null]);
    const feld = nach === "liste" ? "liste" : "kategorie";
    const gruppen = folge.map(([key, name, liste]) => ({ key, name, liste, artikel: hier.filter((a) => a[feld] === key) }));
    // Was in keine Gruppe passt, verschwindet nicht.
    const bekannt = new Set(folge.map(([key]) => key)), rest = hier.filter((a) => !bekannt.has(a[feld]));
    if (rest.length) gruppen.push({ key: "", name: "", liste: null, artikel: rest });
    return { gruppen: gruppen.filter((g) => g.artikel.length), erledigt: artikel.filter((a) => a.erledigt && !eben.has(a.uid)) };
  }

  const rechnen = {
    texte, plusTage, plusMonate, wochentag, wochenstart, wochen, kalenderwoche, wand, zeitraum, blaettern, wochenspalten, agendaspalten, ansichtenwahl, zuschneiden, termin, ersterTag, letzterTag,
    amTag, oben, reihe, lageAm, spuren, balken, begrenzen, stundenfenster, farbe, durchscheinend, kontrast, schriftAuf, einkaufsgruppen,
    TEXTE, DUNKEL, DICHTEN,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = rechnen;
  if (typeof HTMLElement === "undefined" || typeof customElements === "undefined") return;

  // Home Assistant lädt diese Datei gleichzeitig mit seiner Oberfläche. Beobachtet: Wer sich vorher
  // anmeldet, fehlt danach manchmal („Custom element doesn't exist“), vermutlich weil die Oberfläche
  // customElements ersetzt. Darum entsteht hier alles erst, wenn ihr Element angemeldet ist.
  const oberflaeche = () => {

  // Ältere Browser, etwa iPadOS vor 15.4: ohne diese Bausteine gibt es die Karten nicht.
  if (!window.HTMLDialogElement || !window.ResizeObserver || !Element.prototype.replaceChildren) return;

  // ---------------------------------------------------------------- Oberfläche: Gemeinsames

  /** Ein Element. Kinder sind Knoten oder Text, Text wird immer ein Textknoten. */
  function el(name, attribute, ...kinder) {
    const e = document.createElement(name);
    for (const [k, v] of Object.entries(attribute || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "stil") for (const [n, w] of Object.entries(v)) e.style.setProperty(n, String(w));
      else e.setAttribute(k, v === true ? "" : String(v));
    }
    for (const k of kinder.flat()) if (k !== null && k !== undefined && k !== false) e.append(typeof k === "object" ? k : document.createTextNode(String(k)));
    return e;
  }
  const nimm = (tafel, name, sonst) => (Object.prototype.hasOwnProperty.call(tafel, name) ? tafel[name] : sonst);
  const symbol = (name) => el("ha-icon", { icon: name, "aria-hidden": "true" });

  /*
   * Die Gestalt in wenigen Variablen. Erst das Design von Home Assistant, sonst die Farbwelt
   * (sync/vektoren/gestalt.json). Ein Design kann jede --fs-… selbst setzen.
   */
  const STIL = `
    :host {
      --_karte: var(--fs-karte, var(--ha-card-background, var(--card-background-color, #ffffff)));
      --_text: var(--fs-text, var(--primary-text-color, #1c2b23));
      --_leise: var(--fs-leise, var(--secondary-text-color, #55695d));
      --_linie: var(--fs-linie, var(--divider-color, #c6d1c8));
      --_jetzt: var(--fs-jetzt, #c8201f);
      --_band: var(--fs-band, rgba(38, 120, 75, .08));
      --_flaeche: var(--fs-flaeche, rgba(125, 135, 130, .12));
      --_radius: var(--fs-radius, 10px);
      --_groesse: var(--fs-groesse, 16px);
      display: block; height: 100%; color: var(--_text);
    }
    :host([dunkel]) { --_jetzt: var(--fs-jetzt, #ff6b66); --_band: var(--fs-band, rgba(88, 192, 138, .10)); --_flaeche: var(--fs-flaeche, rgba(190, 205, 198, .13)); }
    :host([groesse="mini"]) { --_groesse: var(--fs-groesse, 12px); }
    :host([groesse="klein"]) { --_groesse: var(--fs-groesse, 14px); }
    :host([groesse="gross"]) { --_groesse: var(--fs-groesse, 19px); }
    :host([groesse="wand"]) { --_groesse: var(--fs-groesse, 26px); }
    @supports (color: color-mix(in srgb, red, blue)) {
      :host { --_leise: var(--fs-leise, color-mix(in srgb, var(--_text) 74%, var(--_karte))); }
    }
    * { box-sizing: border-box; }
    ha-card { display: flex; flex-direction: column; height: 100%; overflow: hidden; font-size: var(--_groesse); line-height: 1.3; background: var(--_karte); color: var(--_text); }
    ha-icon { --mdc-icon-size: 1.25em; display: inline-flex; flex: none; }
    button { font: inherit; color: inherit; background: none; border: 0; padding: 0; margin: 0; cursor: pointer; text-align: inherit; -webkit-tap-highlight-color: transparent; }
    button:disabled { cursor: default; }
    :focus-visible { outline: 3px solid var(--_text); outline-offset: 2px; }
    .kopf, .legende, .hinweis, .eingabe { flex: none; }
    .kopf { display: flex; flex-wrap: wrap; align-items: center; gap: .5em .75em; padding: .85em 1em .7em; }
    .kopf h2 { margin: 0; font-size: 1.4em; font-weight: 700; letter-spacing: -.01em; line-height: 1.15; }
    .kopf .neben { color: var(--_leise); font-size: .95em; font-weight: 500; white-space: nowrap; }
    .kopf .titel { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 .6em; margin-right: auto; min-width: 0; }
    .rund { display: inline-flex; align-items: center; justify-content: center; min-width: max(2.6em, 44px); height: max(2.6em, 44px); border-radius: 3em; background: var(--_flaeche); font-weight: 600; }
    .rund.wort { padding: 0 1em; }
    .wahl { display: inline-flex; background: var(--_flaeche); border-radius: 3em; padding: 2px; }
    .wahl button { height: max(2.4em, 44px); padding: 0 .95em; border-radius: 3em; font-weight: 600; color: var(--_leise); white-space: nowrap; }
    .wahl button[aria-pressed="true"] { background: var(--_text); color: var(--_karte); }
    .hinweis { margin: 0 1em .7em; padding: .6em .8em; border-radius: var(--_radius); background: var(--_flaeche); display: flex; flex-wrap: wrap; gap: .3em .8em; align-items: center; }
    .hinweis button { font-weight: 700; text-decoration: underline; min-height: 2em; }
    .leer { padding: 2.5em 1em; text-align: center; color: var(--_leise); }
    .nur-vorlesen { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

    /* Dichte: kleinere Knöpfe und Abstände. Am Touchgerät reicht die Tippfläche über den Knopf hinaus. */
    :host([dichte="kompakt"]) { --_knopf: 34px; --_ueber: 5px; }
    :host([dichte="sehr_kompakt"]) { --_knopf: 28px; --_ueber: 8px; }
    :host([dichte]) .kopf { gap: .3em .6em; padding: .5em .8em .45em; }
    :host([dichte]) .kopf h2 { font-size: 1.2em; }
    :host([dichte]) .rund { min-width: max(2em, var(--_knopf)); height: max(2em, var(--_knopf)); position: relative; }
    :host([dichte]) .rund.wort { padding: 0 .8em; }
    :host([dichte]) .wahl { padding: 1px; }
    :host([dichte]) .wahl button { height: max(1.9em, calc(var(--_knopf) - 2px)); padding: 0 .75em; position: relative; }
    :host([dichte]) .hinweis { margin: 0 .8em .4em; padding: .35em .6em; }
    :host([dichte]) .leer { padding: 1em .8em; }
    :host([dichte="sehr_kompakt"]) .kopf { gap: .25em .5em; padding: .35em .6em .3em; }
    :host([dichte="sehr_kompakt"]) .kopf h2 { font-size: 1.1em; }
    :host([dichte="sehr_kompakt"]) .rund { height: max(1.8em, var(--_knopf)); }
    @media (pointer: coarse) {
      :host([dichte]) .kopf .rund::after, :host([dichte]) .wahl button::after { content: ""; position: absolute; left: 0; right: 0; top: calc(-1 * var(--_ueber)); bottom: calc(-1 * var(--_ueber)); }
      :host([dichte][dichte]) .kopf { row-gap: calc(2 * var(--_ueber)); padding-bottom: calc(var(--_ueber) + 1px); } :host([dichte][dichte]) .wahl { row-gap: calc(2 * var(--_ueber)); }
    }
    /* Reicht die Höhe nicht für Kopf und Inhalt, rollt die ganze Karte, statt etwas abzuschneiden. */
    :host([niedrig]) ha-card { overflow-y: auto; }
    :host([niedrig]) ha-card > :last-child { flex: 0 0 auto; height: 7em; }
    :host([winzig][winzig]) .wahl { width: 100%; flex-wrap: wrap; border-radius: 1.2em; } :host([winzig][winzig]) .wahl button { flex: 1 1 40%; text-align: center; padding: 0 .3em; }
    @media (prefers-reduced-motion: no-preference) { button, .blatt { transition: background-color .15s, color .15s, opacity .15s; } }
  `;

  class FamilySyncKarte extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._karte = el("ha-card", null);
      // Bleibt stehen, während die Karte neu zeichnet, sonst lesen Vorleseprogramme die Änderung nicht.
      this._ansage = el("div", { class: "nur-vorlesen", "aria-live": "polite" });
      this.shadowRoot.append(el("style", null, STIL + this.constructor.STIL), this._karte, this._ansage);
      this._breite = 0;
      this._zeichnung = 0;
    }

    set hass(hass) {
      const erst = !this._hass;
      this._hass = hass;
      this.toggleAttribute("dunkel", !!(hass.themes && hass.themes.darkMode));
      const marke = this._marke();
      if (erst || marke !== this._letzteMarke) { this._letzteMarke = marke; this._neueDaten(); this.zeichnen(); }
    }
    get hass() { return this._hass; }
    get _sprache() { return (this._hass && this._hass.locale && this._hass.locale.language) || "de"; }
    get _t() { return texte(this._sprache); }
    get _em() { return parseFloat(getComputedStyle(this).getPropertyValue("--fs-groesse")) || EM[this._konfig.groesse]; }
    get schmal() { return this._breite > 0 && this._breite < 40 * this._em; }
    get _dichte() { return DICHTEN[this._konfig.dichte]; }
    /** Karten aus 1.5.0 bleiben, wie sie waren: Regeln für wenig Platz nur auf Wunsch oder im Kalender unter fünf Zeilen, seinem Mindestmaß dort. */
    get _klein() { return this._konfig.dichte !== "normal" || this._konfig.groesse === "mini" || this._unterMass; }
    get _unterMass() { return false; }
    /** Merkmale für die Gestalt. Ohne Dichte bleibt alles, wie es in 1.5.0 war. */
    _merkmale() {
      this.setAttribute("groesse", this._konfig.groesse);
      if (this._konfig.dichte === "normal") this.removeAttribute("dichte"); else this.setAttribute("dichte", this._konfig.dichte);
      this.toggleAttribute("schmal", this.schmal);
      this.toggleAttribute("winzig", this._klein && this._breite > 0 && this._breite < 17 * this._em);
    }
    /**
     * Wird der Inhalt unter dem Kopf abgeschnitten und hat keine fünf Zeilen, rollt die ganze Karte.
     * Gemessen wird ohne die Merkmale, sonst hebt sich die Wirkung bei jedem Zeichnen selbst auf.
     */
    _pruefeHoehe() {
      const stelle = this._karte.scrollTop;
      this.removeAttribute("niedrig");
      this.removeAttribute("flach");
      const teile = [...this._karte.children].filter((e) => !e.hidden && e.className !== "laedt"), koerper = teile.pop();
      if (!koerper || !this._klein) return;
      const wenig = 5 * this._em, kopf = teile.reduce((h, e) => h + e.offsetHeight, 0), fest = this._karte.querySelector(".raster > .fest");
      const niedrig = kopf > 0 && this._hoehe > 0 && this._hoehe - kopf < wenig && koerper.scrollHeight > koerper.clientHeight + 1;
      this.toggleAttribute("niedrig", niedrig);
      this.toggleAttribute("flach", !!fest && fest.offsetHeight > 0 && fest.parentNode.clientHeight - fest.offsetHeight < wenig);
      if (niedrig) this._karte.scrollTop = stelle;
    }
    _sage(text) { if (this._ansage.textContent !== text) this._ansage.textContent = text; }

    connectedCallback() {
      this._beobachter = new ResizeObserver((e) => {
        const breite = Math.round(e[0].contentRect.width), hoehe = Math.round(e[0].contentRect.height);
        if (breite === this._breite && hoehe === this._hoehe) return;
        this._breite = breite;
        this._hoehe = hoehe;
        this._neueGroesse();
      });
      this._beobachter.observe(this);
      this._verbunden();
      this.zeichnen();
    }
    disconnectedCallback() { this._beobachter.disconnect(); this._getrennt(); }
    _verbunden() {}
    _getrennt() {}
    _neueDaten() {}
    _neueGroesse() { this.zeichnen(); }

    /** Sammelt mehrere Anlässe zu einer Zeichnung. */
    zeichnen() {
      if (this._zeichnung || !this._hass || !this._konfig || !this.isConnected) return;
      this._zeichnung = requestAnimationFrame(() => { this._zeichnung = 0; this._jetztZeichnen(); });
    }

    _jetztZeichnen() {
      const vorher = this.shadowRoot.activeElement, fokus = vorher && vorher.dataset ? vorher.dataset.fokus : null;
      const roll = this._karte.querySelector("[data-roll]"), stelle = roll && { oben: roll.scrollTop, was: roll.dataset.roll };
      this._merkmale();
      this._karte.setAttribute("lang", this._sprache);
      this._karte.replaceChildren(...this._inhalt().filter(Boolean));
      this._pruefeHoehe();
      if (fokus) { const e = [...this._karte.querySelectorAll("[data-fokus]")].find((x) => x.dataset.fokus === fokus); if (e) e.focus({ preventScroll: true }); }
      const neu = this._karte.querySelector("[data-roll]");
      if (neu && stelle && neu.dataset.roll === stelle.was && !this._rollneu) neu.scrollTop = stelle.oben;
      else if (neu) this._rollen(neu);
      this._rollneu = false;
      this._gezeichnet();
    }
    _rollen() {}
    _gezeichnet() {}

    _wahl(name, eintraege, jetzt, waehlen) {
      return el("div", { class: "wahl", role: "group", "aria-label": name },
        eintraege.map(([wert, text]) => el("button", { type: "button", "aria-pressed": String(wert === jetzt), "data-fokus": "wahl-" + wert, onclick: () => waehlen(wert) }, text)));
    }
  }

  const auswahl = (werte, namen) => ({ select: { mode: "dropdown", options: werte.map((w) => ({ value: w, label: namen[w] })) } });
  const formularsprache = () => texte(document.documentElement.lang || navigator.language);
  const formular = (schema) => ({ schema, computeLabel: (s) => formularsprache().f[s.name] || s.name, computeHelper: (s) => nimm(formularsprache().hilfe, s.name, undefined) });
  const abschnitt = (name, icon, schema) => ({ type: "expandable", name: "", title: formularsprache().abschnitte[name], icon, flatten: true, schema });
  const schalter = (name, an = true) => ({ name, ...(an ? { default: true } : {}), selector: { boolean: {} } });
  const zahl = (name, min, max, mehr) => ({ name, selector: { number: { min, max, mode: "box" } }, ...mehr });
  const paar = (...schema) => ({ type: "grid", name: "", schema });
  const groessenwahl = (t) => ({ ...abschnitt("groesse", "mdi:arrow-expand", [paar({ name: "dichte", selector: auswahl(Object.keys(DICHTEN), t.dichten) }, { name: "groesse", selector: auswahl(GROESSEN, t.groessen) })]), expanded: true });
  const leer = (w) => w === undefined || w === null || w === "";
  const pruefe = (k, name, werte) => { if (!leer(k[name]) && !werte.includes(k[name])) throw new Error(`${name}: ${werte.join(", ")}`); };

  // ---------------------------------------------------------------- Kalender

  const RUHE_MS = 5 * 60000;
  const BLATT_MS = 90000;
  const SAMMELN_MS = 400;
  const NACHLESEN_MS = 10 * 60000;
  const KALENDER = /^calendar\.[a-z0-9_]+$/;
  const WETTER = {
    "clear-night": "mdi:weather-night", cloudy: "mdi:weather-cloudy", exceptional: "mdi:alert-circle-outline", fog: "mdi:weather-fog",
    hail: "mdi:weather-hail", lightning: "mdi:weather-lightning", "lightning-rainy": "mdi:weather-lightning-rainy",
    partlycloudy: "mdi:weather-partly-cloudy", pouring: "mdi:weather-pouring", rainy: "mdi:weather-rainy", snowy: "mdi:weather-snowy",
    "snowy-rainy": "mdi:weather-snowy-rainy", sunny: "mdi:weather-sunny", windy: "mdi:weather-windy", "windy-variant": "mdi:weather-windy-variant",
  };

  class FamilySyncKalender extends FamilySyncKarte {
    static getStubConfig() { return { ansicht: "woche", groesse: "normal", essen: true }; }
    static getConfigForm() {
      const t = formularsprache();
      return formular([
        { name: "titel", selector: { text: {} } },
        { name: "kalender", selector: { entity: { multiple: true, filter: { domain: "calendar", integration: "family_sync" } } } },
        abschnitt("ansichten", "mdi:view-week-outline", [
          { name: "ansichten", selector: { select: { multiple: true, mode: "list", options: ANSICHTEN.map((w) => ({ value: w, label: t[w] })) } } },
          { name: "ansicht", selector: auswahl(ANSICHTEN, t) },
          paar(zahl("tage_woche", 2, 7), zahl("tage", 1, 14, { default: 5 })),
          paar(zahl("stunden_von", 0, 23), zahl("stunden_bis", 1, 24)),
        ]),
        abschnitt("kopf", "mdi:page-layout-header", ["datum", "blaettern", "auswahl", "legende"].map((n) => schalter(n))),
        abschnitt("inhalt", "mdi:calendar-text-outline", [{ name: "wetter", selector: { entity: { filter: { domain: "weather" } } } }, schalter("essen"), schalter("notizen", false)]),
        groessenwahl(t),
      ]);
    }

    constructor() {
      super();
      this._lager = new Map();
      this._aus = new Set();
      this._fehler = [];
      this._vorhersage = [];
      this._lauf = 0;
      this._platz = 4;
      this._blatt = el("dialog", { class: "blatt", onclick: (e) => { if (e.target === this._blatt) this._blatt.close(); }, onclose: () => {
        // Der Knopf kann inzwischen neu gezeichnet sein.
        const knopf = [...this._karte.querySelectorAll("[data-fokus]")].find((x) => x.dataset.fokus === this._von);
        if (knopf) knopf.focus({ preventScroll: true });
      } });
      this.shadowRoot.append(this._blatt);
      for (const art of ["pointerdown", "keydown", "wheel"]) this.addEventListener(art, () => { this._beruehrt = Date.now(); }, { passive: true });
    }

    setConfig(roh) {
      const k = roh || {};
      if (k.kalender !== undefined && k.kalender !== null && !(Array.isArray(k.kalender) && k.kalender.every((x) => typeof x === "string" && KALENDER.test(x)))) throw new Error("kalender: calendar.…");
      pruefe(k, "ansicht", ANSICHTEN);
      pruefe(k, "groesse", GROESSEN);
      pruefe(k, "dichte", Object.keys(DICHTEN));
      if (!leer(k.ansichten) && !(Array.isArray(k.ansichten) && k.ansichten.every((a) => ANSICHTEN.includes(a)))) throw new Error("ansichten: [" + ANSICHTEN.join(", ") + "]");
      const stunde = (name, min, max) => {
        if (leer(k[name])) return null;
        // Begrenzen statt ablehnen: Beim Tippen im Editor steht vor der 18 erst eine 1.
        const n = Math.round(Number(k[name]));
        return Number.isNaN(n) ? null : Math.max(min, Math.min(max, n));
      };
      const von = stunde("stunden_von", 0, 23), bis = stunde("stunden_bis", 1, 24);
      const alt = this._konfig;
      this._konfig = {
        titel: k.titel ? String(k.titel) : "", kalender: k.kalender || [], ...ansichtenwahl(k.ansichten, k.ansicht), groesse: k.groesse || "normal", dichte: k.dichte || "normal",
        tageWoche: leer(k.tage_woche) ? 0 : Math.min(7, Math.max(2, Math.round(Number(k.tage_woche)) || 7)), stunden: { von, bis },
        datum: k.datum !== false, blaettern: k.blaettern !== false, auswahl: k.auswahl !== false, legende: k.legende !== false,
        tage: Math.min(14, Math.max(1, Math.round(Number(k.tage)) || 5)), essen: k.essen !== false, notizen: k.notizen === true,
        wetter: typeof k.wetter === "string" && k.wetter.startsWith("weather.") ? k.wetter : "",
      };
      if (!alt || alt.ansicht !== this._konfig.ansicht || !this._konfig.auswahl || !this._konfig.ansichten.includes(this._ansicht)) this._ansicht = this._konfig.ansicht;
      // Ohne Legende ließe sich ein ausgeblendeter Kalender nicht wieder einblenden.
      if (!this._konfig.legende) this._aus.clear();
      this._stundeEm = 0;
      if (this._hass) { this._letzteMarke = this._marke(); this._neueDaten(); }
      this.zeichnen();
    }
    getCardSize() { return { normal: 12, kompakt: 9, sehr_kompakt: 7 }[this._konfig ? this._konfig.dichte : "normal"]; }
    getGridOptions() { return { columns: "full", rows: { normal: 12, kompakt: 9, sehr_kompakt: 7 }[this._konfig ? this._konfig.dichte : "normal"], min_columns: 4, min_rows: 3 }; }

    get _unterMass() { return this._hoehe > 0 && this._hoehe < 300; }
    /** Die Ansichten zum Wählen. Nur eine oder ausgeschaltet heißt: keine Auswahl. */
    get _wechsel() { return this._konfig.auswahl && this._konfig.ansichten.length > 1 ? this._konfig.ansichten : []; }
    /** Zum Tag springen nur, wenn Auswahl und „Heute“ den Weg zurück zeigen. Sonst öffnet der Tag ein Blatt. */
    _zumTag(tag) { if (this._konfig.blaettern && this._wechsel.includes("tag")) this._gehe("tag", tag); else this._zeigeTag(tag); }

    get _zone() {
      const eigene = this._hass.locale && this._hass.locale.time_zone === "local" && Intl.DateTimeFormat().resolvedOptions().timeZone;
      return eigene || this._hass.config.time_zone;
    }
    get _erster() {
      const h = this._hass.locale && this._hass.locale.first_weekday;
      const fest = nimm({ monday: 0, tuesday: 1, wednesday: 2, thursday: 3, friday: 4, saturday: 5, sunday: 6 }, h, null);
      if (fest !== null) return fest;
      try {
        const l = new Intl.Locale(this._sprache), w = l.getWeekInfo ? l.getWeekInfo() : l.weekInfo;
        return w ? (w.firstDay + 6) % 7 : 0;
      } catch (_) { return 0; }
    }
    get _spalten() { return wochenspalten(this._breite, this._em, this._dichte.spalte, this._konfig.tageWoche); }
    _jetzt() { return wand(Date.now(), this._zone); }

    /** Die Kalender der Karte: gewählt oder alle von Family Sync. */
    _kalender() {
      const h = this._hass;
      const ids = this._konfig.kalender.length ? this._konfig.kalender
        : Object.keys(h.states).filter((id) => KALENDER.test(id) && h.entities && h.entities[id] && h.entities[id].platform === "family_sync" && !h.entities[id].hidden).sort();
      const dunkel = this.hasAttribute("dunkel");
      const geraet = (id) => { const e = h.entities && h.entities[id], d = e && h.devices && h.devices[e.device_id]; return d ? d.name_by_user || d.name || "" : ""; };
      return ids.filter((id) => h.states[id]).map((id) => {
        const a = h.states[id].attributes;
        let name = String(a.friendly_name || id);
        const vorn = geraet(id);
        if (vorn && name.startsWith(vorn + " ")) name = name.slice(vorn.length + 1);
        return { id, name, farbe: farbe(a.farbe, dunkel), essen: a.essen === true };
      });
    }

    /** Ändert sich diese Marke, liest die Karte neu. `stand` kommt vom Server von Family Sync. */
    _marke() {
      if (!this._konfig) return "";
      const h = this._hass;
      return JSON.stringify([this._sprache, this._zone, this._erster, this.hasAttribute("dunkel"), this._kalender().map((k) => [k, h.states[k.id].state === "unavailable", h.states[k.id].attributes.stand])]);
    }

    _verbunden() {
      this._takt = setInterval(() => this._ticken(), 30000);
      this._wetterHolen();
      if (this._hass) this._laden();
    }
    _getrennt() { clearInterval(this._takt); clearTimeout(this._sammeln); this._wetterLassen(); this._geladen = ""; if (this._blatt.open) this._blatt.close(); }

    _ticken() {
      const jetzt = Date.now(), wand = this._jetzt(), ruhe = jetzt - (this._beruehrt || 0);
      // In der Küche lesen auch Gäste: Einzelheiten gehen von selbst zu.
      if (this._blatt.open && ruhe > BLATT_MS) this._blatt.close();
      if (this._beruehrt && ruhe > RUHE_MS) {
        // Ein Tablett an der Wand kehrt von selbst zu heute zurück.
        this._beruehrt = 0;
        this._gehe(this._konfig.ansicht, null);
      } else if (this._stunde && wand.slice(0, 13) !== this._stunde) {
        // Neue Stunde oder neuer Tag: Vergangenes wird leiser, und ohne Berührung rückt das Raster mit.
        this._rollneu = !this._beruehrt;
        this._laden();
        this.zeichnen();
      } else this._jetztlinie();
      this._wetterHolen();
      if (jetzt - (this._gelesen || 0) > NACHLESEN_MS) this._laden(true);
    }

    _tage() { return zeitraum(this._ansicht, this._anker || this._jetzt().slice(0, 10), { tage: this._konfig.tage, erster: this._erster, spalten: this._spalten }); }

    _neueDaten() {
      if (!this.isConnected) return;
      this._wetterHolen();
      // Ein Abgleich ändert mehrere Kalender kurz nacheinander: einmal lesen reicht.
      clearTimeout(this._sammeln);
      this._sammeln = setTimeout(() => this._laden(true), SAMMELN_MS);
    }
    _neueGroesse() { this._laden(); this.zeichnen(); }

    _bereich(tage) { return `${tage[0]}/${tage[tage.length - 1]}/${this._zone}`; }

    async _laden(neu = false) {
      if (!this._hass || !this._konfig || !this.isConnected || !this._breite) return;
      const tage = this._tage(), kalender = this._kalender();
      const schluessel = [tage[0], tage[tage.length - 1], ...kalender.map((k) => k.id)].join();
      if (!neu && schluessel === this._geladen) return;
      this._geladen = schluessel;
      this._gelesen = Date.now();
      const lauf = ++this._lauf;
      // Einen Tag weiter auf beiden Seiten, damit jede Zone abgedeckt ist.
      const frage = `?start=${plusTage(tage[0], -1)}T00:00:00Z&end=${plusTage(tage[tage.length - 1], 2)}T00:00:00Z`;
      const ergebnis = await Promise.all(kalender.map(async (k) => {
        try { return [k, await this._hass.callApi("GET", `calendars/${k.id}${frage}`)]; } catch (_) { return [k, null]; }
      }));
      if (lauf !== this._lauf) return;
      this._fehler = ergebnis.filter(([, r]) => !Array.isArray(r)).map(([k]) => k.name);
      const bereich = this._bereich(tage), alt = this._lager.get(bereich) || new Map();
      // Ein Fehler lässt stehen, was schon da ist.
      const neuer = new Map(ergebnis.map(([k, r]) => [k.id, Array.isArray(r) ? r.map((x) => termin(x, k.id, this._zone)).filter(Boolean) : alt.get(k.id) || []]));
      this._lager.delete(bereich);
      this._lager.set(bereich, neuer);
      // Die zuletzt gesehenen Zeiträume stehen beim Blättern sofort da.
      if (this._lager.size > 12) this._lager.delete(this._lager.keys().next().value);
      this.zeichnen();
    }

    _wetterLassen() {
      const w = this._abo;
      this._abo = null;
      if (w) w.zusage.then((ab) => ab && ab()).catch(() => {});
    }
    _wetterHolen() {
      const id = this._konfig && this._konfig.wetter;
      if (this._abo && this._abo.id === id) return;
      this._wetterLassen();
      this._vorhersage = [];
      if (!id || !this._hass || !this._hass.states[id]) return;
      const abo = { id };
      this._abo = abo;
      abo.zusage = this._hass.connection.subscribeMessage((n) => {
        if (this._abo !== abo) return;
        this._vorhersage = Array.isArray(n.forecast) ? n.forecast : [];
        this.zeichnen();
      }, { type: "weather/subscribe_forecast", entity_id: id, forecast_type: "daily" }).catch(() => { if (this._abo === abo) this._abo = null; });
    }
    _wetterAm(tag) {
      const w = this._vorhersage.find((x) => x && x.datetime && wand(x.datetime, this._zone).slice(0, 10) === tag);
      if (!w || typeof w.temperature !== "number") return null;
      const zustand = this._hass.formatEntityState && this._hass.states[this._konfig.wetter]
        ? this._hass.formatEntityState(this._hass.states[this._konfig.wetter], w.condition) : String(w.condition || "");
      const tief = typeof w.templow === "number" ? `/${Math.round(w.templow)}°` : "";
      return el("span", { class: "wetter", title: zustand }, symbol(nimm(WETTER, w.condition, "mdi:thermometer")), el("span", { class: "nur-vorlesen" }, zustand + " "), `${Math.round(w.temperature)}°`, tief && el("span", { class: "tief" }, tief));
    }

    // Datum und Zeit als Text

    _datum(tag, wie) { return new Intl.DateTimeFormat(this._sprache, { timeZone: "UTC", ...wie }).format(alsUtc(tag)); }
    _uhr(w) {
      const f = this._hass.locale && this._hass.locale.time_format;
      const zwoelf = f === "12" || (f !== "24" && new Intl.DateTimeFormat(f === "system" ? undefined : this._sprache, { hour: "numeric" }).resolvedOptions().hour12);
      if (!zwoelf) return w.slice(11, 16);
      const h = +w.slice(11, 13);
      return `${h % 12 || 12}:${w.slice(14, 16)} ${h < 12 ? "AM" : "PM"}`;
    }
    _zeitText(t, tag) {
      if (t.ganz) return this._t.ganztaegig;
      if (tag && ersterTag(t) < tag) return letzterTag(t) > tag ? this._t.ganztaegig : `${this._t.bis} ${this._uhr(t.ende)}`;
      if (tag && letzterTag(t) > tag) return `${this._t.ab} ${this._uhr(t.start)}`;
      return t.bis > t.von ? `${this._uhr(t.start)} – ${this._uhr(t.ende)}` : this._uhr(t.start);
    }
    /** Nur der Beginn, bei Terminen aus dem Vortag das Ende. */
    _zeitKurz(t, tag) { return ersterTag(t) < tag ? `${this._t.bis} ${this._uhr(t.ende)}` : this._uhr(t.start); }
    _langText(t) {
      const wie = { weekday: "long", day: "numeric", month: "long" };
      const a = this._datum(ersterTag(t), wie), b = this._datum(letzterTag(t), wie);
      if (t.ganz) return a === b ? `${a}, ${this._t.ganztaegig}` : `${a} ${this._t.bis} ${b}`;
      if (a === b) return `${a}, ${this._uhr(t.start)}${t.bis > t.von ? ` ${this._t.bis} ${this._uhr(t.ende)}` : ""}`;
      return `${a}, ${this._uhr(t.start)} ${this._t.bis} ${b}, ${this._uhr(t.ende)}`;
    }
    _ueberschrift(tage) {
      const m = { month: "long", year: "numeric" };
      if (this._ansicht === "monat") return this._datum(this._anker || this._heute, m);
      if (tage.length === 1) return this._datum(tage[0], { weekday: "long", day: "numeric", month: "long" });
      const a = tage[0], b = tage[tage.length - 1];
      if (a.slice(0, 7) === b.slice(0, 7)) return this._datum(a, m);
      return `${this._datum(a, a.slice(0, 4) === b.slice(0, 4) ? { month: "long" } : m)} – ${this._datum(b, m)}`;
    }

    // Zeichnen

    _inhalt() {
      const t = this._t, k = this._konfig;
      this._stunde = this._jetzt().slice(0, 13);
      this._heute = this._stunde.slice(0, 10);
      const kalender = this._kalender();
      if (!kalender.length) return [el("div", { class: "leer" }, t.keinKalender)];
      if (!this._breite) return [];
      this._je = new Map(kalender.map((x) => [x.id, x]));
      const tage = this._tage();
      const lager = this._lager.get(this._bereich(tage));
      this._wartet = !lager;
      this._sage(this._ueberschrift(tage));
      const alle = kalender.flatMap((x) => (this._aus.has(x.id) || !lager ? [] : lager.get(x.id) || []));
      this._essen = new Map();
      if (k.essen) for (const x of alle) if (this._je.get(x.kalender).essen) for (const tag of tage) if (amTag(x, tag)) this._essen.set(tag, [...new Set([...(this._essen.get(tag) || []), x.titel || t.essen])]);
      const termine = alle.filter((x) => !this._je.get(x.kalender).essen).sort(reihe);
      this._termine = termine;
      const kopf = this._kopf(tage), legende = k.legende ? this._legende(kalender.filter((x) => !(x.essen && k.essen))) : null;
      this.toggleAttribute("kopflos", !kopf && !legende && !this._fehler.length);
      const koerper = this._ansicht === "monat" ? this._monat(tage, termine) : this._ansicht === "agenda" ? this._agenda(tage, termine) : this._raster(tage, termine);
      return [kopf, legende,
        this._wartet && !k.datum && el("div", { class: "laedt" }, t.laedt),
        this._fehler.length ? el("div", { class: "hinweis", role: "status" }, t.fehler + this._fehler.join(", "), el("button", { type: "button", onclick: () => this._laden(true) }, t.nochmal)) : null,
        koerper];
    }

    _gehe(ansicht, anker) {
      this._ansicht = ansicht;
      this._anker = anker;
      this._rollneu = true;
      this._laden();
      this.zeichnen();
    }

    _kopf(tage) {
      const t = this._t, spalten = this._spalten, opt = { tage: this._konfig.tage, spalten };
      const anker = this._anker || this._heute;
      const weiter = (r) => () => this._gehe(this._ansicht, blaettern(this._ansicht, anker, r, opt));
      const neben = this._ansicht === "woche" && spalten === 7 ? `${t.kw} ${kalenderwoche(tage[0])}` : "";
      const k = this._konfig, wechsel = this._wechsel;
      const titel = [k.titel && el(k.datum ? "span" : "h2", k.datum ? { class: "neben" } : null, k.titel),
        ...(k.datum ? [el("h2", null, this._ueberschrift(tage)), neben && el("span", { class: "neben" }, neben), this._ansicht === "tag" && this._wetterAm(tage[0]), this._wartet && el("span", { class: "neben" }, t.laedt)] : [])].filter(Boolean);
      if (!titel.length && !k.blaettern && !wechsel.length) return null;
      return el("div", { class: "kopf" },
        titel.length > 0 && el("div", { class: "titel" }, titel),
        k.blaettern && el("div", { class: "gruppe" },
          el("button", { type: "button", class: "rund", "aria-label": t.zurueck, "data-fokus": "zurueck", onclick: weiter(-1) }, symbol("mdi:chevron-left")),
          el("button", { type: "button", class: "rund wort", "data-fokus": "heute", onclick: () => this._gehe(this._ansicht, null) }, t.heute),
          el("button", { type: "button", class: "rund", "aria-label": t.vor, "data-fokus": "vor", onclick: weiter(1) }, symbol("mdi:chevron-right"))),
        wechsel.length > 0 && this._wahl(t.ansicht, wechsel.map((a) => [a, a === "woche" && spalten < 7 ? `${spalten} ${t.tage}` : t[a]]), this._ansicht, (a) => this._gehe(a, this._anker)));
    }

    _legende(kalender) {
      if (kalender.length < 2) return null;
      return el("div", { class: "legende", role: "group", "aria-label": this._t.kalender }, kalender.map((k) => {
        const aus = this._aus.has(k.id);
        return el("button", { type: "button", "aria-pressed": String(!aus), "data-fokus": "legende-" + k.id, stil: { "--farbe": k.farbe },
          onclick: () => { if (aus) this._aus.delete(k.id); else this._aus.add(k.id); this.zeichnen(); } },
        el("span", { class: "punkt" }), k.name);
      }));
    }

    /** Ein Termin als Knopf, der die Einzelheiten öffnet. */
    _knopf(t, klasse, stil, tag, ...inhalt) {
      const k = this._je.get(t.kalender), dunkel = this.hasAttribute("dunkel");
      const vorbei = t.ganz ? t.ende <= this._heute : t.bis < Date.now();
      return el("button", {
        type: "button", class: `termin ${klasse}${t.vorlaeufig ? " vorlaeufig" : ""}${vorbei ? " vorbei" : ""}`, "data-fokus": t.schluessel + tag,
        stil: { "--farbe": k.farbe, "--grund": durchscheinend(k.farbe, (dunkel ? 0.28 : 0.16) * (vorbei ? 0.6 : 1)), "--auf": schriftAuf(k.farbe), ...stil },
        "aria-label": [t.titel || this._t.termin, this._langText(t), t.vorlaeufig && this._t.vorlaeufig, `${this._t.kalender} ${k.name}`].filter(Boolean).join(", "),
        onclick: () => { if (!this._blatt.open) this._von = t.schluessel + tag; this._zeige(t); },
      }, inhalt);
    }

    _zeige(t) {
      const k = this._je.get(t.kalender), x = this._t;
      const zeile = (icon, name, text) => text && el("div", { class: "zeile" }, symbol(icon), el("span", { class: "nur-vorlesen" }, name + ": "), el("span", { class: "wert" }, text));
      this._blatt.replaceChildren(el("div", { class: "blattinhalt", stil: { "--farbe": k.farbe } },
        el("h3", null, t.titel || x.termin),
        t.vorlaeufig && el("p", { class: "leise" }, x.vorlaeufig),
        zeile("mdi:clock-outline", x.zeit, this._langText(t)),
        el("div", { class: "zeile" }, el("span", { class: "punkt" }), el("span", { class: "nur-vorlesen" }, x.kalender + ": "), el("span", { class: "wert" }, k.name)),
        zeile("mdi:map-marker-outline", x.ort, t.ort),
        this._konfig.notizen && zeile("mdi:text", x.notiz, t.notiz),
        el("button", { type: "button", class: "rund wort", autofocus: true, onclick: () => this._blatt.close() }, x.schliessen)));
      this._oeffneBlatt(t.titel || x.termin);
    }

    /** Ein Tag als Blatt: alles, was in der Karte keinen Platz hat. */
    _zeigeTag(tag, von = "tag-") {
      const x = this._t, name = this._datum(tag, { weekday: "long", day: "numeric", month: "long" });
      const hier = (this._termine || []).filter((t) => amTag(t, tag)), essen = (this._essen.get(tag) || []).join(", ");
      this._von = von + tag;
      this._blatt.replaceChildren(el("div", { class: "blattinhalt tagblatt" }, el("h3", null, name, this._wetterAm(tag)),
        essen && el("div", { class: "mahl" }, symbol("mdi:silverware-fork-knife"), el("span", { class: "nur-vorlesen" }, x.essen + ": "), el("span", null, essen)),
        this._karten(hier, tag),
        el("button", { type: "button", class: "rund wort", autofocus: true, onclick: () => this._blatt.close() }, x.schliessen)));
      this._oeffneBlatt(name);
    }
    _oeffneBlatt(name) {
      this._blatt.setAttribute("aria-label", name);
      this._beruehrt = Date.now(); // Vorleser wie VoiceOver klicken ohne Finger und Taste.
      if (!this._blatt.open) this._blatt.showModal(); else this._blatt.querySelector("[autofocus]").focus();
    }

    /** Die Termine eines Tages untereinander, für Agenda, Monat und Blatt. */
    _karten(hier, tag) {
      const x = this._t;
      return [...hier.map((t) => this._knopf(t, "karte", {}, tag, el("span", { class: "zeit" }, this._zeitText(t, tag)), el("span", { class: "name" }, t.titel || x.termin))),
        !hier.length && !this._wartet && el("p", { class: "nichts" }, x.nichts)];
    }

    _tagkopf(tag, ...dazu) {
      const heute = tag === this._heute;
      return el("button", { type: "button", class: "tagkopf" + (heute ? " heute" : ""), "data-fokus": "tag-" + tag, "aria-current": heute ? "date" : null,
        "aria-label": this._datum(tag, { weekday: "long", day: "numeric", month: "long" }), onclick: () => this._zumTag(tag) },
      el("span", { class: "wtag" }, this._datum(tag, { weekday: "short" })), el("span", { class: "zahl" }, String(+tag.slice(8))), dazu);
    }

    _raster(tage, termine) {
      const x = this._t, spalten = { "--tage": tage.length };
      const unten = termine.filter((t) => !oben(t));
      const roh = tage.map((tag) => unten.filter((t) => amTag(t, tag)).map((t) => ({ t, ...lageAm(t, tag) })));
      const { von, bis } = stundenfenster(roh.flat(), this._konfig.stunden);
      // Eine Stunde ist so hoch wie eingestellt, mit freiem Platz höher. Kein Block wird niedriger als eine Zeile.
      const stunde = Math.max(this._dichte.stunde, this._stundeEm || 0), mindest = Math.max(30, Math.ceil((1.35 / stunde) * 60));
      const teile = roh.map((l) => zuschneiden(l, { von, bis }, mindest)), je = teile.map((l) => spuren(l.drin, mindest));
      const lang = (bis - von) * 60, stelle = (m) => `${((m - von * 60) / lang) * 100}%`;
      this._fenster = { von, bis };
      const ganz = balken(tage, termine.filter(oben));
      // Was außerhalb der eingestellten Stunden liegt, steht oben mit der Uhrzeit, statt zu verschwinden.
      const reihen = ganz.reduce((n, b) => Math.max(n, b.zeile + 1), 0);
      const rest = teile.flatMap((l, i) => l.draussen.sort((a, b) => a.von - b.von).map(({ t }, n) => ({ t, spalte: i, zeile: reihen + n, viele: l.draussen.length })));
      const klein = this._konfig.groesse === "mini" ? 1 : 1.11; // Schrift im Block: 1 oder 0.9
      const stunden = Array.from({ length: bis - von }, (_, i) => von + i);
      const uhr = (h) => this._uhr(`2000-01-01T${zwei(h % 24)}:00`).replace(/:00( |$)/, (_, y) => (y ? " " : ":00"));
      return el("div", { class: "raster" + (tage.length === 1 ? " einer" : ""), stil: spalten, "data-roll": this._ansicht + tage[0] },
        el("div", { class: "fest" },
          (tage.length > 1 || !this._konfig.datum) && el("div", { class: "reihe koepfe" }, el("span", null), tage.map((tag) => this._tagkopf(tag, this._wetterAm(tag)))),
          this._essen.size ? el("div", { class: "reihe essen" }, el("span", { class: "rand", title: x.essen }, symbol("mdi:silverware-fork-knife"), el("span", { class: "nur-vorlesen" }, x.essen)),
            tage.map((tag) => el("span", { class: "gericht" }, (this._essen.get(tag) || []).join(", ")))) : null,
          ganz.length + rest.length ? el("div", { class: "reihe ganz" }, ganz.map((b) => this._knopf(b.t, `voll${b.vorher ? " vorher" : ""}${b.nachher ? " nachher" : ""}`,
            { "grid-column": `${b.spalte + 2} / span ${b.breite}`, "grid-row": b.zeile + 1 }, tage[0], el("span", { class: "name" }, b.t.titel || x.termin))),
          rest.filter((b) => b.zeile < reihen + (b.viele > 2 ? 1 : 2)).map((b) => this._knopf(b.t, "zeile1", { "grid-column": b.spalte + 2, "grid-row": b.zeile + 1 }, tage[b.spalte], el("span", { class: "zeit" }, this._zeitKurz(b.t, tage[b.spalte])), el("span", { class: "name" }, b.t.titel || x.termin))),
          rest.filter((b) => b.viele > 2 && b.zeile === reihen + 1).map((b) => el("button", { type: "button", class: "rest", "data-fokus": "rest-" + tage[b.spalte], stil: { "grid-column": b.spalte + 2, "grid-row": reihen + 2 },
            onclick: () => this._zeigeTag(tage[b.spalte], "rest-") }, `+${b.viele - 1} ${x.weitere}`))) : null),
        el("div", { class: "stunden", stil: { "--stunden": bis - von } },
          stunden.map((h) => el("div", { class: "linie", stil: { top: stelle(h * 60) } }, h > von && el("span", null, uhr(h)))),
          el("div", { class: "reihe spalten" }, el("span", null), tage.map((tag, i) => el("div", { class: "spalte" + (tag === this._heute ? " heute" : "") },
            je[i].map((l) => {
              const dauer = Math.max(mindest, l.bis - l.von), em = (dauer / 60) * stunde, hoehe = Math.min(dauer, bis * 60 - l.von);
              // Nur ganze Zeilen: Schrift 0.9, Zeile 1.2, unten die Uhrzeit.
              const zeilen = Math.max(1, Math.floor((em * klein - 1.7) / 1.2)), breit = (this._breite / this._em - 3.4) / tage.length / l.spuren;
              const titel = l.t.titel || x.termin;
              return this._knopf(l.t, "block" + (breit < 5 ? " eng" : "") + (breit < 5 || (breit < 8 && l.ab % 60 === 0) ? " knapp" : "") + (em < (klein === 1 ? 2.6 : 2.25) ? " kurz" : em < 3.75 ? " mittel" : ""), {
                top: stelle(l.von), height: `${(hoehe / lang) * 100}%`, left: `${(l.spur / l.spuren) * 100}%`, width: `${100 / l.spuren}%`, "--zeilen": zeilen,
              }, tag, el("span", { class: "name" }, zeilen > 1 ? titel.split(/\s+/).flatMap((w) => [el("span", null, w), " "]) : titel), el("span", { class: "zeit" }, em < 3.75 || (breit < 7.5 && l.ab > 0) ? this._uhr(l.t.start) : this._zeitText(l.t, tag)));
            }),
            tag === this._heute ? el("div", { class: "jetzt", "aria-hidden": "true" }) : null)))));
    }

    _jetztlinie() {
      const linie = this._karte.querySelector(".jetzt");
      if (!linie || !this._fenster) return;
      const { von, bis } = this._fenster, m = minuten(this._jetzt());
      linie.hidden = m < von * 60 || m > bis * 60;
      linie.style.top = `${((m - von * 60) / ((bis - von) * 60)) * 100}%`;
    }

    _rollen(e) {
      // Beim Öffnen steht die Zeit eine Stunde vor jetzt oben, sonst 7 Uhr.
      const linie = e.querySelector(".jetzt"), stunden = e.querySelector(".stunden");
      if (!stunden || !this._fenster) return;
      const { von, bis } = this._fenster, je = stunden.offsetHeight / (bis - von);
      const ziel = linie ? minuten(this._jetzt()) / 60 - 1 : 7;
      e.scrollTop = Math.max(0, (Math.floor(ziel) - von) * je - je / 3);
    }

    _gezeichnet() { this._jetztlinie(); this._messen(); }

    _agenda(tage, termine) {
      const x = this._t;
      return el("div", { class: "agenda", stil: { "--tage": Math.min(tage.length, agendaspalten(this._breite, this._em, this._dichte.agenda)) }, "data-roll": "agenda" + tage[0] }, tage.map((tag) => {
        const hier = termine.filter((t) => amTag(t, tag));
        const essen = (this._essen.get(tag) || []).join(", ");
        return el("section", { class: "tagspalte" + (tag === this._heute ? " heute" : ""), "aria-label": this._datum(tag, { weekday: "long", day: "numeric", month: "long" }) },
          this._tagkopf(tag, this._wetterAm(tag)),
          essen && el("div", { class: "mahl" }, symbol("mdi:silverware-fork-knife"), el("span", { class: "nur-vorlesen" }, x.essen + ": "), el("span", null, essen)),
          this._karten(hier, tag));
      }));
    }

    _monat(tage, termine) {
      const x = this._t, monat = (this._anker || this._heute).slice(0, 7), wochenzahl = tage.length / 7;
      // Kompakt und zu niedrig für Zeilen mit Titeln: Punkte wie am Telefon, der Tag daneben.
      const niedrig = this._konfig.dichte !== "normal" && this._hoehe > 0 && this._hoehe / this._em - 5 < wochenzahl * (this._dichte.rand + 1.5), schmal = this.schmal || niedrig;
      const reihen = [];
      for (let i = 0; i < tage.length; i += 7) reihen.push(tage.slice(i, i + 7));
      if (schmal && !tage.includes(this._gewaehlt || "")) this._gewaehlt = tage.includes(this._heute) && this._heute.startsWith(monat) ? this._heute : monat + "-01";
      if (schmal && !this._gewaehlt.startsWith(monat)) this._gewaehlt = this._heute.startsWith(monat) ? this._heute : monat + "-01";
      const gitter = el("div", { class: "monat" + (schmal ? " punkte" : ""), stil: { "--wochen": reihen.length } },
        el("div", { class: "wochentage", "aria-hidden": "true" }, reihen[0].map((tag) => el("span", null, this._datum(tag, { weekday: "short" })))),
        reihen.map((woche) => {
          const alle = balken(woche, termine), { sichtbar, mehr } = begrenzen(alle, 7, this._platz);
          return el("div", { class: "monatswoche" }, woche.map((tag, i) => {
            const hier = termine.filter((t) => amTag(t, tag)), heute = tag === this._heute;
            return el("button", { type: "button", "data-fokus": "tag-" + tag, class: `zelle${heute ? " heute" : ""}${tag.startsWith(monat) ? "" : " fremd"}${i >= 5 ? " ende" : ""}${schmal && tag === this._gewaehlt ? " gewaehlt" : ""}`,
              stil: { "grid-column": i + 1 }, "aria-current": heute ? "date" : null, "aria-pressed": schmal ? String(tag === this._gewaehlt) : null,
              "aria-label": `${this._datum(tag, { weekday: "long", day: "numeric", month: "long" })}, ${hier.length} ${hier.length === 1 ? x.termin : x.termine}`,
              onclick: () => { if (schmal) { this._gewaehlt = tag; this.zeichnen(); } else this._zumTag(tag); } },
            el("span", { class: "zahl" }, !schmal && !this._konfig.datum && tag.endsWith("-01") ? this._datum(tag, { day: "numeric", month: "short" }) : String(+tag.slice(8))),
            schmal && el("span", { class: "punktreihe" }, [...new Set(hier.map((t) => t.kalender))].slice(0, 4).map((id) => el("span", { class: "punkt", stil: { "--farbe": this._je.get(id).farbe } }))),
            !schmal && mehr[i] > 0 && el("span", { class: "mehr" }, `+${mehr[i]} ${x.weitere}`));
          }), !schmal && el("div", { class: "lagen" }, sichtbar.map((b) => {
            const lang = oben(b.t) || b.breite > 1;
            return this._knopf(b.t, `${lang ? "voll" : "zeile1"}${b.vorher ? " vorher" : ""}${b.nachher ? " nachher" : ""}`, { "grid-column": `${b.spalte + 1} / span ${b.breite}`, "grid-row": b.zeile + 1 }, woche[0],
              !lang && el("span", { class: "zeit" }, this._uhr(b.t.start)), el("span", { class: "name" }, b.t.titel || x.termin));
          })));
        }));
      if (!schmal) return gitter;
      const tag = this._gewaehlt, hier = termine.filter((t) => amTag(t, tag)), essen = (this._essen.get(tag) || []).join(", ");
      return el("div", { class: "monatsteil" + (niedrig && this._breite > 30 * this._em ? " quer" : ""), "data-roll": "monat" + monat }, gitter, el("section", { class: "tagspalte", "aria-live": "polite" },
        el("h3", null, this._datum(tag, { weekday: "long", day: "numeric", month: "long" }), this._wetterAm(tag)),
        essen && el("div", { class: "mahl" }, symbol("mdi:silverware-fork-knife"), el("span", null, essen)),
        this._karten(hier, tag)));
    }

    /** Wie viele Zeilen in eine Woche des Monats passen. */
    _messen() {
      const k = this._konfig, stunden = this._karte.querySelector(".stunden");
      if (stunden && this._fenster && (k.dichte !== "normal" || k.stunden.von !== null || k.stunden.bis !== null)) {
        const em = Math.round((stunden.clientHeight / (this._fenster.bis - this._fenster.von) / parseFloat(getComputedStyle(stunden).fontSize)) * 10) / 10;
        const alt = Math.max(this._dichte.stunde, this._stundeEm || 0);
        if (Math.abs(Math.max(this._dichte.stunde, em) - alt) > 0.15) { this._stundeEm = em; this._jetztZeichnen(); }
        return;
      }
      const woche = this._karte.querySelector(".monatswoche");
      if (!woche || !woche.querySelector(".lagen")) return;
      const em = parseFloat(getComputedStyle(woche).fontSize), platz = Math.max(1, Math.min(8, Math.floor(0.05 + (woche.clientHeight - this._dichte.rand * em) / (parseFloat(getComputedStyle(woche.querySelector(".lagen")).gridAutoRows) + 0.1 * em))));
      if (platz !== this._platz) { this._platz = platz; this._jetztZeichnen(); }
    }
  }

  FamilySyncKalender.STIL = `
    :host { min-height: 0; }
    ha-card { position: relative; max-height: var(--fs-hoehe, calc(100vh - var(--header-height, 56px) - 16px)); }
    .gruppe { display: inline-flex; gap: .35em; }
    .legende { display: flex; flex-wrap: wrap; gap: .35em; padding: 0 1em .7em; }
    .legende button { display: inline-flex; align-items: center; gap: .45em; min-height: max(2.1em, 40px); padding: 0 .8em 0 .65em; border-radius: 2em; background: var(--_flaeche); font-size: .9em; font-weight: 600; }
    .legende button[aria-pressed="false"] { background: none; color: var(--_leise); text-decoration: line-through; }
    .legende button[aria-pressed="false"] .punkt { background: none; }
    .punkt { width: .75em; height: .75em; border-radius: 50%; background: var(--farbe); border: 2px solid var(--farbe); flex: none; }
    .titel .wetter { font-size: 1em; align-self: center; }
    .wetter { display: inline-flex; align-items: center; gap: .2em; font-size: .85em; font-weight: 600; white-space: nowrap; }
    .wetter .tief { color: var(--_leise); font-weight: 500; }

    .termin { position: relative; display: block; min-width: 0; overflow: hidden; color: var(--_text); background-color: var(--_karte); border-radius: calc(var(--_radius) * .7); }
    .termin .name { font-weight: 650; overflow-wrap: anywhere; }
    .termin .zeit { font-variant-numeric: tabular-nums; }
    .block, .karte { background-image: linear-gradient(var(--grund), var(--grund)); border-left: .3em solid var(--farbe); }
    .voll { background: var(--farbe); color: var(--auf); padding: .16em .55em; font-size: .88em; white-space: nowrap; text-overflow: ellipsis; }
    .voll.vorher { border-top-left-radius: 0; border-bottom-left-radius: 0; }
    .voll.nachher { border-top-right-radius: 0; border-bottom-right-radius: 0; }
    .vorlaeufig.block, .vorlaeufig.karte { background-image: none; outline: 2px dashed var(--farbe); outline-offset: -2px; }
    .vorlaeufig.voll { background: var(--_karte); color: var(--_text); outline: 2px dashed var(--farbe); outline-offset: -2px; }
    .vorbei:not(.voll) .name, .vorbei:not(.voll) .zeit { color: var(--_leise); }
    .vorbei.voll { background: var(--_karte) linear-gradient(var(--grund), var(--grund)); color: var(--_leise); }
    .termin:focus-visible { outline: 3px solid var(--_text); outline-offset: 1px; z-index: 5; }

    .tagkopf { display: flex; align-items: center; gap: .1em .45em; min-width: 0; padding: .3em .2em .4em; }
    .tagkopf .wtag { color: var(--_leise); font-weight: 600; font-size: .95em; }
    .tagkopf .zahl { font-size: 1.45em; font-weight: 700; font-variant-numeric: tabular-nums; min-width: 1.5em; height: 1.5em; line-height: 1.5em; text-align: center; border-radius: 1.5em; }
    .heute > .zahl, .tagkopf.heute .zahl { background: var(--_text); color: var(--_karte); }
    .tagkopf.heute .wtag { color: var(--_text); }

    .raster { flex: 1 1 auto; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; border-top: 1px solid var(--_linie); position: relative; }
    .reihe { display: grid; grid-template-columns: 3.4em repeat(var(--tage), minmax(0, 1fr)); }
    .fest { position: sticky; top: 0; z-index: 4; background: var(--_karte); border-bottom: 1px solid var(--_linie); padding-bottom: .3em; }
    .koepfe .tagkopf { justify-content: center; align-content: flex-start; flex-wrap: wrap; }
    .essen { align-items: start; font-size: .88em; color: var(--_text); padding-bottom: .35em; grid-template-columns: calc(3.4em / .88) repeat(var(--tage), minmax(0, 1fr)); }
    .essen .rand { justify-self: center; color: var(--_leise); }
    .essen .gericht { padding: 0 .4em; text-align: center; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; hyphens: auto; }
    .einer .fest { padding-top: .4em; } .einer .gericht { text-align: left; }
    .ganz { row-gap: 3px; }
    .ganz .termin { margin: 0 3px; }
    .stunden { position: relative; flex: 1 0 auto; min-height: calc(var(--stunden) * var(--_stunde, 3em)); }
    .linie { position: absolute; left: 3.4em; right: 0; border-top: 1px solid var(--_linie); opacity: .75; }
    .linie:first-child { border-top: 0; }
    .linie span { position: absolute; right: 100%; top: -.7em; width: 4em; padding-right: .55em; text-align: right; font-size: .82em; color: var(--_leise); font-variant-numeric: tabular-nums; }
    .spalten { position: absolute; inset: 0; }
    .spalte { position: relative; border-left: 1px solid var(--_linie); }
    .spalte.heute { background: var(--_band); }
    .block { position: absolute; border: solid var(--_karte); border-width: 1px 2px 1px 0; padding: .22em .4em; box-shadow: inset .3em 0 0 var(--farbe); padding-left: .6em; font-size: .9em; line-height: 1.2; display: flex; flex-direction: column; justify-content: flex-start; align-items: stretch; }
    .block .name { flex: none; max-height: calc(var(--zeilen) * 1.2em); overflow: hidden; }
    .block .name > span { display: inline-block; vertical-align: top; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .block .zeit { font-size: .92em; flex: none; white-space: nowrap; overflow: hidden; }
    .block.mittel .name, .block.kurz .name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .block.eng { font-size: .8em; padding-right: .1em; padding-left: .55em; }
    .block.kurz { padding-top: 0; padding-bottom: 0; flex-direction: row; gap: .4em; align-items: center; }
    .block.kurz .zeit { order: -1; flex: none; }
    .jetzt { position: absolute; left: 0; right: 0; height: 0; border-top: 2px solid var(--_jetzt); z-index: 3; pointer-events: none; }
    .jetzt::before { content: ""; position: absolute; left: -5px; top: -6px; width: 10px; height: 10px; border-radius: 50%; background: var(--_jetzt); }

    .agenda { flex: 1 1 auto; min-height: 0; overflow-y: auto; display: grid; grid-template-columns: repeat(var(--tage), minmax(0, 1fr)); gap: .6em; padding: .1em 1em 1em; }
    .tagspalte { display: flex; flex-direction: column; gap: .4em; min-width: 0; }
    .agenda .tagspalte { background: var(--_flaeche); border-radius: var(--_radius); padding: .35em .55em .7em; }
    .agenda .tagspalte.heute { background: var(--_band); box-shadow: inset 0 0 0 2px var(--_text); }
    .agenda .tagkopf .wetter { margin-left: auto; }
    .agenda .tagkopf { flex-wrap: wrap; }
    .karte { padding: .45em .6em .5em; hyphens: auto; -webkit-hyphens: auto; }
    .karte .zeit { display: block; font-size: .88em; }
    .karte .name { display: block; line-height: 1.2; }
    .mahl { display: flex; gap: .4em; align-items: flex-start; font-size: .92em; font-weight: 500; padding: 0 .1em .15em; overflow-wrap: anywhere; }
    .mahl ha-icon { color: var(--_leise); }
    .nichts { margin: .2em .1em; color: var(--_leise); font-size: .92em; }

    .monat { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; overflow-x: hidden; overflow-y: auto; }
    .wochentage { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); color: var(--_leise); font-weight: 600; font-size: .9em; padding-bottom: .3em; }
    .wochentage span { padding: 0 .6em; }
    .monatswoche { position: relative; flex: 1 1 6.2em; min-height: 5.4em; display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); border-top: 1px solid var(--_linie); overflow: hidden; }
    .zelle { grid-row: 1; display: flex; flex-direction: column; justify-content: space-between; align-items: flex-start; padding: .2em .25em; border-left: 1px solid var(--_linie); min-width: 0; }
    .zelle:first-child { border-left: 0; }
    .zelle.ende { background: var(--_flaeche); }
    .zelle.heute { background: var(--_band); }
    .zelle:focus-visible { outline-offset: -3px; }
    .zelle .zahl { font-weight: 700; font-variant-numeric: tabular-nums; min-width: 1.6em; height: 1.6em; line-height: 1.6em; text-align: center; border-radius: 1.6em; }
    .zelle.fremd .zahl { color: var(--_leise); font-weight: 500; }
    .zelle .mehr { font-size: .8em; font-weight: 600; color: var(--_leise); padding-left: .4em; }
    .lagen { position: absolute; left: 0; right: 0; top: 2.05em; display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); grid-auto-rows: max(1.45em, 24px); row-gap: .1em; pointer-events: none; }
    .lagen .termin { pointer-events: auto; margin: 0 3px; font-size: .84em; line-height: 1.5; padding-top: .08em; padding-bottom: 0; }
    .lagen .voll.vorher { margin-left: 0; } .lagen .voll.nachher { margin-right: 0; }
    .zeile1 { display: flex; gap: .35em; align-items: baseline; padding: 0 .35em 0 .5em; background-image: linear-gradient(var(--grund), var(--grund)); box-shadow: inset .25em 0 0 var(--farbe); }
    .zeile1 .zeit { font-size: .92em; }
    .zeile1 .name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
    .monatsteil { flex: 1 1 auto; min-height: 0; overflow-y: auto; }
    .monatsteil .tagspalte { padding: .8em 1em 1em; border-top: 1px solid var(--_linie); }
    .monatsteil h3 { margin: 0; font-size: 1.1em; display: flex; justify-content: space-between; }
    .punkte { padding: 0 .5em .5em; flex: none; }
    .punkte .monatswoche { min-height: 3.4em; border: 0; flex: none; }
    .punkte .wochentage span { text-align: center; padding: 0; }
    .punkte .zelle { border: 0; background: none; align-items: center; justify-content: flex-start; gap: .2em; border-radius: var(--_radius); }
    .punkte .zelle.gewaehlt { background: var(--_flaeche); }
    .punktreihe { display: flex; gap: .2em; } .punktreihe .punkt { width: .5em; height: .5em; border: 0; }

    .blatt { border: 0; padding: 0; border-radius: 18px; width: min(30em, calc(100vw - 2em)); max-height: 85vh; background: var(--_karte); color: var(--_text); font-size: max(15px, calc(var(--_groesse) * 1.1)); line-height: 1.35; box-shadow: 0 12px 48px rgba(0, 0, 0, .35); }
    .blatt::backdrop { background: rgba(8, 18, 13, .5); }
    .blattinhalt { padding: 1.3em 1.4em 1.2em; border-left: .5em solid var(--farbe); display: flex; flex-direction: column; gap: .7em; }
    .blatt h3 { margin: 0; font-size: 1.4em; line-height: 1.2; overflow-wrap: anywhere; }
    .blatt .zeile { display: flex; gap: .7em; align-items: flex-start; }
    .blatt .zeile > .punkt { margin: .28em .25em; }
    .blatt .zeile ha-icon { color: var(--_leise); }
    .blatt .wert { white-space: pre-line; overflow-wrap: anywhere; min-width: 0; }
    .blatt .leise { margin: 0; color: var(--_leise); }
    .blatt .rund { align-self: flex-end; margin-top: .3em; }

    :host([schmal]) .kopf { padding: .8em .8em .6em; }
    :host([schmal]) .legende { padding: 0 .8em .6em; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; } :host([schmal]) .legende button { flex: none; }
    :host([schmal]) .wahl { width: 100%; } :host([schmal]) .wahl button { flex: 1; padding: 0 .3em; text-align: center; }
    :host([schmal]) .agenda { padding: 0 .8em .8em; }
    .ganz .zeile1 { font-size: .88em; line-height: 1.5; align-self: start; width: auto; }
    .tagblatt { border-left: 0; } .tagblatt h3 { display: flex; justify-content: space-between; align-items: center; gap: .6em; }
    .monatsteil.quer { display: flex; } .quer .punkte { flex: 1 1 50%; } .quer .tagspalte { flex: 1 1 50%; border-top: 0; border-left: 1px solid var(--_linie); }

    :host([kopflos]) .raster { border-top: 0; } :host([kopflos]) .agenda { padding-top: .6em; } :host([kopflos]) .monat { padding-top: .5em; }
    .laedt { position: absolute; right: .8em; bottom: .5em; z-index: 5; color: var(--_leise); pointer-events: none; }
    :host([flach]) .raster > .fest { display: contents; } :host([flach]) .koepfe { position: sticky; top: 0; z-index: 4; background: var(--_karte); }
    .rest { font-size: .8em; font-weight: 600; color: var(--_leise); padding: 0 .5em; min-height: 1.7em; white-space: nowrap; overflow: hidden; }
    :host([niedrig]) .kopf, :host([niedrig]) .legende { flex: none; }

    :host([dichte="kompakt"]) { --_stunde: 2.2em; } :host([dichte="sehr_kompakt"]) { --_stunde: 1.6em; }
    :host([dichte]) .legende { gap: .25em; padding: 0 .8em .4em; }
    :host([dichte]) .legende button { min-height: max(1.7em, calc(var(--_knopf) - 6px)); padding: 0 .6em 0 .5em; position: relative; }
    @media (pointer: coarse) { :host([dichte]) .legende button::after { content: ""; position: absolute; left: 0; right: 0; top: calc(-1 * var(--_ueber)); bottom: calc(-1 * var(--_ueber)); }
      :host([dichte][dichte]) .legende { row-gap: calc(2 * var(--_ueber)); padding-top: var(--_ueber); padding-bottom: var(--_ueber); }
      :host([dichte][dichte]) .tagkopf { min-height: 32px; } :host([dichte][dichte]) .punkte .monatswoche { min-height: max(2.5em, 36px); }
      :host([dichte="kompakt"]) { --_stunde: max(2.2em, 24px); } :host([dichte="sehr_kompakt"]) { --_stunde: max(1.6em, 24px); }
    }
    :host([dichte]) .tagkopf { padding: .15em .1em .2em; gap: 0 .35em; } :host([dichte]) .tagkopf .zahl { font-size: 1.2em; }
    :host([dichte]) .blatt .rund { height: max(2.6em, 44px); }
    :host([dichte]) .raster, :host([dichte]) .agenda, :host([dichte]) .monat, :host([dichte]) .monatsteil { scrollbar-width: thin; } :host([dichte][dunkel]) { color-scheme: dark; }
    :host([dichte]) .koepfe .wetter { flex: 1 0 100%; justify-content: center; }
    :host([dichte]) .block.kurz .name { flex: 0 1 auto; min-width: 0; } :host([dichte]) .block.kurz.knapp .zeit { display: none; }
    :host([dichte]) .ganz { row-gap: 2px; } :host([dichte]) .ganz .voll { padding-top: .06em; padding-bottom: .06em; }
    :host([dichte]) .essen { padding-bottom: .15em; } :host([dichte="sehr_kompakt"]) .essen .gericht { -webkit-line-clamp: 1; }
    :host([dichte]) .block { padding-top: .1em; padding-bottom: 0; }
    :host([dichte]) .agenda { gap: .4em; padding: 0 .8em .6em; } :host([dichte]) .agenda .tagspalte { padding: .2em .4em .45em; }
    :host([dichte]) .tagspalte { gap: .25em; } :host([dichte]) .karte { padding: .22em .5em .26em; } :host([dichte]) .mahl { padding-bottom: 0; }
    :host([dichte]) .monatswoche { min-height: 4.3em; } :host([dichte]) .zelle { padding: .1em .15em; } :host([dichte]) .zelle .zahl { min-width: 1.45em; height: 1.45em; line-height: 1.45em; }
    :host([dichte]) .lagen { top: 1.65em; grid-auto-rows: max(1.45em, 20px); }
    @media (pointer: coarse) { :host([dichte][dichte]) .lagen { grid-auto-rows: max(1.45em, 24px); } } :host([dichte]) .wochentage { padding-bottom: .1em; }
    :host([dichte]) .punkte .monatswoche { min-height: 2.5em; } :host([dichte]) .punkte .zelle { gap: .05em; }
    :host([dichte]) .monatsteil .tagspalte { padding: .5em .8em .6em; }
    :host([dichte="sehr_kompakt"]) .legende { padding: 0 .6em .3em; }
    :host([dichte="sehr_kompakt"]) .tagkopf { padding: .05em .1em .1em; } :host([dichte="sehr_kompakt"]) .tagkopf .zahl { font-size: 1.05em; }
    :host([dichte="sehr_kompakt"]) .agenda { gap: .25em; padding: 0 .5em .4em; } :host([dichte="sehr_kompakt"]) .agenda .tagspalte { padding: .1em .3em .3em; }
    :host([dichte="sehr_kompakt"]) .tagspalte { gap: .15em; }
    :host([dichte="sehr_kompakt"]) .tagspalte .karte { padding: .12em .4em .14em; display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 .45em; }
    :host([dichte="sehr_kompakt"]) .monatswoche { min-height: 3.9em; } :host([dichte="sehr_kompakt"]) .lagen { top: 1.45em; grid-auto-rows: max(1.4em, 17px); }
    :host([dichte="sehr_kompakt"]) .zelle .zahl { min-width: 1.35em; height: 1.35em; line-height: 1.35em; }
    :host([dichte="sehr_kompakt"]) .punkte .monatswoche { min-height: 2em; }
    :host([dichte="sehr_kompakt"]) .monatsteil .tagspalte { padding: .35em .6em .4em; }
    :host([dichte][kopflos]) .agenda { padding-top: .4em; }
    /* Sehr kleine Grundschrift: Was sonst eine Stufe kleiner steht, bleibt bei der Grundschrift. */
    :host([groesse="mini"]) .block, :host([groesse="mini"]) .voll, :host([groesse="mini"]) .lagen .termin, :host([groesse="mini"]) .ganz .zeile1, :host([groesse="mini"]) .essen, :host([groesse="mini"]) .legende button, :host([groesse="mini"]) .wetter, :host([groesse="mini"]) .wochentage, :host([groesse="mini"]) .mahl { font-size: 1em; }
    :host([groesse="mini"]) .essen { grid-template-columns: 3.4em repeat(var(--tage), minmax(0, 1fr)); }
    :host([groesse="mini"]) .block.eng, :host([groesse="mini"]) .linie span, :host([groesse="mini"]) .zelle .mehr, :host([groesse="mini"]) .karte .zeit { font-size: .92em; }
    @media (forced-colors: active) { .voll, .block, .karte, .zeile1 { border: 1px solid; } .jetzt { border-top-color: Highlight; } }
  `;

  // ---------------------------------------------------------------- Einkauf

  const LISTE = /^todo\.[a-z0-9_]+$/;
  const EBEN_MS = 3000;
  const ZEICHEN = {
    "obst-gemuese": "mdi:food-apple-outline", "brot-backwaren": "mdi:baguette", "milch-kaese": "mdi:cheese", "fleisch-fisch": "mdi:food-steak",
    "wurst-aufschnitt": "mdi:sausage", tiefkuehl: "mdi:snowflake", vorrat: "mdi:pasta", konserven: "mdi:pot-outline", fruehstueck: "mdi:bowl-mix-outline",
    suesses: "mdi:candy-outline", getraenke: "mdi:bottle-soda-outline", "gewuerze-backen": "mdi:shaker-outline", drogerie: "mdi:lotion-outline",
    gesundheit: "mdi:pill", haushalt: "mdi:spray-bottle", baby: "mdi:baby-bottle-outline", tier: "mdi:paw-outline", sonstiges: "mdi:basket-outline",
  };

  class FamilySyncEinkauf extends FamilySyncKarte {
    static getStubConfig() { return { gruppen: "kategorie", groesse: "normal" }; }
    static getConfigForm() {
      const t = formularsprache();
      return formular([
        { name: "titel", selector: { text: {} } },
        abschnitt("kopf", "mdi:page-layout-header", ["kopf", "sortierung", "eintragen"].map((n) => schalter(n))),
        abschnitt("inhalt", "mdi:cart-outline", [
          { name: "gruppen", selector: auswahl(["kategorie", "liste"], { kategorie: t.kategorien, liste: t.listen }) },
          schalter("erledigte"),
          { name: "entity", selector: { entity: { filter: { domain: "todo", integration: "family_sync" } } } },
        ]),
        groessenwahl(t),
      ]);
    }

    constructor() {
      super();
      this._laeuft = new Set();
      this._eben = new Map();
      this._feld = el("input", { type: "text", enterkeyhint: "done", autocomplete: "off", maxlength: 500, "data-fokus": "feld" });
      this._auf = false;
      // Feste Teile: Das Feld zum Eintragen bleibt beim Neuzeichnen im Dokument, sonst bricht die Eingabe ab.
      this._oben = el("div", { class: "fest" });
      this._form = el("form", { class: "eingabe", onsubmit: (e) => { e.preventDefault(); this._eintragen(); } }, this._feld);
      this._unten = el("div", { class: "rolle", "data-roll": "einkauf" });
      this._karte.append(this._oben, this._form, this._unten);
    }

    setConfig(roh) {
      const k = roh || {};
      if (k.entity !== undefined && k.entity !== null && k.entity !== "" && !(typeof k.entity === "string" && LISTE.test(k.entity))) throw new Error("entity: todo.…");
      pruefe(k, "gruppen", ["kategorie", "liste"]);
      pruefe(k, "groesse", GROESSEN);
      pruefe(k, "dichte", Object.keys(DICHTEN));
      const alt = this._konfig;
      this._konfig = { titel: k.titel ? String(k.titel) : "", entity: k.entity || "", gruppen: k.gruppen || "kategorie", groesse: k.groesse || "normal", dichte: k.dichte || "normal",
        kopf: k.kopf !== false, sortierung: k.sortierung !== false, eintragen: k.eintragen !== false, erledigte: k.erledigte !== false };
      if (!alt || alt.gruppen !== this._konfig.gruppen || !this._konfig.sortierung) this._nach = this._konfig.gruppen;
      this._letzteMarke = null;
      this.zeichnen();
    }
    getCardSize() { return { normal: 8, kompakt: 6, sehr_kompakt: 5 }[this._konfig ? this._konfig.dichte : "normal"]; }
    getGridOptions() { return { columns: 12, min_columns: 4, min_rows: 3 }; }

    _entity() {
      const h = this._hass;
      if (this._konfig.entity) return h.states[this._konfig.entity] || null;
      return Object.values(h.states).find((s) => s.entity_id.startsWith("todo.") && s.attributes.alle_einkaeufe === true) || null;
    }
    // Zustände in Home Assistant sind unveränderlich: ein neues Objekt heißt ein neuer Stand.
    _marke() {
      if (!this._konfig) return "";
      const s = this._entity();
      if (s !== this._stand) { this._stand = s; this._zaehler = (this._zaehler || 0) + 1; }
      return `${this._zaehler}|${this._sprache}|${this.hasAttribute("dunkel")}`;
    }

    _melden(fehler) {
      const text = fehler && fehler.message ? String(fehler.message) : this._t.gescheitert;
      this._meldung = text;
      clearTimeout(this._meldungAus);
      this._meldungAus = setTimeout(() => { this._meldung = ""; this.zeichnen(); }, 8000);
      this.zeichnen();
    }
    _getrennt() { clearTimeout(this._meldungAus); clearTimeout(this._zielAus); this._laeuft.clear(); this._eben.clear(); }

    async _abhaken(entity, a) {
      const eben = this._eben.has(a.uid);
      if (this._laeuft.has(a.uid) || (eben && a.stamm)) return;
      const zurueck = a.erledigt || eben;
      this._laeuft.add(a.uid);
      if (zurueck) this._eben.delete(a.uid);
      else {
        // Der Artikel bleibt kurz durchgestrichen stehen, damit nichts unter dem Finger wegrutscht.
        const marke = {};
        this._eben.set(a.uid, marke);
        setTimeout(() => { if (this._eben.get(a.uid) === marke) { this._eben.delete(a.uid); this.zeichnen(); } }, EBEN_MS);
      }
      this.zeichnen();
      try {
        await this._hass.callService("todo", "update_item", { item: a.uid, status: zurueck ? "needs_action" : "completed" }, { entity_id: entity });
      } catch (f) {
        this._eben.delete(a.uid);
        this._melden(f);
      }
      this._laeuft.delete(a.uid);
      this.zeichnen();
    }

    /** Trägt nur in die gewählte Liste selbst ein, nie über „Alle Einkäufe“ in eine andere. */
    async _eintragen() {
      const text = this._feld.value.trim(), ziel = this._zielliste;
      if (!text || !ziel || this._traegtEin) return;
      if (typeof ziel.entity_id !== "string" || !LISTE.test(ziel.entity_id)) { this._melden(new Error(this._t.listeFehlt)); return; }
      this._traegtEin = true;
      this._formKnopf.disabled = true;
      try {
        await this._hass.callService("todo", "add_item", { item: text }, { entity_id: ziel.entity_id });
        if (this._feld.value.trim() === text) this._feld.value = "";
      } catch (f) { this._melden(f); }
      this._traegtEin = false;
      this._formKnopf.disabled = false;
    }

    _jetztZeichnen() {
      const vorher = this.shadowRoot.activeElement, fokus = vorher && vorher.dataset ? vorher.dataset.fokus : null, stelle = this._unten.scrollTop;
      const [oben, unten] = this._teile();
      this._oben.replaceChildren(...oben.filter(Boolean));
      this._unten.replaceChildren(...unten.filter(Boolean));
      this._pruefeHoehe();
      this._unten.scrollTop = stelle;
      if (fokus && vorher !== this.shadowRoot.activeElement) { const e = [...this._karte.querySelectorAll("[data-fokus]")].find((x) => x.dataset.fokus === fokus); if (e) e.focus({ preventScroll: true }); }
    }

    _teile() {
      const x = this._t, s = this._entity();
      this._merkmale();
      this._karte.setAttribute("lang", this._sprache);
      const attr = s && s.attributes, da = attr && Array.isArray(attr.artikel) && Array.isArray(attr.listen);
      this._eingabe(da ? attr : { listen: [] });
      if (!da) return [[], [el("div", { class: "leer" }, s && s.state === "unavailable" ? x.nichtDa : x.keineListe)]];
      const listen = new Map(attr.listen.map((l) => [l.id, l]));
      const { gruppen, erledigt } = einkaufsgruppen(attr, this._nach, new Set(this._eben.keys()));
      const offen = `${attr.artikel.filter((a) => !a.erledigt).length} ${x.offen}`;
      this._sage(offen);
      const k = this._konfig, wahl = k.sortierung && listen.size > 1;
      this.toggleAttribute("kopflos", !k.kopf && !wahl);
      return [[
        (k.kopf || wahl) && el("div", { class: "kopf" },
          k.kopf && el("div", { class: "titel" }, el("h2", null, k.titel || x.alleEinkaeufe), el("span", { class: "neben" }, offen)),
          wahl && this._wahl(x.sortierung, [["kategorie", x.kategorien], ["liste", x.listen]], this._nach, (n) => { this._nach = n; this.zeichnen(); })),
        this._meldung && el("div", { class: "hinweis", role: "alert" }, this._meldung),
      ], [
        !gruppen.length && el("div", { class: "leer" }, symbol("mdi:check-circle-outline"), el("p", null, x.leer)),
        el("div", { class: "gruppen" }, gruppen.map((g) => el("section", { "aria-label": g.name || x.sonstiges },
          el("h3", null, symbol(this._nach === "liste" ? "mdi:format-list-bulleted" : nimm(ZEICHEN, g.key, "mdi:basket-outline")), el("span", null, g.name || x.sonstiges),
            g.liste && !g.liste.schreiben && el("span", { class: "marke" }, x.nurLesen), el("span", { class: "anzahl" }, g.artikel.length)),
          g.artikel.map((a) => this._artikel(s.entity_id, a, listen))))),
        this._konfig.erledigte && erledigt.length > 0 && el("details", { class: "erledigt", open: this._auf, ontoggle: (e) => { this._auf = e.target.open; } },
          el("summary", { "data-fokus": "erledigt" }, `${x.erledigt} (${erledigt.length})`), el("div", { class: "gruppen" }, erledigt.map((a) => this._artikel(s.entity_id, a, listen)))),
      ]];
    }

    /** Feld, Wahl der Liste und Knopf. Neu gebaut nur, wenn sich die Listen ändern. */
    _eingabe(attr) {
      const x = this._t, moeglich = attr.listen.filter((l) => l.eintragen);
      this._form.hidden = !this._konfig.eintragen || !moeglich.length;
      this._zielliste = moeglich.find((l) => l.id === this._ziel) || moeglich.find((l) => l.id === attr.zielliste) || moeglich[0];
      const marke = JSON.stringify([this._sprache, moeglich.map((l) => [l.id, l.name])]);
      if (marke !== this._formMarke) {
        this._formMarke = marke;
        this._feld.setAttribute("placeholder", x.wasFehlt);
        this._feld.setAttribute("aria-label", x.wasFehlt);
        this._formWahl = moeglich.length > 1 ? el("select", { "aria-label": x.auf, "data-fokus": "ziel", onchange: (e) => this._waehle(e.target.value) }, moeglich.map((l) => el("option", { value: l.id }, l.name))) : null;
        this._formKnopf = el("button", { class: "rund", "aria-label": x.eintragen, "data-fokus": "eintragen" }, symbol("mdi:plus"));
        while (this._form.lastChild !== this._feld) this._form.lastChild.remove();
        this._form.append(...[this._formWahl, this._formKnopf].filter(Boolean));
      }
      if (this._formWahl && this._zielliste) this._formWahl.value = this._zielliste.id;
    }
    _waehle(id) {
      this._ziel = id;
      // Wie der Kalender: nach fünf Minuten gilt wieder die Vorgabe.
      clearTimeout(this._zielAus);
      this._zielAus = setTimeout(() => { this._ziel = null; this.zeichnen(); }, RUHE_MS);
      this.zeichnen();
    }

    _artikel(entity, a, listen) {
      const x = this._t, liste = listen.get(a.liste), eben = this._eben.has(a.uid);
      const an = a.erledigt || eben;
      const unter = [this._nach !== "liste" || a.erledigt ? liste && listen.size > 1 && liste.name : null, a.notiz].filter(Boolean).join(" · ");
      return el("button", { type: "button", class: "artikel" + (an ? " an" : "") + (this._laeuft.has(a.uid) ? " laeuft" : ""), role: "checkbox", "aria-checked": String(!!an), "data-fokus": a.uid,
        disabled: !(liste && liste.schreiben), onclick: () => this._abhaken(entity, a) },
      el("span", { class: "haken" }, an && symbol("mdi:check")),
      el("span", { class: "worte" }, el("span", { class: "was" }, a.text), (unter || (eben && a.stamm)) && el("span", { class: "unter" }, eben && a.stamm ? x.gezaehlt : unter)),
      a.dringend && el("span", { class: "marke dringend" }, x.dringend),
      a.stamm && el("span", { class: "stamm", title: x.stamm }, symbol("mdi:sync"), el("span", { class: "nur-vorlesen" }, x.stamm)));
    }
  }

  FamilySyncEinkauf.STIL = `
    ha-card { max-height: var(--fs-hoehe, none); }
    .eingabe { display: flex; gap: .5em; padding: 0 1em .8em; }
    .eingabe input, .eingabe select { font: inherit; color: inherit; background: var(--_flaeche); border: 0; border-radius: 1.4em; height: 2.8em; padding: 0 1.1em; min-width: 0; }
    .eingabe input { flex: 1 1 8em; } .eingabe input::placeholder { color: var(--_leise); opacity: 1; }
    .eingabe select { flex: 0 1 auto; max-width: 45%; font-weight: 600; } .eingabe option { color: #1c2b23; background: #ffffff; }
    .eingabe .rund { background: var(--_text); color: var(--_karte); height: max(2.8em, 44px); min-width: max(2.8em, 44px); }
    .eingabe[hidden] { display: none; }
    .rolle { flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 0 1em 1em; }
    .gruppen { columns: 17em; column-gap: 1.6em; }
    section { break-inside: avoid; margin: 0 0 1em; }
    h3 { display: flex; align-items: center; gap: .5em; margin: 0; padding: .35em 0; font-size: 1em; font-weight: 700; color: var(--_leise); break-after: avoid; }
    .anzahl { margin-left: auto; font-variant-numeric: tabular-nums; font-weight: 600; }
    .artikel { display: flex; align-items: center; gap: .75em; width: 100%; min-height: 3em; padding: .35em .1em; border-top: 1px solid var(--_linie); break-inside: avoid; }
    .haken { flex: none; width: 1.7em; height: 1.7em; border-radius: 50%; border: 2px solid var(--_leise); display: inline-flex; align-items: center; justify-content: center; }
    .artikel.an .haken { background: var(--fs-haken, #26784b); border-color: var(--fs-haken, #26784b); color: #ffffff; }
    .worte { min-width: 0; flex: 1; overflow-wrap: anywhere; }
    .was { display: block; font-weight: 600; font-size: 1.05em; }
    .artikel.an .was { text-decoration: line-through; color: var(--_leise); font-weight: 500; }
    .unter { display: block; color: var(--_leise); font-size: .88em; }
    .artikel:disabled .haken { border-style: dotted; }
    .stamm { color: var(--_leise); display: inline-flex; }
    .marke { font-size: .8em; font-weight: 700; border-radius: 1em; padding: .1em .6em; background: var(--_flaeche); color: var(--_text); }
    .marke.dringend { background: none; box-shadow: inset 0 0 0 2px var(--_jetzt); }
    .erledigt summary { cursor: pointer; font-weight: 700; color: var(--_leise); min-height: 2.6em; display: flex; align-items: center; gap: .5em; }
    .erledigt summary::before { content: ""; width: .5em; height: .5em; border: solid; border-width: 0 2px 2px 0; transform: rotate(-45deg); margin: 0 .3em; }
    .erledigt[open] summary::before { transform: rotate(45deg); }
    :host([kopflos]) .eingabe, :host([kopflos]) .eingabe[hidden] + .rolle { padding-top: .8em; }
    :host([kopflos]) .hinweis { margin-top: .7em; }
    :host([dichte]) .eingabe { gap: .35em; padding: 0 .8em .45em; }
    :host([dichte]) .eingabe input, :host([dichte]) .eingabe select, :host([dichte]) .eingabe .rund { height: max(2.1em, var(--_knopf)); } :host([dichte]) .eingabe .rund { min-width: max(2.1em, var(--_knopf)); }
    :host([dichte]:not([winzig])) .eingabe { flex-wrap: nowrap; } :host([dichte]:not([winzig])) .eingabe input { flex: 1 1 8em; } :host([dichte]:not([winzig])) .eingabe select { flex: 0 1 auto; max-width: 45%; }
    :host([dichte]) .eingabe input { min-width: 6em; padding: 0 .8em; } :host([dichte]) .eingabe select { padding: 0 .6em 0 .8em; } :host([dichte]) .rolle { scrollbar-width: thin; }
    :host([dichte]) .rolle { padding: 0 .8em .6em; } :host([dichte]) .gruppen { columns: 14em; column-gap: 1.2em; } :host([dichte]) section { margin-bottom: .5em; } :host([dichte]) h3 { padding: .15em 0; }
    :host([dichte]) .artikel { min-height: 2.35em; padding: .15em .1em; gap: .6em; } :host([dichte]) .haken { width: 1.45em; height: 1.45em; } :host([dichte]) .was { font-size: 1em; line-height: 1.2; }
    :host([dichte]) .erledigt summary { min-height: 2em; }
    :host([dichte][kopflos]) .eingabe, :host([dichte][kopflos]) .eingabe[hidden] + .rolle { padding-top: .45em; }
    :host([dichte="sehr_kompakt"]) .eingabe { padding: 0 .6em .3em; } :host([dichte="sehr_kompakt"]) .rolle { padding: 0 .6em .4em; }
    :host([dichte="sehr_kompakt"]) .gruppen { columns: 12em; column-gap: 1em; } :host([dichte="sehr_kompakt"]) section { margin-bottom: .3em; } :host([dichte="sehr_kompakt"]) h3 { padding: .05em 0; }
    :host([dichte="sehr_kompakt"]) .artikel { min-height: 1.75em; padding: .05em; } :host([dichte="sehr_kompakt"]) .haken { width: 1.25em; height: 1.25em; }
    :host([dichte="sehr_kompakt"]) .worte { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 .5em; }
    :host([groesse="mini"]) .unter, :host([groesse="mini"]) .marke { font-size: .92em; }
    @media (pointer: coarse) {
      :host([dichte][dichte]) .artikel { min-height: max(2.35em, 40px); }
      :host([dichte]) .eingabe input, :host([dichte]) .eingabe select, :host([dichte]) .eingabe .rund { height: max(2.1em, 40px); min-width: 40px; }
      :host([dichte]) .eingabe input, :host([dichte]) .eingabe select { font-size: max(1em, 16px); }
    }
    :host([winzig]) h3 span:not(.anzahl) { min-width: 0; overflow-wrap: anywhere; }
    .leer ha-icon { --mdc-icon-size: 3em; } .leer p { margin: .5em 0 0; font-size: 1.1em; }
    :host([schmal]) .eingabe { flex-wrap: wrap; } :host([schmal]) .eingabe input { flex-basis: 100%; } :host([schmal]) .eingabe select { flex: 1; max-width: none; }
  `;

  // ---------------------------------------------------------------- Anmelden

  const anmelden = (name, klasse, deutsch, englisch, beschreibung, description) => {
    if (customElements.get(name)) return;
    customElements.define(name, klasse);
    const de = formularsprache() === TEXTE.de;
    window.customCards = window.customCards || [];
    window.customCards.push({ type: name, name: de ? deutsch : englisch, description: de ? beschreibung : description, preview: true,
      documentationURL: "https://github.com/georgbaumgardt/familysync_homeassistant" });
  };
  anmelden("family-sync-kalender", FamilySyncKalender, "Family Sync Kalender", "Family Sync Calendar",
    "Tag, Woche, Monat und Agenda der Familie", "Day, week, month and agenda of the family");
  anmelden("family-sync-einkauf", FamilySyncEinkauf, "Family Sync Einkauf", "Family Sync Shopping",
    "Alle Einkaufslisten in einer Karte", "All shopping lists in one card");
  };

  if (document.querySelector("home-assistant") && !customElements.get("home-assistant")) customElements.whenDefined("home-assistant").then(oberflaeche);
  else oberflaeche();
})();
