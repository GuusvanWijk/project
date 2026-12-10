
import random


class Card:
    def __init__(self, suit: str, value: str) -> None:
        self.suit = suit
        self.value = value

    def get_value(self) -> int:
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
        """Convert a card into a dictionary for database storage."""
        return {
            "suit": self.suit,
            "value": self.value
        }
    
    @classmethod
    def from_dict(cls, data: dict):
        """Recreate a Card object from database data."""
        return cls(data["suit"], data["value"])



class Deck:
    def __init__(self) -> None:
        """Create a deck of 32 cards."""

        self.deck: list[Card] = []

        values = ['A', '7', '8', '9', '10', 'J', 'Q', 'K']
        suits = ['Hearts', 'Diamonds', 'Clubs', 'Spades']

        for value in values:
            for suit in suits:
                self.deck.append(Card(suit, value))

    def shuffle(self) -> None:
        """Shuffle all cards in the deck."""
        random.shuffle(self.deck)

    def deal(self) -> Card | None:
        """Deal one card and remove it from the deck."""
        if len(self.deck) > 0:
            return self.deck.pop(0)
        return None

    def deal_cards(self, number_of_players: int) -> list[list[Card]]:
        """Deal four cards to each player."""

        if number_of_players < 2:
            raise ValueError("At least 2 players are required.")

        if number_of_players * 4 > len(self.deck):
            raise ValueError("Not enough cards for all players.")

        hands = []

        for i in range(number_of_players):
            hand = []

            for j in range(4):
                card = self.deal()
                hand.append(card)

            hands.append(hand)

        return hands
