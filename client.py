# Ye client hai jo server se connect karta hai aur chess game ka UI deta hai
import socket
import asyncio
import json
import chess
import pygame
import sys
import os
import random
import time
import traceback

# Client class jo game aur UI handle karega
class ChessClient:
    def __init__(self, host='127.0.0.1', port=5556, client_type="player"):
        # Socket initialize karo
        self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.client.connect((host, port))
            self.client.setblocking(False)
        except ConnectionRefusedError:
            print(f"Could not connect to server at {host}:{port}. Make sure server is running.")
            pygame.quit()
            sys.exit(1)
        
        self.client_type = client_type
        self.session_id = None
        self.color = None
        self.board = chess.Board()
        self.opponent_name = "Opponent"
        self.player_name = f"Player_{random.randint(1000, 9999)}"
        
        # Pygame initialize karo
        pygame.init()
        self.screen = pygame.display.set_mode((1000, 600))
        pygame.display.set_caption("Multiplayer Chess Game")
        
        # State tracking
        self.state = "menu"  # menu, create_game, join_game, waiting, playing
        self.available_games = []
        self.game_name_input = ""
        self.selected_game = None
        self.last_refresh_time = 0
        self.refreshing = False
        
        # Assets load karo - using relative paths
        try:
            # Create assets directories if they don't exist
            os.makedirs("assets/pieces", exist_ok=True)
            
            # Try to load the board image, generate a basic one if it doesn't exist
            try:
                self.board_img = pygame.image.load(os.path.join("assets", "board.png"))
            except FileNotFoundError:
                print("Board image not found. Generating a basic one...")
                self.board_img = pygame.Surface((480, 480))
                for i in range(8):
                    for j in range(8):
                        color = (240, 217, 181) if (i + j) % 2 == 0 else (148, 111, 81)
                        pygame.draw.rect(self.board_img, color, (i * 60, j * 60, 60, 60))
                pygame.image.save(self.board_img, os.path.join("assets", "board.png"))

            self.board_img = pygame.transform.scale(self.board_img, (480, 480))
            self.pieces = self.load_pieces()
            
            # Try to load font, use system default if not available
            try:
                self.font = pygame.font.Font(os.path.join("assets", "font.ttf"), 20)
                self.small_font = pygame.font.Font(os.path.join("assets", "font.ttf"), 16)
                self.large_font = pygame.font.Font(os.path.join("assets", "font.ttf"), 32)
            except FileNotFoundError:
                print("Font file not found. Using system default font.")
                self.font = pygame.font.SysFont("Arial", 20)
                self.small_font = pygame.font.SysFont("Arial", 16)
                self.large_font = pygame.font.SysFont("Arial", 32)
            
            # UI Colors
            self.DARK_BLUE = (25, 40, 65)
            self.LIGHT_BLUE = (40, 70, 120)
            self.HIGHLIGHT = (255, 240, 0, 120)
            self.WHITE = (255, 255, 255)
            self.BLACK = (0, 0, 0)
            self.GRAY = (150, 150, 150)
            self.LIGHT_GRAY = (200, 200, 200)
            self.TEXT_COLOR = (220, 220, 220)
            self.GOLD = (212, 175, 55)
            self.GREEN = (34, 139, 34)
            self.RED = (178, 34, 34)
            
            # Load sound effects with fallback for missing files
            try:
                pygame.mixer.init()
                
                # Create dummy silent sound as fallback
                dummy_sound = pygame.mixer.Sound(buffer=bytearray([]))
                
                # Try to load each sound, use dummy if missing
                try:
                    self.move_sound = pygame.mixer.Sound(os.path.join("assets", "move.wav"))
                except:
                    print("Warning: move.wav sound file not found. Using silent sound.")
                    self.move_sound = dummy_sound
                    
                try:
                    self.capture_sound = pygame.mixer.Sound(os.path.join("assets", "capture.wav"))
                except:
                    print("Warning: capture.wav sound file not found. Using silent sound.")
                    self.capture_sound = dummy_sound
                    
                try:
                    self.notification_sound = pygame.mixer.Sound(os.path.join("assets", "notification.wav"))
                except:
                    print("Warning: notification.wav sound file not found. Using silent sound.")
                    self.notification_sound = dummy_sound
                    
            except:
                print("Warning: Audio system unavailable. Sounds disabled.")
                # Create dummy class that does nothing when played
                class DummySound:
                    def play(self): pass
                self.move_sound = DummySound()
                self.capture_sound = DummySound()
                self.notification_sound = DummySound()
            
        except Exception as e:
            print(f"Error setting up assets: {e}")
            print("Make sure you have the assets directory with required files")
            pygame.quit()
            sys.exit(1)
            
        # Game state variables
        self.selected_square = None
        self.chat_messages = []
        self.chat_input = ""
        self.timers = {"white": 600, "black": 600}  # Default 10 minutes each
        self.game_over = False
        self.legal_moves_for_selected = []
        self.last_chat_time = 0
        self.show_chatbot_button = True
        self.chatbot_active = False
        self.chatbot_cooldown = 0
        
        # Button dimensions for menu
        self.buttons = {
            "create_game": pygame.Rect(400, 200, 200, 50),
            "join_game": pygame.Rect(400, 270, 200, 50),
            "spectate": pygame.Rect(400, 340, 200, 50),
            "back": pygame.Rect(400, 500, 200, 50),
            "create_confirm": pygame.Rect(600, 230, 150, 40),
            "join_confirm": pygame.Rect(600, 450, 150, 40),
            "refresh": pygame.Rect(430, 380, 140, 40)
        }
        
        # Chatbot functionality
        self.chatbot_responses = [
            "Good move!",
            "Interesting strategy you're using!",
            "I would have moved differently.",
            "Watch out for your king!",
            "Your pieces are well positioned now.",
            "That's a clever tactic!",
            "Are you planning a checkmate soon?",
            "Your opponent seems nervous.",
            "Have you considered castling?",
            "Remember to control the center of the board!",
            "Knights are powerful in closed positions.",
            "Try to develop all your pieces early.",
            "Good luck with your game!"
        ]
        
        self.game_tips = [
            "Tip: Control the center of the board.",
            "Tip: Develop your knights and bishops early.",
            "Tip: Castle your king to safety.",
            "Tip: Connect your rooks by clearing the back rank.",
            "Tip: Don't bring your queen out too early.",
            "Tip: Pawns are stronger when they support each other.",
            "Tip: Knights are powerful in closed positions.",
            "Tip: Bishops are powerful in open positions.",
            "Tip: Avoid moving the same piece multiple times in the opening.",
            "Tip: Look for tactical opportunities like forks and pins."
        ]
        
        print(f"Client initialized as {client_type}, connecting to {host}:{port}")

    def load_pieces(self):
        pieces = {}
        # Map of chess symbol to piece name
        piece_map = {
            'p': 'pawn',
            'n': 'knight',
            'b': 'bishop',
            'r': 'rook',
            'q': 'queen',
            'k': 'king'
        }
        
        # Check if pieces directory exists
        if not os.path.exists(os.path.join("assets", "pieces")):
            os.makedirs(os.path.join("assets", "pieces"), exist_ok=True)
        
        for color in ["w", "b"]:
            for piece in ["pawn", "knight", "bishop", "rook", "queen", "king"]:
                name = f"{color}_{piece}"
                filepath = os.path.join("assets", "pieces", f"{name}.png")
                
                # Check if piece image exists, create basic one if it doesn't
                if not os.path.exists(filepath):
                    print(f"Creating basic image for {name}")
                    img = pygame.Surface((60, 60), pygame.SRCALPHA)
                    bg_color = (255, 255, 255) if color == "w" else (0, 0, 0)
                    text_color = (0, 0, 0) if color == "w" else (255, 255, 255)
                    pygame.draw.circle(img, bg_color, (30, 30), 25)
                    font = pygame.font.SysFont("Arial", 24)
                    letter = piece[0].upper()
                    text = font.render(letter, True, text_color)
                    img.blit(text, (25, 20))
                    pygame.image.save(img, filepath)
                
                try:
                    img = pygame.image.load(filepath)
                    img = pygame.transform.scale(img, (60, 60))
                    pieces[name] = img
                except Exception as e:
                    print(f"Error loading piece image for {name}.png: {e}")
                    # Create a fallback colored square for missing pieces
                    img = pygame.Surface((60, 60))
                    img.fill((255, 0, 0) if color == "w" else (0, 0, 255))
                    pieces[name] = img
        
        # Add short symbol references to the same images
        for color in ["w", "b"]:
            for symbol, piece_name in piece_map.items():
                if f"{color}_{piece_name}" in pieces:
                    pieces[f"{color}_{symbol}"] = pieces[f"{color}_{piece_name}"]
                
        return pieces

    async def receive_messages(self):
        await self.send_message({"type": self.client_type, "name": self.player_name})
        while True:
            try:
                data = await asyncio.get_event_loop().sock_recv(self.client, 4096)
                if not data:
                    print("Server disconnected")
                    self.chat_messages.append("Server disconnected. Please restart game.")
                    return

                # Try to parse the message
                try:
                    message = json.loads(data.decode())
                    print(f"Received message: {message}")
                    self.process_message(message)
                except json.JSONDecodeError:
                    print("Received malformed JSON, discarding")
                    print(f"Raw data: {data.decode()}")

            except ConnectionResetError:
                print("Connection reset by server")
                self.chat_messages.append("Connection to server lost. Please restart game.")
                break
            except Exception as e:
                print(f"Error receiving message: {e}")
                traceback.print_exc()
                break

    def process_message(self, message):
        print(f"Processing message: {message}")  # Debug print

        if message["type"] == "available_games":
            self.refreshing = False  # Reset refreshing flag
            self.available_games = message["games"]
            if self.client_type == "spectator" and self.state == "menu":
                self.state = "join_game"

        elif message["type"] == "game_created":
            self.chat_messages.append(f"Game '{message['session_name']}' created. Waiting for opponent...")
            self.state = "waiting"
            # First refresh after creating a game
            self.refresh_game_list()

        elif message["type"] == "start":
            # Game start hua, color aur board set karo
            self.color = message["color"]
            self.board = chess.Board(message["fen"])
            if "opponent_name" in message:
                self.opponent_name = message["opponent_name"]
            print(f"Game started, playing as {self.color} against {self.opponent_name}")
            self.chat_messages.append(f"Game started! You are playing as {self.color.capitalize()}")
            self.chat_messages.append(random.choice(self.game_tips))
            self.state = "playing"
            
            # Explicitly request board state if needed
            # This is a double-check to ensure we have the board
            asyncio.create_task(self.send_message({"type": "refresh"}))

        elif message["type"] == "reconnect":
            # Reconnection after disconnect
            self.color = message["color"]
            self.board = chess.Board(message["fen"])
            self.timers = message["timers"]
            if "opponent_name" in message:
                self.opponent_name = message["opponent_name"]
            self.chat_messages.append("Reconnected to your game!")
            self.state = "playing"

        elif message["type"] == "board":
            # Check if this is a move (not just a timer update)
            old_fen = self.board.fen() if self.board else None
            new_board = chess.Board(message["fen"])

            # Play sound for moves
            if old_fen and old_fen.split(' ')[0] != new_board.fen().split(' ')[0]:
                # This is an actual move, not just a timer update
                last_move = None
                if new_board.move_stack:
                    last_move = new_board.peek()

                # Play appropriate sound
                if last_move and new_board.is_capture(last_move):
                    self.capture_sound.play()
                else:
                    self.move_sound.play()

            # Board state update karo
            self.board = new_board
            self.timers = message["timers"]
            
            # Ensure the state is set to playing when we receive a board update
            if self.state != "playing":
                self.state = "playing"
                print("State changed to playing due to board update")

            # Clear selected square and legal moves when board updates
            self.selected_square = None
            self.legal_moves_for_selected = []

        elif message["type"] == "chat":
            # Simple fix to ensure chat messages display properly
            try:
                sender = message.get('sender', 'System')
                msg_text = message.get('message', 'Unknown message')
                self.chat_messages.append(f"{sender}: {msg_text}")

                # Trim if too many messages
                if len(self.chat_messages) > 12:
                    self.chat_messages.pop(0)

                # Play notification sound if appropriate
                if sender != "ChatBot" and sender != "System":
                    self.notification_sound.play()

            except Exception as e:
                print(f"Error processing chat message: {e}")
                self.chat_messages.append("Error displaying message")

        elif message["type"] == "game_over":
            # Game khatam, result show karo
            self.game_over = True
            result_text = message['result']
            if result_text == "1-0":
                result_text = "White wins!"
            elif result_text == "0-1":
                result_text = "Black wins!"
            elif result_text == "1/2-1/2":
                result_text = "Game drawn!"
            elif "winner" in message:
                result_text = f"{message['winner'].capitalize()} wins!"

            self.chat_messages.append(f"Game Over: {result_text}")

        elif message["type"] == "error":
            # Error message show karo
            self.chat_messages.append(f"Error: {message['message']}")
            
            # If error happens during join_game, refresh the game list
            if self.state == "join_game" and "no longer exists" in message.get("message", ""):
                self.refresh_game_list()

    def refresh_game_list(self):
        if not self.refreshing:
            self.refreshing = True
            self.last_refresh_time = time.time()
            asyncio.create_task(self.send_message({"type": "list_games"}))

    async def send_message(self, message):
        try:
            print(f"Sending message: {message}")
            await asyncio.get_event_loop().sock_sendall(self.client, json.dumps(message).encode())
        except ConnectionResetError:
            print("Connection reset by server when trying to send")
            self.chat_messages.append("Connection to server lost. Please restart game.")
        except Exception as e:
            print(f"Error sending message: {e}")
            try:
                self.client.close()
            except:
                pass

    def get_chatbot_response(self):
        # Generate a random chatbot response
        if self.chatbot_active and time.time() - self.chatbot_cooldown > 3:
            self.chatbot_cooldown = time.time()

            # Look at the board state
            if self.board.is_check():
                return "Your king is in check! Be careful."
            elif len(list(self.board.legal_moves)) < 5:
                return "You have very few legal moves left. Think carefully!"
            elif self.board.fullmove_number < 10:
                return random.choice(self.game_tips)
            else:
                return random.choice(self.chatbot_responses)
        return None

    def draw_menu(self):
        self.screen.fill(self.DARK_BLUE)
        
        # Title
        title_text = self.large_font.render("Multiplayer Chess Game", True, self.GOLD)
        self.screen.blit(title_text, (500 - title_text.get_width() // 2, 100))
        
        # Buttons
        self.draw_button("Create Game", self.buttons["create_game"], self.GREEN)
        self.draw_button("Join Game", self.buttons["join_game"], self.LIGHT_BLUE)
        self.draw_button("Spectate", self.buttons["spectate"], self.LIGHT_BLUE)
        
        # Player name display
        name_text = self.small_font.render(f"Your name: {self.player_name}", True, self.WHITE)
        self.screen.blit(name_text, (20, 570))
        
        # Connection info
        connection_text = self.small_font.render("Connected to server", True, self.GREEN)
        self.screen.blit(connection_text, (800, 570))

        # Version and author info
        version_text = self.small_font.render("Chess Game v1.0 (CN Lab Project)", True, self.LIGHT_GRAY)
        self.screen.blit(version_text, (10, 10))

    def draw_create_game(self):
        self.screen.fill(self.DARK_BLUE)
        
        # Title
        title_text = self.large_font.render("Create New Game", True, self.GOLD)
        self.screen.blit(title_text, (500 - title_text.get_width() // 2, 100))
        
        # Game name input
        pygame.draw.rect(self.screen, self.WHITE, (250, 230, 330, 40), 0, 5)
        name_label = self.font.render("Game Name:", True, self.WHITE)
        self.screen.blit(name_label, (250, 190))
        name_text = self.font.render(self.game_name_input, True, self.BLACK)
        self.screen.blit(name_text, (260, 238))
        
        # Display help text
        help_text = self.small_font.render("Enter a name for your game or leave blank for auto-name", True, self.LIGHT_GRAY)
        self.screen.blit(help_text, (250, 280))
        
        # Create button
        self.draw_button("Create", self.buttons["create_confirm"], self.GREEN)
        
        # Back button
        self.draw_button("Back", self.buttons["back"], self.GRAY)

    def draw_join_game(self):
        self.screen.fill(self.DARK_BLUE)
        
        # Title
        if self.client_type == "player":
            title_text = self.large_font.render("Join Game", True, self.GOLD)
        else:
            title_text = self.large_font.render("Spectate Game", True, self.GOLD)
        self.screen.blit(title_text, (500 - title_text.get_width() // 2, 100))
        
        # Refresh status indicator
        if self.refreshing:
            refresh_status = self.small_font.render("Refreshing game list...", True, self.WHITE)
            self.screen.blit(refresh_status, (500 - refresh_status.get_width() // 2, 140))
        
        # Available games list
        pygame.draw.rect(self.screen, self.LIGHT_BLUE, (250, 170, 500, 260), 0, 5)
        
        if not self.available_games:
            no_games_text = self.font.render("No games available. Try creating one!", True, self.WHITE)
            self.screen.blit(no_games_text, (500 - no_games_text.get_width() // 2, 290))
            
            # Refresh button
            refresh_rect = pygame.Rect(450, 350, 100, 30)
            pygame.draw.rect(self.screen, self.LIGHT_GRAY, refresh_rect, 0, 5)
            refresh_text = self.small_font.render("Refresh", True, self.BLACK)
            self.screen.blit(refresh_text, (refresh_rect.centerx - refresh_text.get_width()//2, 
                                          refresh_rect.centery - refresh_text.get_height()//2))
            self.buttons["refresh_small"] = refresh_rect
        else:
            list_title = self.font.render("Available Games:", True, self.WHITE)
            self.screen.blit(list_title, (280, 180))
            
            # Refresh games list button in top-right of games area
            refresh_small_rect = pygame.Rect(700, 180, 30, 30)
            pygame.draw.rect(self.screen, self.LIGHT_GRAY, refresh_small_rect, 0, 5)
            refresh_small_text = self.font.render("⟳", True, self.BLACK)
            self.screen.blit(refresh_small_text, (refresh_small_rect.centerx - refresh_small_text.get_width()//2, 
                                                refresh_small_rect.centery - refresh_small_text.get_height()//2))
            self.buttons["refresh_small"] = refresh_small_rect
            
            for i, game in enumerate(self.available_games[:6]):  # Show max 6 games
                game_rect = pygame.Rect(280, 220 + i * 40, 440, 35)
                color = self.GREEN if self.selected_game == i else self.LIGHT_GRAY
                pygame.draw.rect(self.screen, color, game_rect, 0, 5)
                
                game_text = self.font.render(f"{game['name']} ({game['players']}/2 players)", True, self.BLACK)
                self.screen.blit(game_text, (290, 228 + i * 40))
                
                # Store rect for click detection
                self.buttons[f"game_{i}"] = game_rect
        
        # Join button
        if self.client_type == "player":
            join_text = "Join"
        else:
            join_text = "Spectate"
        self.draw_button(join_text, self.buttons["join_confirm"], 
                        self.GREEN if self.selected_game is not None else self.GRAY)
        
        # Back button
        self.draw_button("Back", self.buttons["back"], self.GRAY)

    def draw_waiting(self):
        self.screen.fill(self.DARK_BLUE)
        
        # Title
        title_text = self.large_font.render("Waiting for Opponent", True, self.GOLD)
        self.screen.blit(title_text, (500 - title_text.get_width() // 2, 180))
        
        # Animated dots for waiting
        dots = "." * (int(time.time() * 2) % 4)
        waiting_text = self.font.render(f"Please wait{dots}", True, self.WHITE)
        self.screen.blit(waiting_text, (500 - waiting_text.get_width() // 2, 250))
        
        # Help text
        help_text = self.small_font.render("Another player must join for the game to start", True, self.LIGHT_GRAY)
        self.screen.blit(help_text, (500 - help_text.get_width() // 2, 290))
        
        # Auto-refresh message
        current_time = time.time()
        if current_time - self.last_refresh_time > 5:  # Auto-refresh every 5 seconds
            self.refresh_game_list()
            
        refresh_text = self.small_font.render("Automatically refreshing game list...", True, self.LIGHT_GRAY)
        self.screen.blit(refresh_text, (500 - refresh_text.get_width() // 2, 330))
        
        # Manual refresh button
        self.draw_button("Refresh", self.buttons["refresh"], self.LIGHT_BLUE)
        
        # Back button
        self.draw_button("Cancel", self.buttons["back"], self.RED)

    def draw_button(self, text, rect, color):
        pygame.draw.rect(self.screen, color, rect, 0, 10)
        button_text = self.font.render(text, True, self.WHITE)
        text_x = rect.x + (rect.width - button_text.get_width()) // 2
        text_y = rect.y + (rect.height - button_text.get_height()) // 2
        self.screen.blit(button_text, (text_x, text_y))

    def draw_board(self):
        self.screen.fill(self.DARK_BLUE)  # Background color

        # Draw main board panel
        pygame.draw.rect(self.screen, self.LIGHT_BLUE, (30, 30, 520, 540), 0, 10)
        self.screen.blit(self.board_img, (50, 50))  # Chessboard

        # Draw player information
        if self.color:
            you_text = self.font.render(f"You ({self.color.capitalize()})", True, self.WHITE)
            opponent_text = self.font.render(f"{self.opponent_name} ({('White' if self.color == 'black' else 'Black')})", True, self.WHITE)
            self.screen.blit(you_text, (50, 10))
            self.screen.blit(opponent_text, (50, 540))

        # Pieces draw karo
        for square in chess.SQUARES:
            piece = self.board.piece_at(square)
            if piece:
                piece_name = f"{'w' if piece.color else 'b'}_{piece.symbol().lower()}"
                x = 50 + (chess.square_file(square) * 60)
                y = 50 + ((7 - chess.square_rank(square)) * 60)
                if piece_name in self.pieces:
                    self.screen.blit(self.pieces[piece_name], (x, y))

        # Draw legal moves
        for move in self.legal_moves_for_selected:
            to_square = move.to_square
            to_file = chess.square_file(to_square)
            to_rank = 7 - chess.square_rank(to_square)

            # Different highlight for capture vs. regular move
            if self.board.piece_at(to_square):  # Capture
                pygame.draw.rect(self.screen, (255, 0, 0, 160),
                             (50 + to_file * 60, 50 + to_rank * 60, 60, 60), 3)
            else:  # Regular move
                pygame.draw.circle(self.screen, (0, 255, 0, 160),
                               (50 + to_file * 60 + 30, 50 + to_rank * 60 + 30), 10)

        # Selected square highlight karo
        if self.selected_square is not None:
            file = chess.square_file(self.selected_square)
            rank = 7 - chess.square_rank(self.selected_square)
            pygame.draw.rect(self.screen, self.HIGHLIGHT, (50 + file * 60, 50 + rank * 60, 60, 60), 4)

        # Draw coordinates
        for i in range(8):
            # Files (a-h)
            file_text = self.small_font.render(chr(97 + i), True, self.TEXT_COLOR)
            self.screen.blit(file_text, (80 + i * 60, 535))
            
            # Ranks (1-8)
            rank_text = self.small_font.render(str(8 - i), True, self.TEXT_COLOR)
            self.screen.blit(rank_text, (35, 80 + i * 60))

        # Chat aur timers draw karo
        self.draw_chat()
        self.draw_timers()

        # Draw game status
        if self.game_over:
            status_text = self.font.render("Game Over", True, self.GOLD)
        elif self.board.is_check():
            status_text = self.font.render("Check!", True, (255, 0, 0))
        else:
            current_player = "White" if self.board.turn else "Black"
            your_turn = (self.color == "white" and self.board.turn) or (self.color == "black" and not self.board.turn)
            status_color = self.GREEN if your_turn and not self.client_type == "spectator" else self.WHITE
            status_text = self.font.render(f"{current_player} to move", True, status_color)

        self.screen.blit(status_text, (600, 20))




    def draw_chat(self):
        # Chat panel background
        pygame.draw.rect(self.screen, self.LIGHT_BLUE, (580, 50, 390, 480), 0, 10)

        # Chat header
        pygame.draw.rect(self.screen, self.GOLD, (590, 60, 370, 30), 0, 5)
        header_text = self.font.render("Chat Room", True, self.BLACK)
        self.screen.blit(header_text, (730 - header_text.get_width()//2, 65))

        # Chat messages area
        pygame.draw.rect(self.screen, (30, 50, 80), (590, 100, 370, 370), 0, 5)

        # Draw each message with name in gold and message in white
        for i, msg in enumerate(self.chat_messages[-12:]):  # Show last 12 messages
            if ": " in msg:
                try:
                    name, content = msg.split(": ", 1)
                    name_text = self.small_font.render(name + ":", True, self.GOLD)
                    content_text = self.small_font.render(content, True, self.TEXT_COLOR)
                    self.screen.blit(name_text, (600, 110 + i * 30))
                    self.screen.blit(content_text, (600 + name_text.get_width() + 5, 110 + i * 30))
                except:
                    # Fallback if message can't be properly split
                    text = self.small_font.render(msg, True, self.TEXT_COLOR)
                    self.screen.blit(text, (600, 110 + i * 30))
            else:
                # System messages shown in light gray
                text = self.small_font.render(msg, True, self.LIGHT_GRAY)
                self.screen.blit(text, (600, 110 + i * 30))
        
        # Chat input area
        pygame.draw.rect(self.screen, self.WHITE, (590, 480, 320, 40), 0, 5)
        text = self.font.render(self.chat_input, True, self.BLACK)
        self.screen.blit(text, (600, 490))
        
        # Send button
        send_button_color = (0, 120, 0) if self.chat_input else (100, 100, 100)
        pygame.draw.rect(self.screen, send_button_color, (920, 480, 40, 40), 0, 5)
        send_text = self.font.render(">", True, self.WHITE)
        self.screen.blit(send_text, (933, 490))
        
        # Chatbot toggle button
        chatbot_color = (0, 150, 0) if self.chatbot_active else (150, 0, 0)
        pygame.draw.rect(self.screen, chatbot_color, (800, 20, 170, 25), 0, 5)
        chatbot_text = self.small_font.render("ChatBot: " + ("ON" if self.chatbot_active else "OFF"), True, self.WHITE)
        self.screen.blit(chatbot_text, (820, 22))

    def draw_timers(self):
        white_time = self.timers.get("white", 600)
        black_time = self.timers.get("black", 600)
        
        # White timer
        pygame.draw.rect(self.screen, (220, 220, 220), (350, 10, 120, 30), 0, 5)
        white_time_text = self.font.render(f"{int(white_time // 60)}:{int(white_time % 60):02d}", True, self.BLACK)
        self.screen.blit(white_time_text, (370, 15))
        
        # Black timer
        pygame.draw.rect(self.screen, (50, 50, 50), (350, 540, 120, 30), 0, 5)
        black_time_text = self.font.render(f"{int(black_time // 60)}:{int(black_time % 60):02d}", True, self.WHITE)
        self.screen.blit(black_time_text, (370, 545))

    def handle_game_click(self, pos):
        x, y = pos
        
        # Handle chatbot toggle button
        if 800 <= x <= 970 and 20 <= y <= 45:
            self.chatbot_active = not self.chatbot_active
            status = "activated" if self.chatbot_active else "deactivated"
            self.chat_messages.append(f"System: ChatBot {status}")
            return
            
        # Handle send button
        if 920 <= x <= 960 and 480 <= y <= 520 and self.chat_input:
            self.send_chat_message()
            return
        
        # Handle chat input area click
        if 590 <= x <= 910 and 480 <= y <= 520:
            # This just activates the input area, the actual typing is handled by keyboard events
            return
            
        # If game is over or we're a spectator, don't handle board clicks
        if self.game_over or (self.client_type == "spectator"):
            return
        
        # Handle board clicks
        if 50 <= x <= 530 and 50 <= y <= 530:
            file = (x - 50) // 60
            rank = 7 - ((y - 50) // 60)
            square = chess.square(file, rank)
            
            # Debug print
            print(f"Clicked square: {chess.square_name(square)}")
            
            # Check if it's our turn
            our_turn = (self.color == "white" and self.board.turn) or (self.color == "black" and not self.board.turn)
            if not our_turn:
                self.chat_messages.append("System: It's not your turn")
                return
            
            if self.selected_square is None:
                piece = self.board.piece_at(square)
                if piece:
                    # Check if this is player's piece
                    piece_color = piece.color  # True for white, False for black
                    my_color = (self.color == "white")  # True for white, False for black
                    
                    if piece_color == my_color:
                        self.selected_square = square
                        
                        # Find all legal moves for this piece
                        self.legal_moves_for_selected = [
                            move for move in self.board.legal_moves 
                            if move.from_square == square
                        ]
                        
                        print(f"Selected: {chess.square_name(square)}")
            else:
                # If user clicks the same square, deselect it
                if square == self.selected_square:
                    self.selected_square = None
                    self.legal_moves_for_selected = []
                    return
                
                # Try to make a move
                move = chess.Move(self.selected_square, square)
                print(f"Attempting move: {move.uci()}")
                
                if move in self.board.legal_moves:
                    print(f"Sending move: {move.uci()}")
                    # Move server ko bhejo
                    asyncio.create_task(self.send_message({"type": "move", "move": move.uci()}))
                    
                    # If chatbot is active, sometimes respond to moves
                    if self.chatbot_active and random.random() < 0.3:
                        self.send_chatbot_message()
                
                # Clear selection
                self.selected_square = None
                self.legal_moves_for_selected = []

    def handle_menu_click(self, pos):
        x, y = pos
        
        if self.state == "menu":
            if self.buttons["create_game"].collidepoint(x, y) and self.client_type == "player":
                self.state = "create_game"
                
            elif self.buttons["join_game"].collidepoint(x, y) and self.client_type == "player":
                self.state = "join_game"
                # Request available games
                self.refresh_game_list()
                
            elif self.buttons["spectate"].collidepoint(x, y):
                self.client_type = "spectator"
                self.state = "join_game"
                # Request available games
                self.refresh_game_list()
                
        elif self.state == "create_game":
            if self.buttons["create_confirm"].collidepoint(x, y):
                game_name = self.game_name_input if self.game_name_input else f"Game_{self.player_name}"
                asyncio.create_task(self.send_message({
                    "type": "create_game",
                    "session_name": game_name
                }))
                
            elif self.buttons["back"].collidepoint(x, y):
                self.state = "menu"
                
        elif self.state == "join_game":
            # Check for game list refresh button
            if "refresh_small" in self.buttons and self.buttons["refresh_small"].collidepoint(x, y):
                self.refresh_game_list()
                return
                
            # Check if a game in the list was clicked
            for i, game in enumerate(self.available_games[:6]):
                if f"game_{i}" in self.buttons and self.buttons[f"game_{i}"].collidepoint(x, y):
                    self.selected_game = i
                    print(f"Selected game: {game['name']}")
                    break
                    
            # Check join button
            if self.buttons["join_confirm"].collidepoint(x, y) and self.selected_game is not None:
                if self.selected_game < len(self.available_games):
                    selected_game_name = self.available_games[self.selected_game]["name"]
                    
                    if self.client_type == "player":
                        # Join as player
                        print(f"Joining game: {selected_game_name}")
                        asyncio.create_task(self.send_message({
                            "type": "join_game",
                            "session_name": selected_game_name
                        }))
                    else:
                        # Join as spectator
                        asyncio.create_task(self.send_message({
                            "type": "spectate_game",
                            "session_name": selected_game_name
                        }))
                else:
                    # Invalid selection
                    print("Invalid game selection")
                    self.selected_game = None
                    
            elif self.buttons["back"].collidepoint(x, y):
                self.state = "menu"
                self.selected_game = None
                if self.client_type == "spectator":
                    self.client_type = "player"
                    
        elif self.state == "waiting":
            if self.buttons["refresh"].collidepoint(x, y):
                # Manually refresh the available games list
                self.refresh_game_list()
                
            elif self.buttons["back"].collidepoint(x, y):
                self.state = "menu"
                # Cancel game creation by telling server
                asyncio.create_task(self.send_message({
                    "type": "cancel_game"
                }))

    def handle_click(self, pos):
        if self.state == "playing":
            self.handle_game_click(pos)
        else:
            self.handle_menu_click(pos)

    def send_chat_message(self):
        if self.chat_input:
            print(f"Sending chat: {self.chat_input}")
            asyncio.create_task(self.send_message({"type": "chat", "message": self.chat_input}))
            self.chat_input = ""
            self.last_chat_time = time.time()

    def send_chatbot_message(self):
        response = self.get_chatbot_response()
        if response:
            asyncio.create_task(self.send_message({
                "type": "chat", 
                "message": response,
                "sender": "ChatBot"
            }))

    def handle_key(self, event):
        if self.state == "create_game":
            if event.key == pygame.K_RETURN:
                game_name = self.game_name_input if self.game_name_input else f"Game_{self.player_name}"
                asyncio.create_task(self.send_message({
                    "type": "create_game",
                    "session_name": game_name
                }))
            elif event.key == pygame.K_BACKSPACE:
                self.game_name_input = self.game_name_input[:-1]
            elif event.key == pygame.K_ESCAPE:
                self.state = "menu"
            elif len(self.game_name_input) < 20 and event.unicode.isprintable():
                self.game_name_input += event.unicode
        
        elif self.state == "waiting":
            if event.key == pygame.K_F5:
                # Refresh on F5
                self.refresh_game_list()
            elif event.key == pygame.K_ESCAPE:
                self.state = "menu"
                # Cancel game creation by telling server
                asyncio.create_task(self.send_message({
                    "type": "cancel_game"
                }))
                
        elif self.state == "join_game":
            if event.key == pygame.K_F5:
                # Refresh on F5
                self.refresh_game_list()
            elif event.key == pygame.K_RETURN and self.selected_game is not None:
                # Join selected game with Enter key
                selected_game_name = self.available_games[self.selected_game]["name"]
                if self.client_type == "player":
                    asyncio.create_task(self.send_message({
                        "type": "join_game",
                        "session_name": selected_game_name
                    }))
                else:
                    asyncio.create_task(self.send_message({
                        "type": "spectate_game",
                        "session_name": selected_game_name
                    }))
            elif event.key == pygame.K_ESCAPE:
                self.state = "menu"
                if self.client_type == "spectator":
                    self.client_type = "player"
                
        elif self.state == "playing":
            if event.key == pygame.K_RETURN:
                self.send_chat_message()
            elif event.key == pygame.K_BACKSPACE:
                self.chat_input = self.chat_input[:-1]
            elif event.key == pygame.K_ESCAPE:
                # Clear selected piece on Escape
                self.selected_square = None
                self.legal_moves_for_selected = []
            elif event.key == pygame.K_F5:  # Refresh with F5
                if not self.game_over:
                    asyncio.create_task(self.send_message({"type": "refresh"}))
            else:
                # Only allow reasonable chat message length
                if len(self.chat_input) < 50 and event.unicode.isprintable():
                    self.chat_input += event.unicode

    async def run(self):
        # Receive messages task start karo
        asyncio.create_task(self.receive_messages())
        clock = pygame.time.Clock()
        last_chatbot_time = time.time()
        self.last_refresh_time = time.time()
        
        # For spectator mode, immediately request game list
        if self.client_type == "spectator":
            self.refresh_game_list()
        
        while True:
            current_time = time.time()
            
            # Random chatbot tips during the game
            if self.state == "playing" and self.chatbot_active and not self.game_over and current_time - last_chatbot_time > 60:
                last_chatbot_time = current_time
                if random.random() < 0.4:  # 40% chance every minute
                    self.send_chatbot_message()
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    try:
                        self.client.close()
                    except:
                        pass
                    pygame.quit()
                    sys.exit()
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.handle_click(event.pos)
                elif event.type == pygame.KEYDOWN:
                    self.handle_key(event)
            
            # UI update karo
            if self.state == "menu":
                self.draw_menu()
            elif self.state == "create_game":
                self.draw_create_game()
            elif self.state == "join_game":
                self.draw_join_game()
            elif self.state == "waiting":
                self.draw_waiting()
            elif self.state == "playing":
                self.draw_board()
            
            pygame.display.flip()
            clock.tick(60)
            await asyncio.sleep(0)

# Client run karo
if __name__ == "__main__":
    import sys
    try:
        client_type = "player" if len(sys.argv) < 2 else sys.argv[1]
        client = ChessClient(client_type=client_type)
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("Client stopped by user")
    except Exception as e:
        print(f"Client error: {e}")
        import traceback
        traceback.print_exc()
        pygame.quit()