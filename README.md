# Family Sync für Home Assistant

Kalender, Einkaufslisten und Nachrichten mit Ping aus [Family Sync](https://family-sync.de) in
Home Assistant.

- **Kalender**: Je Kalender der Familie eine Kalender-Entität mit der Farbe aus Family Sync.
  Serien löst der Server auf. Nur lesen.
- **Einkaufslisten**: Je Liste eine To-do-Liste. Artikel eintragen, auch per Sprache, als
  gekauft abhaken, zurücknehmen, entfernen. Eingaben wie „2 l Milch und Toastbrot“ werden wie
  in den Apps zerlegt, gleiche offene Artikel zusammengelegt.
- **Ping**: Home Assistant schreibt als „Zuhause“ Ende zu Ende verschlüsselt an Personen der
  Familie oder an Gruppen, etwa aus einer Automation. Je Person eine Benachrichtigung, dazu die
  Aktion `family_sync.ping_senden`. Nur, wenn Ping für die Familie eingeschaltet ist.

## Einrichten

1. In HACS dieses Repository als benutzerdefiniertes Repository vom Typ „Integration“
   hinzufügen und **Family Sync** installieren, dann Home Assistant neu starten.
2. Unter Einstellungen, Geräte und Dienste „Integration hinzufügen“, **Family Sync**.
3. Die Adresse des Servers eintragen. Für Family Sync Online bleibt die Vorgabe
   `https://link.family-sync.de`.
4. Home Assistant zeigt einen Code und einen Link. Der Admin der Familie öffnet den Link,
   vergleicht den Code, wählt die Bereiche, die Home Assistant sehen soll, und bestätigt.

Home Assistant meldet sich ohne Passwort als eigenes Konto der Familie an, „Zuhause“. Es sieht
nur die Bereiche, die der Admin wählt, und keine privaten. Es liest keine Notizen, keine Post
und keine Kontakte. Der Admin trennt es auf der Seite Familie wieder.

## Was Home Assistant mit Einkauf tut

| In Home Assistant | In Family Sync |
|---|---|
| Eintrag hinzufügen | neuer Artikel mit Kategorie, oder Menge zum gleichen offenen Artikel dazu |
| Abhaken | gekauft. Ein Stammartikel bleibt offen und zählt einen Kauf |
| Abhaken zurücknehmen | wieder offen |
| Erledigte entfernen | was im Wagen liegt, ist gekauft. Gelöscht wird nichts |
| Offenen Eintrag entfernen | gelöscht, im Papierkorb der Apps |

Eine Liste, die nur ihr Besitzer ändert („Nur ich ändere“), lässt in Home Assistant nur das
Abhaken zu. Ist Einkauf für die Familie auf „nur lesen“ gestellt, sind alle Listen nur lesbar.

## Ping

- **An eine Person**: die Benachrichtigung „Ping an Anna“ oder die Aktion
  `family_sync.ping_senden` mit `an: Anna` (Anzeigename oder Kontoname, auch mehrere). Jede
  Person bekommt die Nachricht in ihrer eigenen Unterhaltung mit Zuhause.
- **An eine Gruppe**: In den Optionen der Integration eine Gruppe mit Name und Personen anlegen.
  Dann gibt es „Ping-Gruppe Eltern“ und `gruppe: Eltern` in der Aktion. Wer die Gruppe in der App
  verlässt, ist auch in den Optionen nicht mehr gewählt.
- Höchstens 30 Nachrichten je Stunde an dieselbe Unterhaltung.
- **Geänderter Schlüssel**: Richtet eine Person Ping neu ein, meldet Home Assistant das unter
  Reparaturen. Frag die Person, bevor du bestätigst. Bis dahin bekommt sie nichts von Zuhause.
- **Neu einrichten**: Wird die Integration entfernt und neu eingerichtet, beginnt Zuhause neue
  Unterhaltungen. Die alten bleiben bei den Menschen.

```yaml
action: family_sync.ping_senden
data:
  an: [Anna, Ben]
  titel: Waschmaschine
  text: ist fertig
```

## Datenschutz

Was Home Assistant zeigt, sieht jeder vor dem Bildschirm. Wer in Home Assistant einen
Sprachdienst in der Cloud nutzt, schickt diktierte Artikel dorthin. Die Diagnose nennt nie das
Token.

Den Schlüssel für Ping erzeugt Home Assistant selbst. Er liegt im Speicher von Home Assistant
und damit in jeder Sicherung, nicht beim Server. Wer eine Sicherung hat, kann lesen, was an
Zuhause ging, und als Zuhause schreiben, mehr nicht. Klartext von Nachrichten speichert Home
Assistant nicht. Beim Entfernen der Integration wird der Schlüssel gelöscht.

## Entwicklung

Der Code entsteht im Repository von Family Sync unter `homeassistant/` und wird hierher
gespiegelt. Fehler und Wünsche gern als Issue hier. Tests:

```
pip install -r requirements_test.txt
python -m pytest
```

Lizenz: Apache 2.0.

---

## English

Calendars and shopping lists from Family Sync in Home Assistant. Install through HACS as a
custom repository, add the **Family Sync** integration and have the family admin confirm the
code shown in Home Assistant. Calendars are read only. Shopping lists can be added to and
checked off; checking off marks an item as bought. With Ping enabled for the family, Home
Assistant writes end-to-end encrypted messages as “Home” to people (one notify entity each, or
the `family_sync.ping_senden` action) and to groups set up in the integration options.
