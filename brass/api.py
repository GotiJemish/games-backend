from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlmodel import Session
import asyncio
from db_connect import get_session, engine
from models import Game, Player
from shared import manager, serialize_game
from pydantic import BaseModel
from .map_data import BRASS_COLORS

router = APIRouter()
active_bot_games: set[str] = set()


class CreateLobbyRequest(BaseModel):
    username: str
    color: str = "RED"
    difficulty: str = "medium"


class JoinLobbyRequest(BaseModel):
    username: str = ""
    color: str = "AUTO"
    difficulty: str = "medium"


def _get_brass_game(session: Session, game_id: str) -> Game | None:
    game = session.get(Game, game_id)
    if not game:
        normalized = game_id.strip().lower()
        if normalized and normalized != game_id:
            game = session.get(Game, normalized)
    if not game or game.game_type != "brass-birmingham":
        return None
    return game


async def _execute_single_bot_turn(game_id: str) -> bool:
    from brass.bot import get_bot_action
    from brass.logic import make_action

    with Session(engine) as db:
        db_game = db.get(Game, game_id)
        if not db_game or db_game.status != "playing" or db_game.game_type != "brass-birmingham":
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
        if new_board_state.get("phase") == "finished":
            db_game.status = "finished"
            db_game.winner = winner
            db_game.current_turn = None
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
        while steps < 25:
            steps += 1
            await asyncio.sleep(0.45)
            should_continue = await _execute_single_bot_turn(game_id)
            if not should_continue:
                break
    except Exception as e:
        print(f"Brass bot error for game {game_id}: {e}")
    finally:
        active_bot_games.discard(game_id)


@router.post("/createLobby")
def create_lobby(req: CreateLobbyRequest, session: Session = Depends(get_session)):
    clean_username = req.username.strip() or "Industrialist"
    color_upper = req.color.strip().upper()
    if color_upper not in BRASS_COLORS:
        raise HTTPException(status_code=400, detail="Color for Brass: Birmingham must be RED, BLUE, GREEN, or YELLOW")

    from brass.logic import initialize_board

    diff = req.difficulty.lower() if req.difficulty.lower() in ("easy", "medium", "hard") else "medium"
    game = Game(game_type="brass-birmingham", board_state=initialize_board([color_upper, "BLUE"], diff))
    session.add(game)
    player = Player(game_id=game.id, username=clean_username, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)
    return serialize_game(game)


@router.post("/{game_id}/joinLobby")
async def join_lobby(game_id: str, req: JoinLobbyRequest, session: Session = Depends(get_session)):
    game = _get_brass_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot join a started or finished game")
    if len(game.players) >= 4:
        raise HTTPException(status_code=400, detail="Game is full (max 4 players)")

    clean_username = req.username.strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username is required")

    taken_colors = {p.color for p in game.players}
    color_upper = req.color.strip().upper()
    if color_upper in ("", "AUTO"):
        picked = next((c for c in BRASS_COLORS if c not in taken_colors), None)
        if not picked:
            raise HTTPException(status_code=400, detail="Game is full")
        color_upper = picked
    elif color_upper not in BRASS_COLORS:
        raise HTTPException(status_code=400, detail="Invalid color for Brass: Birmingham")

    for p in game.players:
        if p.username.lower() == clean_username.lower():
            raise HTTPException(status_code=400, detail="Username already taken in this room")
        if p.color == color_upper:
            raise HTTPException(status_code=400, detail=f"Color {color_upper} is already taken")

    player = Player(game_id=game.id, username=clean_username, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)

    asyncio.create_task(manager.broadcast(game.id, {
        "type": "system",
        "message": f"{clean_username} ({color_upper}) joined Brass: Birmingham.",
    }))
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game),
    }))
    return serialize_game(game)


@router.post("/{game_id}/add_bot")
async def add_bot(game_id: str, req: JoinLobbyRequest, session: Session = Depends(get_session)):
    game = _get_brass_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot add bot to a started or finished game")
    if len(game.players) >= 4:
        raise HTTPException(status_code=400, detail="Game is full")

    taken_colors = {p.color for p in game.players}
    color_upper = req.color.strip().upper()
    if color_upper in ("", "AUTO"):
        picked = next((c for c in BRASS_COLORS if c not in taken_colors), None)
        if not picked:
            raise HTTPException(status_code=400, detail="Game is full")
        color_upper = picked
    elif color_upper not in BRASS_COLORS:
        raise HTTPException(status_code=400, detail="Invalid color for Brass: Birmingham")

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
        "message": f"{bot_name} ({color_upper}) joined.",
    }))
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game),
    }))
    return serialize_game(game)


@router.post("/{game_id}/start")
async def start_game(game_id: str, session: Session = Depends(get_session)):
    game = _get_brass_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Game already started")
    if len(game.players) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 players to start")

    from brass.logic import initialize_board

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
async def brass_websocket_endpoint(websocket: WebSocket, game_id: str, username: str):
    await manager.connect(game_id, websocket)
    try:
        with Session(engine) as db:
            db_game = _get_brass_game(db, game_id)
            if not db_game:
                await websocket.send_json({"type": "error", "message": "Game not found"})
                await websocket.close()
                return
            normalized_id = db_game.id
            await websocket.send_json({"type": "state", "game": serialize_game(db_game)})

        if normalized_id != game_id:
            manager.disconnect(game_id, websocket)
            game_id = normalized_id
            manager.active_connections.setdefault(game_id, []).append(websocket)

        await manager.broadcast(game_id, {"type": "system", "message": f"{username} connected to Brass: Birmingham."})

        while True:
            data = await websocket.receive_json()
            action = data.get("action")

            if action == "brass_action":
                with Session(engine) as db:
                    db_game = _get_brass_game(db, game_id)
                    if not db_game or db_game.status != "playing":
                        await websocket.send_json({"type": "error", "message": "Game is not active"})
                        continue

                    player = next((p for p in db_game.players if p.username.lower() == username.strip().lower()), None)
                    if not player:
                        await websocket.send_json({"type": "error", "message": "Player not found in this game"})
                        continue
                    if db_game.current_turn != player.color:
                        await websocket.send_json({"type": "error", "message": "It's not your turn!"})
                        continue

                    action_type = str(data.get("action_type", ""))
                    payload = data.get("payload") or {}

                    from brass.logic import make_action
                    new_board_state, success, move_desc, next_col = make_action(
                        db_game.board_state, player.color, action_type, payload
                    )
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue

                    db_game.board_state = new_board_state
                    winner = new_board_state.get("winner")
                    if new_board_state.get("phase") == "finished":
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                    elif next_col is not None:
                        db_game.current_turn = next_col

                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)

                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": player.username,
                        "color": player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game),
                    })

                    if db_game.status == "playing":
                        asyncio.create_task(handle_bot_turns(game_id))

            elif action == "chat":
                msg = str(data.get("message", "")).strip()
                if msg:
                    with Session(engine) as db:
                        db_game = _get_brass_game(db, game_id)
                        p = next((pl for pl in db_game.players if pl.username.lower() == username.strip().lower()), None) if db_game else None
                        color = p.color if p else "SYSTEM"
                    await manager.broadcast(game_id, {
                        "type": "chat",
                        "username": username,
                        "color": color,
                        "message": msg,
                    })

    except WebSocketDisconnect:
        manager.disconnect(game_id, websocket)
        await manager.broadcast(game_id, {"type": "system", "message": f"{username} left Brass: Birmingham."})
    except Exception as e:
        print(f"Brass WebSocket error: {e}")
        manager.disconnect(game_id, websocket)
