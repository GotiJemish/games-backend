from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlmodel import Session, select
import asyncio
from db_connect import get_session, engine
from models import Game, Player
from shared import manager, serialize_game
from pydantic import BaseModel

router = APIRouter()
active_bot_games: set[str] = set()

CATAN_COLORS = ["RED", "BLUE", "ORANGE", "WHITE"]


class CreateLobbyRequest(BaseModel):
    username: str
    color: str = "RED"
    difficulty: str = "medium"


class JoinLobbyRequest(BaseModel):
    username: str
    color: str = "AUTO"


def _get_catan_game(session: Session, game_id: str) -> Game | None:
    game = session.get(Game, game_id)
    if not game:
        normalized = game_id.strip().lower()
        if normalized and normalized != game_id:
            game = session.get(Game, normalized)
    if not game or game.game_type != "catan":
        return None
    return game


async def _execute_single_bot_turn(game_id: str) -> bool:
    from catan.bot import get_bot_action
    from catan.logic import make_action

    with Session(engine) as db:
        db_game = db.get(Game, game_id)
        if not db_game or db_game.status != "playing" or db_game.game_type != "catan":
            return False

        current_player = next((p for p in db_game.players if p.color == db_game.current_turn), None)
        if not current_player or not current_player.username.startswith("Computer (Bot)"):
            return False

        board_snapshot = dict(db_game.board_state or {})
        bot_color = current_player.color
        bot_name = current_player.username
        difficulty = board_snapshot.get("difficulty", "medium")

    bot_cmd = await asyncio.to_thread(get_bot_action, board_snapshot, bot_color, difficulty)
    if bot_cmd is None:
        return False
    action_type, payload = bot_cmd

    with Session(engine) as db:
        db_game = db.get(Game, game_id)
        if not db_game or db_game.status != "playing" or db_game.current_turn != bot_color:
            return False

        new_board_state, success, move_desc, next_col = make_action(
            db_game.board_state, bot_color, action_type, payload
        )
        if not success:
            return False

        db_game.board_state = new_board_state
        winner = new_board_state.get("winner")
        if winner:
            db_game.status = "finished"
            db_game.winner = winner
            db_game.current_turn = None
            move_desc += f" {winner} wins with 10 Victory Points!"
        elif next_col is not None:
            db_game.current_turn = next_col

        db_game.has_rolled = False
        db_game.last_roll = None

        db.add(db_game)
        db.commit()
        db.refresh(db_game)

        await manager.broadcast(game_id, {
            "type": "move",
            "username": bot_name,
            "color": bot_color,
            "message": move_desc,
            "game": serialize_game(db_game),
        })

        if db_game.status != "playing":
            return False
        next_p = next((p for p in db_game.players if p.color == db_game.current_turn), None)
        return bool(next_p and next_p.username.startswith("Computer (Bot)"))


async def handle_bot_turns(game_id: str):
    if game_id in active_bot_games:
        return
    active_bot_games.add(game_id)
    try:
        steps = 0
        while steps < 50:
            steps += 1
            await asyncio.sleep(0.55)
            should_continue = await _execute_single_bot_turn(game_id)
            if not should_continue:
                break
    except Exception as e:
        print(f"Catan bot turn error for game {game_id}: {e}")
    finally:
        active_bot_games.discard(game_id)


@router.post("/createLobby")
def create_lobby(req: CreateLobbyRequest, session: Session = Depends(get_session)):
    clean_username = req.username.strip() or "Player"
    color_upper = req.color.strip().upper()
    if color_upper not in CATAN_COLORS:
        raise HTTPException(status_code=400, detail="Color for Catan must be RED, BLUE, ORANGE, or WHITE")

    from catan.logic import initialize_board

    initial_board_state = initialize_board([color_upper], req.difficulty)
    game = Game(game_type="catan", board_state=initial_board_state)
    session.add(game)
    player = Player(game_id=game.id, username=clean_username, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)

    return serialize_game(game)


@router.post("/{game_id}/joinLobby")
async def join_lobby(game_id: str, req: JoinLobbyRequest, session: Session = Depends(get_session)):
    game = _get_catan_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot join a game that has already started or finished")
    if len(game.players) >= 4:
        raise HTTPException(status_code=400, detail="Game is full (max 4 players)")

    clean_username = req.username.strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username is required")

    taken_colors = {p.color for p in game.players}
    color_upper = req.color.strip().upper()
    if color_upper in ("", "AUTO"):
        picked = next((c for c in CATAN_COLORS if c not in taken_colors), None)
        if not picked:
            raise HTTPException(status_code=400, detail="Game is full (max 4 players)")
        color_upper = picked
    elif color_upper not in CATAN_COLORS:
        raise HTTPException(status_code=400, detail="Color for Catan must be RED, BLUE, ORANGE, or WHITE")

    for p in game.players:
        if p.color == color_upper:
            raise HTTPException(status_code=400, detail=f"Color {color_upper} is already taken")
        if p.username == clean_username:
            raise HTTPException(status_code=400, detail=f"Username {clean_username} is already taken in this game")

    player = Player(game_id=game.id, username=clean_username, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)

    asyncio.create_task(manager.broadcast(game.id, {
        "type": "system",
        "message": f"{clean_username} ({color_upper}) has joined the lobby.",
    }))
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game),
    }))

    return serialize_game(game)


@router.post("/{game_id}/add_bot")
async def add_bot(game_id: str, req: JoinLobbyRequest, session: Session = Depends(get_session)):
    game = _get_catan_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot add bot to a game that has already started or finished")
    if len(game.players) >= 4:
        raise HTTPException(status_code=400, detail="Game is full")

    taken_colors = {p.color for p in game.players}
    color_upper = req.color.strip().upper()
    if color_upper in ("", "AUTO"):
        picked = next((c for c in CATAN_COLORS if c not in taken_colors), None)
        if not picked:
            raise HTTPException(status_code=400, detail="Game is full")
        color_upper = picked
    elif color_upper not in CATAN_COLORS:
        raise HTTPException(status_code=400, detail="Color for Catan must be RED, BLUE, ORANGE, or WHITE")

    for p in game.players:
        if p.color == color_upper:
            raise HTTPException(status_code=400, detail=f"Color {color_upper} is already taken")

    bot_name = f"Computer (Bot) {color_upper}"
    player = Player(game_id=game.id, username=bot_name, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)

    asyncio.create_task(manager.broadcast(game.id, {
        "type": "system",
        "message": f"{bot_name} ({color_upper}) has joined the lobby.",
    }))
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game),
    }))

    return serialize_game(game)


@router.post("/{game_id}/start")
async def start_game(game_id: str, session: Session = Depends(get_session)):
    game = _get_catan_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Game has already started or finished")
    if len(game.players) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 players to start")

    from catan.logic import initialize_board

    active_colors = [p.color for p in game.players]
    difficulty = game.board_state.get("difficulty", "medium")
    game.board_state = initialize_board(active_colors, difficulty=difficulty)
    game.current_turn = active_colors[0]
    game.status = "playing"
    game.has_rolled = False
    game.last_roll = None

    session.add(game)
    session.commit()
    session.refresh(game)

    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game),
    }))
    asyncio.create_task(handle_bot_turns(game.id))

    return serialize_game(game)


@router.websocket("/{game_id}/ws")
async def websocket_endpoint(websocket: WebSocket, game_id: str, username: str):
    canonical_game_id = game_id
    with Session(engine) as session:
        game = _get_catan_game(session, game_id)
        if not game:
            await websocket.accept()
            await websocket.close(code=4004, reason="Game not found")
            return
        canonical_game_id = game.id

        player = session.exec(
            select(Player).where(Player.game_id == canonical_game_id, Player.username == username)
        ).first()
        if not player:
            await websocket.accept()
            await websocket.close(code=4003, reason="Player not registered in this game")
            return

        player_color = player.color

    await manager.connect(canonical_game_id, websocket)

    await manager.broadcast(canonical_game_id, {
        "type": "system",
        "message": f"{username} ({player_color}) has connected to the game.",
    })

    should_trigger_bot = False
    with Session(engine) as session:
        db_game = session.get(Game, canonical_game_id)
        if db_game:
            await manager.broadcast(canonical_game_id, {
                "type": "state",
                "game": serialize_game(db_game),
            })
            if db_game.status == "playing":
                current_p = next((p for p in db_game.players if p.color == db_game.current_turn), None)
                if current_p and current_p.username.startswith("Computer (Bot)"):
                    should_trigger_bot = True

    if should_trigger_bot:
        asyncio.create_task(handle_bot_turns(canonical_game_id))

    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")

            with Session(engine) as db:
                db_game = db.get(Game, canonical_game_id)
                db_player = db.exec(
                    select(Player).where(Player.game_id == canonical_game_id, Player.username == username)
                ).first()

                if not db_game or not db_player:
                    await websocket.send_json({"type": "error", "message": "Game or player context lost."})
                    continue

                if action == "chat":
                    await manager.broadcast(canonical_game_id, {
                        "type": "chat",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": data.get("message"),
                    })
                    continue

                if action == "catan_action":
                    if db_game.status != "playing":
                        await websocket.send_json({"type": "error", "message": "Game is not playing."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue

                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue

                    from catan.logic import make_action

                    new_board_state, success, move_desc, next_col = make_action(
                        db_game.board_state,
                        db_player.color,
                        action_type,
                        payload,
                    )
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue

                    db_game.board_state = new_board_state
                    winner = new_board_state.get("winner")
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        move_desc += f" {winner} wins with 10 Victory Points!"
                    elif next_col is not None:
                        db_game.current_turn = next_col

                    db_game.has_rolled = False
                    db_game.last_roll = None

                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)

                    await manager.broadcast(canonical_game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game),
                    })
                    asyncio.create_task(handle_bot_turns(canonical_game_id))
    except WebSocketDisconnect:
        manager.disconnect(canonical_game_id, websocket)
        asyncio.create_task(manager.broadcast(canonical_game_id, {
            "type": "system",
            "message": f"{username} has disconnected.",
        }))
