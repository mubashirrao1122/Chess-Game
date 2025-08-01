# Ye server hai jo clients ko connect karta hai, games manage karta hai aur real-time updates deta hai
import socket
import asyncio
import json
import chess
import time
import random
import traceback

# Server ka main class jo sab kuch handle karega
class ChessServer:
    def __init__(self, host='127.0.0.1', port=5556):  # Using port 5556
        # Socket initialize karo
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # Create a TCP socket using IPv4 for communication
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # Allow the reuse of the same address and port
        self.server.bind((host, port))  # Bind the socket to the specified host and port
        self.server.listen(10)  # Start listening for incoming connections with a maximum backlog of 10
        self.server.setblocking(False)  # Set the socket to non-blocking mode for asynchronous operations

        # Data structures for managing clients and games
        self.clients = {}  # {client_socket: {"type": "player"/"spectator", "session_id": id, "name": name}}
        self.lobby = []  # Waiting players
        self.games = {}  # {session_id: {"board": chess.Board, "players": [white, black], "spectators": [], "timers": {}}}
        self.session_counter = 0
        self.game_sessions = {}  # {session_name: session_id}
        self.available_games = []  # List of available game names for joining
        self.disconnected_players = {}  # {player_name: {session_id, last_state, reconnect_time}}

        # Chatbot responses for system messages
        self.game_start_messages = [
            "Game has started! Good luck to both players!",
            "Let the battle begin! May the best player win!",
            "The game is on! Remember to think before you move!",
            "Chess is a game of patience and strategy. Enjoy your match!",
            "A new game has begun! Play your best!"
        ]

        self.move_comments = [
            "Interesting move!",
            "Hmm, let's see how that plays out.",
            "That piece is now in a strong position.",
            "A strategic decision.",
            "The game is getting interesting!",
            "That changes the board dynamic.",
            "A classical approach to this position."
        ]

        print(f"Server initialized on {host}:{port}")

    # Periodic matchmaking task
    async def run_matchmaking(self):
        while True:
            try:
                # Check for waiting players and add them to games
                for client in list(self.clients.keys()):
                    if client in self.clients and client not in self.lobby and self.clients[client]["type"] == "player" and self.clients[client]["session_id"] is None:
                        self.lobby.append(client)
                        print(f"Added {self.clients[client]['name']} to lobby")

                # Try to match players in lobby
                await self.matchmake()

                # Run every 2 seconds
                await asyncio.sleep(2)
            except Exception as e:
                print(f"Error in matchmaking: {e}")
                traceback.print_exc()

    # Client connections accept karo
    async def accept_connections(self):
        # Loop chalao to continuously clients accept karo
        while True:
            client, addr = await asyncio.get_event_loop().sock_accept(self.server)
            print(f"New connection from {addr}")
            # Har client ke liye ek task start karo
            asyncio.create_task(self.handle_client(client))

    # Har client ke messages handle karo
    async def handle_client(self, client):
        try:
            # Client se initial message receive karo
            data = await asyncio.get_event_loop().sock_recv(client, 1024)
            message = json.loads(data.decode())
            client_type = message.get("type")
            client_name = message.get("name", f"Player_{len(self.clients) + 1}")

            print(f"Client connected as {client_type}, name: {client_name}")

            # Check if player is reconnecting
            if client_type == "player" and client_name in self.disconnected_players:
                reconnect_info = self.disconnected_players[client_name]
                current_time = time.time()

                # Check if reconnection is within time limit (2 minutes)
                if current_time - reconnect_info["disconnect_time"] <= 120:
                    session_id = reconnect_info["session_id"]

                    # Check if the game still exists
                    if session_id in self.games:
                        game = self.games[session_id]
                        player_index = reconnect_info["player_index"]

                        # Replace the old socket with the new one
                        game["players"][player_index] = client
                        color = "white" if player_index == 0 else "black"
                        opponent_index = 1 if player_index == 0 else 0

                        if len(game["player_names"]) > opponent_index:
                            opponent_name = game["player_names"][opponent_index]
                        else:
                            opponent_name = "Opponent"

                        # Update client info
                        self.clients[client] = {
                            "type": "player",
                            "session_id": session_id,
                            "name": client_name
                        }

                        # Send reconnection message to the client
                        await self.send_message(client, {
                            "type": "reconnect",
                            "color": color,
                            "fen": game["board"].fen(),
                            "timers": game["timers"],
                            "opponent_name": opponent_name
                        })

                        # Notify opponent about reconnection
                        await self.broadcast_message(session_id, {
                            "type": "chat",
                            "message": f"{client_name} has reconnected to the game.",
                            "sender": "System"
                        })

                        # Resume the game - send explicit board state
                        if session_id in self.games:
                            await asyncio.sleep(0.2)  # Small delay to ensure reconnect message is processed first
                            await self.broadcast_game_state(session_id)

                        # Remove from disconnected players
                        del self.disconnected_players[client_name]

                        # Continue handling messages
                        while True:
                            data = await asyncio.get_event_loop().sock_recv(client, 4096)  # Increased buffer size
                            if not data:
                                break
                            message = json.loads(data.decode())
                            print(f"Received from client: {message}")
                            await self.process_message(client, message)
                        return

            # Regular connection (not reconnect)
            self.clients[client] = {
                "type": client_type,
                "session_id": None,
                "name": client_name
            }

            # If this is a player looking for a game
            if client_type == "player":
                # First, send the list of available games
                await self.send_available_games(client)

                # Normal flow - check for game creation or joining
                while True:
                    data = await asyncio.get_event_loop().sock_recv(client, 4096)  # Increased buffer size
                    if not data:
                        break
                    message = json.loads(data.decode())
                    print(f"Received message from {client_name}: {message}")

                    # Handle game creation
                    if message.get("type") == "create_game":
                        session_name = message.get("session_name", f"Game_{self.session_counter + 1}")
                        self.session_counter += 1
                        session_id = self.session_counter

                        # Create an initial game with just one player
                        self.games[session_id] = {
                            "board": chess.Board(),
                            "players": [client],
                            "player_names": [client_name],
                            "spectators": [],
                            "timers": {"white": 600, "black": 600},
                            "last_move_time": time.time(),
                            "active_player": client
                        }

                        self.game_sessions[session_name] = session_id
                        self.available_games.append(session_name)

                        self.clients[client]["session_id"] = session_id

                        # Notify client game was created
                        await self.send_message(client, {
                            "type": "game_created",
                            "session_name": session_name
                        })

                        # Update everyone with new available games
                        await self.broadcast_available_games()

                        print(f"Created new game: {session_name} (ID: {session_id}) by {client_name}")

                    # Handle game joining
                    elif message.get("type") == "join_game":
                        session_name = message.get("session_name")
                        print(f"Client {client_name} attempting to join game: {session_name}")

                        if session_name and session_name in self.game_sessions:
                            # Join specific game
                            session_id = self.game_sessions[session_name]

                            print(f"Found session ID: {session_id} for game: {session_name}")

                            if session_id in self.games:
                                game = self.games[session_id]
                                print(f"Game has {len(game['players'])} players")

                                if len(game["players"]) < 2:
                                    # Add second player
                                    black = client
                                    white = game["players"][0]

                                    # Update game with the second player
                                    game["players"].append(black)
                                    white_name = self.clients[white]["name"]
                                    black_name = client_name
                                    game["player_names"] = [white_name, black_name]
                                    self.clients[black]["session_id"] = session_id

                                    # FIXED: First establish connection and game information for both players
                                    try:
                                        # Send start messages to both players first
                                        await self.send_message(white, {
                                            "type": "start",
                                            "color": "white",
                                            "fen": game["board"].fen(),
                                            "opponent_name": black_name
                                        })

                                        await self.send_message(black, {
                                            "type": "start",
                                            "color": "black",
                                            "fen": game["board"].fen(),
                                            "opponent_name": white_name
                                        })

                                        # Small delay to ensure start messages are processed
                                        await asyncio.sleep(0.2)

                                        # Now explicitly send the board state to both players
                                        await self.send_message(white, {
                                            "type": "board",
                                            "fen": game["board"].fen(),
                                            "timers": game["timers"]
                                        })

                                        await self.send_message(black, {
                                            "type": "board",
                                            "fen": game["board"].fen(),
                                            "timers": game["timers"]
                                        })

                                        # Remove from available games
                                        if session_name in self.available_games:
                                            self.available_games.remove(session_name)

                                        # Update everyone with new available games
                                        await self.broadcast_available_games()

                                        # Start the timer
                                        asyncio.create_task(self.manage_timer(session_id))

                                        # Send game start message
                                        await self.broadcast_message(session_id, {
                                            "type": "chat",
                                            "message": random.choice(self.game_start_messages),
                                            "sender": "System"
                                        })

                                        print(f"Game started: {white_name} vs {black_name}")
                                    except Exception as e:
                                        print(f"Error starting game: {e}")
                                        traceback.print_exc()
                                else:
                                    # Game is already full
                                    print(f"Game {session_name} is already full")
                                    await self.send_message(client, {
                                        "type": "error",
                                        "message": "Game is already full"
                                    })
                            else:
                                # Game does not exist
                                print(f"Game session {session_id} no longer exists")
                                await self.send_message(client, {
                                    "type": "error",
                                    "message": "Game no longer exists"
                                })

                                # Clean up the reference
                                if session_name in self.game_sessions:
                                    del self.game_sessions[session_name]
                                if session_name in self.available_games:
                                    self.available_games.remove(session_name)
                        else:
                            # Join random game
                            print(f"Invalid game or no game selected: {session_name}")
                            await self.send_message(client, {
                                "type": "error",
                                "message": "Invalid game or no game selected"
                            })

                    # Handle cancel game request
                    elif message.get("type") == "cancel_game":
                        session_id = self.clients[client]["session_id"]
                        if session_id and session_id in self.games:
                            game = self.games[session_id]
                            if len(game["players"]) == 1 and game["players"][0] == client:
                                # Find the game name and remove it
                                game_name = None
                                for name, sid in self.game_sessions.items():
                                    if sid == session_id:
                                        game_name = name
                                        break

                                if game_name:
                                    if game_name in self.available_games:
                                        self.available_games.remove(game_name)
                                    del self.game_sessions[game_name]

                                # Remove the game
                                del self.games[session_id]

                                # Reset client's session ID
                                self.clients[client]["session_id"] = None

                                # Update available games for everyone
                                await self.broadcast_available_games()
                                print(f"Game {session_id} canceled by {client_name}")

                    # Handle list games request
                    elif message.get("type") == "list_games":
                        await self.send_available_games(client)

                    # Regular message processing
                    else:
                        await self.process_message(client, message)

            # Handle spectator
            elif client_type == "spectator":
                # Show available games to spectate
                await self.send_available_games(client)

                # Continue processing spectator messages
                while True:
                    data = await asyncio.get_event_loop().sock_recv(client, 4096)  # Increased buffer size
                    if not data:
                        break

                    message = json.loads(data.decode())
                    print(f"Received from spectator {client_name}: {message}")

                    if message.get("type") == "list_games":
                        await self.send_available_games(client)

                    elif message.get("type") == "spectate_game":
                        session_name = message.get("session_name")
                        if session_name and session_name in self.game_sessions:
                            session_id = self.game_sessions[session_name]
                            if session_id in self.games:
                                # Add spectator to the game
                                game = self.games[session_id]
                                game["spectators"].append(client)
                                self.clients[client]["session_id"] = session_id

                                # Send current game state
                                await self.send_message(client, {
                                    "type": "board",
                                    "fen": game["board"].fen(),
                                    "timers": game["timers"]
                                })

                                # Notify players about spectator
                                await self.broadcast_message(session_id, {
                                    "type": "chat",
                                    "message": f"{client_name} is now spectating the game.",
                                    "sender": "System"
                                })
                            else:
                                await self.send_message(client, {
                                    "type": "error",
                                    "message": "Game no longer exists"
                                })
                        else:
                            await self.send_message(client, {
                                "type": "error",
                                "message": "Invalid game selected"
                            })
                    else:
                        await self.process_message(client, message)

        except Exception as e:
            print(f"Error with client: {e}")
            traceback.print_exc()
        finally:
            await self.disconnect_client(client)

    # Send available games list to all waiting clients
    async def broadcast_available_games(self):
        print(f"Broadcasting available games: {self.available_games}")
        try:
            for client in list(self.clients.keys()):
                if client in self.clients and self.clients[client]["session_id"] is None:  # Client not in a game yet
                    await self.send_available_games(client)
        except Exception as e:
            print(f"Error broadcasting available games: {e}")

    # Send available games to specific client
    async def send_available_games(self, client):
        try:
            active_games = []
            is_spectator = client in self.clients and self.clients[client]["type"] == "spectator"

            # For regular players, use the available_games list (games waiting for players)
            if not is_spectator:
                for game_name in self.available_games:
                    if game_name in self.game_sessions:
                        session_id = self.game_sessions[game_name]
                        if session_id in self.games:
                            game = self.games[session_id]
                            # Only include games that have space for another player
                            if len(game["players"]) < 2:
                                active_games.append({
                                    "name": game_name,
                                    "players": len(game["players"])
                                })
            # For spectators, include ALL active games from game_sessions
            else:
                for game_name, session_id in list(self.game_sessions.items()):
                    if session_id in self.games:
                        game = self.games[session_id]
                        # Include both waiting and active games for spectators
                        active_games.append({
                            "name": game_name,
                            "players": len(game["players"])
                        })

            print(f"Sending available games to client: {active_games}")
            await self.send_message(client, {
                "type": "available_games",
                "games": active_games
            })
        except Exception as e:
            print(f"Error sending available games: {e}")
            traceback.print_exc()

    # Lobby mein players ko match karo
    async def matchmake(self, specific_game=None):
        try:
            # If specific game is requested, try to match for that game
            if specific_game and specific_game in self.game_sessions:
                session_id = self.game_sessions[specific_game]

                # Check if this game exists but needs another player
                if session_id in self.games:
                    game = self.games[session_id]
                    if len(game["players"]) < 2 and len(self.lobby) > 0:
                        # Get the next player from lobby
                        player = None
                        for client in self.lobby:
                            if client in self.clients and self.clients[client]["session_id"] is None:
                                player = client
                                break

                        if player:
                            # Add the player to the game
                            black = player  # Second player is black
                            self.lobby.remove(black)
                            white = game["players"][0]  # First player is white

                            # Update the game with the second player
                            game["players"].append(black)
                            white_name = self.clients[white]["name"]
                            black_name = self.clients[black]["name"]
                            game["player_names"] = [white_name, black_name]
                            self.clients[black]["session_id"] = session_id

                            # FIXED: First establish connection and game information
                            try:
                                # Send start messages to both players first
                                await self.send_message(white, {
                                    "type": "start",
                                    "color": "white",
                                    "fen": game["board"].fen(),
                                    "opponent_name": black_name
                                })

                                await self.send_message(black, {
                                    "type": "start",
                                    "color": "black",
                                    "fen": game["board"].fen(),
                                    "opponent_name": white_name
                                })

                                # Small delay to ensure start messages are processed
                                await asyncio.sleep(0.2)

                                # Now explicitly send the board state to both players
                                await self.send_message(white, {
                                    "type": "board",
                                    "fen": game["board"].fen(),
                                    "timers": game["timers"]
                                })

                                await self.send_message(black, {
                                    "type": "board",
                                    "fen": game["board"].fen(),
                                    "timers": game["timers"]
                                })

                                # Update the available games
                                if specific_game in self.available_games:
                                    self.available_games.remove(specific_game)
                                await self.broadcast_available_games()

                                # Start the timer
                                asyncio.create_task(self.manage_timer(session_id))

                                # Send game start message
                                await self.broadcast_message(session_id, {
                                    "type": "chat",
                                    "message": random.choice(self.game_start_messages),
                                    "sender": "System"
                                })
                            except Exception as e:
                                print(f"Error during matchmaking: {e}")
                                traceback.print_exc()
                    return

            # Jab 2 players ho, ek game session start karo (automatic matchmaking)
            if len(self.lobby) >= 2:
                white = self.lobby.pop(0)
                black = self.lobby.pop(0)
                self.session_counter += 1
                session_id = self.session_counter

                # Create a name for this game
                session_name = f"Game_{session_id}"
                self.game_sessions[session_name] = session_id

                # Get player names
                white_name = self.clients[white]["name"]
                black_name = self.clients[black]["name"]

                # Game session initialize karo
                self.games[session_id] = {
                    "board": chess.Board(),
                    "players": [white, black],
                    "player_names": [white_name, black_name],
                    "spectators": [],
                    "timers": {"white": 600, "black": 600},  # 10 minutes each
                    "last_move_time": time.time(),
                    "active_player": white
                }
                self.clients[white]["session_id"] = session_id
                self.clients[black]["session_id"] = session_id

                try:
                    # FIXED: First establish connection and game information
                    # Send start messages to both players first
                    await self.send_message(white, {
                        "type": "start",
                        "color": "white",
                        "fen": chess.Board().fen(),
                        "opponent_name": black_name
                    })

                    await self.send_message(black, {
                        "type": "start",
                        "color": "black",
                        "fen": chess.Board().fen(),
                        "opponent_name": white_name
                    })

                    # Small delay to ensure start messages are processed
                    await asyncio.sleep(0.2)

                    # Now explicitly send the board state to both players
                    await self.send_message(white, {
                        "type": "board",
                        "fen": self.games[session_id]["board"].fen(),
                        "timers": self.games[session_id]["timers"]
                    })

                    await self.send_message(black, {
                        "type": "board",
                        "fen": self.games[session_id]["board"].fen(),
                        "timers": self.games[session_id]["timers"]
                    })

                    print(f"Starting game session {session_id} with {white_name} (White) vs {black_name} (Black)")

                    # Broadcast game start message
                    await self.broadcast_message(session_id, {
                        "type": "chat",
                        "message": random.choice(self.game_start_messages),
                        "sender": "System"
                    })

                    # Update available games
                    await self.broadcast_available_games()

                    # Timer task start karo
                    asyncio.create_task(self.manage_timer(session_id))
                except Exception as e:
                    print(f"Error starting matched game: {e}")
                    traceback.print_exc()
        except Exception as e:
            print(f"Error in matchmaking: {e}")
            traceback.print_exc()

    # Client ke messages process karo
    async def process_message(self, client, message):
        try:
            # If client isn't in a game yet, we handle it elsewhere
            if client not in self.clients or not self.clients[client]["session_id"]:
                # Special handling for list_games request
                if message.get("type") == "list_games":
                    await self.send_available_games(client)
                return

            session_id = self.clients[client]["session_id"]
            if not session_id or session_id not in self.games:
                print(f"Client not in game session: {session_id}")
                return

            game = self.games[session_id]
            client_name = self.clients[client]["name"]

            if message["type"] == "move":
                # Move validate karo
                move = message["move"]
                board = game["board"]
                print(f"Processing move: {move} from {client_name}")
                try:
                    # Check if it's this player's turn
                    player_color = "white" if client == game["players"][0] else "black"
                    active_color = "white" if game["active_player"] == game["players"][0] else "black"

                    if player_color != active_color:
                        await self.send_message(client, {"type": "error", "message": "Not your turn"})
                        return

                    # Record the move and piece for commentary
                    piece_moved = board.piece_at(chess.parse_square(move[:2]))
                    piece_name = self.get_piece_name(piece_moved)
                    is_capture = board.piece_at(chess.parse_square(move[2:4])) is not None

                    # Make the move
                    board.push_uci(move)

                    # Game state update karo
                    game["last_move_time"] = time.time()
                    game["active_player"] = game["players"][1] if game["active_player"] == game["players"][0] else game["players"][0]

                    # Sabko updated state bhejo
                    await self.broadcast_game_state(session_id)

                    # Occasionally add commentary about the move
                    if random.random() < 0.3:  # 30% chance
                        move_type = "captures" if is_capture else "moves"
                        comment = f"{client_name}'s {piece_name} {move_type} to {move[2:4]}. {random.choice(self.move_comments)}"
                        await self.broadcast_message(session_id, {
                            "type": "chat",
                            "message": comment,
                            "sender": "ChatBot"
                        })

                    # Check for game end
                    if board.is_game_over():
                        result = board.result()
                        result_message = "Game drawn!" if result == "1/2-1/2" else f"{'White' if result == '1-0' else 'Black'} wins!"

                        await self.broadcast_message(session_id, {"type": "game_over", "result": result})

                        # Send a game summary message
                        await self.broadcast_message(session_id, {
                            "type": "chat",
                            "message": f"Game Over: {result_message}",
                            "sender": "System"
                        })

                        # Clean up the game after a short delay
                        asyncio.create_task(self.cleanup_game(session_id, 10))  # Clean up after 10 seconds

                    # Check for check or checkmate for announcements
                    elif board.is_check():
                        in_check = "Black" if board.turn == chess.BLACK else "White"
                        await self.broadcast_message(session_id, {
                            "type": "chat",
                            "message": f"{in_check} is in check!",
                            "sender": "System"
                        })

                except ValueError as e:
                    # Invalid move ka error bhejo
                    print(f"Invalid move: {move}, error: {e}")
                    await self.send_message(client, {"type": "error", "message": "Invalid move"})

            elif message["type"] == "chat":
                # Handle ChatBot messages differently from player messages
                if "sender" in message and message["sender"] == "ChatBot":
                    # This is a chatbot message from the client
                    sender = "ChatBot"
                else:
                    # This is a regular player/spectator message
                    client_role = "Player" if self.clients[client]["type"] == "player" else "Spectator"
                    sender = f"{client_name} ({client_role})"

                # Chat message ko broadcast karo - make sure all clients see this
                print(f"Broadcasting chat from {sender}: {message['message']}")

                # Create properly formatted chat message with consistent fields
                chat_message = {
                    "type": "chat",
                    "message": message["message"],
                    "sender": sender
                }

                # Make sure to broadcast to ALL clients in this game session
                await self.broadcast_message(session_id, chat_message)

            elif message["type"] == "refresh":
                # Client asked for a refresh of the game state
                await self.broadcast_game_state(session_id)
        except Exception as e:
            print(f"Error processing message: {e}")
            traceback.print_exc()

    # Clean up a game after it ends
    async def cleanup_game(self, session_id, delay=10):
        await asyncio.sleep(delay)
        try:
            if session_id in self.games:
                # Find and remove the game session name
                for name, sid in list(self.game_sessions.items()):
                    if sid == session_id:
                        if name in self.available_games:
                            self.available_games.remove(name)
                        del self.game_sessions[name]
                        break

                # Remove the game
                del self.games[session_id]
                print(f"Cleaned up game session {session_id}")
        except Exception as e:
            print(f"Error cleaning up game: {e}")

    # Get the name of a chess piece for commentary
    def get_piece_name(self, piece):
        if not piece:
            return "Pawn"

        piece_names = {
            'p': "Pawn",
            'n': "Knight",
            'b': "Bishop",
            'r': "Rook",
            'q': "Queen",
            'k': "King"
        }
        return piece_names.get(piece.symbol().lower(), "Piece")

    # Game state sabko bhejo
    async def broadcast_game_state(self, session_id):
        if session_id not in self.games:
            return

        game = self.games[session_id]
        message = {
            "type": "board",
            "fen": game["board"].fen(),
            "timers": game["timers"]
        }

        try:
            # Send to each client individually to handle any errors
            for client in game["players"] + game["spectators"]:
                if client in self.clients:  # Make sure client is still connected
                    await self.send_message(client, message)
        except Exception as e:
            print(f"Error in broadcast_game_state: {e}")
            traceback.print_exc()

    # Message sabko bhejo
    async def broadcast_message(self, session_id, message):
        print(f"Broadcasting to session {session_id}: {message}")  # Debug print
        if session_id not in self.games:
            return

        game = self.games[session_id]
        for client in game["players"] + game["spectators"]:
            if client in self.clients:  # Make sure client is still connected
                await self.send_message(client, message)

    # Timer manage karo
    async def manage_timer(self, session_id):
        try:
            game = self.games[session_id]
            last_update_time = time.time()

            while session_id in self.games and not game["board"].is_game_over():
                current_time = time.time()
                active_player = game["active_player"]
                elapsed = current_time - last_update_time
                last_update_time = current_time

                if len(game["players"]) < 2:
                    # Don't start timer until both players joined
                    await asyncio.sleep(1)
                    continue

                active_color = "white" if active_player == game["players"][0] else "black"
                game["timers"][active_color] -= elapsed

                # Low time warning at 30 seconds
                if 29 < game["timers"][active_color] < 31:
                    low_time_player = game["player_names"][0] if active_color == "white" else game["player_names"][1]
                    await self.broadcast_message(session_id, {
                        "type": "chat",
                        "message": f"{low_time_player} has less than 30 seconds remaining!",
                        "sender": "System"
                    })

                if game["timers"][active_color] <= 0:
                    # Time out, game over
                    winner = "black" if active_color == "white" else "white"
                    winner_name = game["player_names"][1] if active_color == "white" else game["player_names"][0]

                    await self.broadcast_message(session_id, {
                        "type": "game_over",
                        "result": "Time out",
                        "winner": winner
                    })

                    await self.broadcast_message(session_id, {
                        "type": "chat",
                        "message": f"Game Over: {winner_name} wins on time!",
                        "sender": "System"
                    })

                    # Clean up the game after a short delay
                    asyncio.create_task(self.cleanup_game(session_id, 10))
                    break

                await self.broadcast_game_state(session_id)
                await asyncio.sleep(1)
        except Exception as e:
            print(f"Error in timer: {e}")
            traceback.print_exc()

    # Client ko message bhejo
    async def send_message(self, client, message):
        try:
            # Convert message to JSON and encode it
            data = json.dumps(message).encode()
            # Add message size for better debugging
            print(f"Sending message type: {message['type']}, size: {len(data)} bytes")
            # Send the full message at once
            await asyncio.get_event_loop().sock_sendall(client, data)
        except Exception as e:
            print(f"Error sending message: {e}")
            traceback.print_exc()
            await self.disconnect_client(client)

    # Client disconnect handle karo
    async def disconnect_client(self, client):
        if client in self.clients:
            client_name = self.clients[client]["name"]
            session_id = self.clients[client]["session_id"]

            if session_id and session_id in self.games:
                game = self.games[session_id]

                if client in game["players"]:
                    player_index = game["players"].index(client)

                    # Store disconnected player info for possible reconnection
                    self.disconnected_players[client_name] = {
                        "session_id": session_id,
                        "player_index": player_index,
                        "disconnect_time": time.time()
                    }

                    # Notify other players about disconnection
                    await self.broadcast_message(session_id, {
                        "type": "chat",
                        "message": f"{client_name} has disconnected. They have 2 minutes to reconnect.",
                        "sender": "System"
                    })

                    # Start a timer to clean up if player doesn't reconnect
                    asyncio.create_task(self.handle_disconnected_player(client_name, session_id))

                elif client in game["spectators"]:
                    game["spectators"].remove(client)

                    # Notify about spectator leaving
                    await self.broadcast_message(session_id, {
                        "type": "chat",
                        "message": f"{client_name} has stopped spectating.",
                        "sender": "System"
                    })

            if client in self.lobby:
                self.lobby.remove(client)

            del self.clients[client]
            try:
                client.close()
            except:
                pass
            print(f"Client {client_name} disconnected")

    # Handle player disconnection with reconnection window
    async def handle_disconnected_player(self, player_name, session_id):
        await asyncio.sleep(120)  # 2 minute reconnection window

        try:
            # Check if player has reconnected
            if player_name in self.disconnected_players:
                print(f"Player {player_name} did not reconnect within the time limit")

                # If game still exists, end it
                if session_id in self.games:
                    game = self.games[session_id]

                    # Find which player index this was
                    disconnected_info = self.disconnected_players[player_name]
                    player_index = disconnected_info["player_index"]
                    winner_index = 1 - player_index  # The other player wins

                    # Make sure there are enough players still
                    if len(game["player_names"]) > winner_index:
                        winner_name = game["player_names"][winner_index]

                        # Notify about forfeit
                        await self.broadcast_message(session_id, {
                            "type": "game_over",
                            "result": "Forfeit",
                            "winner": "white" if winner_index == 0 else "black"
                        })

                        await self.broadcast_message(session_id, {
                            "type": "chat",
                            "message": f"Game Over: {player_name} forfeited. {winner_name} wins!",
                            "sender": "System"
                        })
                    else:
                        # Just end the game if no winner
                        await self.broadcast_message(session_id, {
                            "type": "game_over",
                            "result": "Abandoned",
                        })

                    # Clean up the game
                    asyncio.create_task(self.cleanup_game(session_id))

                # Remove from disconnected players
                del self.disconnected_players[player_name]
        except Exception as e:
            print(f"Error handling disconnected player: {e}")
            traceback.print_exc()

    # Server start karo
    async def start(self):
        print("Server chal raha hai...")
        # Start the matchmaking task
        matchmaking_task = asyncio.create_task(self.run_matchmaking())
        try:
            await self.accept_connections()
        finally:
            matchmaking_task.cancel()

# Server run karo
if __name__ == "__main__":
    try:
        server = ChessServer()
        asyncio.run(server.start())
    except KeyboardInterrupt:
        print("Server stopped by user")
    except Exception as e:
        print(f"Server error: {e}")
        traceback.print_exc()  # Print detailed traceback