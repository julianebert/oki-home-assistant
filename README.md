# oki für Home Assistant

Verbindet [oki](https://oki.julianebert.de), die App für Rezepte, Wochenplan und Einkaufslisten, mit Home Assistant. Du brauchst ein oki-Konto und Home Assistant 2026.10 oder neuer.

## Entitäten

| Entität | Inhalt | Aktualisierung |
|---|---|---|
| `binary_sensor.oki_kochmodus` | An, solange jemand im Haushalt den Kochmodus offen hat. Attribut `recipes`: Titel der Rezepte | sofort |
| `sensor.oki_abendessen_heute` | Geplante Gerichte oder `Nichts geplant`. Attribut `dishes`: je Gericht `title`, `servings`, `prep_minutes`, `cook_minutes`, `url`, `image_url` | jede Minute |
| `todo.oki_<name der liste>` | Eine To-do-Liste je Einkaufsliste, mit Hinzufügen, Umbenennen, Abhaken und Löschen. Der Zustand ist die Zahl offener Einträge | jede Minute |

Ist Home Assistant nicht auf Deutsch eingestellt, heißen die ersten beiden `binary_sensor.oki_cook_mode` und `sensor.oki_dinner_today`.

**Gut zu wissen**

- Home Assistant hält dafür eine Verbindung zu oki offen. Fällt sie aus, fragt es den Kochmodus alle 15 Sekunden ab, bis sie wieder steht.
- Schließt jemand den Kochmodus, geht er sofort aus. Wird das Handy gesperrt oder geht der Akku aus, dauert es bis zu vier Minuten.
- Einträge wie `500 g Mehl` erkennt oki mit Menge, Einheit und Kategorie. Steht die Zutat schon offen auf der Liste, zählt oki die Menge dazu.

## Installieren

1. HACS öffnen, im Menü oben rechts **Benutzerdefinierte Repositories** wählen und `https://github.com/julianebert/oki-home-assistant` als **Integration** hinzufügen.
2. **oki** herunterladen und Home Assistant neu starten.
3. In oki unter **Einstellungen > Home Assistant** einen Schlüssel erzeugen und kopieren.
4. In Home Assistant unter **Einstellungen > Geräte & Dienste > Integration hinzufügen** nach **oki** suchen und den Schlüssel einfügen.

Ohne HACS: den Ordner `custom_components/oki` nach `config/custom_components/oki` kopieren, dann weiter ab dem Neustart.

Der Schlüssel gibt Zugriff auf deine Einkaufslisten und dein Abendessen. In oki kannst du ihn jederzeit erneuern oder trennen. Home Assistant fragt dann nach einem neuen.

## Beispiele

Küchenlicht hell, solange gekocht wird:

```yaml
alias: Küchenlicht im Kochmodus
triggers:
  - trigger: state
    entity_id: binary_sensor.oki_kochmodus
    from: "off"
    to: "on"
actions:
  - action: light.turn_on
    target:
      entity_id: light.kueche
    data:
      brightness_pct: 100
```

Etwas automatisch auf die Einkaufsliste setzen:

```yaml
action: todo.add_item
target:
  entity_id: todo.oki_einkaufsliste
data:
  item: 1 Packung Spülmaschinentabs
```

Nachmittags erinnern, wenn noch kein Abendessen geplant ist:

```yaml
alias: Abendessen planen
triggers:
  - trigger: time
    at: "15:00:00"
conditions:
  - condition: state
    entity_id: sensor.oki_abendessen_heute
    state: Nichts geplant
actions:
  - action: notify.notify
    data:
      message: Für heute Abend ist noch nichts geplant.
```

## Entwickeln

```bash
uv venv --python 3.14
uv pip install -r requirements-test.txt
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

Die Schnittstelle von oki steht in dessen `AGENTS.md`, Abschnitt „Home Assistant“.
