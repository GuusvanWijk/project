# Online Toepen

**Gemaakt door:** Guus

Online Toepen is een webapplicatie waarmee vrienden samen het traditionele Nederlandse kaartspel **Toepen** kunnen spelen. Zowel volledig online in real-time op meerdere apparaten als met een ingebouwde digitale puntenteller voor wanneer je met fysieke kaarten aan tafel speelt.
Dit is mijn screencast link https://app.screencastify.com/watch/cwC1CaepuN0tJpYpEVrW

---

## Schermafbeeldingen

| Speeltafel & Toepen | Lobby |
| :---: | :---: |
| <img src="../static/screenshots/game.png" alt="Speeltafel" width="380"> | <img src="../static/screenshots/lobby.png" alt="Lobby" width="380"> |

| Deelnemen aan spel | Punten tellen |
| :---: | :---: |
| <img src="../static/screenshots/joinen.png" alt="Joinen" width="380"> | <img src="../static/screenshots/points.png" alt="Puntenteller" width="380"> |
---

## Over het project

### Wat lost het op en voor wie is het?
Bij een avondje kaarten met vrienden loop je vaak tegen twee dingen aan: je hebt geen pen en papier bij de hand om de strafpunten bij te houden, of je wilt een potje Toepen spelen terwijl niet iedereen op dezelfde locatie zit.

Online Toepen biedt daarom twee oplossingen in een applicatie:
1. **Online Multiplayer (2–6 spelers):** Maakt een lobby aan met een unieke code, deel de code en speel real-time tegen elkaar zonder de pagina handmatig te hoeven verversen.
2. **Punten tellen (Offline scorebord):** Een snelle, sessie-gebaseerde puntenteller voor aan de keukentafel, inclusief automatische eliminatie bij 11 strafpunten en bijhouden van gewonnen potjes.

### Belangrijkste spelregels & functionaliteiten
* **Real-time multiplayer met WebSockets:** Acties zoals joinen, kaart spelen, slagen winnen en toepen worden direct gesynchroniseerd naar alle spelers in dezelfde kamer via Flask-SocketIO.
* **Vuile was:** Bij 2 tot en met 5 spelers kunnen spelers aan het begin van een ronde *vuile was* claimen (3 plaatjes + een 7, of 4 plaatjes). Medespelers kunnen kiezen om te **vertrouwen** of te **controleren** met als mogelijk gevolg strafpunten en open kaarten bij een valse claim.
* **Toepen & Overtoepen:** Spelers kunnen tijdens hun beurt de inzet verhogen (*toepen*). Medespelers kiezen om **mee te gaan** of te **passen** tegen het huidige aantal strafpunten, en deelnemende spelers kunnen later **overtoepen**.
* **Slagregels & Boer-regel:** Verplicht kleur bekennen (`lead_suit`), automatische slagafhandeling met 2 seconden zichtbaarheid van de laatste kaart, en extra strafpunten wanneer de vierde slag met een Boer wordt gewonnen.

---

## Installatie & lokaal draaien

### Vereisten
* Python 3.10 of hoger
* `pip` (Python package manager)

### Stappenplan
1. **Clone de repository:**
   ```bash
   git clone <jouw-repository-url>
   cd <jouw-projectmap>
   ```

2. **Maak een virtuele omgeving aan en activeer deze:**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate
   ```

3. **Installeer de benodigde packages:**
   ```bash
   pip install flask flask-sqlalchemy flask-socketio
   ```
   *(Of via `pip install -r requirements.txt` als je die hebt toegevoegd.)*

4. **Start de applicatie:**
   ```bash
   python -m flask --debug run
   ```

5. **Open de applicatie in je browser:**
   Ga naar `http://127.0.0.1:5000`. De SQLite-database (`taupen.db`) wordt automatisch aangemaakt bij de eerste keer opstarten.---





## Structuur van het project

```text
online-toepen/
├── app.py                  # Startpunt: maakt Flask + SocketIO aan, draait DB-migraties en bevat alle URL-routes
├── config.py               # Centrale spelconstanten en Flask-/database-instellingen
├── extensions.py           # Gedeelde extensie-instanties (SocketIO) om circulaire imports te voorkomen
├── helpers.py              # Foutafhandeling (error.html), speler-authenticatie via token, redirects en kaart-filter
├── game_logic.py           # Zuivere spelregels (beurtvolgorde, strafpunten, vuile was, slagen en rondes)
├── scoreboard_handlers.py  # Route-logica voor de handmatige puntenteller (sessie-gebaseerd)
├── lobby_handlers.py       # Route-logica voor kamer aanmaken, joinen en spel starten
├── game_handlers.py        # Route-logica voor het actieve online spel (spelen, vuile was, toepen)
├── models.py               # SQLAlchemy databasemodellen (Game en Player)
├── cards.py                # Kaart- en decklogica (Deck, Card, schudden, delen en kaartwaarden)
├── static/
│   ├── cards/              # Kaartafbeeldingen (bijv. TH@3x.png)
│   ├── socket.js           # Client-side Socket.IO-luisteraars voor live updates
│   └── style.css           # Vormgeving van de interface
└── templates/
    ├── index.html          # Startpagina met keuzemenu
    ├── count_points.html   # Speler-invoer voor handmatig punten tellen
    ├── points.html         # Handmatig scorebord
    ├── create_game.html    # Formulier om een nieuw online potje te starten
    ├── join_game.html      # Formulier om met een 4-tekenscode deel te nemen
    ├── lobby.html          # Wachtkamer voor spelers voor de start
    ├── game.html           # Actieve speeltafel
    └── error.html          # Foutpagina met HTTP-statuscode en duidelijke oorzaak
```
Waarom deze opsplitsing?


1. **Overzichtelijke routes (`app.py`)**: `app.py` fungeert als een inhoudsopgave waarin alle URL-routes op een plek staan, zonder honderden regels spellogica ertussen.
2. **Herbruikbare en testbare spelregels (`game_logic.py`)**: spelregels zoals slagwinnaar bepalen, punten tellen en *vuile was* controleren staan los van HTTP-requests en templates.
3. **Geen circulaire imports (`extensions.py` & `config.py`)**: constante waarden en de `socketio`-instantie staan los, zodat handlers en spellogica ze veilig kunnen importeren.
4. **Duidelijke foutafhandeling (`helpers.py`)**: elke ongeldige actie of ontbrekende resource stuurt direct naar `error.html` met een specifieke reden.

Zie voor uitgebreide uitleg [`functie_uitleg.md`](functie_uitleg.md)

---


## Gebruikte technologieën, data & dependencies

* **Backend:** [Flask](https://flask.palletsprojects.com/) (routing, Jinja2-templates, sessies en flash-berichten)
* **Real-time communicatie:** [Flask-SocketIO](https://flask-socketio.readthedocs.io/) (WebSocket rooms voor live updates per `game_code`)
* **Database & ORM:** [Flask-SQLAlchemy](https://flask-sqlalchemy.palletsprojects.com/) met SQLite (`taupen.db`) voor het opslaan van actieve spellen (`Game`) en spelers (`Player`)
* **Kaartafbeeldingen:** Vector/PNG-kaartset in `static/cards/` (`<waarde><kleur>@3x.png`), gekoppeld via een custom Jinja2-filter (`card_image`)
