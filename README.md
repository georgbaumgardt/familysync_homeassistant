# Family Sync für Home Assistant

Kalender, Einkaufslisten und Nachrichten mit Ping aus [Family Sync](https://family-sync.de) in
Home Assistant.

- **Kalender**: Je Kalender der Familie eine Kalender-Entität mit der Farbe aus Family Sync.
  Serien löst der Server auf. Nur lesen. Dazu eine eigene Karte mit Tag, Woche, Monat und Agenda.
- **Einkaufslisten**: Je Liste eine To-do-Liste. Artikel eintragen, auch per Sprache, als
  gekauft abhaken, zurücknehmen, entfernen. Eingaben wie „2 l Milch und Toastbrot“ werden wie
  in den Apps zerlegt, gleiche offene Artikel zusammengelegt. „Alle Einkäufe“ fasst alle Listen
  zusammen, mit eigener Karte.
- **Ping**: Home Assistant schreibt als „Zuhause“ Ende zu Ende verschlüsselt an Personen der
  Familie oder an Gruppen, etwa aus einer Automation. Je Person eine Benachrichtigung, dazu die
  Aktion `family_sync.send_ping`. Antworten kommen als Ereignis zurück. Nur, wenn Ping für die
  Familie eingeschaltet ist.
- **Heute**: Sensoren für die Termine von heute und morgen und für das Essen, für ein Tablett in
  der Küche ohne eigene Vorlagen.

## Einrichten

1. In HACS nach **Family Sync** suchen, installieren und Home Assistant neu starten. Findet die
   Suche nichts, dieses Repository in HACS als benutzerdefiniertes Repository vom Typ
   „Integration“ hinzufügen.
2. Unter Einstellungen, Geräte und Dienste „Integration hinzufügen“, **Family Sync**.
3. Die Adresse des Servers eintragen. Für Family Sync Online bleibt die Vorgabe
   `https://link.family-sync.de`.
4. Home Assistant zeigt einen Code und einen Link. Der Admin der Familie öffnet den Link,
   vergleicht den Code, wählt die Sichtbarkeiten, die Home Assistant sehen soll, und bestätigt.
   Der Link führt in Family Sync zu Einstellungen, Familie verwalten, Home Assistant und trägt
   den Code schon ein. Home Assistant merkt das von selbst und ist nach wenigen Sekunden fertig.

Geht dabei etwas schief, etwa weil der Code abgelaufen ist, steht der Grund über dem Formular,
und ein neuer Versuch holt einen neuen Code. Mehr unter [Fehlersuche](#fehlersuche).

Die Namen der Entitäten beginnen mit dem Namen der Familie. Liegt das Gerät „Family Sync“ in
einem Bereich, setzt Home Assistant dessen Namen davor, im Bereich „Büro“ etwa
`todo.buro_family_sync_musterfamilie_wocheneinkauf`. Wer das nicht will, lässt das Gerät ohne
Bereich.

Home Assistant meldet sich ohne Passwort als eigenes Konto der Familie an, „Zuhause“. Es sieht
nur die Sichtbarkeiten, die der Admin wählt, und keine privaten. Es liest keine Notizen, keine Post
und keine Kontakte. Der Admin trennt es auf der Seite Familie wieder.

### Was Home Assistant sieht, ändern

Home Assistant zeigt Kalender und Listen nur aus den Sichtbarkeiten, die der Admin beim Bestätigen
angehakt hat. Vorgewählt ist nur die ganze Familie. Fehlt ein Kalender oder eine Liste:

1. In Family Sync als Admin Einstellungen, Familie verwalten, Karte **Home Assistant** öffnen.
   Unter „Sieht:“ stehen die gewählten Sichtbarkeiten.
2. In Home Assistant noch einmal „Integration hinzufügen“, **Family Sync**. Es erscheint ein neuer
   Code mit Link.
3. In derselben Karte unter „Was Home Assistant sieht“ alles anhaken, was erscheinen soll, und den
   Code bestätigen. Home Assistant meldet danach, die Familie sei schon eingerichtet. Das ist
   richtig so, die neue Auswahl gilt, und Listen und Kalender erscheinen von selbst.

Eine Liste in **Privat** sieht Home Assistant nie. Leg sie in Einkauf mit der Sichtbarkeit Familie
an, wenn sie in die Küche soll.

## Karten für das Dashboard

Beide Karten bringt die Integration mit, es ist nichts weiter zu installieren. Dashboard
bearbeiten, „Karte hinzufügen“, nach „Family Sync“ suchen. Fehlen sie gleich nach dem Installieren
oder nach einem Update, Home Assistant neu starten und die Seite im Browser neu laden.

**Family Sync Kalender**: Tag, Woche, Monat und Agenda mit Blöcken in den Farben der Kalender,
ganztägige Termine oben, eine Linie für jetzt, auf Wunsch Essen und Wetter. Tippen zeigt
Einzelheiten. Die Karte ändert nichts.

```yaml
type: custom:family-sync-kalender
ansicht: agenda          # tag, woche, monat oder agenda
groesse: wand            # Schrift: mini, klein, normal, gross oder wand (lesbar aus zwei Metern)
tage: 5                  # Tage in der Agenda
wetter: weather.zuhause  # wahlweise
```

Alles davon steht auch im Editor der Karte. Ohne `kalender` zeigt sie alle Kalender aus Family
Sync. Den Ort eines Termins sieht man erst nach dem Antippen, Notizen nur mit `notizen: true`.
Arbeitskalender lässt man für ein Tablett in der Küche besser weg.

**Family Sync Einkauf**: „Alle Einkäufe“ nach Kategorien oder nach Listen, abhaken und eintragen.

```yaml
type: custom:family-sync-einkauf
gruppen: kategorie       # oder liste
groesse: normal
```

**Weniger Platz verwenden.** Jede Karte lässt sich einzeln enger stellen. `dichte` macht Knöpfe,
Abstände und Stunden kleiner, `groesse` die Schrift. Am Touchgerät bleiben die Tippflächen größer.
Jeder Teil des Kopfes lässt sich ausschalten, ohne alle beginnt die Karte gleich mit dem Inhalt.

```yaml
type: custom:family-sync-kalender
dichte: sehr_kompakt     # normal, kompakt oder sehr_kompakt
groesse: klein
ansichten: [woche, agenda]  # was die Karte anbietet, bei nur einer entfällt die Auswahl
ansicht: agenda          # beim Öffnen. Wird sie nicht angeboten, gilt die erste angebotene
tage_woche: 5            # 2 bis 7, weniger als 7 beginnen bei heute
stunden_von: 8           # was außerhalb liegt, steht oben im Raster
stunden_bis: 18
datum: true              # Teile des Kopfes, jeweils true oder false
blaettern: true
auswahl: true            # Auswahl der Ansichten
legende: false           # Kalender zum Ein- und Ausblenden
```

```yaml
type: custom:family-sync-einkauf
dichte: kompakt
kopf: false              # Überschrift und Anzahl
sortierung: false        # Auswahl Kategorien oder Listen
eintragen: false         # Feld zum Eintragen
```

Führt kein Weg zurück, weil Blättern oder Auswahl fehlt, öffnet ein Tipp auf einen Tag ein Blatt
statt der Tagesansicht. In Abschnitten lassen sich beide Karten bis auf 4 Spalten und 3 Zeilen
kleiner ziehen. Ohne diese Angaben sehen die Karten aus wie bisher.

Farben und Maße folgen dem Design von Home Assistant. Ein Design kann sie überschreiben, etwa
`fs-radius`, `fs-karte`, `fs-text`, `fs-jetzt` oder `fs-groesse`.

Die Karten brauchen einen Browser ab etwa 2022, auf dem iPad ab iPadOS 15.4.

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

**Alle Einkäufe** zeigt die Artikel aller Listen, die Home Assistant sieht. Die Beschreibung nennt
die Liste. Abhaken und Entfernen wirken in der Liste des Artikels, mit ihren Rechten. Neue Artikel
kommen in eine feste Liste: anfangs die erste deiner Übersicht, zu ändern unter „Konfigurieren“,
„Liste für neue Artikel in Alle Einkäufe“. Gibt es sie nicht mehr, sagt Home Assistant das, statt
woanders einzutragen.

**Mit Assist**: „Setz Milch auf die Einkaufsliste“ füllt die eingebaute Einkaufsliste von Home
Assistant, nicht die von Family Sync. Gib deiner Liste einen Sprachnamen: Entität öffnen,
Zahnrad, „Sprachassistenten“, Alias „Wocheneinkauf“. Dann geht „Setz Milch auf Wocheneinkauf“. Ohne
Alias kennt Assist nur den vollen Namen mit „Family Sync“ und der Familie davor. „Alle Einkäufe“ ist
für Sprache anfangs nicht freigegeben, damit Assist immer die echte Liste trifft. Wer die eingebaute Liste nicht braucht, entfernt die Integration
„Einkaufsliste“, dann bleibt nur die von Family Sync.

## Ping

- **An eine Person**: die Benachrichtigung „Ping an Anna“ oder die Aktion
  `family_sync.send_ping`. Im Editor für Automationen wählst du unter „An“ die Ziele aus einer
  Liste. In YAML gehen auch Namen: Anzeigename oder Kontoname, Groß und Klein egal. Jede Person
  bekommt die Nachricht in ihrer eigenen Unterhaltung mit Zuhause.
- **An eine Gruppe**: In den Optionen der Integration („Konfigurieren“) eine Gruppe mit Name und
  Personen anlegen. Dann gibt es „Ping-Gruppe Eltern“, in der Auswahl von `send_ping` und als
  Name `Eltern`. Wer die Gruppe in der App verlässt, ist auch in den Optionen nicht mehr gewählt.
- Heißt eine Person wie eine Gruppe, sendet die Aktion mit diesem Namen nicht, sondern fragt
  nach dem Ziel aus der Liste. Ein unbekannter Name hält die ganze Aktion an, bevor etwas
  gesendet ist.
- Höchstens 30 Nachrichten je Stunde an dieselbe Unterhaltung. Die Grenze steht in den Optionen
  unter „Grenze für Ping“ und zählt auch über einen Neustart hinweg.
- In der Auswahl der Personen für eine Gruppe steht hinter Vertrauten „(vertraute Person)“. Was
  in die Gruppe geht, lesen sie mit.
- **Antworten**: In den Optionen unter „Antworten als Ereignis“ einschaltbar, Vorgabe aus, dann
  nur zu zweit oder auch aus Gruppen. Schreibt jemand Zuhause zurück, auch mit der Geste
  „Antworten“, löst Home Assistant das Ereignis `family_sync_ping_antwort` aus, mit `name`,
  `konto`, `text`, `gruppe` (Name der Gruppe oder leer), `gesendet` und `config_entry_id`. Nur
  Nachrichten der letzten Stunde, nie verschwindende. Den Text hält die Integration nicht fest,
  der Rekorder von Home Assistant aber schon. Siehe [Datenschutz](#datenschutz).
- **Wem du traust**: Jede Person in der Unterhaltung löst das Ereignis aus, in Gruppen auch
  Vertraute. `konto` ist geprüft, der Text nicht. Eine Automation prüft darum `konto` und
  `gruppe`, nie nur den Text.
- **Geänderter Schlüssel**: Richtet eine Person Ping neu ein, meldet Home Assistant das unter
  Reparaturen. Frag die Person, bevor du bestätigst. Bis dahin bekommt sie nichts von Zuhause.
- **Neu einrichten**: Wird die Integration entfernt und neu eingerichtet, beginnt Zuhause neue
  Unterhaltungen. Die alten bleiben bei den Menschen.

```yaml
action: family_sync.send_ping
data:
  to: [Anna, Ben]
  title: Waschmaschine
  message: ist fertig
```

| Feld | Inhalt |
|---|---|
| `to` | Ziele: Benachrichtigungen „Ping an …“ und „Ping-Gruppe …“ aus der Liste, oder Namen. Pflicht |
| `message` | die Nachricht. Pflicht |
| `title` | erste Zeile, wenn gewünscht |
| `config_entry_id` | nur für Namen, wenn mehr als eine Familie verbunden ist |

Die ältere Aktion `family_sync.ping_senden` mit `an`, `gruppe`, `text` und `titel` gilt weiter.
Neue Automationen nehmen `send_ping`.

Auf eine Antwort reagieren, etwa wenn Anna auf „Wer holt Brot?“ mit „Ich“ antwortet:

```yaml
triggers:
  - trigger: event
    event_type: family_sync_ping_antwort
    event_data:
      konto: anna
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.text | trim | lower == 'ich' }}"
actions:
  - action: input_boolean.turn_off
    target:
      entity_id: input_boolean.brot_fehlt
```

## Drei Automationen zum Kopieren

Unter Einstellungen, Automationen und Szenen „Automation erstellen“, „Neu erstellen“, oben rechts
„In YAML bearbeiten“, den Block einfügen und speichern. Was du ersetzen musst, steht darüber. Die
Kennungen deiner Entitäten findest du unter Einstellungen, Geräte und Dienste, Family Sync,
Entitäten. Sie beginnen mit `family_sync_` und dem Namen der Familie.

**1. Die Waschmaschine ist fertig.** Braucht eine Steckdose, die die Leistung misst. Ersetze
`sensor.waschmaschine_leistung` und `Anna`.

```yaml
alias: Waschmaschine fertig
description: Ping, wenn die Waschmaschine fünf Minuten lang kaum Strom braucht
triggers:
  - trigger: numeric_state
    entity_id: sensor.waschmaschine_leistung
    below: 5
    for:
      minutes: 5
actions:
  - action: family_sync.send_ping
    data:
      to: Anna
      title: Waschmaschine
      message: Die Wäsche ist fertig.
mode: single
```

**2. Ein Termin beginnt in 30 Minuten.** Ersetze `calendar.family_sync_musterfamilie_familie`
durch einen Kalender von Family Sync und `Eltern` durch eine Person oder eine Ping-Gruppe.

```yaml
alias: Termin in 30 Minuten
description: Ping an die Eltern eine halbe Stunde vor jedem Termin im Familienkalender
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.family_sync_musterfamilie_familie
    offset: "-0:30:0"
conditions:
  - condition: template
    value_template: "{{ not trigger.calendar_event.all_day }}"
actions:
  - action: family_sync.send_ping
    data:
      to: Eltern
      title: "In 30 Minuten: {{ trigger.calendar_event.summary }}"
      message: >-
        Beginn {{ as_timestamp(trigger.calendar_event.start) | timestamp_custom('%H:%M') }}
        {%- if trigger.calendar_event.location %}, {{ trigger.calendar_event.location }}{% endif %}
mode: queued
```

**3. Beim Supermarkt an die Einkaufsliste denken.** Braucht eine Zone „Supermarkt“ und die
Person mit der App von Home Assistant auf dem Handy. Ersetze `person.anna`, `Anna` und
`todo.family_sync_musterfamilie_wocheneinkauf`. Der Zustand der Liste ist die Zahl der offenen
Artikel.

```yaml
alias: Einkaufsliste beim Supermarkt
description: Ping, wenn Anna zum Supermarkt kommt und auf der Liste etwas offen ist
triggers:
  - trigger: zone
    entity_id: person.anna
    zone: zone.supermarkt
    event: enter
conditions:
  - condition: numeric_state
    entity_id: todo.family_sync_musterfamilie_wocheneinkauf
    above: 0
actions:
  - action: family_sync.send_ping
    data:
      to: Anna
      title: Einkaufsliste
      message: >-
        Offen auf dem Wocheneinkauf: {{ states('todo.family_sync_musterfamilie_wocheneinkauf') }}
mode: single
```

Ausprobieren ohne zu warten: in der Automation oben rechts „⋮“, „Aktionen ausführen“. Bei Nummer 1
und 3 kommt die Nachricht sofort. Nummer 2 braucht einen echten Termin: Leg in Family Sync einen in
35 Minuten an, fünf Minuten später kommt die Nachricht.

## Heute

- **Termine heute** und **Termine morgen**: Zahl der Termine, im Attribut `termine` je Termin
  `zeit`, `ganztaegig`, `titel`, `kalender` und `farbe`, nie Notiz oder Ort. Ganztägige zuerst,
  vorläufige mit „(vorläufig)“. Welche Kalender zählen, steht in den Optionen unter „Kalender für
  Termine heute und morgen“. Vorgabe sind alle außer „Essen“. Für die Küche lässt man
  Arbeitskalender besser weg.
- **Essen heute**: was im Kalender „Essen“ für heute geplant ist, mehrere mit Komma. Gibt es
  nur, wenn Home Assistant einen solchen Kalender sieht.
- **Essen diese Woche**: Zahl der Tage mit Essen, im Attribut `woche` der Montag, in `tage` je
  Tag die Gerichte, in `topf` die Wünsche dieser Woche und in `topf_naechste` die der nächsten,
  je mit `titel`, `von` und `likes`.

```yaml
type: markdown
content: >
  {% for t in state_attr('sensor.family_sync_musterfamilie_termine_heute', 'termine') or [] %}
  **{{ t.zeit or 'ganztägig' }}** {{ t.titel }}
  {% endfor %}
```

## Familiengerichte

Sind Familiengerichte für die Familie eingeschaltet und sieht Home Assistant die Sichtbarkeit
Familie, gibt es den Sensor „Familiengerichte“ (Zahl, die Namen als Attribut `gerichte`,
Lieblingsgerichte zuerst und in `lieblinge`) und die Aktion `family_sync.gericht_vorschlagen`.
Sie legt ein Familiengericht als Zuhause in den Topf der Woche. Wer die Woche plant, sieht es
unter „Von der Familie gewünscht“. Home Assistant plant nie selbst ein.

- `gericht`: Name, Groß und Klein egal, oder Kennung.
- `woche`: ein Tag dieser, der nächsten oder der übernächsten Woche, Vorgabe die nächste.
- `an` oder `gruppe`: schickt den Vorschlag dazu als Karte in Ping, nur an Personen der Familie
  und an Gruppen ohne Vertraute.
- `von`: legt den Wunsch im Namen einer Person der Familie in den Topf, etwa wenn ein Kind am
  Tablett wählt. Vertraute gehen nicht. Ohne `von` wünscht Zuhause. Geprüft wird nur, dass es
  eine Person der Familie ist, nicht, wer am Tablett steht. In den Apps sieht der Wunsch aus wie
  ihr eigener.
- Ist Einkauf für die Familie auf „nur lesen“ gestellt, schreibt und sendet die Aktion nichts.

Für ein Tablett ohne Skripte gibt es die Auswahl **Familiengericht** und **Wunsch von** und den
Knopf **In den Topf**. Der Knopf legt das gewählte Gericht für die nächste Woche in den Topf
(`topf_naechste`) und setzt beide Auswahlen zurück. Ohne Knopfdruck vergisst Home Assistant die
Wahl nach fünf Minuten.

```yaml
action: family_sync.gericht_vorschlagen
data:
  gericht: Lasagne
  an: Anna
```

**Mit Assist**: Eigene Sätze kann eine Integration nicht mitbringen. Leg dafür in deinem
Konfigurationsordner die Datei `custom_sentences/de/family_sync.yaml` an und starte Home
Assistant neu:

```yaml
language: de
intents:
  FamilySyncGerichtVorschlagen:
    data:
      - sentences:
          - "(schlag|schlage) {gericht} [für] [die] {woche} Woche vor"
          - "(schlag|schlage) {gericht} vor"
          - "wünsch[e] mir {gericht} [für] [die] {woche} Woche"
lists:
  gericht:
    wildcard: true
  woche:
    values:
      - diese
      - nächste
      - übernächste
```

Dann versteht Assist etwa „Schlag Lasagne für nächste Woche vor“ und antwortet „Lasagne liegt für
die Woche ab 7. Dezember im Topf.“ Kennt es das Gericht nicht, sagt es das.

## Fehlersuche

| Was du siehst | Was dahintersteckt, und was hilft |
|---|---|
| „Der Code ist abgelaufen oder wurde nicht bestätigt“ | Der Code gilt zehn Minuten. Schick das Formular noch einmal ab, dann gibt es einen neuen Code. Der Admin bestätigt ihn in Family Sync unter Einstellungen, Familie verwalten, Home Assistant |
| „Der Server ist nicht erreichbar“ | Adresse prüfen. Für Family Sync Online ist sie `https://link.family-sync.de`. Ein eigener Server braucht https, ohne https geht nur localhost |
| „Der Code wurde für eine andere Familie bestätigt“ | Bei einer neuen Anmeldung muss der Admin derselben Familie bestätigen. Das falsch angemeldete Gerät meldet Home Assistant wieder ab |
| „Neue Ping-Gruppe“ meldet, Ping sei nicht bereit | Gruppen gibt es nur mit Ping. Der Admin schaltet Ping in Family Sync ein, Home Assistant richtet es danach in wenigen Minuten selbst ein. Kalender und Einkauf laufen auch ohne Ping |
| Keine Benachrichtigung „Ping an …“ für eine Person | Die Person hat Ping noch nicht eingerichtet. Sobald sie das tut, erscheint die Benachrichtigung |
| „Keine Person und keine Ping-Gruppe …“ | Der Name in `to` passt zu niemandem. Wähle das Ziel im Editor aus der Liste oder nimm den Anzeigenamen aus Family Sync |
| „Der Schlüssel von … hat sich geändert“ | Unter Einstellungen, Reparaturen bestätigen, nachdem du die Person gefragt hast. Bis dahin bekommt sie nichts von Zuhause |
| „Höchstens 30 Nachrichten je Stunde …“ | Schutz gegen eine Automation, die sich im Kreis dreht. Prüfe den Auslöser, etwa mit `for:` oder `mode: single`. Die Grenze steht in den Optionen |
| „Home Assistant ist bei Family Sync abgemeldet“ | Der Admin hat Home Assistant getrennt, oder das Token gilt nicht mehr. Unter Einstellungen, Geräte und Dienste wartet Family Sync auf eine neue Anmeldung, mit einem neuen Code |
| Eine Liste lässt sich nur abhaken | Die Liste ändert nur, wer sie angelegt hat, oder Einkauf ist für die Familie auf „nur lesen“ gestellt |
| Ein Kalender oder eine Liste fehlt | Sie liegt in Privat oder in einer Sichtbarkeit, die Home Assistant nicht sieht. Siehe [Was Home Assistant sieht, ändern](#was-home-assistant-sieht-ändern) |
| Karte zeigt „Custom element doesn't exist“ | Home Assistant nach dem Installieren oder Aktualisieren neu starten, dann die Seite neu laden. Sehr alte Browser können die Karten nicht zeigen |
| „In „…“ darf Home Assistant nichts eintragen“ oder „Die Liste für neue Artikel gibt es nicht mehr“ | Unter „Konfigurieren“ eine andere Liste für neue Artikel wählen |
| Familiengerichte fehlen | Der Admin hat sie nicht eingeschaltet, oder Home Assistant sieht die Sichtbarkeit Familie nicht. Das legt der Admin beim Bestätigen des Codes fest |

**Diagnose**: Unter Einstellungen, Geräte und Dienste, Family Sync, „⋮“, „Diagnose
herunterladen“. Sie nennt die Adresse des Servers, Art und Rechte der Sichtbarkeiten, Zahlen und den
Zustand von Ping. Der Familienname, die Namen der Sichtbarkeiten, das Token und der Schlüssel stehen
nicht darin. Issues sind öffentlich: Sieh die Datei an, bevor du sie an ein Issue hängst.

**Protokoll**: Für mehr Einzelheiten in `configuration.yaml` eintragen und neu starten, danach
unter Einstellungen, System, Protokolle nachsehen:

```yaml
logger:
  logs:
    custom_components.family_sync: debug
```

## Datenschutz

Was Home Assistant zeigt, sieht jeder vor dem Bildschirm. Wer in Home Assistant einen
Sprachdienst in der Cloud nutzt, schickt diktierte Artikel dorthin. Die Diagnose nennt nie das
Token, den Familiennamen oder die Namen der Sichtbarkeiten.

Den Schlüssel für Ping erzeugt Home Assistant selbst. Er liegt im Speicher von Home Assistant
und damit in jeder Sicherung, nicht beim Server. Wer eine Sicherung hat, kann lesen, was an
Zuhause ging, und als Zuhause schreiben, mehr nicht. Klartext von Nachrichten speichert die
Integration nicht. Beim Entfernen der Integration wird der Schlüssel gelöscht.

Antworten auf Ping gehen als Ereignis über Home Assistant, und der Rekorder speichert Ereignisse
mit Inhalt in seiner Datenbank, bis sie nach `purge_keep_days` (Vorgabe zehn Tage) gelöscht
werden. Darum ist das Ereignis zunächst aus. Wer es einschaltet, sagt es der Familie und nimmt es
aus dem Rekorder:

```yaml
recorder:
  exclude:
    event_types:
      - family_sync_ping_antwort
```

Die Spuren von Automationen (Traces) halten die Daten des Auslösers trotzdem fest, bis sie
verfallen.

## Entwicklung

Der Code entsteht im Repository von Family Sync unter `homeassistant/` und wird hierher
gespiegelt. Fehler und Wünsche gern als Issue hier. Tests:

```
pip install -r requirements_test.txt
python -m pytest
node --test tests/karten.test.js
```

Lizenz: Apache 2.0.

---

## English

Calendars, shopping lists and messages with Ping from [Family Sync](https://family-sync.de) in
Home Assistant.

- **Calendars**: one calendar entity per family calendar, with its colour from Family Sync. The
  server expands recurring events. Read only.
- **Shopping lists**: one to-do list per list. Add items, also by voice, check them off as
  bought, undo, remove. Input like “2 l milk and toast” is split as in the apps, and equal open
  items are merged.
- **Ping**: Home Assistant writes end-to-end encrypted messages as “Home” to people of the family
  or to groups, for example from an automation. One notify entity per person, plus the action
  `family_sync.send_ping`. Replies come back as an event. Only when Ping is turned on for the
  family.
- **Today**: sensors for today's and tomorrow's events and for meals, for a kitchen tablet
  without templates of your own.

### Setup

1. In HACS, search for **Family Sync**, install it and restart Home Assistant. If the search finds
   nothing, add this repository in HACS as a custom repository of type “Integration”.
2. Under Settings, Devices & services, “Add integration”, **Family Sync**.
3. Enter the server address. For Family Sync Online keep the default
   `https://link.family-sync.de`.
4. Home Assistant shows a code and a link. The family admin opens the link, compares the code,
   chooses the visibilities Home Assistant may see, and confirms. The link opens Settings, Manage
   family, Home Assistant in Family Sync with the code filled in. Home Assistant notices by
   itself and is done within seconds.

If something goes wrong, for example because the code expired, the reason is shown above the
form, and another try gets a new code. See [Troubleshooting](#troubleshooting).

Entity names start with the family name. If the device “Family Sync” is in an area, Home
Assistant puts the area name in front, in the area “Office” for example
`todo.office_family_sync_smith_family_groceries`. Leave the device without an area if you do not
want that.

Home Assistant signs in without a password as its own account of the family, “Home”. It sees only
the visibilities the admin chooses, nothing private. It reads no notes, no mail and no contacts.
The admin disconnects it again on the Family page.

### Change what Home Assistant sees

Home Assistant shows calendars and lists only from the visibilities the admin ticked when
confirming. Only the whole family is preselected. If a calendar or a list is missing:

1. In Family Sync, as admin, open Settings, Manage family, card **Home Assistant**. It names the
   visibilities chosen now.
2. In Home Assistant, choose “Add integration”, **Family Sync** once more. A new code appears.
3. In the same card, tick everything Home Assistant should see and confirm the code. Home Assistant
   then says the family is already configured. That is expected: the new choice applies, and lists
   and calendars appear by themselves.

Home Assistant never sees a **private** list. Create it with the visibility Family in Einkauf if it
belongs in the kitchen.

### Dashboard cards

Both cards come with the integration, there is nothing else to install. Edit the dashboard, “Add
card”, search for “Family Sync”. If they are missing right after installing or updating, restart
Home Assistant and reload the page.

- **Calendar** (`custom:family-sync-kalender`): day, week, month and agenda in the calendar colours,
  all-day events on top, a line for now, optionally meals and weather. Tap for details. Read only.
  Options: `ansicht` (`tag`, `woche`, `monat`, `agenda`), `groesse` (text size: `mini`, `klein`, `normal`,
  `gross`, `wand`, readable from two metres), `tage`, `kalender`, `wetter`, `essen`, `notizen`.
- **Shopping** (`custom:family-sync-einkauf`): “All shopping” by category or list, check off and
  add. Options: `gruppen` (`kategorie`, `liste`), `groesse`, `eintragen`, `erledigte`.

To use less space, set each card on its own. `dichte` (`normal`, `kompakt`, `sehr_kompakt`) makes
buttons, spacing and hours smaller, touch areas stay larger on touch devices. Calendar: `ansichten`
lists the views offered (with only one the switcher disappears), `ansicht` is the view when opened,
`tage_woche` (2 to 7, fewer than 7 start today), `stunden_von` and `stunden_bis` set the hours of the
grid (events outside are listed above it), `datum`, `blaettern`, `auswahl` and `legende` turn the
parts of the header on or off. Shopping: `kopf`, `sortierung` and `eintragen`. In sections both cards
shrink down to 4 columns and 3 rows. Without these options the cards look as before.

The editor of each card has all options. The cards need a browser from about 2022, iPadOS 15.4 or
later.

### What Home Assistant does with shopping

| In Home Assistant | In Family Sync |
|---|---|
| Add item | new item with category, or the amount is added to the same open item |
| Check off | bought. A staple stays open and counts a purchase |
| Uncheck | open again |
| Remove completed | what is in the cart is bought. Nothing is deleted |
| Remove an open item | deleted, in the trash of the apps |

A list only its owner changes (“Only I change”) allows only checking off in Home Assistant. If
shopping is set to “read only” for the family, all lists are read only.

**All shopping** shows the items of every list Home Assistant can see, the description names the
list. Checking off and removing act on the item in its own list, with the rights of that list. New
items go to one fixed list: at first the first one of your overview, to change under “Configure”,
“List for new items in All shopping”. If it is gone, Home Assistant says so instead of adding the
item elsewhere.

**With Assist**: “Add milk to my shopping list” fills the built-in shopping list of Home
Assistant, not the one from Family Sync. Give your list a voice name: open the entity, gear icon,
“Voice assistants”, alias “Groceries”. Then “Add milk to Groceries” works. Without an alias Assist
only knows the full name with “Family Sync” and the family in front. “All shopping” is not exposed to
voice at first, so Assist always finds the real list. If
you do not need the built-in list, remove the “Shopping list” integration.

### Ping

- **To a person**: the notify entity “Ping to Anna” or the action `family_sync.send_ping`. In the
  automation editor you pick the recipients under “To” from a list. In YAML names work too:
  display name or account name, case does not matter. Each person gets the message in their own
  conversation with Home.
- **To a group**: in the integration options (“Configure”), create a group with a name and
  people. Then there is “Ping group Parents”, in the list of `send_ping` and by its name
  `Parents`. Whoever leaves the group in the app is no longer selected in the options.
- If a person has the same name as a group, the action does not send to that name but asks you to
  pick the recipient from the list. An unknown name stops the whole action before anything is
  sent.
- At most 30 messages per hour to the same conversation. The limit is under “Ping limit” in the
  options and the count survives a restart.
- When picking people for a group, trusted people are marked “(trusted person)”. They read what
  goes to the group.
- **Replies**: turned on in the options under “Replies as events”, off by default, then only
  one-to-one or also from groups. When someone writes back to Home, also with the “Reply” gesture,
  Home Assistant fires the event `family_sync_ping_antwort` with `name`, `konto`, `text`, `gruppe`
  (group name or empty), `gesendet` and `config_entry_id`. Only messages from the last hour, never
  disappearing ones. The integration does not keep the text, but Home Assistant's recorder does.
  See [Privacy](#privacy).
- **Whom to trust**: every person in the conversation fires the event, in groups trusted people
  too. `konto` is verified, the text is not. So an automation checks `konto` and `gruppe`, never
  only the text.
- **Changed key**: if a person sets up Ping again, Home Assistant reports it under Repairs. Ask
  the person before you confirm. Until then they get nothing from Home.
- **Set up again**: if the integration is removed and set up again, Home starts new
  conversations. The old ones stay with the people.

```yaml
action: family_sync.send_ping
data:
  to: [Anna, Ben]
  title: Washing machine
  message: is done
```

| Field | Content |
|---|---|
| `to` | recipients: notify entities “Ping to …” and “Ping group …” from the list, or names. Required |
| `message` | the message. Required |
| `title` | optional first line |
| `config_entry_id` | only for names, when more than one family is connected |

The older action `family_sync.ping_senden` with `an`, `gruppe`, `text` and `titel` keeps
working. New automations use `send_ping`.

### Three automations to copy

Under Settings, Automations & scenes, “Create automation”, “Create new automation”, top right
“Edit in YAML”, paste the block and save. What you need to replace is said above each block. You
find the IDs of your entities under Settings, Devices & services, Family Sync, Entities. They
start with `family_sync_` and the name of the family.

**1. The washing machine is done.** Needs a plug that measures power. Replace
`sensor.washing_machine_power` and `Anna`.

```yaml
alias: Washing machine done
description: Ping when the washing machine draws almost no power for five minutes
triggers:
  - trigger: numeric_state
    entity_id: sensor.washing_machine_power
    below: 5
    for:
      minutes: 5
actions:
  - action: family_sync.send_ping
    data:
      to: Anna
      title: Washing machine
      message: The laundry is done.
mode: single
```

**2. An event starts in 30 minutes.** Replace `calendar.family_sync_smith_family_family` with a
Family Sync calendar and `Parents` with a person or a Ping group.

```yaml
alias: Event in 30 minutes
description: Ping the parents half an hour before every event in the family calendar
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.family_sync_smith_family_family
    offset: "-0:30:0"
conditions:
  - condition: template
    value_template: "{{ not trigger.calendar_event.all_day }}"
actions:
  - action: family_sync.send_ping
    data:
      to: Parents
      title: "In 30 minutes: {{ trigger.calendar_event.summary }}"
      message: >-
        Starts {{ as_timestamp(trigger.calendar_event.start) | timestamp_custom('%H:%M') }}
        {%- if trigger.calendar_event.location %}, {{ trigger.calendar_event.location }}{% endif %}
mode: queued
```

**3. Remember the shopping list at the supermarket.** Needs a zone “Supermarket” and the person
with the Home Assistant app on their phone. Replace `person.anna`, `Anna` and
`todo.family_sync_smith_family_groceries`. The state of the list is the number of open items.

```yaml
alias: Shopping list at the supermarket
description: Ping when Anna arrives at the supermarket and something is open on the list
triggers:
  - trigger: zone
    entity_id: person.anna
    zone: zone.supermarket
    event: enter
conditions:
  - condition: numeric_state
    entity_id: todo.family_sync_smith_family_groceries
    above: 0
actions:
  - action: family_sync.send_ping
    data:
      to: Anna
      title: Shopping list
      message: >-
        Open on the groceries list: {{ states('todo.family_sync_smith_family_groceries') }}
mode: single
```

To try one without waiting: in the automation, top right “⋮”, “Run actions”. For numbers 1 and 3
the message comes right away. Number 2 needs a real event: create one in Family Sync 35 minutes
ahead, five minutes later the message comes.

### Today

- **Events today** and **Events tomorrow**: the number of events, and in the attribute `termine`
  per event `zeit`, `ganztaegig`, `titel`, `kalender` and `farbe`, never notes or location.
  All-day first, tentative ones marked “(vorläufig)”. Which calendars count is set in the options under
  “Calendars for events today and tomorrow”. Default: all except meals. For a kitchen, better
  leave out work calendars.
- **Meals today**: what the meals calendar holds for today, several joined by commas. Only if
  Home Assistant sees such a calendar.
- **Meals this week**: the number of days with a meal, in the attribute `woche` the Monday, in
  `tage` the dishes per day, in `topf` this week's wishes and in `topf_naechste` next week's, each
  with `titel`, `von` and `likes`.

### Family dishes

If family dishes are turned on for the family and Home Assistant sees the family visibility,
there is the sensor “Family dishes” (a count, the names in the attribute `gerichte`, favourites
first and in `lieblinge`) and the action `family_sync.gericht_vorschlagen`. It puts a family dish
as Home into the pot of the week. Whoever plans the week sees it under “Wished by the family”.
Home Assistant never plans by itself.

- `gericht`: name, case does not matter, or ID.
- `woche`: a day of this week, next week or the week after. Default: next week.
- `an` or `gruppe`: also sends the suggestion as a card in Ping, only to people of the family and
  to groups without trusted people.
- `von`: puts the wish into the pot in the name of a family member, for example when a child picks
  on the tablet. Not for trusted people. Without `von`, Home wishes. Only membership in the family
  is checked, not who stands at the tablet. In the apps the wish looks like their own.
- If shopping is set to “read only” for the family, the action writes and sends nothing.

For a tablet without scripts there are the selects **Family dish** and **Wished by** and the
button **Into the pot**. The button puts the chosen dish into next week's pot (`topf_naechste`)
and resets both selects. Without a press, Home Assistant forgets the choice after five minutes.

```yaml
action: family_sync.gericht_vorschlagen
data:
  gericht: Lasagne
  an: Anna
```

**With Assist**: an integration cannot bring its own sentences. Copy the sentence file from the
German section into `custom_sentences/de/family_sync.yaml` in your configuration folder and
restart Home Assistant. The sentences are German.

### Troubleshooting

| What you see | What is behind it, and what helps |
|---|---|
| “The code has expired or was not confirmed” | The code is valid for ten minutes. Submit the form again to get a new code. The admin confirms it in Family Sync under Settings, Manage family, Home Assistant |
| “The server cannot be reached” | Check the address. For Family Sync Online it is `https://link.family-sync.de`. An own server needs https; without https only localhost works |
| “The code was confirmed for a different family” | When signing in again, the admin of the same family must confirm. Home Assistant signs the wrongly connected device out again |
| “New Ping group” says Ping is not ready | Groups need Ping. The admin turns Ping on in Family Sync, then Home Assistant sets it up by itself within a few minutes. Calendars and shopping work without Ping |
| No notify entity “Ping to …” for a person | The person has not set up Ping yet. As soon as they do, the entity appears |
| “There is no person or Ping group …” | The name in `to` matches nobody. Pick the recipient from the list in the editor or use the display name from Family Sync |
| “The key of … has changed” | Confirm under Settings, Repairs after you asked the person. Until then they get nothing from Home |
| “At most 30 messages per hour …” | Protection against an automation running in circles. Check the trigger, for example with `for:` or `mode: single`. The limit is in the options |
| “Home Assistant is signed out of Family Sync” | The admin disconnected Home Assistant, or the token is no longer valid. Under Settings, Devices & services, Family Sync waits for a new sign-in with a new code |
| A list only allows checking off | Only the person who created it changes the list, or shopping is set to “read only” for the family |
| A calendar or a list is missing | It is private or in a visibility Home Assistant does not see. See [Change what Home Assistant sees](#change-what-home-assistant-sees) |
| A card says “Custom element doesn't exist” | Restart Home Assistant after installing or updating, then reload the page. Very old browsers cannot show the cards |
| Family dishes are missing | The admin has not turned them on, or Home Assistant does not see the family visibility. The admin sets that when confirming the code |

**Diagnostics**: Settings, Devices & services, Family Sync, “⋮”, “Download diagnostics”. They show
the server address, the kind and mode of each visibility, counts and the state of Ping. They do not
contain the family name, the names of the visibilities, the token or the key. Issues are public, so
look at the file before you attach it to one.

**Log**: for more detail, add this to `configuration.yaml`, restart, then look under Settings,
System, Logs:

```yaml
logger:
  logs:
    custom_components.family_sync: debug
```

### Privacy

What Home Assistant shows, everyone in front of the screen sees. If you use a cloud speech
service in Home Assistant, dictated items go there. Diagnostics never show the
token, the family name or the names of the visibilities.

Home Assistant creates the key for Ping itself. It is stored in Home Assistant and therefore in
every backup, not on the server. Whoever has a backup can read what was sent to Home and write as
Home, nothing more. The integration does not store message plain text. Removing the integration
deletes the key.

Replies to Ping travel as an event in Home Assistant, and the recorder stores events with their
data in its database until `purge_keep_days` removes them (ten days by default). That is why the event is
off at first. Whoever turns it on tells the family and excludes it from the recorder:

```yaml
recorder:
  exclude:
    event_types:
      - family_sync_ping_antwort
```

Automation traces still keep the trigger data until they expire.

### Development

The code is written in the Family Sync repository under `homeassistant/` and mirrored here.
Bugs and wishes are welcome as issues here. Tests:

```
pip install -r requirements_test.txt
python -m pytest
node --test tests/karten.test.js
```

Licence: Apache 2.0.
