/* Regeln der Karten ohne Browser: node --test tests/ (docs/HOME-ASSISTANT.md 12.2). */
"use strict";
const test = require("node:test");
const { deepStrictEqual: gleich, ok, strictEqual: ist } = require("node:assert");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");

const DATEI = join(__dirname, "../custom_components/family_sync/karten/family-sync-karten.js");
const k = require(DATEI);
const ZONE = "Europe/Berlin";
const ganz = (von, bis, titel = "T") => k.termin({ summary: titel, start: { date: von }, end: { date: bis }, uid: titel }, "calendar.a", ZONE);
const um = (von, bis, titel = "T", mehr = {}) => k.termin({ summary: titel, start: { dateTime: von }, end: { dateTime: bis }, uid: titel, ...mehr }, "calendar.a", ZONE);

test("Wochen, Kalenderwoche und Blättern", () => {
  ist(k.kalenderwoche("2026-12-31"), 53);
  ist(k.kalenderwoche("2027-01-03"), 53);
  ist(k.kalenderwoche("2027-01-04"), 1);
  ist(k.wochen("2027-02-10").length, 4);
  ist(k.wochen("2027-01-10")[0][0], "2026-12-28");
  ist(k.wochen("2027-01-10", 6)[0][0], "2026-12-27"); // Woche ab Sonntag
  gleich(k.zeitraum("woche", "2027-01-13").slice(0, 2), ["2027-01-11", "2027-01-12"]);
  gleich(k.zeitraum("woche", "2027-01-13", { spalten: 3 }), ["2027-01-13", "2027-01-14", "2027-01-15"]);
  ist(k.blaettern("woche", "2027-01-13", 1, { spalten: 3 }), "2027-01-16");
  ist(k.blaettern("monat", "2027-01-31", 1), "2027-02-01");
  ist(k.blaettern("monat", "2027-01-31", -1), "2026-12-01");
  ist(k.plusTage("2027-03-27", 2), "2027-03-29"); // über die Zeitumstellung
  gleich([1250, 1250, 390].map((b, i) => k.wochenspalten(b, [16, 26, 16][i])), [7, 5, 3]);
  gleich([[1024, 26], [390, 16], [1250, 16]].map(([b, em]) => k.agendaspalten(b, em)), [4, 1, 7]);
});

test("Ganztägig endet am Tag vor `end`", () => {
  const t = ganz("2027-01-13", "2027-01-16");
  ist(k.letzterTag(t), "2027-01-15");
  ok(k.amTag(t, "2027-01-15") && !k.amTag(t, "2027-01-16"));
  ist(k.letzterTag(ganz("2027-01-13", "2027-01-13")), "2027-01-13");
});

test("Ende um Mitternacht zählt zum Tag davor", () => {
  const t = um("2027-01-13T20:00:00+01:00", "2027-01-14T00:00:00+01:00");
  ist(k.letzterTag(t), "2027-01-13");
  gleich(k.lageAm(t, "2027-01-13"), { von: 1200, bis: 1440 });
  const nacht = um("2027-01-13T22:00:00+01:00", "2027-01-14T06:00:00+01:00");
  gleich(k.lageAm(nacht, "2027-01-14"), { von: 0, bis: 360 });
  ok(!k.oben(nacht));
});

test("Zone und Zeitumstellung", () => {
  ist(k.wand("2027-07-01T10:00:00Z", ZONE), "2027-07-01T12:00");
  ist(k.wand("2027-07-01T22:30:00Z", ZONE), "2027-07-02T00:30");
  // 28.03.2027 hat 23 Stunden: ein ganzer Tag nach der Uhr steht trotzdem oben.
  ok(k.oben(um("2027-03-28T00:00:00+01:00", "2027-03-29T00:00:00+02:00")));
  ok(!k.oben(um("2027-03-28T01:00:00+01:00", "2027-03-28T23:00:00+02:00")));
});

test("Kaputtes und Vorläufiges", () => {
  ist(k.termin({}, "calendar.a", ZONE), null);
  ist(um("nie", "nimmer"), null);
  const t = um("2027-01-13T19:00:00+01:00", "2027-01-13T21:00:00+01:00", "Kino (vorläufig)");
  gleich([t.titel, t.vorlaeufig], ["Kino", true]);
});

test("Überschneidungen stehen nebeneinander", () => {
  const s = k.spuren([{ von: 540, bis: 690 }, { von: 660, bis: 720 }, { von: 720, bis: 780 }, { von: 900, bis: 905 }, { von: 910, bis: 960 }]);
  gleich(s.map((x) => [x.spur, x.spuren]), [[0, 2], [1, 2], [0, 1], [0, 2], [1, 2]]);
});

test("Balken über Tage und was nicht passt", () => {
  const tage = k.zeitraum("woche", "2027-01-13");
  const b = k.balken(tage, [ganz("2027-01-09", "2027-01-13", "A"), ganz("2027-01-12", "2027-01-20", "B"), ganz("2027-01-14", "2027-01-15", "C")]);
  gleich(b.map((x) => [x.t.titel, x.spalte, x.breite, x.zeile, x.vorher, x.nachher]), [["A", 0, 2, 0, true, false], ["B", 1, 6, 1, false, true], ["C", 3, 1, 0, false, false]]);
  const { sichtbar, mehr } = k.begrenzen(b, 7, 1);
  gleich(sichtbar.map((x) => x.t.titel), ["A", "C"]);
  gleich(mehr, [0, 1, 1, 1, 1, 1, 1]);
});

test("Farben: nur #rrggbb, Schrift immer lesbar", () => {
  ist(k.farbe("red;background:url(//x)", false), "#5f6670");
  ist(k.farbe(null, false), "#5f6670");
  ist(k.farbe("#2B62B8", true), "#5b8fe0");
  ist(k.schriftAuf("#d35400"), "#000000");
  ist(k.schriftAuf("#5b4b9a"), "#ffffff");
  // Jede freie Farbe erreicht 4,5 zu 1.
  for (let r = 0; r < 256; r += 15) for (let g = 0; g < 256; g += 15) for (let b = 0; b < 256; b += 15) {
    const f = "#" + [r, g, b].map((x) => x.toString(16).padStart(2, "0")).join("");
    ok(k.kontrast(f, k.schriftAuf(f)) >= 4.5, f);
  }
});

test("Einkauf: nach Kategorie und Liste, Unbekanntes geht nicht verloren", () => {
  const a = (uid, liste, kategorie, erledigt = false) => ({ uid, liste, kategorie, erledigt });
  const attr = {
    listen: [{ id: "l1", name: "Woche" }, { id: "l2", name: "Drogerie" }], kategorien: [{ key: "obst", name: "Obst" }, { key: "haushalt", name: "Haushalt" }],
    artikel: [a("1", "l1", "obst"), a("2", "l2", "haushalt"), a("3", "l1", "haushalt", true), a("4", "l9", "neu")],
  };
  const kurz = (g) => g.gruppen.map((x) => [x.name, x.artikel.map((y) => y.uid).join()]);
  gleich(kurz(k.einkaufsgruppen(attr, "kategorie")), [["Obst", "1"], ["Haushalt", "2"], ["", "4"]]);
  gleich(kurz(k.einkaufsgruppen(attr, "liste")), [["Woche", "1"], ["Drogerie", "2"], ["", "4"]]);
  const eben = k.einkaufsgruppen(attr, "kategorie", new Set(["3"]));
  gleich(kurz(eben)[1], ["Haushalt", "2,3"]);
  ist(eben.erledigt.length, 0);
  gleich(k.einkaufsgruppen({}, "liste"), { gruppen: [], erledigt: [] });
});

test("Angebotene Ansichten und die beim Öffnen", () => {
  const alle = ["tag", "woche", "monat", "agenda"];
  gleich(k.ansichtenwahl(undefined, undefined), { ansichten: alle, ansicht: "woche" }); // wie 1.5.0
  gleich(k.ansichtenwahl([], "monat"), { ansichten: alle, ansicht: "monat" });
  gleich(k.ansichtenwahl(["agenda", "tag"], "agenda"), { ansichten: ["tag", "agenda"], ansicht: "agenda" });
  gleich(k.ansichtenwahl(["agenda", "monat"], "woche"), { ansichten: ["monat", "agenda"], ansicht: "monat" }); // nicht angeboten
  gleich(k.ansichtenwahl(["agenda"]), { ansichten: ["agenda"], ansicht: "agenda" });
});

test("Tage der Woche: der Wunsch gilt, soweit er lesbar bleibt", () => {
  gleich([2, 4, 6, 7].map((w) => k.wochenspalten(1250, 16, 6.5, w)), [2, 4, 6, 7]);
  ist(k.wochenspalten(390, 16, 6.5, 7), 4);
  ist(k.wochenspalten(160, 12, 5.2, 7), 2);
  for (const n of [2, 4, 6]) {
    gleich(k.zeitraum("woche", "2027-01-13", { spalten: n }).length, n);
    ist(k.blaettern("woche", "2027-01-13", -1, { spalten: n }), k.plusTage("2027-01-13", -n));
  }
});

test("Gezeigte Stunden: fest eingestellt, und nichts verschwindet", () => {
  const l = [{ von: 300, bis: 360 }, { von: 600, bis: 660 }];
  gleich(k.stundenfenster(l), { von: 5, bis: 21 });
  gleich(k.stundenfenster(l, { von: null, bis: null }), { von: 5, bis: 21 });
  gleich(k.stundenfenster(l, { von: 8, bis: 18 }), { von: 8, bis: 18 });
  gleich(k.stundenfenster(l, { von: 18, bis: 8 }), { von: 18, bis: 19 }); // verdreht, etwa beim Tippen
  gleich(k.stundenfenster([], { bis: 6 }), { von: 5, bis: 6 });
  gleich(k.stundenfenster([], { von: 23, bis: null }), { von: 23, bis: 24 });
  const lagen = [{ von: 300, bis: 480 }, { von: 420, bis: 600 }, { von: 1070, bis: 1200 }, { von: 1080, bis: 1140 }, { von: 480, bis: 480 }];
  const { drin, draussen } = k.zuschneiden(lagen, { von: 8, bis: 18 });
  gleich(draussen.map((x) => x.von), [300, 1080]);
  gleich(drin.map((x) => [x.ab, x.von, x.bis]), [[420, 480, 600], [1070, 1050, 1080], [480, 480, 480]]);
  ist(k.zuschneiden(lagen, { von: 0, bis: 24 }).draussen.length, 0);
});

test("Dichte: normal ist der Stand von 1.5.0, sonst enger", () => {
  gleich(k.DICHTEN.normal, { stunde: 3, spalte: 6.5, agenda: 8.5, rand: 3.1 });
  for (const w of ["stunde", "spalte", "rand"]) ok(k.DICHTEN.normal[w] > k.DICHTEN.kompakt[w] && k.DICHTEN.kompakt[w] > k.DICHTEN.sehr_kompakt[w], w);
  for (const s of ["de", "en"]) gleich(Object.keys(k.TEXTE[s].dichten), Object.keys(k.DICHTEN));
});

test("Texte in beiden Sprachen vollständig", () => {
  const namen = (o) => Object.entries(o).flatMap(([n, w]) => (w && typeof w === "object" ? namen(w).map((x) => `${n}.${x}`) : [n])).sort();
  gleich(namen(k.TEXTE.en), namen(k.TEXTE.de));
});

test("Text kommt nie als HTML in die Seite, nichts von außen", () => {
  const code = readFileSync(DATEI, "utf-8").replace(/\/\*[\s\S]*?\*\/|(^|\s)\/\/ .*$/gm, "");
  // Der einzige Verweis nach außen ist die Anleitung in der Auswahl der Karten, geladen wird er nie.
  gleich(code.match(/https?:\/\/[^"]*/g), ["https://github.com/georgbaumgardt/familysync_homeassistant"]);
  for (const w of ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "fetch(", "XMLHttpRequest", "import(", "localStorage"]) ok(!code.includes(w), w);
});

test("Die Karten warten auf die Oberfläche von Home Assistant", async () => {
  // Vorher angelegte Klassen fehlten in Home Assistant bei manchen Aufrufen.
  const vm = require("node:vm");
  const lauf = (inHome) => {
    const da = new Map();
    let los;
    const umgebung = { HTMLElement: class {}, Intl, console, navigator: { language: "de" }, setTimeout, clearTimeout,
      HTMLDialogElement: class {}, ResizeObserver: class {}, Element: class { replaceChildren() {} },
      document: { querySelector: (s) => (inHome && s === "home-assistant" ? {} : null), documentElement: { lang: "de" } },
      customElements: { get: (n) => da.get(n), define: (n, c) => da.set(n, c), whenDefined: () => new Promise((r) => { los = r; }) } };
    umgebung.window = umgebung;
    vm.runInNewContext(readFileSync(DATEI, "utf8"), umgebung);
    return { da, los: () => los() };
  };
  ist(lauf(false).da.size, 2);
  const spaeter = lauf(true);
  ist(spaeter.da.size, 0);
  spaeter.los();
  await new Promise((r) => setImmediate(r));
  gleich([...spaeter.da.keys()], ["family-sync-kalender", "family-sync-einkauf"]);
});
