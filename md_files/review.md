# Code Review — Online Toepen

**Gereviewd door:** Lars en Roemer

Hieronder staan de feedbackpunten die Lars en roemeer gaven tijdens de code review.


## Feedback van Lars

### 1. Errors hadden geen duidelijke oorzaak
* **Wat was het probleem?** Overal stond een simpele `abort(403)` of `abort(404)`, waardoor je alleen een standaard foutpagina kreeg zonder te zien wat er nou precies misging of hoe je terug kon.
* **Oplossing:** Ik heb  `raise_error(status_code, message)` gemaakt in `helpers.py`. Die verwijst nu direct naar `error.html` met de foutcode, een duidelijke uitleg (bijv. *"Only the host can start the game."*) en een knop terug naar het startscherm.

### 2. Geneste loops en lastige beurtlogica
* **Wat was het probleem?** In de functies voor het toepen en de beurtvolgorde stonden best veel geneste `if`-statements en loops door `game.players`, waardoor de code moeilijk te volgen was.
* **Oplossing:** Het zoeken naar de volgende speler of toep-responder is verplaatst naar losse hulpfuncties (`next_player_after` en `next_toep_responder` in `game_logic.py`), en in de routes gebruiken we vroege returns zodat er minder diepe nesting nodig is. De code is hier en daar nog steeds complex met een grote O maar daar had ik de tijd niet meer voor.

### 3. Veel `or []` en `or {}` in de code
* **Wat was het probleem?** Op heel veel plekken stond `game.table_cards or []` of `game.dirty_wash_votes or {}`. Dat werkt wel, maar maakt de code onnodig rommelig.
* **Oplossing:** Bij het starten en resetten van een ronde zetten we deze velden  netjes standaard op `[]` of `{}`. Op plekken waar databasevelden toch nog `None` kunnen zijn, laten we `or []` staan als veilig vangnet tegen crashes, het blijft dus wel nodig alhoewel het er rommelig uitziet.

### 4. Te lange functies en alles in één `app.py`
* **Wat was het probleem?** `app.py` was meer dan 1100 regels lang omdat alle routes, hulpfuncties en spelregels door elkaar stonden.
* **Oplossing:** We hebben de code opgesplitst in losse bestanden (`config.py`, `extensions.py`, `helpers.py`, `game_logic.py` en aparte `*_handlers.py` bestanden). `app.py` bevat nu alleen nog de routes en setup zodat je in een oogopslag ziet hoe alles inelkaar steekt.

---

## Feedback Roemer



### 1. Dubbele checks tussen `handle_game` en de POST-routes
* **Wat was het probleem?** In `handle_game` checken we of een knop getoond mag worden (zoals `can_toep` of `can_play`), en in de POST-functies doen we bijna dezelfde checks nog een keer. 
* **Oplossing:** Maar dit  is nodig zodat niemand kan valsspelen via een losse POST-request. Als ik meer tijd had gehad zouden deze voorwaarden  nog netter in één gedeelde functie in `game_logic.py` kunnen.

### 2. Het js document heeft nog comments nodig
* **Wat was het probleem?** Het JavaScript document heeft nog comments nodig om het leesbaar en begrijpelijk te maken. 

* **Oplossing:**  Had ik nog niet gedaan, is nu overzichtelijk en leesbaar. 
### 3. Oude potjes blijven in de database staan
* **Wat was het probleem?** Aangemaakte spellen blijven nu voor altijd in `taupen.db` staan, ook als spelers het tabblad wegklikken. Een mooie toevoeging voor later zou zijn om spellen ouder dan 24 uur automatisch te verwijderen. 
*  **Oplossing:** Hier had ik voorgekozen om het op deze manier te doen in plaats van een temporary database omdat we dit bij de books- en financeopdracht ook gebruikt hadden. Het was wel netter geweest als de speller verwijderd worden aangezien er nu maar +-1000000 potjes gespeeld kunnen worden.

### 

---

