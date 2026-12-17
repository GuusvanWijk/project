from flask import render_template, redirect, url_for
from models import Game, Player


def raise_error(status_code: int, message: str):
    """
    Rendert error.html met de HTTP-statuscode (zoals 403 of 404) en een uitleg
    waarom de fout optreedt. Geeft ook exact die HTTP-statuscode mee aan de response.
    """
    return render_template("error.html", code=status_code, message=message), status_code


def get_player_for_game(game_code: str, access_token: str):
    """
    Controleert of het spel bestaat en of het access_token bij een speler in dat spel hoort.
    Geeft (game, player, None) terug bij succes, of (None, None, error_response) bij een fout.
    """
    # Stap 1: zoek het spel op basis van de 4-letterige game_code
    game = Game.query.filter_by(game_code=game_code).first()
    if game is None:
        return None, None, raise_error(404, f"Game '{game_code}' was not found.")

    # Stap 2: controleer of de speler met dit access_token in dit specifieke spel zit
    player = Player.query.filter_by(
        game_id=game.id, access_token=access_token
    ).first()
    if player is None:
        return None, None, raise_error(403, "Invalid or missing access token for this game.")

    return game, player, None


def game_redirect(game_code: str, access_token: str):
    """Stuurt de speler terug naar het actieve speelscherm van het betreffende potje."""
    return redirect(url_for("game", game_code=game_code, access_token=access_token))


def card_image(card: dict) -> str:
    """
    Zet een kaart-dictionary (bijv. {'value': '10', 'suit': 'Hearts'}) om naar
    de bestandsnaam van het bijbehorende kaartplaatje (bijv. 'TH@3x.png').
    """
    value = str(card["value"]).upper()
    suit = str(card["suit"]).upper()

    # Vertaal kaartwaarden naar de code in de bestandsnaam
    value_names = {
        "10": "T", "ACE": "A", "JACK": "J",
        "QUEEN": "Q", "KING": "K"
    }
    # Vertaal kaartkleuren naar een letter
    suit_names = {
        "SPADES": "S", "SPADE": "S", "CLUBS": "C", "CLUB": "C",
        "HEARTS": "H", "HEART": "H", "DIAMONDS": "D", "DIAMOND": "D",
        "♠": "S", "♣": "C", "♥": "H", "♦": "D"
    }
    return f"{value_names.get(value, value)}{suit_names.get(suit, suit)}@3x.png"