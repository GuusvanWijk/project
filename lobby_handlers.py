import random
import secrets
import string

from flask import render_template, request, redirect, url_for, flash
from config import MIN_PLAYERS, MAX_PLAYERS, MAX_DIRTY_WASH_PLAYERS
from extensions import socketio
from models import db, Game, Player
from helpers import raise_error, get_player_for_game, game_redirect
from game_logic import active_players, next_player_after, make_new_deal, reset_toep_state


def handle_create_game():
    """Maakt een nieuw spel aan met een unieke code van 4 tekens en maakt de maker host."""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            return render_template("create_game.html", error="Please enter your name.")

        # Genereer een unieke 4-letterige/cijferige spelcode die nog niet in de database staat
        characters = string.ascii_uppercase + string.digits
        game_code = "".join(secrets.choice(characters) for _ in range(4))
        while Game.query.filter_by(game_code=game_code).first():
            game_code = "".join(secrets.choice(characters) for _ in range(4))

        # Maak het spel en de host-speler aan en sla beide op in de database
        game = Game(game_code=game_code)
        host = Player(name=name, is_host=True)
        game.players.append(host)
        db.session.add(game)
        db.session.commit()

        return redirect(url_for(
            "lobby", game_code=game_code, access_token=host.access_token
        ))

    return render_template("create_game.html")


def handle_lobby(game_code, access_token):
    """Authenticeert de speler en toont de wachtkamer (lobby) voor het spel."""
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err
    return render_template("lobby.html", game=game, player=player)


def handle_join_game():
    """
    Laat een nieuwe speler aansluiten bij een bestaand spel mits de naam geldig is,
    het spel nog wacht op spelers en het maximum aantal spelers niet is bereikt.
    """
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        game_code = request.form.get("game_code", "").strip().upper()

        # Basisvalidatie van naam en lengte van de spelcode
        if not name:
            return render_template("join_game.html", error="Please enter your name.")
        if len(game_code) != 4:
            return render_template(
                "join_game.html",
                error="The game code must contain 4 characters."
            )

        # Controleer of het spel bestaat, nog niet gestart is en plek heeft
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

        # Voeg de speler toe aan het spel en meld de update via Socket.IO aan de kamer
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


def handle_start_game(game_code, access_token):
    """
    Start het spel (alleen toegestaan voor de host): kiest een deler, bepaalt wie
    als eerste uitkomt, deelt kaarten voor ronde 1 en zet de beginfase klaar.
    """
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    # Alleen de host mag het potje starten; als het al gestart is, stuur direct naar het spel
    if not player.is_host:
        return raise_error(403, "Only the host can start the game.")
    if game.status != "waiting":
        return game_redirect(game_code, access_token)

    # Controleer of het aantal spelers binnen de toegestane grenzen valt
    players = active_players(game)
    if not MIN_PLAYERS <= len(players) <= MAX_PLAYERS:
        flash(f"A game needs between {MIN_PLAYERS} and {MAX_PLAYERS} players.", "warning")
        return redirect(url_for(
            "lobby", game_code=game_code, access_token=access_token
        ))

    # Kies deler, eerste speler en deel kaarten uit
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