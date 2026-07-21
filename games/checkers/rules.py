from __future__ import annotations

from typing import Any

FILES = "abcdefgh"
BOARD_SIZE = 8
BLACK = "black"
RED = "red"
COLORS = (BLACK, RED)
COLOR_LABELS = {BLACK: "مشکی", RED: "قرمز"}


def square_name(row: int, col: int) -> str:
    if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
        raise ValueError("مختصات خانه خارج از صفحه است.")
    return f"{FILES[col]}{BOARD_SIZE - row}"


def square_coords(square: str) -> tuple[int, int]:
    value = str(square or "").strip().lower()
    if len(value) != 2 or value[0] not in FILES or not value[1].isdigit():
        raise ValueError("شناسه خانه نامعتبر است.")
    col = FILES.index(value[0])
    rank = int(value[1])
    row = BOARD_SIZE - rank
    if not (0 <= row < BOARD_SIZE):
        raise ValueError("شناسه خانه خارج از صفحه است.")
    return row, col


def is_dark_square(row: int, col: int) -> bool:
    return (row + col) % 2 == 1


def opponent(color: str) -> str:
    return RED if color == BLACK else BLACK


def forward_step(color: str) -> int:
    return 1 if color == BLACK else -1


def move_directions(piece: dict[str, Any]) -> list[tuple[int, int]]:
    if piece.get("king"):
        return [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    step = forward_step(str(piece["color"]))
    return [(step, -1), (step, 1)]


def initial_board() -> dict[str, dict[str, Any]]:
    board: dict[str, dict[str, Any]] = {}
    serial = 0
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            if not is_dark_square(row, col):
                continue
            color: str | None = None
            if row <= 2:
                color = BLACK
            elif row >= 5:
                color = RED
            if color is None:
                continue
            serial += 1
            square = square_name(row, col)
            board[square] = {
                "id": f"{color}_{serial}",
                "color": color,
                "king": False,
            }
    return board


def piece_capture_moves(
    board: dict[str, dict[str, Any]],
    from_square: str,
) -> list[dict[str, Any]]:
    piece = board.get(from_square)
    if piece is None:
        return []
    row, col = square_coords(from_square)
    moves: list[dict[str, Any]] = []
    for dr, dc in move_directions(piece):
        middle_row, middle_col = row + dr, col + dc
        target_row, target_col = row + 2 * dr, col + 2 * dc
        if not (0 <= target_row < BOARD_SIZE and 0 <= target_col < BOARD_SIZE):
            continue
        if not (0 <= middle_row < BOARD_SIZE and 0 <= middle_col < BOARD_SIZE):
            continue
        middle_square = square_name(middle_row, middle_col)
        target_square = square_name(target_row, target_col)
        middle_piece = board.get(middle_square)
        if middle_piece is None or middle_piece.get("color") == piece.get("color"):
            continue
        if target_square in board:
            continue
        moves.append(
            {
                "id": f"{from_square}>{target_square}",
                "from": from_square,
                "to": target_square,
                "captured": middle_square,
                "piece_id": piece["id"],
                "is_capture": True,
            }
        )
    return moves


def piece_simple_moves(
    board: dict[str, dict[str, Any]],
    from_square: str,
) -> list[dict[str, Any]]:
    piece = board.get(from_square)
    if piece is None:
        return []
    row, col = square_coords(from_square)
    moves: list[dict[str, Any]] = []
    for dr, dc in move_directions(piece):
        target_row, target_col = row + dr, col + dc
        if not (0 <= target_row < BOARD_SIZE and 0 <= target_col < BOARD_SIZE):
            continue
        target_square = square_name(target_row, target_col)
        if target_square in board:
            continue
        moves.append(
            {
                "id": f"{from_square}>{target_square}",
                "from": from_square,
                "to": target_square,
                "captured": None,
                "piece_id": piece["id"],
                "is_capture": False,
            }
        )
    return moves


def legal_moves(
    board: dict[str, dict[str, Any]],
    color: str,
    forced_square: str | None = None,
) -> list[dict[str, Any]]:
    if color not in COLORS:
        return []

    if forced_square:
        forced_piece = board.get(forced_square)
        if forced_piece is None or forced_piece.get("color") != color:
            return []
        return piece_capture_moves(board, forced_square)

    capture_moves: list[dict[str, Any]] = []
    own_squares = [
        square for square, piece in board.items()
        if piece.get("color") == color
    ]
    for square in own_squares:
        capture_moves.extend(piece_capture_moves(board, square))
    if capture_moves:
        return capture_moves

    normal_moves: list[dict[str, Any]] = []
    for square in own_squares:
        normal_moves.extend(piece_simple_moves(board, square))
    return normal_moves


def find_legal_move(
    board: dict[str, dict[str, Any]],
    color: str,
    move_id: str,
    forced_square: str | None = None,
) -> dict[str, Any] | None:
    return next(
        (
            move for move in legal_moves(board, color, forced_square)
            if move["id"] == move_id
        ),
        None,
    )


def should_promote(color: str, square: str) -> bool:
    row, _ = square_coords(square)
    return (color == BLACK and row == BOARD_SIZE - 1) or (color == RED and row == 0)


def piece_count(board: dict[str, dict[str, Any]], color: str) -> int:
    return sum(1 for piece in board.values() if piece.get("color") == color)


def king_count(board: dict[str, dict[str, Any]], color: str) -> int:
    return sum(
        1 for piece in board.values()
        if piece.get("color") == color and piece.get("king")
    )


def move_label(move: dict[str, Any]) -> str:
    marker = " × " if move.get("is_capture") else " → "
    return f"{move['from']}{marker}{move['to']}"
