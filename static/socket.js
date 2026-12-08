
const socket = io();

const gameCode = document.body.dataset.gameCode;
const myPlayerId = Number(document.body.dataset.playerId);
const page = document.body.dataset.page;


// Join the Socket.IO room when connected
socket.on("connect", function () {
    socket.emit("join_lobby", {
        game_code: gameCode
    });
});


// Update the player list when someone joins or leaves
socket.on("players_updated", function (data) {

    const playerList = document.getElementById("player-list");

    if (playerList) {

        playerList.innerHTML = "";

        data.players.forEach(function (playerData) {

            const player = document.createElement("li");

            player.dataset.playerId = playerData.id;
            player.textContent = playerData.name;

            if (Number(playerData.id) === myPlayerId) {
                player.textContent += " (You)";
            }

            if (playerData.is_host) {
                player.textContent += " (Host)";
            }

            playerList.appendChild(player);
        });
    }


    // Update the player count in the lobby
    const status = document.getElementById("lobby-status");

    if (status) {
        status.textContent = "Players in lobby: " + data.player_count;
    }


    // Update the start button if the host changes or players join/leave
    const startSection = document.getElementById("start-game-section");

    if (startSection) {

        if (data.player_count < 2) {

            startSection.innerHTML = "<p>Waiting for at least 2 players...</p>";

        } else if (myPlayerId === Number(data.host_id)) {

            startSection.innerHTML =
                '<form action="/start-game/' + gameCode + '" method="POST">' +
                '<button type="submit">Start Game</button>' +
                '</form>';

        } else {

            startSection.innerHTML = "<p>Waiting for the host to start the game...</p>";
        }
    }

});


// When the host starts the game, redirect everyone in the lobby
socket.on("game_started", function () {

    if (page === "lobby") {
        window.location.href = "/game/" + gameCode;
    }

});
