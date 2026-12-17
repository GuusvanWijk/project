# Technische Documentatie & Architectuur — Online Toepen

Dit document geeft een compleet overzicht van de bestandsstructuur en wat elke module en functie precies doet.

---

## Uitleg per Python-bestand en functie

### `config.py`
Bevat alle vaste spelregels en configuratiewaarden zodat deze niet verspreid als losse getallen ("magic numbers") in de code staan:
* `ELIMINATION_POINTS = 11`: aantal strafpunten waarbij een speler afvalt.
* `HAND_SIZE = 4`: aantal kaarten per speler per ronde.
* `MAX_TRICKS = 4`: aantal slagen per ronde.
* `MIN_PLAYERS = 2` / `MAX_PLAYERS = 6`: minimale en maximale groepsgrootte.
* `MAX_DIRTY_WASH_PLAYERS = 5`: maximaal aantal actieve spelers waarbij de *vuile was*-regel geldt.
* `SECRET_KEY`, `SQLALCHEMY_DATABASE_URI`, `SQLALCHEMY_TRACK_MODIFICATIONS`: Flask- en SQLite-instellingen.

---

### `extensions.py`
* `socketio = SocketIO()`: maakt de gedeelde Flask-SocketIO-instantie aan. Door deze hier te definiëren en in `app.py` te koppelen via `socketio.init_app(app)`, kunnen `game_logic.py`, `lobby_handlers.py` en `game_handlers.py` live berichten versturen (`socketio.emit(...)`) zonder circulaire imports.

---

### `helpers.py`
Bevat ondersteunende functies die door meerdere handlers worden gebruikt:
* `raise_error(status_code, message)`: rendert `templates/error.html` met de HTTP-statuscode (`403` of `404`) en een menselijk leesbare uitleg waarom de actie is geweigerd of niet gevonden.
* `get_player_for_game(game_code, access_token)`: zoekt het spel op via `game_code` en controleert of `access_token` bij een speler in dat spel hoort. Geeft `(game, player, None)` terug bij succes, of `(None, None, error_response)` bij een `404` of `403`.
* `game_redirect(game_code, access_token)`: stuurt de gebruiker terug naar de actieve speeltafel (`/game/<game_code>/<access_token>`).
* `card_image(card)`: Jinja2-templatefilter dat een kaart-dictionary (bijv. `{'value': '10', 'suit': 'Hearts'}`) omzet naar de juiste bestandsnaam in `static/cards/` (bijv. `TH@3x.png`).

---

### `game_logic.py`
Bevat alle zuivere spelregels van Toepen:
* `active_players(game)`: geeft alle spelers in het potje terug die nog niet zijn geëlimineerd (`penalty_points < 11`).
* `round_players(game)`: geeft alle actieve spelers terug die in de huidige ronde nog niet hebben gepast (`round_folded_ids`).
* `next_player_after(game, player_id, candidates)`: loopt circulair langs de tafelvolgorde en vindt de eerstvolgende speler na `player_id` die in `candidates` zit.
* `next_toep_responder(game)`: bepaalt in beurtvolgorde wie als volgende moet reageren (`go` of `pass`) op de meest recente *toep* of *overtoep*. Geeft `None` terug zodra iedereen heeft gereageerd.
* `award_points(player, points)`: telt strafpunten op bij een speler en zet `is_eliminated = True` bij 11 of meer punten.
* `reset_toep_state(game)`: zet alle toep- en pasvelden van `Game` terug naar de beginstand voor een nieuwe ronde.
* `dirty_wash_is_valid(cards)`: controleert of een hand een geldige *vuile was* is (minimaal 3 plaatjes `J/Q/K` + een `7`, óf 4 plaatjes).
* `_exchange_claimant_hand(game, claimant, done_ids)`: stopt de huidige kaarten van de melder terug in de trekstapel, schudt deze en deelt 4 nieuwe kaarten als er genoeg kaarten over zijn.
* `resolve_dirty_wash_claim(game, claimant)`: handelt een *vuile was*-claim af zodra alle andere actieve spelers hebben gestemd (`check` of `trust`):
  * Niemand controleert: melder krijgt 4 nieuwe kaarten.
  * Wel gecontroleerd + geldig: controleerders krijgen elk 1 strafpunt en melder krijgt 4 nieuwe kaarten.
  * Wel gecontroleerd + vals: melder krijgt 1 strafpunt en moet met open kaarten (`dirty_wash_exposed = True`) verder spelen.
* `all_dirty_wash_choices_made(game)`: controleert of elke actieve speler zijn *vuile was*-keuze heeft afgerond.
* `make_new_deal(players)`: maakt een nieuw `Deck`, schudt, deelt 4 kaarten per speler, reset `dirty_wash_exposed` en geeft de resterende trekstapel terug.
* `get_trick_winner(game, table_cards)`: filtert de gespeelde kaarten op de gevraagde kleur (`lead_suit`) en bepaalt met `Card.get_value()` de hoogste kaart en de winnaar van de slag.
* `finish_round(game, round_winner, final_card=None)`: deelt strafpunten uit aan verliezers (`toep_level + 1`, of `1` zonder toep), past de optionele Boer-regel toe bij winst van de 4e slag met een `J`, controleert of er nog maar 1 speler over is (einde match), of draait de deler door en start de volgende ronde.

---

### `scoreboard_handlers.py`
Handelt de losse, offline/lokale puntenteller af via de Flask-`session` (zonder database):
* `handle_index()`: rendert de startpagina (`index.html`).
* `handle_count_points()`: verwerkt het aanmaken van de spelerslijst (extra veld toevoegen of namen valideren en opslaan in `session`).
* `handle_points()`: toont het handmatige scorebord (`points.html`) inclusief matchstanden en eventuele winnaars/verliezer.
* `handle_change_points(player_id, change)`: verhoogt (`add`) of verlaagt (`subtract`) de score van een speler met 1 punt en registreert eliminatie bij 11 punten.
* `handle_restart_game()`: zet alle huidige rondescores op `0` terwijl `match_scores` behouden blijven.
* `handle_new_game()`: wist de browsersessie en keert terug naar het invoerscherm.

---

### `lobby_handlers.py`
Handelt het aanmaken, betreden en starten van online multiplayer-kamers af:
* `handle_create_game()`: genereert een unieke 4-tekenscode, maakt een nieuw `Game`- en host-`Player`-record aan in SQLite en stuurt door naar de lobby.
* `handle_lobby(game_code, access_token)`: controleert de toegang via `get_player_for_game` en toont de wachtkamer (`lobby.html`).
* `handle_join_game()`: valideert naam, 4-tekenscode, wachtstatus, maximum aantal spelers en unieke naam, voegt de speler toe en stuurt een `players_updated`-event via Socket.IO.
* `handle_start_game(game_code, access_token)`: controleert of de aanvrager de host is en het spel tussen 2 en 6 spelers heeft, kiest willekeurig een deler, deelt ronde 1 en stuurt een `game_started`-event.

---

### `game_handlers.py`
Handelt alle acties aan de actieve online speeltafel af:
* `handle_game(game_code, access_token)`: berekent welke acties op dat moment geldig zijn voor de speler (`can_play`, `can_toep`, `can_overtoep`, `is_toep_responder`, `can_dirty_wash`, `can_claim_dirty_wash`, `can_vote_dirty_wash`) en rendert `game.html`.
* `handle_dirty_wash_action(game_code, access_token, action)`: verwerkt `claim`, `check`, `trust` en `geen` tijdens de `dirty_wash`-fase.
* `handle_toep_action(game_code, access_token, action)`: verwerkt `toep`, `go`, `pass` en `overtoep` tijdens de `playing`-fase, inclusief directe rondewinst als alle tegenstanders passen.
* `handle_play_card(game_code, access_token, card_index)`: controleert beurt en kleur bekennen (`lead_suit`), legt de kaart op tafel en start bij de laatste kaart van de slag een achtergrondtaak.
* `complete_trick_after_delay(app_instance, game_code)`: wacht 2 seconden zodat spelers de laatste kaart en slagwinnaar zien, en start daarna de volgende slag of roept na 4 slagen `finish_round` aan.

---

### `app.py`
* Initialiseert de `Flask`-app, `SQLAlchemy` (`db`), `SocketIO` en het `card_image`-filter.
* Voert bij het opstarten `db.create_all()` en een lichte kolommigratie uit voor `dirty_wash_votes` en `dirty_wash_done_ids`.
* Definieert alle `@app.route(...)`-endpoints overzichtelijk onder elkaar en delegeert de uitvoering naar `scoreboard_handlers`, `lobby_handlers` en `game_handlers`.
* Bevat `@socketio.on("join_lobby")` om socket-verbindingen na tokenvalidatie in de juiste spelkamer (`join_room(game_code)`) te plaatsen.