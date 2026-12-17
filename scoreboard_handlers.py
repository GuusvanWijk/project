from flask import render_template, request, session, redirect, url_for
from config import ELIMINATION_POINTS, MIN_PLAYERS


def handle_index():
    """Toont het startscherm van de applicatie."""
    return render_template("index.html")


def handle_count_points():
    """
    Verwerkt het instelscherm voor de handmatige puntenteller:
    voegt een extra invoerveld toe of start het scorebord na validatie van de namen.
    """
    if request.method == "POST":
        players = request.form.getlist("players")

        # Als op '+' / 'add' is geklikt, voeg een leeg spelerveld toe en toon het formulier opnieuw
        if request.form.get("action") == "add":
            players.append("")
        else:
            # Verwijder lege namen en controleer het minimum aantal spelers
            players = [name.strip() for name in players if name.strip()]
            if len(players) < MIN_PLAYERS:
                return render_template(
                    "count_points.html",
                    players=request.form.getlist("players"),
                    error=f"You need at least {MIN_PLAYERS} players."
                )

            # Controleer of alle namen uniek zijn (hoofdletterongevoelig)
            if len(players) != len(set(name.lower() for name in players)):
                return render_template(
                    "count_points.html",
                    players=players,
                    error="Every player needs a different name."
                )

            # Sla de spelers en matchstanden op in de sessie en ga naar het scorebord
            session["players"] = [{"name": name, "score": 0} for name in players]
            session["match_scores"] = [0] * len(players)
            return redirect(url_for("points"))
    else:
        # Standaard starten met twee lege spelervelden bij een GET-request
        players = ["", ""]

    return render_template("count_points.html", players=players, error=None)


def handle_points():
    """Toont het handmatige scorebord met huidige punten, matchstanden en eventuele uitslag."""
    players = session.get("players", [])
    return render_template(
        "points.html",
        players=players,
        match_scores=session.get("match_scores", [0] * len(players)),
        loser=session.get("loser"),
        winners=session.get("winners")
    )


def handle_change_points(player_id, change):
    """
    Verhoogt of verlaagt de score van een speler met 1 punt op het handmatige scorebord.
    Zodra een speler 11 punten bereikt, is die speler af en krijgen de anderen +1 matchpunt.
    """
    players = session.get("players", [])

    # Als de ronde al een verliezer heeft, geen punten meer wijzigen
    if session.get("loser"):
        return redirect(url_for("points"))

    if 0 <= player_id < len(players):
        if change == "add":
            players[player_id]["score"] += 1
        elif change == "subtract" and players[player_id]["score"] > 0:
            players[player_id]["score"] -= 1

        # Controleer op eliminatie bij 11 punten
        if players[player_id]["score"] == ELIMINATION_POINTS:
            session["loser"] = players[player_id]["name"]
            session["winners"] = [
                p["name"] for i, p in enumerate(players) if i != player_id
            ]
            match_scores = session.get("match_scores", [0] * len(players))
            for i in range(len(players)):
                if i != player_id:
                    match_scores[i] += 1
            session["match_scores"] = match_scores

        session["players"] = players

    return redirect(url_for("points"))


def handle_restart_game():
    """Zet alle huidige rondescores terug naar 0, terwijl de gewonnen potjes (match_scores) blijven staan."""
    players = session.get("players", [])
    for player in players:
        player["score"] = 0
    session["players"] = players
    session.pop("loser", None)
    session.pop("winners", None)
    return redirect(url_for("points"))


def handle_new_game():
    """Wist de sessie van het handmatige scorebord en gaat terug naar de spelerkeuze."""
    session.clear()
    return redirect(url_for("count_points"))