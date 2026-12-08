from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_code = db.Column(db.String(4), unique=True, nullable=False)
    status = db.Column(db.String(20), default="waiting")
    players = db.relationship(
        "Player",
        back_populates="game",
        cascade="all, delete-orphan"
    )


class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(30), nullable=False)
    is_host = db.Column(db.Boolean, default=False)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), nullable=False)
    cards = db.Column(db.JSON, nullable=True)
    game = db.relationship("Game", back_populates="players")

