# Standard library imports for secure tokens, string constants, and random shuffling/choices
import secrets
import string
import random

# Flask web framework imports for routing, templates, requests, sessions, and redirects
from flask import Flask, render_template, request
from flask import session, redirect, url_for, flash

# Flask-SocketIO imports for real-time multiplayer updates using WebSocket rooms
from flask_socketio import SocketIO, join_room

# SQLAlchemy utilities for inspecting database columns and running raw SQL migrations
from sqlalchemy import inspect, text

# Local project modules: database models (Game, Player) and card/deck logic
from models import db, Game, Player
from cards import Deck, Card


# ---------------------------------------------------------------------
# Constants and Application Configuration
# ---------------------------------------------------------------------

ELIMINATION_POINTS = 11
HAND_SIZE = 4
MAX_TRICKS = 4
MIN_PLAYERS = 2
MAX_PLAYERS = 6
MAX_DIRTY_WASH_PLAYERS = 5

app = Flask(__name__)
app.secret_key = "secrectkey"  # Used to sign Flask session cookies (e.g., flash messages & manual scoreboard)
socketio = SocketIO(app)       # Wraps the Flask app to support real-time Socket.IO events

# Configure SQLite database and disable unnecessary modification tracking overhead
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///taupen.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db.init_app(app)


# ---------------------------------------------------------------------
# Error Handling Helper
# ---------------------------------------------------------------------

def raise_error(status_code: int, message: str):
    """Renders error.html directly with the HTTP status code and error message."""
    return render_template("error.html", code=status_code, message=message), status_code


# ---------------------------------------------------------------------
# Jinja2 Template Filters
# ---------------------------------------------------------------------

@app.template_filter("card_image")
def card_image(card):
    """
    Converts a card dictionary (e.g., {'value': '10', 'suit': 'Hearts'})
    into its corresponding image filename (e.g., 'TH@3x.png').
    """
    value = str(card["value"]).upper()
    suit = str(card["suit"]).upper()

    # Map full card names or '10' to single-character image codes
    value_names = {
        "10": "T", "ACE": "A", "JACK": "J",
        "QUEEN": "Q", "KING": "K"
    }
    # Map full suit names or symbols to single-letter suit codes
    suit_names = {
        "SPADES": "S", "SPADE": "S", "CLUBS": "C", "CLUB": "C",
        "HEARTS": "H", "HEART": "H", "DIAMONDS": "D", "DIAMOND": "D",
        "♠": "S", "♣": "C", "♥": "H", "♦": "D"
    }
    return f"{value_names.get(value, value)}{suit_names.get(suit, suit)}@3x.png"


# ---------------------------------------------------------------------
# Database Initialization & Lightweight Schema Migration
# ---------------------------------------------------------------------

with app.app_context():
    # Create all database tables defined in models.py if they do not exist yet
    db.create_all()

    # Inspect existing columns in the 'game' table to safely add newer JSON columns
    game_columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("game")
    }

    if "dirty_wash_votes" not in game_columns:
        db.session.execute(
            text("ALTER TABLE game ADD COLUMN dirty_wash_votes JSON")
        )

    if "dirty_wash_done_ids" not in game_columns:
        db.session.execute(
            text("ALTER TABLE game ADD COLUMN dirty_wash_done_ids JSON")
        )

    db.session.commit()


# ---------------------------------------------------------------------
# Shared Helper Functions
# ---------------------------------------------------------------------

def get_player_for_game(game_code, access_token):
    """
    Authenticates a player using the game_code and their unique access_token.
    Returns (game, player, None) if valid, or (None, None, error_response) on failure.
    """
    game = Game.query.filter_by(game_code=game_code).first()
    if game is None:
        return None, None, raise_error(404, f"Game '{game_code}' was not found.")

    player = Player.query.filter_by(
        game_id=game.id, access_token=access_token
    ).first()
    if player is None:
        return None, None, raise_error(403, "Invalid or missing access token for this game.")

    return game, player, None


def game_redirect(game_code, access_token):
    """Redirects back to the active game table view for the given player token."""
    return redirect(url_for("game", game_code=game_code, access_token=access_token))


def active_players(game):
    """Returns all players in the match who have not been eliminated."""
    return [p for p in game.players if not p.is_eliminated]


def round_players(game):
    """Returns active players who have not folded ('passed') during the current round."""
    folded = set(game.round_folded_ids or [])
    return [
        p for p in game.players
        if not p.is_eliminated and p.id not in folded
    ]


def next_player_after(game, player_id, candidates):
    """
    Finds the next eligible player in seating order after `player_id`
    from `candidates`, wrapping around the table circularly.
    """
    if not candidates:
        return None
    all_players = list(game.players)
    start = next(
        (i for i, p in enumerate(all_players) if p.id == player_id),
        -1
    )
    candidate_ids = {p.id for p in candidates}
    for step in range(1, len(all_players) + 1):
        candidate = all_players[(start + step) % len(all_players)]
        if candidate.id in candidate_ids:
            return candidate
    return None


def next_toep_responder(game):
    """
    Determines the next player in turn order who needs to respond ('go' or 'pass')
    to the most recent Toep / Overtoep raise. Returns None once everyone has responded.
    """
    candidates = round_players(game)
    responses = game.toep_responses or {}
    raiser_id = game.toep_last_player_id
    if not candidates or raiser_id is None:
        return None

    all_players = list(game.players)
    start = next(
        (i for i, p in enumerate(all_players) if p.id == raiser_id),
        -1
    )
    candidate_ids = {p.id for p in candidates}

    for step in range(1, len(all_players) + 1):
        candidate = all_players[(start + step) % len(all_players)]
        if (
            candidate.id in candidate_ids
            and str(candidate.id) not in responses
        ):
            return candidate
    return None


def award_points(player, points):
    """Adds penalty points to a player and eliminates them at 11 or more points."""
    player.penalty_points += points
    if player.penalty_points >= ELIMINATION_POINTS:
        player.is_eliminated = True


def reset_toep_state(game):
    """Resets all Toep-betting and round-folding fields for a fresh round."""
    game.toep_level = 0
    game.toep_last_player_id = None
    game.toep_responder_id = None
    game.toep_responses = {}
    game.toep_joined_ids = []
    game.round_folded_ids = []


def dirty_wash_is_valid(cards):
    """
    Checks whether a hand qualifies as a valid 'vuile was' (dirty wash):
    either 3 picture cards (J, Q, K) + a 7, or all 4 picture cards.
    """
    values = [card["value"] for card in (cards or [])]
    picture_cards = sum(value in ("J", "Q", "K") for value in values)
    has_seven = "7" in values
    return (picture_cards >= 3 and has_seven) or picture_cards == HAND_SIZE


def _exchange_claimant_hand(game, claimant, done_ids):
    """
    Returns the claimant's current hand to the draw pile, shuffles, and deals
    4 replacement cards if enough cards are left. Returns True on success.
    """
    pile = list(game.draw_pile or [])
    pile.extend(claimant.cards or [])
    random.shuffle(pile)

    if len(pile) < HAND_SIZE:
        return False

    claimant.cards = [pile.pop() for _ in range(HAND_SIZE)]
    game.draw_pile = pile
    claimant.dirty_wash_exposed = False

    # New cards mean the claimant can make a new choice.
    if claimant.id in done_ids:
        done_ids.remove(claimant.id)

    game.dirty_wash_done_ids = done_ids
    return True


def resolve_dirty_wash_claim(game, claimant):
    """Resolve a claim after every other active player has voted."""
    votes = dict(game.dirty_wash_votes or {})
    done_ids = list(game.dirty_wash_done_ids or [])

    checkers = [
        player for player in active_players(game)
        if player.id != claimant.id
        and votes.get(str(player.id)) == "check"
    ]

    # Nobody checked: claimant gets four new cards.
    if not checkers:
        if _exchange_claimant_hand(game, claimant, done_ids):
            message = (
                f"Nobody checked {claimant.name}'s vuile-was claim. "
                f"{claimant.name} receives four new cards and can choose again."
            )
        else:
            message = "There are not enough cards left to exchange this hand."

    # At least one player checked: evaluate the claim.
    elif dirty_wash_is_valid(claimant.cards):
        for checker in checkers:
            award_points(checker, 1)

        if _exchange_claimant_hand(game, claimant, done_ids):
            message = (
                f"{claimant.name}'s vuile-was claim was valid. "
                f"{len(checkers)} checker(s) receive 1 penalty point. "
                f"{claimant.name} receives four new cards and can choose again."
            )
        else:
            message = "There are not enough cards left to exchange this hand."

    else:
        award_points(claimant, 1)
        claimant.dirty_wash_exposed = True

        # The claimant keeps the same cards, so remains locked.
        message = (
            f"{claimant.name}'s vuile-was claim was false. "
            "The claimant receives 1 penalty point and must keep the cards face up."
        )

    game.dirty_wash_claimant_id = None
    game.dirty_wash_votes = {}

    return message


def all_dirty_wash_choices_made(game):
    """Returns True when every active player has finalized their 'vuile was' choice."""
    active = active_players(game)
    done_ids = set(game.dirty_wash_done_ids or [])

    return bool(active) and all(
        player.id in done_ids for player in active
    )


def make_new_deal(players):
    """
    Shuffles a fresh deck, deals 4 cards to each player, resets exposed flags,
    and returns the remaining cards as the draw pile.
    """
    deck = Deck()
    deck.shuffle()
    hands = deck.deal_cards(len(players))
    for player, hand in zip(players, hands):
        player.cards = [card.to_dict() for card in hand]
        player.dirty_wash_exposed = False
    return [card.to_dict() for card in deck.deck]


def get_trick_winner(game, table_cards):
    """
    Returns (winning_card, trick_winner) for a completed trick by comparing
    only cards that followed the lead suit.
    """
    cards_of_lead_suit = [
        c for c in table_cards if c["suit"] == game.lead_suit
    ]
    winning_card = max(
        cards_of_lead_suit,
        key=lambda c: Card.from_dict(c).get_value()
    )
    trick_winner = db.session.get(Player, winning_card["player_id"])
    return winning_card, trick_winner


def finish_round(game, round_winner, final_card=None):
    """
    Awards penalty points at the end of a round, checks for match completion,
    or rotates the dealer and starts the next round.
    """
    # A folded player has already received the penalty for passing.
    # Remaining players who lose receive 1 normally, or stake + 1 after a Toep.
    remaining_in_round = round_players(game)
    base_penalty = (game.toep_level + 1) if game.toep_level else 1

    for player in remaining_in_round:
        if player.id != round_winner.id:
            award_points(player, base_penalty)

    # Optional rule: winning the fourth trick with a Jack gives every
    # player who is still in the match one additional penalty point.
    if final_card and final_card["value"] == "J":
        for player in game.players:
            if not player.is_eliminated:
                award_points(player, 1)

    survivors = active_players(game)
    if len(survivors) <= 1:
        game.status = "finished"
        game.winner_id = survivors[0].id if survivors else round_winner.id
        game.round_phase = "finished"
        db.session.commit()
        socketio.emit("game_updated", to=game.game_code)
        return

    old_dealer = next(
        (p for p in game.players if p.id == game.dealer_id),
        None
    )
    next_dealer = next_player_after(game, old_dealer.id, survivors) if old_dealer else survivors[0]
    first_player = next_player_after(game, next_dealer.id, survivors)

    draw_pile = make_new_deal(survivors)
    game.draw_pile = draw_pile
    game.dealer_id = next_dealer.id
    game.current_player_id = first_player.id if first_player else next_dealer.id
    game.round_number += 1
    game.trick_number = 1
    game.lead_suit = None
    game.table_cards = []
    game.round_phase = "dirty_wash" if len(survivors) <= MAX_DIRTY_WASH_PLAYERS else "playing"
    game.dirty_wash_claimant_id = None
    game.dirty_wash_votes = {}
    game.dirty_wash_done_ids = []
    reset_toep_state(game)

    db.session.commit()
    socketio.emit("game_updated", to=game.game_code)


# ---------------------------------------------------------------------
# Homepage and separate manual score counter
# ---------------------------------------------------------------------

@app.route("/")
def index():
    """Renders the main landing page."""
    return render_template("index.html")


@app.route("/count-points", methods=["GET", "POST"])
def count_points():
    """Setup page for the manual score counter stored in the browser session."""
    if request.method == "POST":
        players = request.form.getlist("players")
        if request.form.get("action") == "add":
            players.append("")
        else:
            players = [name.strip() for name in players if name.strip()]
            if len(players) < MIN_PLAYERS:
                return render_template(
                    "count_points.html",
                    players=request.form.getlist("players"),
                    error=f"You need at least {MIN_PLAYERS} players."
                )
            if len(players) != len(set(name.lower() for name in players)):
                return render_template(
                    "count_points.html", players=players,
                    error="Every player needs a different name."
                )
            session["players"] = [
                {"name": name, "score": 0} for name in players
            ]
            session["match_scores"] = [0] * len(players)
            return redirect(url_for("points"))
    else:
        players = ["", ""]
    return render_template("count_points.html", players=players, error=None)


@app.route("/points")
def points():
    """Displays the session-based manual scoreboard."""
    players = session.get("players", [])
    return render_template(
        "points.html",
        players=players,
        match_scores=session.get("match_scores", [0] * len(players)),
        loser=session.get("loser"),
        winners=session.get("winners")
    )


@app.route("/points/change/<int:player_id>/<string:change>", methods=["POST"])
def change_points(player_id, change):
    """Adds or subtracts 1 point on the manual scoreboard and checks for elimination."""
    players = session.get("players", [])
    if session.get("loser"):
        return redirect(url_for("points"))

    if 0 <= player_id < len(players):
        if change == "add":
            players[player_id]["score"] += 1
        elif change == "subtract" and players[player_id]["score"] > 0:
            players[player_id]["score"] -= 1

        if players[player_id]["score"] == ELIMINATION_POINTS:
            session["loser"] = players[player_id]["name"]
            session["winners"] = [
                p["name"] for i, p in enumerate(players) if i != player_id
            ]
            match_scores = session.get("match_scores", [0] * len(players))
            for i in range(len(players)):
                if i != player_id:
                    match_scores[i] += 1
            session["match_scores"] = match_scores

        session["players"] = players
    return redirect(url_for("points"))


@app.route("/restart-game", methods=["POST"])
def restart_game():
    """Resets current round scores to 0 while keeping match wins."""
    players = session.get("players", [])
    for player in players:
        player["score"] = 0
    session["players"] = players
    session.pop("loser", None)
    session.pop("winners", None)
    return redirect(url_for("points"))


@app.route("/new-game", methods=["POST"])
def new_game():
    """Clears the manual scoreboard session and returns to player setup."""
    session.clear()
    return redirect(url_for("count_points"))


# ---------------------------------------------------------------------
# Lobby. Multiplayer identity uses a unique token per player, not the
# browser session, so multiple tabs in one browser can test separately.
# ---------------------------------------------------------------------

@app.route("/create-game", methods=["GET", "POST"])
def create_game():
    """Creates a new game room with a unique 4-character code and host player."""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            return render_template(
                "create_game.html", error="Please enter your name."
            )

        characters = string.ascii_uppercase + string.digits
        game_code = "".join(secrets.choice(characters) for _ in range(4))
        while Game.query.filter_by(game_code=game_code).first():
            game_code = "".join(secrets.choice(characters) for _ in range(4))

        game = Game(game_code=game_code)
        host = Player(name=name, is_host=True)
        game.players.append(host)
        db.session.add(game)
        db.session.commit()

        return redirect(url_for(
            "lobby", game_code=game_code, access_token=host.access_token
        ))
    return render_template("create_game.html")


@app.route("/lobby/<game_code>/<access_token>")
def lobby(game_code, access_token):
    """Renders the lobby waiting room for an authenticated player."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err
    return render_template("lobby.html", game=game, player=player)


@app.route("/join-game", methods=["GET", "POST"])
def join_game():
    """Adds a new player to an existing lobby if room rules allow."""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        game_code = request.form.get("game_code", "").strip().upper()

        if not name:
            return render_template("join_game.html", error="Please enter your name.")
        if len(game_code) != 4:
            return render_template(
                "join_game.html",
                error="The game code must contain 4 characters."
            )

        game = Game.query.filter_by(game_code=game_code).first()
        if game is None:
            return render_template(
                "join_game.html", error="Game not found. Please check the code."
            )
        if game.status != "waiting":
            return render_template(
                "join_game.html", error="This game has already started."
            )
        if len(game.players) >= MAX_PLAYERS:
            return render_template(
                "join_game.html",
                error=f"This game is full. Maximum {MAX_PLAYERS} players allowed."
            )
        if any(p.name.lower() == name.lower() for p in game.players):
            return render_template(
                "join_game.html", error="That name is already being used."
            )

        player = Player(name=name, is_host=False)
        game.players.append(player)
        db.session.commit()

        socketio.emit(
            "players_updated",
            {
                "players": [
                    {"id": p.id, "name": p.name, "is_host": p.is_host}
                    for p in game.players
                ],
                "player_count": len(game.players),
                "host_id": next((p.id for p in game.players if p.is_host), None)
            },
            to=game_code
        )
        return redirect(url_for(
            "lobby", game_code=game_code, access_token=player.access_token
        ))
    return render_template("join_game.html")


@app.route("/start-game/<game_code>/<access_token>", methods=["POST"])
def start_game(game_code, access_token):
    """Starts the match (host only), chooses a dealer, and deals round 1."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    if not player.is_host:
        return raise_error(403, "Only the host can start the game.")
    if game.status != "waiting":
        return game_redirect(game_code, access_token)

    players = active_players(game)
    if not MIN_PLAYERS <= len(players) <= MAX_PLAYERS:
        flash(f"A game needs between {MIN_PLAYERS} and {MAX_PLAYERS} players.", "warning")
        return redirect(url_for(
            "lobby", game_code=game_code, access_token=access_token
        ))

    dealer = random.choice(players)
    first_player = next_player_after(game, dealer.id, players)
    draw_pile = make_new_deal(players)

    game.dealer_id = dealer.id
    game.current_player_id = first_player.id if first_player else dealer.id
    game.round_number = 1
    game.trick_number = 1
    game.lead_suit = None
    game.table_cards = []
    game.draw_pile = draw_pile
    game.status = "playing"
    game.round_phase = "dirty_wash" if len(players) <= MAX_DIRTY_WASH_PLAYERS else "playing"
    game.dirty_wash_claimant_id = None
    game.dirty_wash_votes = {}
    game.dirty_wash_done_ids = []
    reset_toep_state(game)

    db.session.commit()
    socketio.emit("game_started", to=game_code)
    return game_redirect(game_code, access_token)


# ---------------------------------------------------------------------
# Game page and vuile-was actions
# ---------------------------------------------------------------------

@app.route("/game/<game_code>/<access_token>")
def game(game_code, access_token):
    """Renders the active game view and determines allowed UI actions for `player`."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    winner = db.session.get(Player, game.winner_id) if game.winner_id else None

    folded_ids = game.round_folded_ids or []
    can_play = (
        game.status == "playing"
        and game.round_phase == "playing"
        and game.current_player_id == player.id
        and player.id not in folded_ids
        and not player.is_eliminated
        and game.toep_responder_id is None
    )
    active_count = len(active_players(game))

    dirty_wash_votes = game.dirty_wash_votes or {}
    dirty_wash_done_ids = game.dirty_wash_done_ids or []
    my_dirty_wash_vote = dirty_wash_votes.get(str(player.id))

    can_dirty_wash = (
        game.round_phase == "dirty_wash"
        and active_count <= MAX_DIRTY_WASH_PLAYERS
        and not player.is_eliminated
        and game.dirty_wash_claimant_id is None
        and player.id not in dirty_wash_done_ids
    )

    can_claim_dirty_wash = can_dirty_wash and not player.dirty_wash_exposed
    can_vote_dirty_wash = (
        game.round_phase == "dirty_wash"
        and game.dirty_wash_claimant_id is not None
        and game.dirty_wash_claimant_id != player.id
        and not player.is_eliminated
        and str(player.id) not in dirty_wash_votes
    )
    claim_player = (
        db.session.get(Player, game.dirty_wash_claimant_id)
        if game.dirty_wash_claimant_id else None
    )
    is_toep_responder = game.toep_responder_id == player.id
    joined_ids = game.toep_joined_ids or []
    can_overtoep = (
        game.toep_level > 0
        and player.id in joined_ids
        and player.id != game.toep_last_player_id
        and player.id not in folded_ids
        and not player.is_eliminated
        and (
            game.toep_responder_id is None
            or is_toep_responder
        )
    )
    can_toep = (
        game.status == "playing"
        and game.round_phase == "playing"
        and game.current_player_id == player.id
        and game.toep_level == 0
        and game.toep_responder_id is None
        and len(game.table_cards or []) < len(round_players(game))
        and player.id not in folded_ids
        and not player.is_eliminated
    )
    toep_player = (
        db.session.get(Player, game.toep_last_player_id)
        if game.toep_last_player_id else None
    )

    return render_template(
        "game.html",
        game=game,
        player=player,
        cards=player.cards or [],
        winner=winner,
        is_my_turn=can_play,
        can_play=can_play,
        can_toep=can_toep,
        can_overtoep=can_overtoep,
        is_toep_responder=is_toep_responder,
        can_dirty_wash=can_dirty_wash,
        can_claim_dirty_wash=can_claim_dirty_wash,
        can_vote_dirty_wash=can_vote_dirty_wash,
        my_dirty_wash_vote=my_dirty_wash_vote,
        dirty_wash_votes=dirty_wash_votes,
        claim_player=claim_player,
        toep_player=toep_player,
        is_host=player.is_host,
        access_token=access_token
    )


@app.route("/dirty-wash/<game_code>/<access_token>/<action>", methods=["POST"])
def dirty_wash_action(game_code, access_token, action):
    """Handles 'claim', 'check', 'trust', and 'geen' actions during 'dirty_wash'."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    if game.status != "playing" or game.round_phase != "dirty_wash":
        return game_redirect(game_code, access_token)

    active = active_players(game)
    if len(active) > MAX_DIRTY_WASH_PLAYERS:
        game.round_phase = "playing"
        db.session.commit()
        socketio.emit("game_updated", to=game_code)
        return game_redirect(game_code, access_token)

    if player not in active:
        return raise_error(403, "Eliminated players cannot perform vuile-was actions.")

    claimant = (
        db.session.get(Player, game.dirty_wash_claimant_id)
        if game.dirty_wash_claimant_id else None
    )
    votes = dict(game.dirty_wash_votes or {})
    done_ids = list(game.dirty_wash_done_ids or [])

    if action == "claim":
        if claimant is not None:
            return raise_error(403, "Another player already has an active vuile-was claim.")
        if player.dirty_wash_exposed:
            return raise_error(403, "You cannot claim vuile was with exposed cards.")
        if player.id in done_ids:
            return raise_error(403, "You have already made your vuile-was choice this round.")

        game.dirty_wash_claimant_id = player.id

        # The claimant has now used their choice for these cards.
        done_ids.append(player.id)
        game.dirty_wash_done_ids = done_ids

        # These votes are only for checking this particular claim.
        game.dirty_wash_votes = {}

        flash(
            f"{player.name} claims vuile was. "
            "The other players must choose whether to check it."
        )

    elif action in ("check", "trust"):
        if claimant is None:
            return raise_error(403, "There is no active vuile-was claim to vote on.")
        if claimant.id == player.id:
            return raise_error(403, "You cannot vote on your own vuile-was claim.")
        if str(player.id) in votes:
            return raise_error(403, "You have already voted on this vuile-was claim.")

        votes[str(player.id)] = action
        game.dirty_wash_votes = votes

        other_players = [p for p in active if p.id != claimant.id]
        if all(str(p.id) in votes for p in other_players):
            message = resolve_dirty_wash_claim(game, claimant)
            flash(message)

            # Switch to 'playing' if all active players have finalized their choices
            if all_dirty_wash_choices_made(game):
                game.round_phase = "playing"

    elif action == "geen":
        if claimant is not None:
            return raise_error(403, "Cannot choose 'geen vuile was' while a claim is being voted on.")
        if player.id in done_ids:
            return raise_error(403, "You have already made your vuile-was choice this round.")

        done_ids.append(player.id)
        game.dirty_wash_done_ids = done_ids

        votes[str(player.id)] = "geen"
        game.dirty_wash_votes = votes

        if all_dirty_wash_choices_made(game):
            game.round_phase = "playing"
            flash("Everyone chose Geen vuile was. The round begins!")

    else:
        return raise_error(404, f"Unknown vuile-was action '{action}'.")

    survivors = active_players(game)
    if len(survivors) <= 1:
        game.status = "finished"
        game.winner_id = survivors[0].id if survivors else None
        game.round_phase = "finished"

    db.session.commit()
    socketio.emit("game_updated", to=game_code)
    return game_redirect(game_code, access_token)


# ---------------------------------------------------------------------
# Toepen actions
# ---------------------------------------------------------------------

@app.route("/toep/<game_code>/<access_token>/<action>", methods=["POST"])
def toep_action(game_code, access_token, action):
    """Handles 'toep', 'go', 'pass', and 'overtoep' actions during 'playing'."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    if game.status != "playing" or game.round_phase != "playing":
        return raise_error(403, "Toep actions are only allowed during the playing phase.")
    if player.is_eliminated:
        return raise_error(403, "Eliminated players cannot perform toep actions.")
    if player.id in (game.round_folded_ids or []):
        return raise_error(403, "Folded players cannot perform toep actions.")

    if action == "toep":
        if game.toep_level != 0:
            return raise_error(403, "A toep is already active in this round.")
        if game.toep_responder_id is not None:
            return raise_error(403, "Cannot toep while waiting for toep responses.")
        if game.current_player_id != player.id:
            return raise_error(403, "Only the current turn player can initiate a toep.")
        if len(game.table_cards or []) >= len(round_players(game)):
            return raise_error(403, "Cannot toep after all cards for this trick have been played.")

        game.toep_level = 1
        game.toep_last_player_id = player.id
        game.toep_joined_ids = [player.id]
        game.toep_responses = {str(player.id): "toep"}
        game.toep_responder_id = None
        next_responder = next_toep_responder(game)
        game.toep_responder_id = next_responder.id if next_responder else None

    elif action in ("go", "pass", "overtoep"):
        if game.toep_level == 0:
            return raise_error(403, "There is no active toep to respond to or raise.")

        # A player may overtoep at any time after joining the current toep.
        if action == "overtoep":
            if player.id not in (game.toep_joined_ids or []):
                return raise_error(403, "Only players who joined the toep can overtoep.")
            if player.id == game.toep_last_player_id:
                return raise_error(403, "You cannot overtoep your own toep.")
            if game.toep_responder_id is not None and game.toep_responder_id != player.id:
                return raise_error(403, "It is another player's turn to respond to the toep.")
            if game.toep_responder_id is None and game.current_player_id != player.id:
                return raise_error(403, "Only the current turn player can overtoep right now.")

            game.toep_level += 1
            game.toep_last_player_id = player.id
            game.toep_responses = {str(player.id): "overtoep"}
            joined = list(game.toep_joined_ids or [])
            if player.id not in joined:
                joined.append(player.id)
            game.toep_joined_ids = joined
            next_responder = next_toep_responder(game)
            game.toep_responder_id = next_responder.id if next_responder else None

        else:
            if game.toep_responder_id != player.id:
                return raise_error(403, "It is not your turn to respond to the toep.")
            responses = dict(game.toep_responses or {})
            responses[str(player.id)] = action
            game.toep_responses = responses

            if action == "go":
                joined = list(game.toep_joined_ids or [])
                if player.id not in joined:
                    joined.append(player.id)
                game.toep_joined_ids = joined
            else:
                award_points(player, game.toep_level)
                folded = list(game.round_folded_ids or [])
                if player.id not in folded:
                    folded.append(player.id)
                game.round_folded_ids = folded

                remaining_after_pass = round_players(game)
                if (
                    game.current_player_id == player.id
                    and remaining_after_pass
                ):
                    next_card_player = next_player_after(
                        game, player.id, remaining_after_pass
                    )
                    if next_card_player:
                        game.current_player_id = next_card_player.id

            next_responder = next_toep_responder(game)
            game.toep_responder_id = next_responder.id if next_responder else None

    else:
        return raise_error(404, f"Unknown toep action '{action}'.")

    # If only one player remains in the round, that player wins immediately.
    remaining = round_players(game)
    if len(remaining) == 1 and game.toep_level > 0:
        game.toep_responder_id = None
        db.session.commit()
        finish_round(game, remaining[0])
        return game_redirect(game_code, access_token)

    db.session.commit()
    socketio.emit("game_updated", to=game_code)
    return game_redirect(game_code, access_token)


# ---------------------------------------------------------------------
# Playing cards and completing tricks
# ---------------------------------------------------------------------

@app.route("/play-card/<game_code>/<access_token>/<int:card_index>", methods=["POST"])
def play_card(game_code, access_token, card_index):
    """Plays a selected card onto the table if valid and resolves completed tricks."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    if game.status != "playing" or game.round_phase != "playing":
        return game_redirect(game_code, access_token)

    if game.toep_responder_id is not None:
        flash("Resolve the Toep first before playing a card.", "warning")
        return game_redirect(game_code, access_token)

    players_in_round = round_players(game)
    if game.current_player_id != player.id or player not in players_in_round:
        return raise_error(403, "It is not your turn to play a card.")

    if len(game.table_cards or []) >= len(players_in_round):
        return game_redirect(game_code, access_token)

    cards = list(player.cards or [])
    if not cards:
        return raise_error(404, "No cards given in player's hand.")
    if card_index < 0 or card_index >= len(cards):
        return raise_error(404, f"Card index {card_index} is out of range.")

    selected_card = cards[card_index]
    if game.lead_suit is not None:
        has_lead_suit = any(c["suit"] == game.lead_suit for c in cards)
        if has_lead_suit and selected_card["suit"] != game.lead_suit:
            flash("You must follow the suit led by the first player!", "warning")
            return game_redirect(game_code, access_token)

    if game.lead_suit is None:
        game.lead_suit = selected_card["suit"]

    table_cards = list(game.table_cards or [])
    table_cards.append({
        "player_id": player.id,
        "player_name": player.name,
        "suit": selected_card["suit"],
        "value": selected_card["value"]
    })
    game.table_cards = table_cards
    cards.pop(card_index)
    player.cards = cards

    if len(table_cards) < len(players_in_round):
        next_player = next_player_after(game, player.id, players_in_round)
        game.current_player_id = next_player.id
        db.session.commit()
        socketio.emit("game_updated", to=game_code)
    else:
        _, trick_winner = get_trick_winner(game, table_cards)
        db.session.commit()

        socketio.emit(
            "card_played",
            {"player_name": player.name, "image": card_image(selected_card)},
            to=game_code
        )
        socketio.emit("trick_won", {"player_name": trick_winner.name}, to=game_code)
        socketio.start_background_task(complete_trick_after_delay, game_code)

    return game_redirect(game_code, access_token)


def complete_trick_after_delay(game_code):
    """Waits 2 seconds after a trick finishes, then advances to the next trick or ends the round."""
    socketio.sleep(2)

    with app.app_context():
        game = Game.query.filter_by(game_code=game_code).first()
        if game is None or game.status != "playing" or game.round_phase != "playing":
            return

        players_in_round = round_players(game)
        table_cards = list(game.table_cards or [])
        if not players_in_round or len(table_cards) != len(players_in_round):
            return

        winning_card, trick_winner = get_trick_winner(game, table_cards)

        if game.trick_number < MAX_TRICKS:
            game.trick_number += 1
            game.current_player_id = trick_winner.id
            game.table_cards = []
            game.lead_suit = None
            db.session.commit()
            socketio.emit("game_updated", to=game_code)
        else:
            finish_round(game, trick_winner, winning_card)


# ---------------------------------------------------------------------
# Socket.IO
# ---------------------------------------------------------------------

@socketio.on("join_lobby")
def handle_join_lobby(data):
    """Verifies game_code and access_token before adding the client socket to the room."""
    game_code = data.get("game_code")
    access_token = data.get("access_token")
    if not game_code or not access_token:
        return
    player = Player.query.filter_by(access_token=access_token).first()
    if player is None or player.game.game_code != game_code:
        return
    join_room(game_code)


if __name__ == "__main__":
    socketio.run(app, debug=True)
