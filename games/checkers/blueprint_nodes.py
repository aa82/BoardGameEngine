from __future__ import annotations

from engine.blueprint import NodeExecutionResult, NodeRegistry, NodeTypeDefinition, PinSpec
from games.checkers.rules import (
    BLACK,
    COLOR_LABELS,
    RED,
    find_legal_move,
    initial_board,
    legal_moves,
    opponent,
    piece_count,
    should_promote,
)


def exec_pin(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type="exec", kind="exec")


def data_pin(pin_id: str, label: str, direction: str, data_type: str, *, required=False, default=None) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type=data_type, kind="data", required=required, default=default)


def register_checkers_nodes(registry: NodeRegistry) -> None:
    registry.register(NodeTypeDefinition(
        type_id="checkers.start_game",
        label="Initialize Checkers Board",
        category="Checkers",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=start_game,
        source="games/checkers/blueprint_nodes.py",
    ))
    registry.register(NodeTypeDefinition(
        type_id="checkers.apply_move",
        label="Apply Legal Checkers Move",
        category="Checkers",
        input_pins=[
            exec_pin("exec", "Exec", "input"),
            data_pin("move_id", "Move ID", "input", "string", required=True),
        ],
        output_pins=[
            exec_pin("then", "Then", "output"),
            data_pin("destination", "Destination", "output", "square"),
            data_pin("captured_piece_id", "Captured Piece ID", "output", "optional[string]"),
            data_pin("promoted", "Promoted", "output", "bool"),
            data_pin("piece_id", "Piece ID", "output", "string"),
        ],
        executor=apply_move,
        source="games/checkers/blueprint_nodes.py",
        description="Custom code node that validates and mutates the board only.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="checkers.analyze_resolution",
        label="Analyze Move Resolution",
        category="Checkers",
        input_pins=[
            data_pin("destination", "Destination", "input", "square", required=True),
            data_pin("captured_piece_id", "Captured Piece ID", "input", "optional[string]"),
            data_pin("promoted", "Promoted", "input", "bool", required=True),
            data_pin("piece_id", "Piece ID", "input", "string", required=True),
        ],
        output_pins=[
            data_pin("continue_jump", "Continue Jump", "output", "bool"),
            data_pin("game_over", "Game Over", "output", "bool"),
            data_pin("winner_ids", "Winner IDs", "output", "list[player_id]"),
            data_pin("winner_text", "Winner Text", "output", "string"),
            data_pin("reason", "Reason", "output", "string"),
            data_pin("destination", "Destination", "output", "square"),
            data_pin("piece_id", "Piece ID", "output", "string"),
        ],
        executor=analyze_resolution,
        pure=True,
        source="games/checkers/blueprint_nodes.py",
        description="Pure custom rule node used by the resolve subgraph.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="checkers.require_multi_jump",
        label="Require Multi Jump",
        category="Checkers",
        input_pins=[
            exec_pin("exec", "Exec", "input"),
            data_pin("destination", "Destination", "input", "square", required=True),
            data_pin("piece_id", "Piece ID", "input", "string", required=True),
        ],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=require_multi_jump,
        source="games/checkers/blueprint_nodes.py",
    ))
    registry.register(NodeTypeDefinition(
        type_id="checkers.finish_game",
        label="Finish Checkers Game",
        category="Checkers",
        input_pins=[
            exec_pin("exec", "Exec", "input"),
            data_pin("winner_ids", "Winner IDs", "input", "list[player_id]", default=[]),
            data_pin("winner_text", "Winner Text", "input", "string", required=True),
            data_pin("reason", "Reason", "input", "string", required=True),
        ],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=finish_game,
        source="games/checkers/blueprint_nodes.py",
    ))
    registry.register(NodeTypeDefinition(
        type_id="checkers.log_turn_changed",
        label="Log Checkers Turn Change",
        category="Checkers",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=log_turn_changed,
        source="games/checkers/blueprint_nodes.py",
    ))


def start_game(ctx, node, inputs):
    player_ids = list(ctx.state.players.keys())
    if len(player_ids) != 2:
        raise ValueError("چکرز دقیقاً به دو بازیکن نیاز دارد.")
    black_id, red_id = player_ids
    ctx.state.players[black_id].vars["color"] = BLACK
    ctx.state.players[red_id].vars["color"] = RED
    ctx.state.vars.update({
        "board": initial_board(),
        "color_by_user": {str(black_id): BLACK, str(red_id): RED},
        "forced_piece": None,
        "move_number": 0,
        "quiet_half_moves": 0,
        "last_move": None,
    })
    ctx.state.started = True
    ctx.setup_turn_order([black_id, red_id])
    ctx.log("checkers_game_started", {"black_user_id": black_id, "red_user_id": red_id, "source": "blueprint"})
    ctx.send_public(f"♟ بازی چکرز شروع شد. {ctx.state.players[black_id].name} با مهره‌های مشکی اولین حرکت را انجام می‌دهد.")
    ctx.emit_presentation_event("checkers_board_ready", {"black_user_id": black_id, "red_user_id": red_id})
    return NodeExecutionResult(exec_output="then")


def apply_move(ctx, node, inputs):
    if ctx.player is None:
        raise ValueError("بازیکن عضو چکرز نیست.")
    board = ctx.state.vars["board"]
    color = ctx.player.vars["color"]
    forced_square = ctx.state.vars.get("forced_piece")
    move = find_legal_move(board, color, str(inputs.get("move_id") or ""), forced_square)
    if move is None:
        raise ValueError("این حرکت دیگر مجاز نیست؛ نمای بازی را تازه کن.")
    source = move["from"]
    destination = move["to"]
    piece = board.pop(source)
    captured_square = move.get("captured")
    captured_piece = board.pop(captured_square, None) if captured_square else None
    board[destination] = piece
    promoted = False
    if not piece.get("king") and should_promote(color, destination):
        piece["king"] = True
        promoted = True
    ctx.state.vars["move_number"] = int(ctx.state.vars.get("move_number", 0)) + 1
    ctx.state.vars["quiet_half_moves"] = 0 if captured_piece else int(ctx.state.vars.get("quiet_half_moves", 0)) + 1
    move_data = {
        "move_id": move["id"],
        "piece_id": piece["id"],
        "player_id": ctx.player.user_id,
        "player_name": ctx.player.name,
        "color": color,
        "from": source,
        "to": destination,
        "captured_square": captured_square,
        "captured_piece_id": captured_piece.get("id") if captured_piece else None,
        "captured_color": captured_piece.get("color") if captured_piece else None,
        "captured_king": bool(captured_piece and captured_piece.get("king")),
        "promoted": promoted,
        "move_number": ctx.state.vars["move_number"],
    }
    ctx.state.vars["last_move"] = move_data
    ctx.log("checkers_piece_moved", move_data)
    ctx.emit_presentation_event("checkers_piece_moved", move_data)
    if captured_piece:
        ctx.send_public(f"{ctx.player.name} مهره را از {source} به {destination} برد و یک مهره گرفت.")
    else:
        ctx.send_public(f"{ctx.player.name} مهره را از {source} به {destination} برد.")
    return NodeExecutionResult(outputs={
        "destination": destination,
        "captured_piece_id": captured_piece.get("id") if captured_piece else None,
        "promoted": promoted,
        "piece_id": piece["id"],
    }, exec_output="then")


def analyze_resolution(ctx, node, inputs):
    board = ctx.state.vars["board"]
    color = ctx.player.vars["color"]
    destination = str(inputs["destination"])
    captured_piece_id = inputs.get("captured_piece_id")
    promoted = bool(inputs.get("promoted"))
    continuation = [] if promoted else legal_moves(board, color, destination)
    continue_jump = bool(captured_piece_id and continuation)
    game_over = False
    winner_ids: list[int] = []
    winner_text = ""
    reason = "next_turn"
    if not continue_jump:
        enemy_color = opponent(color)
        enemy_has_pieces = piece_count(board, enemy_color) > 0
        enemy_has_moves = bool(legal_moves(board, enemy_color)) if enemy_has_pieces else False
        if not enemy_has_pieces or not enemy_has_moves:
            game_over = True
            winner_ids = [ctx.player.user_id]
            winner_text = f"🏆 {ctx.player.name} برنده چکرز شد!"
            reason = "no_pieces" if not enemy_has_pieces else "no_legal_moves"
        elif int(ctx.state.vars.get("quiet_half_moves", 0)) >= 80:
            game_over = True
            winner_ids = []
            winner_text = "🤝 بازی پس از ۴۰ حرکت بدون گرفتن مهره مساوی شد."
            reason = "draw_40_move_rule"
    return NodeExecutionResult(outputs={
        "continue_jump": continue_jump,
        "game_over": game_over,
        "winner_ids": winner_ids,
        "winner_text": winner_text,
        "reason": reason,
        "destination": destination,
        "piece_id": str(inputs["piece_id"]),
    }, exec_output=None)


def require_multi_jump(ctx, node, inputs):
    destination = str(inputs["destination"])
    piece_id = str(inputs["piece_id"])
    ctx.state.vars["forced_piece"] = destination
    color = ctx.player.vars["color"]
    choices = [item["id"] for item in legal_moves(ctx.state.vars["board"], color, destination)]
    ctx.log("checkers_multi_jump_required", {"player_id": ctx.player.user_id, "piece_id": piece_id, "square": destination, "choices": choices})
    ctx.emit_presentation_event("checkers_multi_jump_required", {"piece_id": piece_id, "square": destination}, target_user_id=ctx.player.user_id)
    return NodeExecutionResult(exec_output="then")


def finish_game(ctx, node, inputs):
    ctx.state.vars["forced_piece"] = None
    winner_ids = [int(item) for item in (inputs.get("winner_ids") or [])]
    winner_text = str(inputs.get("winner_text") or "")
    reason = str(inputs.get("reason") or "")
    ctx.emit_presentation_event("checkers_game_finished", {
        "winner_id": winner_ids[0] if winner_ids else None,
        "winner_color": ctx.player.vars.get("color") if winner_ids else None,
        "reason": reason,
    })
    ctx.end_game(winner_ids, winner_text)
    return NodeExecutionResult(exec_output="then")


def log_turn_changed(ctx, node, inputs):
    ctx.state.vars["forced_piece"] = None
    current = ctx.state.current_player()
    if current:
        color = current.vars.get("color")
        ctx.log("checkers_turn_changed", {
            "player_id": current.user_id,
            "player_name": current.name,
            "color": color,
            "color_label": COLOR_LABELS.get(color, color),
        })
    return NodeExecutionResult(exec_output="then")
