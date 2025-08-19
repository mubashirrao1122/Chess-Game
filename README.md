# Chess Game

A real-time multiplayer chess game built with Python, featuring a client-server architecture with Pygame for the graphical interface.

## Features

- **Multiplayer Support**: Real-time online chess matches between two players
- **Spectator Mode**: Watch ongoing games as a spectator
- **Reconnection System**: Players can reconnect to ongoing games if disconnected
- **Game Lobby**: Join available games or create new ones
- **Chess Engine**: Full chess rule implementation using the `python-chess` library
- **Visual Interface**: Beautiful Pygame-based GUI with chess piece graphics
- **Sound Effects**: Audio feedback for moves, captures, and game events
- **Chat System**: In-game communication between players

## Requirements

- Python 3.7+
- pygame
- python-chess

## Installation

1. Clone this repository:
```bash
git clone https://github.com/mubashirrao1122/chess-game.git
cd chess-game
```

2. Create a virtual environment (recommended):
```bash
python -m venv chess_env
source chess_env/bin/activate  # On Windows: chess_env\Scripts\activate
```

3. Install required packages:
```bash
pip install pygame python-chess
```

## How to Play

### Starting the Server

1. Run the server first:
```bash
python server.py
```
The server will start on `127.0.0.1:5556` by default.

### Starting the Client

1. Run the client:
```bash
python client.py
```

2. The game will connect to the server and you can:
   - Join an existing game
   - Create a new game
   - Spectate ongoing matches

### Game Controls

- **Mouse**: Click and drag to move pieces
- **Keyboard**: Use standard chess notation for moves
- **Escape**: Exit the game

## Project Structure

```
chess-game/
├── client.py          # Client-side game logic and UI
├── server.py          # Server-side game management
├── assets/           # Game assets
│   ├── pieces/       # Chess piece images
│   ├── board.png     # Chess board image
│   ├── font.ttf      # Game font
│   └── sounds/       # Sound effects
└── README.md         # This file
```

## Technical Details

- **Architecture**: Client-Server model using TCP sockets
- **Game Engine**: Python-chess library for chess logic
- **Graphics**: Pygame for rendering and user interface
- **Networking**: Asynchronous socket communication
- **Data Format**: JSON for client-server communication

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add some amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is open source and available under the [MIT License](LICENSE).

## Author

Created by Mubashir

## Acknowledgments

- Chess piece graphics from various open-source chess sets
- Sound effects from freesound.org

- Built with Python, Pygame, and python-chess
