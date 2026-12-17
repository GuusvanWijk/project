import random

from config import ELIMINATION_POINTS, HAND_SIZE, MAX_DIRTY_WASH_PLAYERS
from extensions import socketio
from models import db, Player
from cards import Deck, Card


# ---------------------------------------------------------------------
# Spelersselectie en beurtvolgorde
# ---------------------------------------------------------------------

def active_players(game):
    """Geeft alle spelers terug die nog niet zijn geelimineerd >= 11 strafpunten."""
    return [p for p in game.players if not p.is_eliminated]


def round_players(game):
    """
    Geeft de nog actieve spelers in de huidige ronde terug die nog niet
    hebben gepast 'folded' na een toep of overtoep.
    """
    folded = set(game.round_folded_ids or [])
    return [
        p for p in game.players
        if not p.is_eliminated and p.id not in folded
    ]


def next_player_after(game, player_id, candidates):
    """
    Zoekt aan de hand van de tafelvolgorde de eerstvolgende speler na player_id
    die in candidates voorkomt en loopt rond van het einde terug naar het begin.
    """
    if not candidates:
        return None
    all_players = list(game.players)
    start = next(
        (i for i, p in enumerate(all_players) if p.id == player_id),
        -1
    )
    candidate_ids = {p.id for p in candidates}

    # Loop maximaal een volledige ronde langs alle spelers aan tafel
    for step in range(1, len(all_players) + 1):
        candidate = all_players[(start + step) % len(all_players)]
        if candidate.id in candidate_ids:
            return candidate
    return None


def next_toep_responder(game):
    """
    Bepaalt wie als volgende moet reageren 'go' of 'pass' op de laatste toep/overtoep.
    Geeft None terug zodra iedereen in de ronde heeft gereageerd.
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


# ---------------------------------------------------------------------
# Strafpunten en resetten van rondestatus
# ---------------------------------------------------------------------

def award_points(player, points):
    """Telt strafpunten bij een speler op en elimineert de speler bij >= 11 punten."""
    player.penalty_points += points
    if player.penalty_points >= ELIMINATION_POINTS:
        player.is_eliminated = True


def reset_toep_state(game):
    """Zet alle toep- en pas-velden van het spel terug naar de beginstand voor een nieuwe ronde."""
    game.toep_level = 0
    game.toep_last_player_id = None
    game.toep_responder_id = None
    game.toep_responses = {}
    game.toep_joined_ids = []
    game.round_folded_ids = []


# 
# Regels en afhandeling van vuile was = dirty wash

def dirty_wash_is_valid(cards):
    """
    Controleert of een hand een geldige vuile was is:
    minimaal 3 plaatjes (J, Q, K) + een 7, of 4 plaatjes.
    """
    values = [card["value"] for card in (cards or [])]
    picture_cards = sum(value in ("J", "Q", "K") for value in values)
    has_seven = "7" in values
    return (picture_cards >= 3 and has_seven) or picture_cards == HAND_SIZE


def _exchange_claimant_hand(game, claimant, done_ids):
    """
    Legt de huidige hand van de melder terug op de trekstapel, schudt deze en
    deelt 4 nieuwe kaarten als er genoeg kaarten in de stapel zitten.
    """
    # Stap 1: voeg huidige kaarten van de melder weer bij de trekstapel en schud
    pile = list(game.draw_pile or [])
    pile.extend(claimant.cards or [])
    random.shuffle(pile)

    # Stap 2: controleer of er genoeg kaarten zijn voor een nieuwe hand van 4 kaarten
    if len(pile) < HAND_SIZE:
        return False

    # Stap 3: deel 4 verse kaarten en maak de hand weer gesloten (niet open op tafel)
    claimant.cards = [pile.pop() for _ in range(HAND_SIZE)]
    game.draw_pile = pile
    claimant.dirty_wash_exposed = False

    # Stap 4: de melder mag met zijn nieuwe kaarten opnieuw een keuze maken
    if claimant.id in done_ids:
        done_ids.remove(claimant.id)

    game.dirty_wash_done_ids = done_ids
    return True


def resolve_dirty_wash_claim(game, claimant):
    """
    Handelt een vuile was claim af zodra alle andere actieve spelers hebben gestemd
    check of trust. Geeft een melding terug voor de speler.
    """
    votes = dict(game.dirty_wash_votes or {})
    done_ids = list(game.dirty_wash_done_ids or [])

    # Verzamel alle andere actieve spelers die de claim hebben gecontroleerd check
    checkers = [
        player for player in active_players(game)
        if player.id != claimant.id
        and votes.get(str(player.id)) == "check"
    ]

    # Geval 1: niemand heeft gecontroleerd dan krijgtmelder krijgt 4 nieuwe kaarten
    if not checkers:
        if _exchange_claimant_hand(game, claimant, done_ids):
            message = (
                f"Nobody checked {claimant.name}'s vuile-was claim. "
                f"{claimant.name} receives four new cards and can choose again."
            )
        else:
            message = "There are not enough cards left to exchange this hand."

    # Geval 2: er is gecontroleerd en de claim was geldig dan  krijgen de controleerders 1 strafpunt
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

    # Geval 3: er is gecontroleerd en de claim was vals dan krijgt de melder 1 strafpunt en open kaarten
    else:
        award_points(claimant, 1)
        claimant.dirty_wash_exposed = True
        message = (
            f"{claimant.name}'s vuile-was claim was false. "
            "The claimant receives 1 penalty point and must keep the cards face up."
        )

    # Ruim de lopende claim en stemmen weer op
    game.dirty_wash_claimant_id = None
    game.dirty_wash_votes = {}
    return message


def all_dirty_wash_choices_made(game):
    """Geeft True terug als elke nog actieve speler zijn vuile-was-keuze heeft afgerond."""
    active = active_players(game)
    done_ids = set(game.dirty_wash_done_ids or [])
    return bool(active) and all(player.id in done_ids for player in active)



# Kaarten delen, slagen bepalen en rondes afsluiten

def make_new_deal(players):
    """
    Schudt een nieuw deck, deelt 4 kaarten aan elke speler, zet open kaarten uit
    en geeft de overgebleven kaarten terug als trekstapel.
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
    Bepaalt de winnende kaart en de winnende speler van een slag door alleen
    te kijken naar kaarten van de gevraagde kleur (lead_suit).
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
    Deelt strafpunten uit aan het eind van een ronde, kijkt of er een eindwinnaar is,
    of draait de deler door en start de volgende ronde.
    """
    # Stap 1: spelers die nog in de ronde zitten en verliezen krijgen (toep_level + 1) of 1 punt
    remaining_in_round = round_players(game)
    base_penalty = (game.toep_level + 1) if game.toep_level else 1

    for player in remaining_in_round:
        if player.id != round_winner.id:
            award_points(player, base_penalty)

    # Stap 2: speciale regel de laatste slag winnen met een Boer geeft +1 strafpunt aan iedereen
    if final_card and final_card["value"] == "J":
        for player in game.players:
            if not player.is_eliminated:
                award_points(player, 1)

    # Stap 3: controleer of er nog hooguit 1 speler over is in de hele match
    survivors = active_players(game)
    if len(survivors) <= 1:
        game.status = "finished"
        game.winner_id = survivors[0].id if survivors else round_winner.id
        game.round_phase = "finished"
        db.session.commit()
        socketio.emit("game_updated", to=game.game_code)
        return

    # Stap 4: bepaal de nieuwe deler en de eerste speler die uitkomt
    old_dealer = next((p for p in game.players if p.id == game.dealer_id), None)
    next_dealer = next_player_after(game, old_dealer.id, survivors) if old_dealer else survivors[0]
    first_player = next_player_after(game, next_dealer.id, survivors)

    # Stap 5: deel nieuwe kaarten en zet alle ronde- en toepvelden klaar voor de volgende ronde
    game.draw_pile = make_new_deal(survivors)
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