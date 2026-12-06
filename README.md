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
  Aktion `family_sync.send_ping`. Nur, wenn Ping für die Familie eingeschaltet ist.

## Einrichten

1. In HACS dieses Repository als benutzerdefiniertes Repository vom Typ „Integration“
   hinzufügen und **Family Sync** installieren, dann Home Assistant neu starten.
2. Unter Einstellungen, Geräte und Dienste „Integration hinzufügen“, **Family Sync**.
3. Die Adresse des Servers eintragen. Für Family Sync Online bleibt die Vorgabe
   `https://link.family-sync.de`.
4. Home Assistant zeigt einen Code und einen Link. Der Admin der Familie öffnet den Link,
   vergleicht den Code, wählt die Sichtbarkeiten, die Home Assistant sehen soll, und bestätigt.
   Home Assistant merkt das von selbst und ist nach wenigen Sekunden fertig.

Geht dabei etwas schief, etwa weil der Code abgelaufen ist, steht der Grund über dem Formular,
und ein neuer Versuch holt einen neuen Code. Mehr unter [Fehlersuche](#fehlersuche).

Home Assistant meldet sich ohne Passwort als eigenes Konto der Familie an, „Zuhause“. Es sieht
nur die Sichtbarkeiten, die der Admin wählt, und keine privaten. Es liest keine Notizen, keine Post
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
  `family_sync.send_ping`. Im Editor für Automationen wählst du unter „An“ die Ziele aus einer
  Liste. In YAML gehen auch Namen: Anzeigename oder Kontoname, Groß und Klein egal. Jede Person
  bekommt die Nachricht in ihrer eigenen Unterhaltung mit Zuhause.
- **An eine Gruppe**: In den Optionen der Integration („Konfigurieren“) eine Gruppe mit Name und
  Personen anlegen. Dann gibt es „Ping-Gruppe Eltern“, in der Auswahl von `send_ping` und als
  Name `Eltern`. Wer die Gruppe in der App verlässt, ist auch in den Optionen nicht mehr gewählt.
- Heißt eine Person wie eine Gruppe, sendet die Aktion mit diesem Namen nicht, sondern fragt
  nach dem Ziel aus der Liste. Ein unbekannter Name hält die ganze Aktion an, bevor etwas
  gesendet ist.
- Höchstens 30 Nachrichten je Stunde an dieselbe Unterhaltung.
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
- Ist Einkauf für die Familie auf „nur lesen“ gestellt, schreibt und sendet die Aktion nichts.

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
| „Der Code ist abgelaufen oder wurde nicht bestätigt“ | Der Code gilt zehn Minuten. Schick das Formular noch einmal ab, dann gibt es einen neuen Code. Der Admin bestätigt ihn in Family Sync auf der Seite Familie unter „Home Assistant“ |
| „Der Server ist nicht erreichbar“ | Adresse prüfen. Für Family Sync Online ist sie `https://link.family-sync.de`. Ein eigener Server braucht https, ohne https geht nur localhost |
| „Der Code wurde für eine andere Familie bestätigt“ | Bei einer neuen Anmeldung muss der Admin derselben Familie bestätigen. Das falsch angemeldete Gerät meldet Home Assistant wieder ab |
| „Konfigurieren“ meldet, Ping sei nicht bereit | Gruppen gibt es nur mit Ping. Der Admin schaltet Ping in Family Sync ein, Home Assistant richtet es danach in wenigen Minuten selbst ein. Kalender und Einkauf laufen auch ohne Ping |
| Keine Benachrichtigung „Ping an …“ für eine Person | Die Person hat Ping noch nicht eingerichtet. Sobald sie das tut, erscheint die Benachrichtigung |
| „Keine Person und keine Ping-Gruppe …“ | Der Name in `to` passt zu niemandem. Wähle das Ziel im Editor aus der Liste oder nimm den Anzeigenamen aus Family Sync |
| „Der Schlüssel von … hat sich geändert“ | Unter Einstellungen, Reparaturen bestätigen, nachdem du die Person gefragt hast. Bis dahin bekommt sie nichts von Zuhause |
| „Höchstens 30 Nachrichten je Stunde …“ | Schutz gegen eine Automation, die sich im Kreis dreht. Prüfe den Auslöser, etwa mit `for:` oder `mode: single` |
| „Home Assistant ist bei Family Sync abgemeldet“ | Der Admin hat Home Assistant getrennt, oder das Token gilt nicht mehr. Unter Einstellungen, Geräte und Dienste wartet Family Sync auf eine neue Anmeldung, mit einem neuen Code |
| Eine Liste lässt sich nur abhaken | Die Liste ändert nur, wer sie angelegt hat, oder Einkauf ist für die Familie auf „nur lesen“ gestellt |
| Familiengerichte fehlen | Der Admin hat sie nicht eingeschaltet, oder Home Assistant sieht die Sichtbarkeit Familie nicht. Das legt der Admin beim Bestätigen des Codes fest |

**Diagnose**: Unter Einstellungen, Geräte und Dienste, Family Sync, „⋮“, „Diagnose
herunterladen“. Sie nennt Adresse, Sichtbarkeiten, Zahlen und den Zustand von Ping, nie das Token
und nie den Schlüssel. Häng sie an ein Issue.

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

Calendars, shopping lists and messages with Ping from [Family Sync](https://family-sync.de) in
Home Assistant.

- **Calendars**: one calendar entity per family calendar, with its colour from Family Sync. The
  server expands recurring events. Read only.
- **Shopping lists**: one to-do list per list. Add items, also by voice, check them off as
  bought, undo, remove. Input like “2 l milk and toast” is split as in the apps, and equal open
  items are merged.
- **Ping**: Home Assistant writes end-to-end encrypted messages as “Home” to people of the family
  or to groups, for example from an automation. One notify entity per person, plus the action
  `family_sync.send_ping`. Only when Ping is turned on for the family.

### Setup

1. In HACS, add this repository as a custom repository of type “Integration” and install
   **Family Sync**, then restart Home Assistant.
2. Under Settings, Devices & services, “Add integration”, **Family Sync**.
3. Enter the server address. For Family Sync Online keep the default
   `https://link.family-sync.de`.
4. Home Assistant shows a code and a link. The family admin opens the link, compares the code,
   chooses the visibilities Home Assistant may see, and confirms. Home Assistant notices by
   itself and is done within seconds.

If something goes wrong, for example because the code expired, the reason is shown above the
form, and another try gets a new code. See [Troubleshooting](#troubleshooting).

Home Assistant signs in without a password as its own account of the family, “Home”. It sees only
the visibilities the admin chooses, nothing private. It reads no notes, no mail and no contacts.
The admin disconnects it again on the Family page.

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
- At most 30 messages per hour to the same conversation.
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
- If shopping is set to “read only” for the family, the action writes and sends nothing.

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
| “The code has expired or was not confirmed” | The code is valid for ten minutes. Submit the form again to get a new code. The admin confirms it in Family Sync on the Family page under “Home Assistant” |
| “The server cannot be reached” | Check the address. For Family Sync Online it is `https://link.family-sync.de`. An own server needs https; without https only localhost works |
| “The code was confirmed for a different family” | When signing in again, the admin of the same family must confirm. Home Assistant signs the wrongly connected device out again |
| “Configure” says Ping is not ready | Groups need Ping. The admin turns Ping on in Family Sync, then Home Assistant sets it up by itself within a few minutes. Calendars and shopping work without Ping |
| No notify entity “Ping to …” for a person | The person has not set up Ping yet. As soon as they do, the entity appears |
| “There is no person or Ping group …” | The name in `to` matches nobody. Pick the recipient from the list in the editor or use the display name from Family Sync |
| “The key of … has changed” | Confirm under Settings, Repairs after you asked the person. Until then they get nothing from Home |
| “At most 30 messages per hour …” | Protection against an automation running in circles. Check the trigger, for example with `for:` or `mode: single` |
| “Home Assistant is signed out of Family Sync” | The admin disconnected Home Assistant, or the token is no longer valid. Under Settings, Devices & services, Family Sync waits for a new sign-in with a new code |
| A list only allows checking off | Only the person who created it changes the list, or shopping is set to “read only” for the family |
| Family dishes are missing | The admin has not turned them on, or Home Assistant does not see the family visibility. The admin sets that when confirming the code |

**Diagnostics**: Settings, Devices & services, Family Sync, “⋮”, “Download diagnostics”. They show
address, visibilities, counts and the state of Ping, never the token and never the key. Attach
them to an issue.

**Log**: for more detail, add this to `configuration.yaml`, restart, then look under Settings,
System, Logs:

```yaml
logger:
  logs:
    custom_components.family_sync: debug
```

### Privacy

What Home Assistant shows, everyone in front of the screen sees. If you use a cloud speech
service in Home Assistant, dictated items go there. Diagnostics never show the token.

Home Assistant creates the key for Ping itself. It is stored in Home Assistant and therefore in
every backup, not on the server. Whoever has a backup can read what was sent to Home and write as
Home, nothing more. Home Assistant does not store message plain text. Removing the integration
deletes the key.

### Development

The code is written in the Family Sync repository under `homeassistant/` and mirrored here.
Bugs and wishes are welcome as issues here. Tests:

```
pip install -r requirements_test.txt
python -m pytest
```

Licence: Apache 2.0.
