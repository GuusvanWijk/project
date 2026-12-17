// Stap 1: maak verbinding met de Socket.IO-server en lees speler-/paginagegevens uit data-attributen op <body>
const socket = io();

const gameCode = document.body.dataset.gameCode;
const myPlayerId = Number(document.body.dataset.playerId);
const accessToken = document.body.dataset.accessToken;
const page = document.body.dataset.page;

// Stap 2: zodra de WebSocket-verbinding tot stand komt, meld deze client zich aan bij de spelkamer
socket.on("connect", function () {
    socket.emit("join_lobby", {
        game_code: gameCode,
        access_token: accessToken
    });
});

// Stap 3: werk de spelerslijst, spelersstatus en startknop live bij wanneer iemand de lobby joint
socket.on("players_updated", function (data) {
    // Vernieuw de lijst met spelers en markeer jezelf en eventueel de host
    const playerList = document.getElementById("player-list");
    if (playerList) {
        playerList.innerHTML = "";
        data.players.forEach(function (playerData) {
            const item = document.createElement("li");
            item.dataset.playerId = playerData.id;
            item.textContent = playerData.name;
            if (Number(playerData.id) === myPlayerId) item.textContent += " (You)";
            if (playerData.is_host) item.textContent += " (Host)";
            playerList.appendChild(item);
        });
    }

    // Werk het totale aantal spelers in de lobby bij
    const status = document.getElementById("lobby-status");
    if (status) status.textContent = "Players in lobby: " + data.player_count;

    // Pas de startsectie aan: wachtmelding bij < 2 spelers, Start-knop voor de host, of wachttekst voor anderen
    const startSection = document.getElementById("start-game-section");
    if (startSection) {
        if (data.player_count < 2) {
            startSection.innerHTML = "<p>Waiting for at least 2 players...</p>";
        } else if (myPlayerId === Number(data.host_id)) {
            startSection.innerHTML =
                '<form action="/start-game/' + gameCode + '/' + encodeURIComponent(accessToken) + '" method="POST">' +
                '<button type="submit">Start Game</button></form>';
        } else {
            startSection.innerHTML = "<p>Waiting for the host to start the game...</p>";
        }
    }
});

// Stap 4: stuur spelers die op de lobby-pagina zitten automatisch door zodra de host het spel start
socket.on("game_started", function () {
    if (page === "lobby") {
        window.location.href = "/game/" + gameCode + "/" + encodeURIComponent(accessToken);
    }
});

// Stap 5: toon bovenaan het scherm een melding wie de slag heeft gewonnen
socket.on("trick_won", function (data) {
    let notification = document.getElementById("trick-notification");
    if (!notification) {
        notification = document.createElement("div");
        notification.id = "trick-notification";
        notification.className = "trick-notification";
        document.body.prepend(notification);
    }
    notification.textContent = "🏆 " + data.player_name + " won the trick!";
    notification.style.display = "block";
});

// Stap 6: voeg een gespeelde kaart inclusief afbeelding en spelersnaam visueel toe aan de tafel
socket.on("card_played", function (data) {
    const table = document.getElementById("played-cards");
    if (!table) return;

    // Verwijder de melding 'lege tafel' zodra de eerste kaart wordt neergelegd
    const emptyMessage = document.getElementById("empty-table-message");
    if (emptyMessage) emptyMessage.remove();

    // Bouw het kaartelement op met oplopende z-index zodat latere kaarten netjes over eerdere vallen
    const cardContainer = document.createElement("div");
    cardContainer.className = "played-card";
    cardContainer.style.zIndex = table.children.length + 1;

    const cardImage = document.createElement("img");
    cardImage.src = "/static/cards/" + data.image;
    cardImage.alt = data.player_name + " played a card";
    cardImage.className = "playing-card";

    const playerName = document.createElement("span");
    playerName.textContent = data.player_name;

    cardContainer.appendChild(cardImage);
    cardContainer.appendChild(playerName);
    table.appendChild(cardContainer);
});

// Stap 7: herlaad de speeltafel wanneer de server een algemene spelupdate stuurt
socket.on("game_updated", function () {
    if (page === "game") window.location.reload();
});