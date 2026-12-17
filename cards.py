import random


class Card:
    def __init__(self, suit: str, value: str) -> None:
        self.suit = suit
        self.value = value

    def get_value(self) -> int:
        # Toepen: 10 is het hoogste, daarna 9, 8, 7, A, K, Q, J.
        card_values = {
            "J": 1,
            "Q": 2,
            "K": 3,
            "A": 4,
            "7": 5,
            "8": 6,
            "9": 7,
            "10": 8
        }
        return card_values[self.value]

    def description(self) -> str:
        return f"{self.value} of {self.suit}"

    def to_dict(self) -> dict:
        return {"suit": self.suit, "value": self.value}

    @classmethod
    def from_dict(cls, data: dict):
        return cls(data["suit"], data["value"])


class Deck:
    def __init__(self) -> None:
        self.deck: list[Card] = []
        values = ["A", "7", "8", "9", "10", "J", "Q", "K"]
        suits = ["Hearts", "Diamonds", "Clubs", "Spades"]

        for value in values:
            for suit in suits:
                self.deck.append(Card(suit, value))

    def shuffle(self) -> None:
        random.shuffle(self.deck)

    def deal(self) -> Card | None:
        return self.deck.pop(0) if self.deck else None

    def deal_cards(self, number_of_players: int) -> list[list[Card]]:
        if number_of_players < 2:
            raise ValueError("At least 2 players are required.")
        if number_of_players * 4 > len(self.deck):
            raise ValueError("Not enough cards for all players.")

        hands = []
        for _ in range(number_of_players):
            hand = [self.deal() for _ in range(4)]
            hands.append(hand)
        return hands
