
import secrets
import string

from flask import Flask, render_template, request
from flask import abort, session, redirect, url_for

from models import db, Game, Player
from cards import Deck

from flask_socketio import SocketIO, join_room


app = Flask(__name__)

app.secret_key = "your-secret-key"

socketio = SocketIO(app)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///taupen.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

with app.app_context():
    db.create_all()


# the homepage
@app.route("/")
def index():
    return render_template("index.html")


# to create a new counting game and fill in the names for the game
@app.route("/count-points", methods=["GET", "POST"])
def count_points():

    if request.method == "POST":

        players = request.form.getlist("players")

        if request.form.get("action") == "add":
            players.append("")

        else:
            players = [player.strip() for player in players if player.strip()]

            if len(players) < 2:
                return render_template(
                    "count_points.html",
                    players=request.form.getlist("players"),
                    error="You need at least 2 players."
                )

            if len(players) != len(set(player.lower() for player in players)):
                return render_template(
                    "count_points.html",
                    players=players,
                    error="Every player needs a different name."
                )

            session["players"] = [
                {"name": player, "score": 0}
                for player in players
            ]

            session["match_scores"] = [0] * len(players)

            return redirect(url_for("points"))

    else:
        players = ["", ""]

    return render_template(
        "count_points.html",
        players=players,
        error=None
    )


## to get the start of the points tracker page
@app.route("/points")
def points():

    players = session.get("players", [])

    return render_template(
        "points.html",
        players=players,
        match_scores=session.get("match_scores", [0] * len(players)),
        loser=session.get("loser"),
        winners=session.get("winners")
    )


## to add and subtract points and set winner if point == 11
@app.route("/points/change/<int:player_id>/<string:change>", methods=["POST"])
def change_points(player_id, change):

    players = session.get("players", [])

    if session.get("loser"):
        return redirect(url_for("points"))

    if 0 <= player_id < len(players):

        if change == "add":
            players[player_id]["score"] += 1

        elif change == "subtract" and players[player_id]["score"] > 0:
            players[player_id]["score"] -= 1

        if players[player_id]["score"] == 11:

            session["loser"] = players[player_id]["name"]

            session["winners"] = [
                player["name"]
                for i, player in enumerate(players)
                if i != player_id
            ]

            match_scores = session.get("match_scores", [0] * len(players))

            for i in range(len(players)):
                if i != player_id:
                    match_scores[i] += 1

            session["match_scores"] = match_scores

        session["players"] = players

    return redirect(url_for("points"))


# to create new game with same players and remember winners
@app.route("/restart-game", methods=["POST"])
def restart_game():

    players = session.get("players", [])

    for player in players:
        player["score"] = 0

    session["players"] = players

    session.pop("loser", None)
    session.pop("winners", None)

    return redirect(url_for("points"))


## to create completely new game after win/lose
@app.route("/new-game", methods=["POST"])
def new_game():

    session.clear()

    return redirect(url_for("count_points"))


# for creating a new lobby redirects immediately to the lobby
@app.route("/create-game", methods=["GET", "POST"])
def create_game():

    if request.method == "POST":

        name = request.form.get("name", "").strip()

        if not name:
            return render_template("create_game.html", error="Please enter your name.")

        characters = string.ascii_uppercase + string.digits

        game_code = ""

        for i in range(4):
            game_code += secrets.choice(characters)

        while Game.query.filter_by(game_code=game_code).first() is not None:

            game_code = ""

            for i in range(4):
                game_code += secrets.choice(characters)

        game = Game(game_code=game_code)

        host = Player(name=name, is_host=True)

        game.players.append(host)

        db.session.add(game)
        db.session.commit()

        session["player_id"] = host.id

        return redirect(url_for("lobby", game_code=game_code))

    return render_template("create_game.html")


# the lobby renders lobby.html with game
@app.route("/lobby/<game_code>")
def lobby(game_code):

    game = Game.query.filter_by(game_code=game_code).first()

    if game is None:
        return "Game not found", 404

    return render_template(
        "lobby.html",
        game=game
    )


## joins the game with some checks
@app.route("/join-game", methods=["GET", "POST"])
def join_game():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        game_code = request.form.get("game_code", "").strip().upper()

        if not name:
            return render_template("join_game.html", error="Please enter your name.")

        if len(game_code) != 4:
            return render_template("join_game.html", error="The game code must contain 4 characters.")

        game = Game.query.filter_by(game_code=game_code).first()

        if game is None:
            return render_template("join_game.html", error="Game not found. Please check the code.")

        if game.status != "waiting":
            return render_template("join_game.html", error="This game has already started.")

        player = Player(name=name, is_host=False)

        game.players.append(player)

        db.session.commit()

        session["player_id"] = player.id

        socketio.emit(
            "players_updated",
            {
                "players": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "is_host": p.is_host
                    }
                    for p in game.players
                ],
                "player_count": len(game.players),
                "host_id": next(
                    (p.id for p in game.players if p.is_host),
                    None
                )
            },
            to=game_code
        )

        return redirect(url_for("lobby", game_code=game_code))

    return render_template("join_game.html")


# checks to start the game and adds a hand to each player
@app.route("/start-game/<game_code>", methods=["POST"])
def start_game(game_code):

    game = Game.query.filter_by(game_code=game_code).first_or_404()

    player_id = session.get("player_id")
    player = db.session.get(Player, player_id)

    if player is None or player.game_id != game.id:
        abort(403)

    if game.status != "waiting":
        return redirect(url_for("game", game_code=game_code))

    if len(game.players) < 2:
        return redirect(url_for("lobby", game_code=game_code))

    deck = Deck()
    deck.shuffle()

    hands = deck.deal_cards(len(game.players))

    for player, hand in zip(game.players, hands):
        player.cards = [card.to_dict() for card in hand]

    game.status = "playing"

    db.session.commit()

    socketio.emit(
        "game_started",
        to=game_code
    )

    return redirect(url_for("game", game_code=game_code))


## the game starts here
@app.route("/game/<game_code>")
def game(game_code):

    game = Game.query.filter_by(game_code=game_code).first_or_404()

    player_id = session.get("player_id")
    player = db.session.get(Player, player_id)

    # Check whether player belongs to this game
    if player is None or player.game_id != game.id:
        abort(403)

    # Check whether game has started
    if game.status != "playing":
        return redirect(url_for("lobby", game_code=game_code))

    # Get only this player's cards
    cards = player.cards or []

    return render_template(
        "game.html",
        game=game,
        player=player,
        cards=cards
    )


## for the interactive JavaScript
@socketio.on("join_lobby")
def handle_join_lobby(data):

    game_code = data.get("game_code")

    player_id = session.get("player_id")
    player = db.session.get(Player, player_id)

    if player is None or player.game.game_code != game_code:
        return

    join_room(game_code)


if __name__ == "__main__":
    socketio.run(app, debug=True)
