# Assessment---

## 1. Hoogtepunten

### 1. Volledige vuile-wasfase met bluf en controle (game_logic.py & game_handlers.py)
In plaats van alleen een simpele automatische check heb ik echt het blufgedeelte van toepen proberen na te bouwen:
- Spelers kunnen vuile was claimen, ook als ze het eigenlijk niet hebben.
- De andere actieve spelers moeten allemaal apart kiezen tussen vertrouwen of controleren.
- Pas als iedereen heeft gestemd, wordt de claim afgehandeld: bij een onterechte controle krijgen de controleerders 1 strafpunt, en bij een valse claim krijgt de melder 1 strafpunt en moet diegene de rest van de ronde met open kaarten spelen.

### 2. Toepen, overtoepen en beurtvolgorde (next_toep_responder & handle_toep_action)
Een lastig stukje van toepen is dat een toep of overtoep de gewone kaartbeurt onderbreekt en in tafelvolgorde langs de spelers moet gaan:
- De functie voor de volgende toep-reactie kijkt in de juiste volgorde wie er nog moet reageren op de laatste verhoging.
- Als iemand past, krijgt diegene meteen het huidige toep-niveau aan strafpunten en wordt die uit de ronde gehaald, en als die speler ook aan de beurt was met kaarten schuift de beurt vanzelf door.
- Zodra er nog maar één speler in de ronde overblijft, stopt de ronde meteen via de ronde-afronding.

### 3. Joinen van een lobby met unieke code (handle_join_game & lobby_handlers.py)
Als een speler wil aansluiten bij een potje, kan dat alleen met een geldige code en een naam die nog niet in de lobby zit:
- De ingevulde code wordt netjes opgeschoond en in hoofdletters gezet, gecontroleerd op lengte en opgezocht in de database, waarbij ook wordt gekeken of het spel nog wacht op spelers en nog niet vol zit.
- De naam wordt gecontroleerd op dubbele namen, waarna de speler een eigen access token krijgt en de rest in de kamer via Socket.IO meteen de nieuwe spelerslijst ziet.

---

## 2. Belangrijkste ontwerpbeslissingen

### Beslissing 1: Een eigen access token in de URL in plaats van alleen browser-sessions
- **Waarom genomen:** Tijdens het bouwen en testen moet je steeds met meerdere spelers tegelijk kunnen spelen en dingen uitproberen.
- **Wat was er niet handig aan het eerdere idee:** Met gewone sessies in Flask delen alle tabbladen in dezelfde browser dezelfde sessie. Zodra je een tweede tabblad opende voor een andere speler, overschreef dat de eerste speler, wat testen en samen op één laptop spelen heel onhandig maakte.
- **Waarom de nieuwe oplossing beter is:** Elke speler krijgt nu een eigen access token in de URL, terwijl de sessie alleen nog voor de losse puntenteller wordt gebruikt en ook Socket.IO dit token controleert. Daardoor kan ik makkelijk in meerdere tabbladen testen zonder dat spelers elkaar in de weg zitten.

### Beslissing 2: app.py opsplitsen in losse bestanden (game_logic.py en handlers)
- **Waarom genomen:** Toen er steeds meer spelregels bij kwamen zoals vuile was, overtoepen, kleur bekennen en de boer-regel, werd app.py veel te lang en stond alles door elkaar.
- **Wat was er niet handig aan het eerdere idee:** In één groot bestand van meer dan 1100 regels raakte ik snel het overzicht kwijt waar welke route zat en waar een bepaalde regel werd afgehandeld.
- **Waarom de nieuwe oplossing beter is:** Nu blijven in app.py vooral de routes overzichtelijk staan en zit de rest netjes in aparte bestanden met een duidelijke rol. Dat werkt nu veel fijner en maakt het makkelijker om iets aan te passen zonder per ongeluk iets anders te slopen.

### Beslissing 3: JSON-kolommen in SQLite voor de tijdelijke rondestatus
- **Waarom genomen:** Tijdens een ronde veranderen er steeds dingen, zoals wie al heeft gestemd op vuile was, welke kaarten er op tafel liggen en wie er heeft gepast.
- **Wat was er niet handig aan het eerdere idee:** Voor al die tijdelijke ronde dingen aparte tabellen in de database maken zou veel extra modellen en gedoe opleveren voor data die na elke ronde toch weer wordt gereset.
- **Waarom de nieuwe oplossing beter is:** Met JSON-velden in de database en een kleine controle bij het opstarten om ontbrekende kolommen toe te voegen blijft de database simpel, terwijl de spelstatus bij een refresh wel gewoon bewaard blijft.