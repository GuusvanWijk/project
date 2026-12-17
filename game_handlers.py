from flask import render_template, flash, current_app
from config import MAX_TRICKS, MAX_DIRTY_WASH_PLAYERS
from extensions import socketio
from models import db, Game, Player
from helpers import raise_error, get_player_for_game, game_redirect, card_image
from game_logic import (
    active_players,
    round_players,
    next_player_after,
    next_toep_responder,
    award_points,
    resolve_dirty_wash_claim,
    all_dirty_wash_choices_made,
    get_trick_winner,
    finish_round,
)


def handle_game(game_code, access_token):
    """
    Bepaalt welke knoppen en acties op dit moment zijn toegestaan voor de speler
    en rendert het actieve speelscherm game.html.
    """
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    winner = db.session.get(Player, game.winner_id) if game.winner_id else None
    folded_ids = game.round_folded_ids or []
    active_count = len(active_players(game))

    # Mag deze speler nu een kaart spelen?
    can_play = (
        game.status == "playing"
        and game.round_phase == "playing"
        and game.current_player_id == player.id
        and player.id not in folded_ids
        and not player.is_eliminated
        and game.toep_responder_id is None
    )

    # Status voor de 'vuile was'-fase (claimen, controleren/vertrouwen of geen vuile was)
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

    # Status voor toepen, overtoepen en reageren op een toep
    is_toep_responder = game.toep_responder_id == player.id
    joined_ids = game.toep_joined_ids or []
    can_overtoep = (
        game.toep_level > 0
        and player.id in joined_ids
        and player.id != game.toep_last_player_id
        and player.id not in folded_ids
        and not player.is_eliminated
        and (game.toep_responder_id is None or is_toep_responder)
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


def handle_dirty_wash_action(game_code, access_token, action):
    """
    Verwerkt de acties 'claim', 'check', 'trust' en 'geen' tijdens de vuile was opties.
    """
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    # Alleen verwerken tijdens de actieve vuile was fase van een lopend potje
    if game.status != "playing" or game.round_phase != "dirty_wash":
        return game_redirect(game_code, access_token)

    # Als er meer dan 5 actieve spelers over zijn gaat de ronde direct door naar spelen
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
        # Controleer of claimen op dit moment is toegestaan
        if claimant is not None:
            return raise_error(403, "Another player already has an active vuile-was claim.")
        if player.dirty_wash_exposed:
            return raise_error(403, "You cannot claim vuile was with exposed cards.")
        if player.id in done_ids:
            return raise_error(403, "You have already made your vuile-was choice this round.")

        game.dirty_wash_claimant_id = player.id
        done_ids.append(player.id)
        game.dirty_wash_done_ids = done_ids
        game.dirty_wash_votes = {}

        flash(
            f"{player.name} claims vuile was. "
            "The other players must choose whether to check it."
        )

    elif action in ("check", "trust"):
        # Controleer of de speler mag stemmen op een actieve claim van een ander
        if claimant is None:
            return raise_error(403, "There is no active vuile-was claim to vote on.")
        if claimant.id == player.id:
            return raise_error(403, "You cannot vote on your own vuile-was claim.")
        if str(player.id) in votes:
            return raise_error(403, "You have already voted on this vuile-was claim.")

        votes[str(player.id)] = action
        game.dirty_wash_votes = votes

        # Zodra alle andere actieve spelers hebben gestemd, wordt de claim beoordeeld
        other_players = [p for p in active if p.id != claimant.id]
        if all(str(p.id) in votes for p in other_players):
            message = resolve_dirty_wash_claim(game, claimant)
            flash(message)
            if all_dirty_wash_choices_made(game):
                game.round_phase = "playing"

    elif action == "geen":
        # Speler kiest 'geen vuile was' voor zijn huidige kaarten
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

    # Controleer of het potje door strafpunten tijdens de vuile was is geëindigd
    survivors = active_players(game)
    if len(survivors) <= 1:
        game.status = "finished"
        game.winner_id = survivors[0].id if survivors else None
        game.round_phase = "finished"

    db.session.commit()
    socketio.emit("game_updated", to=game_code)
    return game_redirect(game_code, access_token)


def handle_toep_action(game_code, access_token, action):
    """
    Verwerkt de acties 'toep' = inzet verhogen, 'go' = meegaan, 'pass' = passen met strafpunten
    en 'overtoep' = nog verder verhogen tijdens de speelfase.
    """
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    # Basiscontroles spel moet bezig zijn en speler mag niet af zijn of al gepast hebben
    if game.status != "playing" or game.round_phase != "playing":
        return raise_error(403, "Toep actions are only allowed during the playing phase.")
    if player.is_eliminated:
        return raise_error(403, "Eliminated players cannot perform toep actions.")
    if player.id in (game.round_folded_ids or []):
        return raise_error(403, "Folded players cannot perform toep actions.")

    if action == "toep":
        # Een nieuwe toep starten kan alleen als er nog geen toep loopt en het jouw beurt is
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
        next_responder = next_toep_responder(game)
        game.toep_responder_id = next_responder.id if next_responder else None

    elif action in ("go", "pass", "overtoep"):
        if game.toep_level == 0:
            return raise_error(403, "There is no active toep to respond to or raise.")

        if action == "overtoep":
            # Alleen spelers die al meedoen met de toep mogen overtoepen op het juiste moment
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
            # Reageren 'go' of 'pass' kan alleen als deze speler aan de beurt is om te reageren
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
                # Bij 'pass' krijgt de speler direct strafpunten gelijk aan het huidige toep_level
                award_points(player, game.toep_level)
                folded = list(game.round_folded_ids or [])
                if player.id not in folded:
                    folded.append(player.id)
                game.round_folded_ids = folded

                # Als de speler die past ook aan de beurt was met kaarten, schuif de beurt door
                remaining_after_pass = round_players(game)
                if game.current_player_id == player.id and remaining_after_pass:
                    next_card_player = next_player_after(
                        game, player.id, remaining_after_pass
                    )
                    if next_card_player:
                        game.current_player_id = next_card_player.id

            next_responder = next_toep_responder(game)
            game.toep_responder_id = next_responder.id if next_responder else None

    else:
        return raise_error(404, f"Unknown toep action '{action}'.")

    # Als iedereen behalve een speler heeft gepast na een toep, wint die laatste speler direct de ronde
    remaining = round_players(game)
    if len(remaining) == 1 and game.toep_level > 0:
        game.toep_responder_id = None
        db.session.commit()
        finish_round(game, remaining[0])
        return game_redirect(game_code, access_token)

    db.session.commit()
    socketio.emit("game_updated", to=game_code)
    return game_redirect(game_code, access_token)


def handle_play_card(game_code, access_token, card_index):
    """
    Legt de gekozen kaart uit de hand van de speler op tafel indien geldig en op volgkleur,
    schuift de beurt door of start de afronding van de slag als alle kaarten liggen.
    """
    game, player, err = get_player_for_game(game_code, access_token)
    if err:
        return err

    if game.status != "playing" or game.round_phase != "playing":
        return game_redirect(game_code, access_token)

    # Eerst alle lopende toep-reacties afhandelen voordat er een kaart gespeeld mag worden
    if game.toep_responder_id is not None:
        flash("Resolve the Toep first before playing a card.", "warning")
        return game_redirect(game_code, access_token)

    # Controleer of deze speler nu aan de beurt is in de ronde
    players_in_round = round_players(game)
    if game.current_player_id != player.id or player not in players_in_round:
        return raise_error(403, "It is not your turn to play a card.")

    if len(game.table_cards or []) >= len(players_in_round):
        return game_redirect(game_code, access_token)

    # Controleer of de speler kaarten heeft en of card_index binnen de hand valt
    cards = list(player.cards or [])
    if not cards:
        return raise_error(404, "No cards given in player's hand.")
    if card_index < 0 or card_index >= len(cards):
        return raise_error(404, f"Card index {card_index} is out of range.")

    # Verplicht kleur bekennen als de speler de gevraagde kleur (lead_suit) in handen heeft
    selected_card = cards[card_index]
    if game.lead_suit is not None:
        has_lead_suit = any(c["suit"] == game.lead_suit for c in cards)
        if has_lead_suit and selected_card["suit"] != game.lead_suit:
            flash("You must follow the suit led by the first player!", "warning")
            return game_redirect(game_code, access_token)

    # De allereerste kaart van de slag bepaalt de gevraagde kleur (lead_suit)
    if game.lead_suit is None:
        game.lead_suit = selected_card["suit"]

    # Leg de kaart op tafel en verwijder hem uit de hand van de speler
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

    # Nog niet iedereen heeft een kaart gespeeld dan de beurt naar de volgende speler
    if len(table_cards) < len(players_in_round):
        next_player = next_player_after(game, player.id, players_in_round)
        game.current_player_id = next_player.id
        db.session.commit()
        socketio.emit("game_updated", to=game_code)
    else:
        # Alle kaarten voor deze slag liggen op tafel dan de stuur events en wacht 2 sec voor vervolg
        _, trick_winner = get_trick_winner(game, table_cards)
        db.session.commit()

        socketio.emit(
            "card_played",
            {"player_name": player.name, "image": card_image(selected_card)},
            to=game_code
        )
        socketio.emit("trick_won", {"player_name": trick_winner.name}, to=game_code)

        app_instance = current_app._get_current_object()
        socketio.start_background_task(complete_trick_after_delay, app_instance, game_code)

    return game_redirect(game_code, access_token)


def complete_trick_after_delay(app_instance, game_code):
    """
    Wacht 2 seconden zodat spelers de laatste kaart en slagwinnaar kunnen zien,
    en start daarna de volgende slag of sluit de ronde af na 4 slagen.
    """
    socketio.sleep(2)

    with app_instance.app_context():
        game = Game.query.filter_by(game_code=game_code).first()
        if game is None or game.status != "playing" or game.round_phase != "playing":
            return

        players_in_round = round_players(game)
        table_cards = list(game.table_cards or [])
        if not players_in_round or len(table_cards) != len(players_in_round):
            return

        winning_card, trick_winner = get_trick_winner(game, table_cards)

        if game.trick_number < MAX_TRICKS:
            # Nieuwe slag binnen dezelfde ronde: winnaar van de slag komt uit
            game.trick_number += 1
            game.current_player_id = trick_winner.id
            game.table_cards = []
            game.lead_suit = None
            db.session.commit()
            socketio.emit("game_updated", to=game_code)
        else:
            # Vierde slag is gespeeld -> ronde afsluiten en punten verdelen
            finish_round(game, trick_winner, winning_card)