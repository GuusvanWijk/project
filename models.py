
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_code = db.Column(db.String(4), unique=True, nullable=False)
    status = db.Column(db.String(20), default="waiting")

    # Game progress
    round_number = db.Column(db.Integer, default=1)
    trick_number = db.Column(db.Integer, default=1)

    # Players involved in the current round
    dealer_id = db.Column(db.Integer, nullable=True)
    current_player_id = db.Column(db.Integer, nullable=True)
    winner_id = db.Column(db.Integer, nullable=True)
    
    # Current trick
    lead_suit = db.Column(db.String(20), nullable=True)
    table_cards = db.Column(db.JSON, default=list)

    # Toep
    toep_level = db.Column(db.Integer, default=0)

    players = db.relationship(
        "Player",
        back_populates="game",
        cascade="all, delete-orphan",
        order_by="Player.id"
    )


class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(30), nullable=False)
    is_host = db.Column(db.Boolean, default=False)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), nullable=False)
    cards = db.Column(db.JSON, nullable=True)

    # Player score and elimination
    penalty_points = db.Column(db.Integer, default=0)
    is_eliminated = db.Column(db.Boolean, default=False)

    game = db.relationship("Game", back_populates="players")
