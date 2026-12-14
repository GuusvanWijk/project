from flask_sqlalchemy import SQLAlchemy
import secrets

db = SQLAlchemy()


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_code = db.Column(db.String(4), unique=True, nullable=False)
    status = db.Column(db.String(20), default="waiting")

    round_number = db.Column(db.Integer, default=1)
    trick_number = db.Column(db.Integer, default=1)
    round_phase = db.Column(db.String(20), default="dirty_wash")

    dealer_id = db.Column(db.Integer, nullable=True)
    current_player_id = db.Column(db.Integer, nullable=True)
    winner_id = db.Column(db.Integer, nullable=True)

    lead_suit = db.Column(db.String(20), nullable=True)
    table_cards = db.Column(db.JSON, default=list)

    # Toepen state
    toep_level = db.Column(db.Integer, default=0)
    toep_last_player_id = db.Column(db.Integer, nullable=True)
    toep_responder_id = db.Column(db.Integer, nullable=True)
    toep_responses = db.Column(db.JSON, default=dict)
    toep_joined_ids = db.Column(db.JSON, default=list)
    round_folded_ids = db.Column(db.JSON, default=list)

    # Cards not currently dealt; used for vuile-was exchanges.
    draw_pile = db.Column(db.JSON, default=list)

    dirty_wash_claimant_id = db.Column(db.Integer, nullable=True)
    dirty_wash_votes = db.Column(db.JSON, default=dict)

    # Players who have already made a vuile-was choice for their current cards.
    dirty_wash_done_ids = db.Column(db.JSON, default=list)
    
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

    # A per-player URL token avoids shared browser-session problems
    # when several people test in separate tabs/windows.
    access_token = db.Column(
        db.String(64), unique=True, nullable=False,
        default=lambda: secrets.token_urlsafe(24)
    )

    cards = db.Column(db.JSON, nullable=True)
    penalty_points = db.Column(db.Integer, default=0)
    is_eliminated = db.Column(db.Boolean, default=False)
    dirty_wash_exposed = db.Column(db.Boolean, default=False)

    game = db.relationship("Game", back_populates="players")
