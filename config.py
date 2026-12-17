# Spelregels en limieten voor Online Toepen
ELIMINATION_POINTS = 11       # Bij 11 of meer strafpunten valt een speler af
HAND_SIZE = 4                 # Aantal kaarten dat elke speler aan het begin van een ronde krijgt
MAX_TRICKS = 4                # Aantal slagen per ronde (4 kaarten per speler = 4 slagen)
MIN_PLAYERS = 2               # Minimaal aantal spelers om een potje te starten
MAX_PLAYERS = 6               # Maximaal aantal spelers aan een tafel
MAX_DIRTY_WASH_PLAYERS = 5    # Vuile was is alleen actief bij maximaal 5 actieve spelers

# Flask- en database-instellingen
SECRET_KEY = "secrectkey"                        # Sleutel voor het ondertekenen van sessies en flash-berichten
SQLALCHEMY_DATABASE_URI = "sqlite:///taupen.db"  # Pad naar de SQLite-database
SQLALCHEMY_TRACK_MODIFICATIONS = False           # Voorkomt onnodige SQLAlchemy-signaaloverhead