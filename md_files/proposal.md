# Projectvoorstel – Online Taupen

**Naam:** Guus van Wijk  
**Project:** Online Taupen

## 1. Het probleem

Taupen is een kaartspel wat met vier kaarten per speler wordt gespeeld en waar je punten moet bijhouden.

Het probleem dat ik wil oplossen is dat een groep vrienden Taupen niet samen kan spelen wanneer ze niet bijelkaar zijn. Ook kan het bijhouden van de scores onhandig zijn zonder papier of notities.

## 2. Verwachte gebruikers

De belangrijkste gebruikers zijn mensen die taupen willen spelen.

Een speler moet alleen een spel kunnen aanmaken of deelnemen met een code. En de spelregels kennen.

## 3. Gebruiksomgeving

Het spel wordt gebruikt op een telefoon.

Een speler maakt een nieuw spel aan en krijgt een unieke spelcode. Andere spelers kunnen deze code gebruiken om aan hetzelfde spel deel te nemen. Daarna kan het spel worden gestart. Ook is er een keuze als ze fysieke kaarten hebben dat ze dan alleen de namen van spelers hoeven in te vullen en ze de scores bij kunnen houden.

Het spel kan hierdoor zowel op afstand als fysiek naast elkaar worden gebruikt, waarbij iedere speler zijn eigen apparaat gebruikt.



## 4. Wat doet de oplossing anders/beter?

De oplossing richt zich op het handig bij kunnen houden van de scores, of op het kunnen taupen als je geen kaarten bij de hand hebt.

Hierdoor hoeven spelers zich vooral bezig te houden met het spelen van het spel zelf.


---

# 5. Schets van de oplossing

## Startscherm
Dit schets gedeelte is door AI gemaakt maar zo wil ik het er ongeveer uit laten zien.

```text
+-----------------------------+
|                             |
|          TAUPEN             |
|                             |
|     [ Nieuw spel ]          |
|                             |
|     [ Spel joinen ]         |
|                             |
+-----------------------------+
```

De speler kan een nieuw spel starten of deelnemen aan een bestaand spel.

## Spel aanmaken

```text
+-----------------------------+
|        NIEUW SPEL           |
|                             |
| Naam: [ Guus           ]    |
|                             |
|       [ Spel aanmaken ]     |
+-----------------------------+
```

Na het aanmaken krijgt de speler bijvoorbeeld:

```text
Spelcode: X7K4P
```

Deze code kan met andere spelers worden gedeeld.

## Lobby

```text
+-----------------------------+
|       TAUPEN - LOBBY        |
|                             |
| Spelcode: X7K4P             |
|                             |
| ● Guus                       |
| ● Jan                        |
| ● Lisa                       |
| ● Bram                       |
|                             |
|      [ Start spel ]         |
+-----------------------------+
```

De maker van het spel kan het spel starten zodra de spelers aanwezig zijn.

## Spelscherm

```text
+--------------------------------+
|            TAUPEN              |
|                                |
| Beurt van: Guus                |
|                                |
| [ speelkaart ] [ kaart Guus ]  |
|                                |
| Jouw waarde:  ???              |
|                                |
| [ Waarde doorgeven ]           |
| [ Uitdagen ]                   |
|                                |
| Stand:                         |
| Guus       12                  |
| Jan         9                  |
| Lisa       11                  |
+--------------------------------+
```

Het precieze scherm wordt aangepast aan de gekozen spelregels van Taupen.

## Einde van het spel

```text
+-----------------------------+
|         GAME OVER           |
|                             |
|       🏆 Guus wint!        |
|                             |
| Guus       20 punten        |
| Jan        15 punten        |
| Lisa       11 punten        |
|                             |
|      [ Opnieuw spelen ]     |
+-----------------------------+
```

De speler kan daarna opnieuw een potje starten met dezelfde spelers.

---

# 6. Functionaliteiten

## Must-have

De volgende functionaliteiten zijn noodzakelijk voor de basisversie:

### Keuze kaarten aanwezig of niet
- Keuze tussen score bijhouden of complete spel spelen.
- In het geval dat er kaarten zijn komt het scherm waar ze punten bijhouden.

### Spel starten
- Een speler kan een nieuw Taupen-spel aanmaken.
- Het systeem genereert een unieke spelcode.
- Andere spelers kunnen met deze code deelnemen.

### Lobby
- Spelers kunnen een naam invoeren.
- Alle deelnemers worden weergegeven.
- De maker van het spel kan het spel starten.

### Spelverloop
- Het systeem bepaalt wie aan de beurt is.
- Kaarten worden verdeeld.
- Iedere speler krijgt de juiste informatie te zien.
- Spelers kunnen kaarten opleggen in de juiste volgorde.
- Het systeem controleert of acties volgens de spelregels geldig zijn.
- Het systeem verwerkt de gevolgen van een actie automatisch.

### Score
- De score van iedere speler wordt bijgehouden.
- Na iedere ronde wordt de score bijgewerkt.
- Het systeem bepaalt wanneer het spel afgelopen is.
- De winnaar wordt weergegeven.


## Should-have

Deze functionaliteiten zijn interessant, maar niet noodzakelijk voor een werkende eerste versie:

1. **Opnieuw spelen**  
   Na een potje kan dezelfde groep direct een nieuw spel starten.

2. **Timer per beurt**  
   Een speler krijgt bijvoorbeeld een bepaalde hoeveelheid tijd om zijn beurt uit te voeren.

3. **Chat**  
   Spelers kunnen tijdens het spel met elkaar praten.

4. **Spelstatistieken**  
   Bijvoorbeeld het aantal gespeelde potjes en gewonnen potjes per speler.

5. **Andere spelvormen**
   Bijvoorbeeld pesten toevoegen of een dobbelspel als mexen.   

---

# 7. Benodigde data en technologie

## Databronnen

Voor dit project zijn geen externe databronnen nodig.

Alle informatie die nodig is voor het spel wordt door de applicatie zelf gegenereerd of door de spelers ingevoerd.


# 8. Wat wordt moeilijk?

## Multiplayer

Het moeilijkste onderdeel is waarschijnlijk dat meerdere spelers tegelijkertijd hetzelfde spel spelen.

Wanneer één speler bijvoorbeeld een actie uitvoert, moeten de andere spelers dit ook zien. De server moet daarom steeds weten wat de actuele status van het spel is.

**Fallback:** als real-time communicatie te moeilijk blijkt, kan de eerste versie gebruikmaken van regelmatig vernieuwen of polling.


## Scope

Een risico is dat het project te groot wordt door steeds meer functies toe te voegen.

Daarom wordt eerst alleen de basisversie van Taupen gebouwd. Functionaliteiten zoals chat, statistieken, animaties en andere spellen worden pas toegevoegd wanneer het basisspel volledig werkt.

---

