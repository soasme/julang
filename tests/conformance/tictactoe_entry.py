import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer

ROWS = [[0, 1, 2], [3, 4, 5], [6, 7, 8], [0, 3, 6], [1, 4, 7], [2, 5, 8], [0, 4, 8], [2, 4, 6]]
ANY_TURN = "--any-turn" in sys.argv
games = []


def won(moves, player):
    return any(all({"player": player, "square": q} in moves for q in row) for row in ROWS)


def status(moves):
    if won(moves, "X"):
        return "XWon"
    if won(moves, "O"):
        return "OWon"
    if len(moves) == 9:
        return "Drawn"
    return "XToMove" if len(moves) % 2 == 0 else "OToMove"


def game(text):
    if text.isascii() and text.isdigit() and int(text) < len(games):
        return games[int(text)]
    return None


def move(body):
    try:
        m = json.loads(body)
    except ValueError:
        return None
    if not isinstance(m, dict) or m.get("player") not in ("X", "O"):
        return None
    square = m.get("square")
    if type(square) is not int or not 0 <= square < 9:
        return None
    return {"player": m["player"], "square": square}


class Handler(BaseHTTPRequestHandler):
    def answer(self, code, value=None):
        body = b"" if value is None else json.dumps(value).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = self.path.split("/")
        if len(parts) == 3 and parts[1] == "games" and game(parts[2]) is not None:
            moves = game(parts[2])
            return self.answer(200, {"moves": moves, "status": status(moves)})
        self.answer(404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        parts = self.path.split("/")
        if parts == ["", "games"]:
            games.append([])
            return self.answer(201, len(games) - 1)
        if len(parts) != 4 or parts[1] != "games" or parts[3] != "moves":
            return self.answer(404)
        m = move(body)
        if m is None:
            return self.answer(400, "bad move")
        moves = game(parts[2])
        if moves is None:
            return self.answer(404)
        if status(moves) not in ("XToMove", "OToMove"):
            return self.answer(422, "GameOver")
        if not ANY_TURN and m["player"] != ("X" if len(moves) % 2 == 0 else "O"):
            return self.answer(422, "NotYourTurn")
        if any(x["square"] == m["square"] for x in moves):
            return self.answer(422, "SquareTaken")
        moves.append(m)
        self.answer(200, status(moves))

    def do_PUT(self):
        self.answer(404)

    do_PATCH = do_DELETE = do_PUT

    def log_message(self, *args):
        pass


TCPServer.allow_reuse_address = True
TCPServer(("127.0.0.1", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
