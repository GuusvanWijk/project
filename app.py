from flask import Flask
from flask_socketio import join_room
from sqlalchemy import inspect, text

import config
from extensions import socketio
from models import db, Player
from helpers import card_image
import scoreboard_handlers as sb
import lobby_handlers as lobby_h
import game_handlers as game_h


# maakt de Flask-app aan en laad instellingen vanuit config.py
app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["SQLALCHEMY_DATABASE_URI"] = config.SQLALCHEMY_DATABASE_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = config.SQLALCHEMY_TRACK_MODIFICATIONS

# koppel de SQLAlchemy database en Socket.IO de real-time updates aan de app
db.init_app(app)
socketio.init_app(app)

# registreert het Jinja2-filter zodat templates kaartbestandsnamen kunnen opbouwen
app.add_template_filter(card_image, "card_image")


# Database-aanmaak en lichte schemamigratie
with app.app_context():
    # Maak tabellen aan als ze nog niet bestaan
    db.create_all()

    # Controleer of nieuwere JSON-kolommen al bestaan in de 'game'-tabel en voeg ze toe indien nodig
    game_columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("game")
    }
    if "dirty_wash_votes" not in game_columns:
        db.session.execute(text("ALTER TABLE game ADD COLUMN dirty_wash_votes JSON"))
    if "dirty_wash_done_ids" not in game_columns:
        db.session.execute(text("ALTER TABLE game ADD COLUMN dirty_wash_done_ids JSON"))

    db.session.commit()


# Scoreboard-routes voor de handmatige puntenteller

@app.route("/")
def index():
    """Startpagina."""
    return sb.handle_index()


@app.route("/count-points", methods=["GET", "POST"])
def count_points():
    """Speler-setup voor de handmatige puntenteller."""
    return sb.handle_count_points()


@app.route("/points")
def points():
    """Overzichtsscherm van de handmatige puntenteller."""
    return sb.handle_points()


@app.route("/points/change/<int:player_id>/<string:change>", methods=["POST"])
def change_points(player_id, change):
    """Verhoogt of verlaagt het aantal strafpunten op het handmatige scorebord."""
    return sb.handle_change_points(player_id, change)


@app.route("/restart-game", methods=["POST"])
def restart_game():
    """Reset de huidige rondescores op het handmatige scorebord."""
    return sb.handle_restart_game()


@app.route("/new-game", methods=["POST"])
def new_game():
    """Wist de sessie en start een nieuwe opstelling voor de puntenteller."""
    return sb.handle_new_game()



# Lobby-routes (kamer aanmaken, joinen en starten)

@app.route("/create-game", methods=["GET", "POST"])
def create_game():
    """Maakt een nieuw online spel met een unieke code aan."""
    return lobby_h.handle_create_game()


@app.route("/lobby/<game_code>/<access_token>")
def lobby(game_code, access_token):
    """Wachtkamer voor een de toegelate speler."""
    return lobby_h.handle_lobby(game_code, access_token)


@app.route("/join-game", methods=["GET", "POST"])
def join_game():
    """Laat een speler aansluiten bij een wachtend spel."""
    return lobby_h.handle_join_game()


@app.route("/start-game/<game_code>/<access_token>", methods=["POST"])
def start_game(game_code, access_token):
    """Start het potje, alleen voor de host, en deelt ronde 1."""
    return lobby_h.handle_start_game(game_code, access_token)


# Spel-routes (speeltafel, vuile was, toepen en kaarten spelen)

@app.route("/game/<game_code>/<access_token>")
def game(game_code, access_token):
    """Actieve speeltafel voor een speler."""
    return game_h.handle_game(game_code, access_token)


@app.route("/dirty-wash/<game_code>/<access_token>/<action>", methods=["POST"])
def dirty_wash_action(game_code, access_token, action):
    """Verwerkt acties tijdens de vuile was opties."""
    return game_h.handle_dirty_wash_action(game_code, access_token, action)


@app.route("/toep/<game_code>/<access_token>/<action>", methods=["POST"])
def toep_action(game_code, access_token, action):
    """Verwerkt toep-, go-, pass- en overtoep-acties."""
    return game_h.handle_toep_action(game_code, access_token, action)


@app.route("/play-card/<game_code>/<access_token>/<int:card_index>", methods=["POST"])
def play_card(game_code, access_token, card_index):
    """Legt een gekozen kaart uit de hand van de speler op tafel."""
    return game_h.handle_play_card(game_code, access_token, card_index)



# Socket.IO real-time events

@socketio.on("join_lobby")
def handle_join_lobby(data):
    """
    Controleert game_code en access_token voordat een socket-client wordt
    toegevoegd aan de Socket.IO-kamer van het spel.
    """
    game_code = data.get("game_code")
    access_token = data.get("access_token")
    if not game_code or not access_token:
        return

    player = Player.query.filter_by(access_token=access_token).first()
    if player is None or player.game.game_code != game_code:
        return

    join_room(game_code)


if __name__ == "__main__":
    # Start de ontwikkelserver met Socket.IO-ondersteuning
    socketio.run(app, debug=True)
