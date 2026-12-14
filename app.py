
import secrets
import string
import random

from flask import Flask, render_template, request
from flask import abort, session, redirect, url_for, flash

from models import db, Game, Player
from cards import Deck, Card

from flask_socketio import SocketIO, join_room


app = Flask(__name__)

app.secret_key = "your-secret-key"

socketio = SocketIO(app)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///taupen.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

# Convert a card's value and suit into its PNG filename
@app.template_filter("card_image")
def card_image(card):

    value = str(card["value"]).upper()
    suit = str(card["suit"]).upper()

    # Convert card values into the filename format
    value_names = {
        "10": "T",
        "ACE": "A",
        "JACK": "J",
        "QUEEN": "Q",
        "KING": "K"
    }

    # Convert suit names into the filename format
    suit_names = {
        "SPADES": "S",
        "SPADE": "S",
        "CLUBS": "C",
        "CLUB": "C",
        "HEARTS": "H",
        "HEART": "H",
        "DIAMONDS": "D",
        "DIAMOND": "D",
        "♠": "S",
        "♣": "C",
        "♥": "H",
        "♦": "D"
    }

    value = value_names.get(value, value)
    suit = suit_names.get(suit, suit)

    return f"{value}{suit}@3x.png"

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
            return render_template(
                "join_game.html",
                error="This game has already started."
            )

        # Maximum of 6 players, including the host
        if len(game.players) >= 6:
            return render_template(
                "join_game.html",
                error="This game is full. Maximum 6 players allowed."
            )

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
# also starts the game and deals the first round
@app.route("/start-game/<game_code>", methods=["POST"])
def start_game(game_code):

    game = Game.query.filter_by(game_code=game_code).first_or_404()

    player_id = session.get("player_id")
    player = db.session.get(Player, player_id)

    if player is None or player.game_id != game.id:
        abort(403)

    # Only the host can start the game
    if not player.is_host:
        abort(403)

    if game.status != "waiting":
        return redirect(url_for("game", game_code=game_code))

    active_players = [
        p for p in game.players
        if not p.is_eliminated
    ]

    if len(active_players) < 2:
        return redirect(url_for("lobby", game_code=game_code))

    # Randomly select the first dealer
    dealer = random.choice(active_players)

    # The player to the dealer's left starts
    dealer_index = active_players.index(dealer)
    first_player_index = (dealer_index + 1) % len(active_players)
    first_player = active_players[first_player_index]

    # Create and shuffle the deck
    deck = Deck()
    deck.shuffle()

    hands = deck.deal_cards(len(active_players))

    # Give each player four cards
    for current_player, hand in zip(active_players, hands):
        current_player.cards = [card.to_dict() for card in hand]

    # Save the initial game state
    game.dealer_id = dealer.id
    game.current_player_id = first_player.id
    game.round_number = 1
    game.trick_number = 1
    game.lead_suit = None
    game.table_cards = []
    game.toep_level = 0
    game.status = "playing"

    db.session.commit()

    socketio.emit("game_started", to=game_code)

    return redirect(url_for("game", game_code=game_code))


## the game starts here
@app.route("/game/<game_code>")
def game(game_code):

    game = Game.query.filter_by(game_code=game_code).first_or_404()

    player_id = session.get("player_id")
    player = db.session.get(Player, player_id)

    if player is None or player.game_id != game.id:
        abort(403)

    cards = player.cards or []

    winner = None
    if game.winner_id is not None:
        winner = db.session.get(Player, game.winner_id)

    return render_template(
        "game.html",
        game=game,
        player=player,
        cards=cards,
        winner=winner,
        is_my_turn=(game.current_player_id == player.id)
    )

## the game waits each tric/round so it is readable 
def complete_trick_after_delay(game_code):

    # Wait 3 seconds so everyone can read the notification
    socketio.sleep(2)

    with app.app_context():

        game = Game.query.filter_by(game_code=game_code).first()

        if game is None or game.status != "playing":
            return

        active_players = [
            p for p in game.players
            if not p.is_eliminated
        ]

        table_cards = list(game.table_cards or [])

        # Make sure everyone has played
        if len(table_cards) != len(active_players):
            return

        # Determine the winner of the trick
        cards_of_lead_suit = [
            card for card in table_cards
            if card["suit"] == game.lead_suit
        ]

        winning_card = max(
            cards_of_lead_suit,
            key=lambda card: Card.from_dict(card).get_value()
        )

        trick_winner = db.session.get(
            Player,
            winning_card["player_id"]
        )

        # If this wasn't the last trick of the round
        if game.trick_number < 4:

            game.trick_number += 1
            game.current_player_id = trick_winner.id
            game.table_cards = []
            game.lead_suit = None

        else:

            # End of round: everyone except the winner
            # receives one penalty point
            for p in active_players:

                if p.id != trick_winner.id:
                    p.penalty_points += 1

                if p.penalty_points >= 15:
                    p.is_eliminated = True

            # Find players still in the game
            active_players = [
                p for p in game.players
                if not p.is_eliminated
            ]

            # Check whether only one player remains
            if len(active_players) == 1:

                game.status = "finished"
                game.winner_id = active_players[0].id

            else:

                # Find the next dealer clockwise
                all_players = game.players
                old_dealer = db.session.get(
                    Player,
                    game.dealer_id
                )

                old_dealer_index = all_players.index(old_dealer)

                next_dealer = None

                for step in range(1, len(all_players) + 1):

                    candidate = all_players[
                        (old_dealer_index + step) % len(all_players)
                    ]

                    if not candidate.is_eliminated:
                        next_dealer = candidate
                        break

                # The player to the dealer's left starts
                dealer_index = active_players.index(next_dealer)

                first_player_index = (
                    dealer_index + 1
                ) % len(active_players)

                first_player = active_players[first_player_index]

                # Deal a new round
                deck = Deck()
                deck.shuffle()

                hands = deck.deal_cards(len(active_players))

                for p, hand in zip(active_players, hands):
                    p.cards = [card.to_dict() for card in hand]

                game.dealer_id = next_dealer.id
                game.current_player_id = first_player.id
                game.round_number += 1
                game.trick_number = 1
                game.lead_suit = None
                game.table_cards = []
                game.toep_level = 0

        db.session.commit()

        # Update everyone's screens
        socketio.emit("game_updated", to=game_code)


## this is the actual cardgame
@app.route("/play-card/<game_code>/<int:card_index>", methods=["POST"])
def play_card(game_code, card_index):

    game = Game.query.filter_by(game_code=game_code).first_or_404()

    player_id = session.get("player_id")
    player = db.session.get(Player, player_id)

    if player is None or player.game_id != game.id:
        abort(403)

    if game.status != "playing":
        return redirect(url_for("game", game_code=game_code))

    active_players = [
        p for p in game.players
        if not p.is_eliminated
    ]

    # Prevent another card from being played
    # while the trick winner notification is showing
    if len(game.table_cards or []) >= len(active_players):
        return redirect(url_for("game", game_code=game_code))

    if game.current_player_id != player.id:
        abort(403)

    cards = player.cards or []

    if card_index < 0 or card_index >= len(cards):
        abort(404)

    selected_card = cards[card_index]

    # Check whether the player must follow suit
    if game.lead_suit is not None:

        has_lead_suit = any(
            card["suit"] == game.lead_suit
            for card in cards
        )

        if has_lead_suit and selected_card["suit"] != game.lead_suit:
            flash(
                "Need to lay the same suit as the trick leader!",
                "warning"
            )
            return redirect(url_for("game", game_code=game_code))

    # Set lead suit with the first card
    if game.lead_suit is None:
        game.lead_suit = selected_card["suit"]

    # Add card to the table
    table_cards = list(game.table_cards or [])

    table_cards.append({
        "player_id": player.id,
        "player_name": player.name,
        "suit": selected_card["suit"],
        "value": selected_card["value"]
    })

    game.table_cards = table_cards

    # Remove played card from player's hand
    updated_cards = list(player.cards or [])
    updated_cards.pop(card_index)
    player.cards = updated_cards

    # Check whether everyone has played
    if len(table_cards) < len(active_players):

        # Move to next player clockwise
        current_index = active_players.index(player)
        next_index = (current_index + 1) % len(active_players)

        game.current_player_id = active_players[next_index].id

        db.session.commit()

        socketio.emit("game_updated", to=game_code)

    else:
        # Determine the trick winner
        cards_of_lead_suit = [
            card for card in table_cards
            if card["suit"] == game.lead_suit
        ]

        winning_card = max(
            cards_of_lead_suit,
            key=lambda card: Card.from_dict(card).get_value()
        )

        trick_winner = db.session.get(
            Player,
            winning_card["player_id"]
        )

        db.session.commit()

        # Show the final played card on everyone's screen
        socketio.emit(
            "card_played",
            {
                "player_name": player.name,
                "image": card_image(selected_card)
            },
            to=game_code
        )

        # Notify EVERY player who won the trick
        socketio.emit(
            "trick_won",
            {
                "player_name": trick_winner.name
            },
            to=game_code
        )

        # Start the 3-second delay in the background
        socketio.start_background_task(
            complete_trick_after_delay,
            game_code
        )

        # Show the notification to the player who played the last card
        flash(
            f"{trick_winner.name} won the trick!",
            "trick-winner"
        )

    return redirect(url_for("game", game_code=game_code))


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
