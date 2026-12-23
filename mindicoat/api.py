import asyncio
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlmodel import Session
from db_connect import engine, get_session
from models import Game, Player
from shared import manager, serialize_game
from .logic import MINDI_SEATS, initialize_board, make_action

router = APIRouter()
active_bot_games: set[str] = set()


class CreateLobbyRequest(BaseModel):
    username: str
    color: str = "SOUTH"
    difficulty: str = "medium"


class JoinLobbyRequest(BaseModel):
    username: str = ""
    color: str = "AUTO"
    difficulty: str = "medium"


def _get_mindicoat_game(session: Session, game_id: str) -> Game | None:
    game = session.get(Game, game_id)
    if not game:
        normalized = game_id.strip().lower()
        if normalized and normalized != game_id:
            game = session.get(Game, normalized)
    if not game or game.game_type != "mindicoat":
        return None
    return game


async def _execute_single_bot_turn(game_id: str) -> tuple[bool, bool]:
    from .bot import get_bot_action

    with Session(engine) as db:
        db_game = db.get(Game, game_id)
        if not db_game or db_game.status != "playing" or db_game.game_type != "mindicoat":
            return False, False

        current_player = next((p for p in db_game.players if p.color == db_game.current_turn), None)
        if not current_player or not current_player.username.startswith("Computer (Bot)"):
            return False, False

        board_snapshot = dict(db_game.board_state or {})
        bot_seat = current_player.color
        bot_name = current_player.username
        difficulty = board_snapshot.get("difficulty", "medium")
        prev_trick_len = len(board_snapshot.get("current_trick", []))

    bot_cmd = await asyncio.to_thread(get_bot_action, board_snapshot, bot_seat, difficulty)
    if bot_cmd is None:
        return False, False
    action_type, payload = bot_cmd

    with Session(engine) as db:
        db_game = db.get(Game, game_id)
        if not db_game or db_game.status != "playing" or db_game.current_turn != bot_seat:
            return False, False

        new_board_state, success, move_desc, next_seat = make_action(
            db_game.board_state, bot_seat, action_type, payload
        )
        if not success:
            return False, False

        trick_completed = prev_trick_len == 3 and len(new_board_state.get("current_trick", [])) == 0

        db_game.board_state = new_board_state
        if new_board_state.get("phase") == "finished":
            db_game.status = "finished"
            db_game.winner = new_board_state.get("winner")
            db_game.current_turn = None
        elif next_seat is not None:
            db_game.current_turn = next_seat

        db.add(db_game)
        db.commit()
        db.refresh(db_game)

        await manager.broadcast(
            game_id,
            {
                "type": "move",
                "username": bot_name,
                "color": bot_seat,
                "message": move_desc,
                "game": serialize_game(db_game),
            },
        )

        if db_game.status != "playing":
            return False, trick_completed
        next_p = next((p for p in db_game.players if p.color == db_game.current_turn), None)
        return bool(next_p and next_p.username.startswith("Computer (Bot)")), trick_completed


async def handle_bot_turns(game_id: str):
    if game_id in active_bot_games:
        return
    active_bot_games.add(game_id)
    try:
        steps = 0
        next_delay = 0.65
        while steps < 56:
            steps += 1
            await asyncio.sleep(next_delay)
            should_continue, trick_completed = await _execute_single_bot_turn(game_id)
            if not should_continue:
                break
            next_delay = 1.35 if trick_completed else 0.65
    except Exception as e:
        print(f"MindiCoat bot error for game {game_id}: {e}")
    finally:
        active_bot_games.discard(game_id)


@router.post("/createLobby")
def create_lobby(req: CreateLobbyRequest, session: Session = Depends(get_session)):
    clean_username = req.username.strip() or "Player 1"
    seat_upper = req.color.strip().upper()
    if seat_upper not in MINDI_SEATS:
        raise HTTPException(status_code=400, detail="Seat for MindiCoat must be SOUTH, WEST, NORTH, or EAST")

    diff = req.difficulty.lower() if req.difficulty.lower() in ("easy", "medium", "hard") else "medium"
    game = Game(game_type="mindicoat", board_state=initialize_board(MINDI_SEATS, diff))
    session.add(game)
    player = Player(game_id=game.id, username=clean_username, color=seat_upper)
    session.add(player)
    session.commit()
    session.refresh(game)
    return serialize_game(game)


@router.post("/{game_id}/joinLobby")
async def join_lobby(game_id: str, req: JoinLobbyRequest, session: Session = Depends(get_session)):
    game = _get_mindicoat_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot join a started or finished game")
    if len(game.players) >= 4:
        raise HTTPException(status_code=400, detail="Table is full (4 players required)")

    clean_username = req.username.strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username is required")

    taken_seats = {p.color for p in game.players}
    seat_upper = req.color.strip().upper()
    if seat_upper in ("", "AUTO"):
        picked = next((s for s in MINDI_SEATS if s not in taken_seats), None)
        if not picked:
            raise HTTPException(status_code=400, detail="Table is full")
        seat_upper = picked
    elif seat_upper not in MINDI_SEATS:
        raise HTTPException(status_code=400, detail="Invalid seat for MindiCoat")

    for p in game.players:
        if p.username.lower() == clean_username.lower():
            raise HTTPException(status_code=400, detail="Username already taken at this table")
        if p.color == seat_upper:
            raise HTTPException(status_code=400, detail=f"Seat {seat_upper} is already taken")

    player = Player(game_id=game.id, username=clean_username, color=seat_upper)
    session.add(player)
    session.commit()
    session.refresh(game)

    asyncio.create_task(
        manager.broadcast(
            game.id,
            {"type": "system", "message": f"{clean_username} ({seat_upper}) joined MindiCoat."},
        )
    )
    asyncio.create_task(
        manager.broadcast(
            game.id,
            {"type": "state", "game": serialize_game(game)},
        )
    )
    return serialize_game(game)


@router.post("/{game_id}/add_bot")
async def add_bot(game_id: str, req: JoinLobbyRequest, session: Session = Depends(get_session)):
    game = _get_mindicoat_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot add bot to a started or finished game")
    if len(game.players) >= 4:
        raise HTTPException(status_code=400, detail="Table is full")

    taken_seats = {p.color for p in game.players}
    seat_upper = req.color.strip().upper()
    if seat_upper in ("", "AUTO"):
        picked = next((s for s in MINDI_SEATS if s not in taken_seats), None)
        if not picked:
            raise HTTPException(status_code=400, detail="Table is full")
        seat_upper = picked
    elif seat_upper not in MINDI_SEATS:
        raise HTTPException(status_code=400, detail="Invalid seat for MindiCoat")

    for p in game.players:
        if p.color == seat_upper:
            raise HTTPException(status_code=400, detail=f"Seat {seat_upper} is already taken")

    bot_name = f"Computer (Bot) {seat_upper}"
    player = Player(game_id=game.id, username=bot_name, color=seat_upper)
    session.add(player)
    session.commit()
    session.refresh(game)

    asyncio.create_task(
        manager.broadcast(
            game.id,
            {"type": "system", "message": f"{bot_name} ({seat_upper}) joined."},
        )
    )
    asyncio.create_task(
        manager.broadcast(
            game.id,
            {"type": "state", "game": serialize_game(game)},
        )
    )
    return serialize_game(game)


@router.post("/{game_id}/start")
async def start_game(game_id: str, session: Session = Depends(get_session)):
    game = _get_mindicoat_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Game already started")
    if len(game.players) < 4:
        raise HTTPException(status_code=400, detail="MindiCoat requires all 4 seats (add bots or wait for players)")

    difficulty = game.board_state.get("difficulty", "medium")
    game.board_state = initialize_board(MINDI_SEATS, difficulty=difficulty)
    game.current_turn = game.board_state["turn_seat"]
    game.status = "playing"
    game.has_rolled = False
    game.last_roll = None

    session.add(game)
    session.commit()
    session.refresh(game)

    asyncio.create_task(
        manager.broadcast(
            game.id,
            {"type": "state", "game": serialize_game(game)},
        )
    )
    asyncio.create_task(handle_bot_turns(game.id))
    return serialize_game(game)


@router.websocket("/{game_id}/ws")
async def websocket_endpoint(websocket: WebSocket, game_id: str, username: str):
    with Session(engine) as session:
        game = _get_mindicoat_game(session, game_id)
        if not game:
            await websocket.accept()
            await websocket.close(code=4004, reason="Game not found")
            return

        player = next((p for p in game.players if p.username == username), None)
        if not player:
            await websocket.accept()
            await websocket.close(code=4003, reason="Player not registered at this table")
            return
        canonical_game_id = game.id
        player_seat = player.color

    await manager.connect(canonical_game_id, websocket)
    await manager.broadcast(
        canonical_game_id,
        {"type": "system", "message": f"{username} ({player_seat}) connected."},
    )

    with Session(engine) as session:
        db_game = session.get(Game, canonical_game_id)
        if db_game:
            await manager.broadcast(
                canonical_game_id,
                {"type": "state", "game": serialize_game(db_game)},
            )

    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")

            with Session(engine) as db:
                db_game = db.get(Game, canonical_game_id)
                db_player = (
                    next((p for p in db_game.players if p.username == username), None)
                    if db_game
                    else None
                )
                if not db_game or not db_player:
                    await websocket.send_json({"type": "error", "message": "Room or player context lost."})
                    continue

                if action == "chat":
                    msg = str(data.get("message", "")).strip()
                    if msg:
                        await manager.broadcast(
                            canonical_game_id,
                            {
                                "type": "chat",
                                "username": db_player.username,
                                "color": db_player.color,
                                "message": msg,
                            },
                        )
                    continue

                if action == "new_hand":
                    new_board_state, success, move_desc, next_seat = make_action(
                        db_game.board_state, db_player.color, "new_hand", {}
                    )
                    if success:
                        db_game.board_state = new_board_state
                        db_game.status = "playing"
                        db_game.winner = None
                        db_game.current_turn = next_seat
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        await manager.broadcast(
                            canonical_game_id,
                            {
                                "type": "move",
                                "username": db_player.username,
                                "color": db_player.color,
                                "message": move_desc,
                                "game": serialize_game(db_game),
                            },
                        )
                        asyncio.create_task(handle_bot_turns(canonical_game_id))
                    continue

                if db_game.status != "playing":
                    await websocket.send_json({"type": "error", "message": "Match is not active."})
                    continue

                if action == "play_card":
                    new_board_state, success, move_desc, next_seat = make_action(
                        db_game.board_state,
                        db_player.color,
                        "play_card",
                        {"card": data.get("card")},
                    )
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue

                    db_game.board_state = new_board_state
                    if new_board_state.get("phase") == "finished":
                        db_game.status = "finished"
                        db_game.winner = new_board_state.get("winner")
                        db_game.current_turn = None
                    elif next_seat is not None:
                        db_game.current_turn = next_seat

                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)

                    await manager.broadcast(
                        canonical_game_id,
                        {
                            "type": "move",
                            "username": db_player.username,
                            "color": db_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game),
                        },
                    )
                    asyncio.create_task(handle_bot_turns(canonical_game_id))
    except WebSocketDisconnect:
        manager.disconnect(canonical_game_id, websocket)
        asyncio.create_task(
            manager.broadcast(
                canonical_game_id,
                {"type": "system", "message": f"{username} disconnected."},
            )
        )
