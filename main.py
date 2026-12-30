import os
import random
import secrets
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Header, Request
from fastapi.responses import JSONResponse
from typing import Any, Dict, List, Optional, TypedDict
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select
from db_connect import init_db, get_session, engine
from models import Game, Player
from go.api import router as go_router
from chess_game.api import router as chess_router
from tic_tac_toe.api import router as ttt_router
from checkers.api import router as checkers_router
from shogi.api import router as shogi_router
from chaturanga.api import router as chaturanga_router
from catan.api import router as catan_router
from risk.api import router as risk_router
from clue.api import router as clue_router
from backgammon.api import router as backgammon_router
from carcassonne.api import router as carcassonne_router
from ticket_to_ride.api import router as ttr_router
from azul.api import router as azul_router
from cascadia.api import router as cascadia_router
from gloomhaven.api import router as gloomhaven_router
from brass.api import router as brass_router
from pachisi.api import router as pachisi_router
from scrabble.api import router as scrabble_router
from cluedo.api import router as cluedo_router
from jenga.api import router as jenga_router
from mindicoat.api import router as mindicoat_router
from teen_patti.api import router as teen_patti_router
from pydantic import BaseModel

# Create a connection manager for WebSockets
from shared import manager, serialize_game

active_bot_games: set[str] = set()


async def _execute_single_bot_turn(game_id: str) -> bool:
    """Run one bot turn in its own DB session and return True if another bot turn should follow."""
    with Session(engine) as db:
        db_game = db.get(Game, game_id)
        if not db_game or db_game.status != "playing":
            return False

        current_player = next((p for p in db_game.players if p.color == db_game.current_turn), None)
        if not current_player or not current_player.username.startswith("Computer (Bot)"):
            return False

        if True:
                
            if db_game.game_type == "go":
                from go.bot import get_bot_move
                from go.logic import make_move as go_make_move, calculate_score
                from go.rules import get_next_turn_go
                
                row, col, pass_turn = get_bot_move(db_game.board_state, current_player.color)
                
                if pass_turn:
                    db_game.board_state = {**db_game.board_state, "consecutive_passes": db_game.board_state.get("consecutive_passes", 0) + 1}
                    msg = f"{current_player.username} passed."
                    
                    if db_game.board_state["consecutive_passes"] >= 2:
                        score = calculate_score(db_game.board_state)
                        db_game.status = "finished"
                        db_game.winner = score["winner"]
                        db_game.current_turn = None
                        msg += f" Both players passed. Game ended! Scores - Black: {score['BLACK']}, White: {score['WHITE']}. Winner: {score['winner']}!"
                    else:
                        db_game.current_turn = get_next_turn_go(current_player.color)
                        
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": current_player.username,
                        "color": current_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif row is not None and col is not None:
                    new_board_state, success, move_desc = go_make_move(db_game.board_state, current_player.color, row, col)
                    if success:
                        db_game.board_state = new_board_state
                        db_game.current_turn = get_next_turn_go(current_player.color)
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        
            elif db_game.game_type == "snake-ladder":
                from snake_ladder.logic import make_move as sl_make_move, check_winner as sl_check_winner
                from snake_ladder.rules import get_next_turn
                
                roll = random.randint(1, 6)
                new_board_state, move_desc = sl_make_move(db_game.board_state, current_player.color, roll)
                db_game.board_state = new_board_state
                db_game.last_roll = roll
                db_game.has_rolled = False
                
                winner = sl_check_winner(new_board_state)
                if winner:
                    db_game.status = "finished"
                    db_game.winner = winner
                    db_game.current_turn = None
                    move_desc += f" {current_player.username} HAS WON THE GAME!"
                else:
                    if roll == 6:
                        move_desc += f" {current_player.username} gets another turn!"
                    else:
                        active_colors = [p.color for p in db_game.players]
                        next_color = get_next_turn(current_player.color, active_colors)
                        db_game.current_turn = next_color
                        
                db.add(db_game)
                db.commit()
                db.refresh(db_game)
                
                await manager.broadcast(game_id, {
                    "type": "move",
                    "username": current_player.username,
                    "color": current_player.color,
                    "roll": roll,
                    "message": move_desc,
                    "game": serialize_game(db_game)
                })
                
            elif db_game.game_type == "ludo":
                from ludo.bot import get_bot_move
                from ludo.logic import make_move as ludo_make_move, check_winner as ludo_check_winner
                from ludo.rules import get_next_turn
                
                roll = random.randint(1, 6)
                db_game.last_roll = roll
                
                active_colors = [p.color for p in db_game.players]
                token_idx = get_bot_move(db_game.board_state, current_player.color, roll, active_colors)
                
                if token_idx == -1:
                    next_color = get_next_turn(current_player.color, active_colors)
                    db_game.current_turn = next_color
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    msg = f"{current_player.username} rolled a {roll} and has no valid moves. Turn passes to {next_color}."
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "roll",
                        "username": current_player.username,
                        "color": current_player.color,
                        "roll": roll,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                else:
                    board_copy = {k: (list(v) if isinstance(v, list) else v) for k, v in db_game.board_state.items()}
                    new_board_state, captured, move_desc = ludo_make_move(board_copy, current_player.color, token_idx, roll, active_colors)
                    
                    db_game.board_state = new_board_state
                    db_game.last_roll = roll
                    db_game.has_rolled = False
                    
                    winner = ludo_check_winner(new_board_state, active_colors)
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        move_desc += f" {winner} HAS WON THE GAME!"
                    else:
                        if roll == 6 or captured:
                            move_desc += f" {current_player.color} gets another roll!"
                        else:
                            active_colors = [p.color for p in db_game.players]
                            next_color = get_next_turn(current_player.color, active_colors)
                            db_game.current_turn = next_color
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": current_player.username,
                        "color": current_player.color,
                        "roll": roll,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
            elif db_game.game_type == "chess":
                from chess_game.bot import get_bot_move
                from chess_game.logic import make_move as chess_make_move
                from chess_game.rules import get_next_turn_chess, is_game_over as chess_is_game_over
                
                difficulty = db_game.board_state.get("difficulty", "medium")
                fen = db_game.board_state.get("fen")
                
                bot_move_uci = get_bot_move(fen, difficulty) if isinstance(fen, str) and fen else None
                if bot_move_uci:
                    new_board_state, success, move_desc = chess_make_move(db_game.board_state, bot_move_uci)
                    if success:
                        db_game.board_state = new_board_state
                        
                        is_over, winner = chess_is_game_over(new_board_state["fen"])
                        if is_over:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            move_desc += f" Game Over! Winner: {winner}"
                        else:
                            db_game.current_turn = get_next_turn_chess(current_player.color)
                            
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
            elif db_game.game_type == "tic-tac-toe":
                from tic_tac_toe.bot import get_bot_move
                from tic_tac_toe.logic import make_move as ttt_make_move
                from tic_tac_toe.rules import get_next_turn_ttt, check_winner_ttt
                
                difficulty = db_game.board_state.get("difficulty", "medium")
                board = db_game.board_state.get("board")
                
                bot_move = get_bot_move(board, current_player.color, difficulty) if isinstance(board, list) else None
                if bot_move is not None:
                    new_board_state, success, move_desc = ttt_make_move(db_game.board_state, current_player.color, bot_move)
                    if success:
                        db_game.board_state = new_board_state
                        
                        winner = check_winner_ttt(new_board_state["board"])
                        if winner:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            if winner == "DRAW":
                                move_desc += " Game Over! It's a DRAW!"
                            else:
                                move_desc += f" Game Over! Winner: {winner}"
                        else:
                            db_game.current_turn = get_next_turn_ttt(current_player.color)
                            
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
            elif db_game.game_type == "bingo":
                from bingo.bot import get_bot_move
                from bingo.logic import make_move as bingo_make_move
                from bingo.rules import get_next_turn_bingo, check_winner_bingo
                
                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_move = get_bot_move(db_game.board_state, current_player.color, difficulty)
                if bot_move is not None:
                    new_board_state, success, move_desc = bingo_make_move(db_game.board_state, current_player.color, bot_move)
                    if success:
                        db_game.board_state = new_board_state
                        
                        winner = check_winner_bingo(new_board_state)
                        if winner:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            if winner == "DRAW":
                                move_desc += " Game Over! It's a DRAW!"
                            else:
                                move_desc += f" Game Over! Winner: {winner}"
                        else:
                            db_game.current_turn = get_next_turn_bingo(current_player.color)
                            
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
            
            elif db_game.game_type == "checkers":
                from checkers.bot import get_bot_move as checkers_bot_move
                from checkers.logic import make_move as checkers_make_move
                from checkers.rules import get_next_turn_checkers, check_winner_checkers
                
                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_move = checkers_bot_move(db_game.board_state, current_player.color, difficulty)
                
                if bot_move is not None:
                    from_pos, to_pos = bot_move
                    new_board_state, success, move_desc = checkers_make_move(
                        db_game.board_state, current_player.color, from_pos, to_pos
                    )
                    if success:
                        db_game.board_state = new_board_state
                        
                        # Check for chain jumps
                        if new_board_state.get("chain_from") is not None:
                            db_game.has_rolled = False
                            db_game.last_roll = None
                            db.add(db_game)
                            db.commit()
                            db.refresh(db_game)
                            await manager.broadcast(game_id, {
                                "type": "move",
                                "username": current_player.username,
                                "color": current_player.color,
                                "message": move_desc,
                                "game": serialize_game(db_game)
                            })
                            return True
                        
                        winner = check_winner_checkers(new_board_state)
                        if winner:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            move_desc += f" Game Over! Winner: {winner}"
                        else:
                            db_game.current_turn = get_next_turn_checkers(current_player.color)
                            
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                else:
                    winner = check_winner_checkers(db_game.board_state) or get_next_turn_checkers(current_player.color)
                    db_game.status = "finished"
                    db_game.winner = winner
                    db_game.current_turn = None
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": current_player.username,
                        "color": current_player.color,
                        "message": f"{current_player.username} has no valid moves. Game Over! Winner: {winner}",
                        "game": serialize_game(db_game)
                    })
                    return False

            elif db_game.game_type == "shogi":
                from shogi.bot import get_bot_move as shogi_bot_move
                from shogi.logic import make_move as shogi_make_move
                from shogi.rules import get_next_turn_shogi, check_winner_shogi

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_move = shogi_bot_move(db_game.board_state, current_player.color, difficulty)
                if bot_move is not None:
                    new_board_state, success, move_desc = shogi_make_move(
                        db_game.board_state,
                        current_player.color,
                        bot_move.get("from_pos"),
                        bot_move["to_pos"],
                        promote=bool(bot_move.get("promote")),
                        drop_piece=bot_move.get("drop_piece"),
                    )
                    if success:
                        db_game.board_state = new_board_state
                        next_color = get_next_turn_shogi(current_player.color)
                        winner = check_winner_shogi(new_board_state, next_color)
                        if winner:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            move_desc += f" Checkmate! Winner: {winner}"
                        else:
                            db_game.current_turn = next_color
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                else:
                    winner = get_next_turn_shogi(current_player.color)
                    db_game.status = "finished"
                    db_game.winner = winner
                    db_game.current_turn = None
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": current_player.username,
                        "color": current_player.color,
                        "message": f"{current_player.username} has no legal moves. Game Over! Winner: {winner}",
                        "game": serialize_game(db_game)
                    })
                    return False

            elif db_game.game_type == "catan":
                from catan.bot import get_bot_action as catan_bot_action
                from catan.logic import make_action as catan_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = catan_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = catan_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "risk":
                from risk.bot import get_bot_action as risk_bot_action
                from risk.logic import make_action as risk_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = risk_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = risk_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
                        db_game.board_state = new_board_state
                        winner = new_board_state.get("winner")
                        if winner:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "clue":
                from clue.bot import get_bot_action as clue_bot_action
                from clue.logic import make_action as clue_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = clue_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = clue_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "backgammon":
                from backgammon.bot import get_bot_action as bg_bot_action
                from backgammon.logic import make_action as bg_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = bg_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = bg_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
                        db_game.board_state = new_board_state
                        winner = new_board_state.get("winner")
                        if winner:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "carcassonne":
                from carcassonne.bot import get_bot_action as carc_bot_action
                from carcassonne.logic import make_action as carc_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = carc_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = carc_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "ticket-to-ride":
                from ticket_to_ride.bot import get_bot_action as ttr_bot_action
                from ticket_to_ride.logic import make_action as ttr_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = ttr_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = ttr_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "azul":
                from azul.bot import get_bot_action as azul_bot_action
                from azul.logic import make_action as azul_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = azul_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = azul_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "cascadia":
                from cascadia.bot import get_bot_action as cascadia_bot_action
                from cascadia.logic import make_action as cascadia_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = cascadia_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = cascadia_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "gloomhaven":
                from gloomhaven.bot import get_bot_action as gh_bot_action
                from gloomhaven.logic import make_action as gh_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = gh_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = gh_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "brass-birmingham":
                from brass.bot import get_bot_action as brass_bot_action
                from brass.logic import make_action as brass_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = brass_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = brass_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "pachisi":
                from pachisi.bot import get_bot_action as pachisi_bot_action
                from pachisi.logic import make_action as pachisi_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = pachisi_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = pachisi_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "scrabble":
                from scrabble.bot import get_bot_action as scrabble_bot_action
                from scrabble.logic import make_action as scrabble_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = scrabble_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = scrabble_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "cluedo":
                from cluedo.bot import get_bot_action as cluedo_bot_action
                from cluedo.logic import make_action as cluedo_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = cluedo_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = cluedo_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "jenga":
                from jenga.bot import get_bot_action as jenga_bot_action
                from jenga.logic import make_action as jenga_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = jenga_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = jenga_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
                        db_game.board_state = new_board_state
                        winner = new_board_state.get("winner")
                        if new_board_state.get("phase") == "collapsed":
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "chaturanga":
                from chaturanga.bot import get_bot_move as chaturanga_bot_move
                from chaturanga.logic import make_move as chaturanga_make_move
                from chaturanga.rules import get_next_turn_chaturanga, check_winner_chaturanga

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_move = chaturanga_bot_move(db_game.board_state, current_player.color, difficulty)
                if bot_move is not None:
                    new_board_state, success, move_desc = chaturanga_make_move(
                        db_game.board_state,
                        current_player.color,
                        bot_move["from_pos"],
                        bot_move["to_pos"],
                    )
                    if success:
                        db_game.board_state = new_board_state
                        next_color = get_next_turn_chaturanga(current_player.color)
                        winner, reason = check_winner_chaturanga(new_board_state, next_color)
                        if winner:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            if reason:
                                move_desc += f" {reason}"
                        else:
                            db_game.current_turn = next_color
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                else:
                    winner = get_next_turn_chaturanga(current_player.color)
                    db_game.status = "finished"
                    db_game.winner = winner
                    db_game.current_turn = None
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": current_player.username,
                        "color": current_player.color,
                        "message": f"{current_player.username} has no legal moves. Game Over! Winner: {winner}",
                        "game": serialize_game(db_game)
                    })
                    return False

            elif db_game.game_type == "catan":
                from catan.bot import get_bot_action as catan_bot_action
                from catan.logic import make_action as catan_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = catan_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = catan_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            elif db_game.game_type == "risk":
                from risk.bot import get_bot_action as risk_bot_action
                from risk.logic import make_action as risk_make_action

                difficulty = db_game.board_state.get("difficulty", "medium")
                bot_cmd = risk_bot_action(db_game.board_state, current_player.color, difficulty)
                if bot_cmd is not None:
                    action_type, payload = bot_cmd
                    new_board_state, success, move_desc, next_col = risk_make_action(
                        db_game.board_state, current_player.color, action_type, payload
                    )
                    if success:
                        db_game.board_state = new_board_state
                        winner = new_board_state.get("winner")
                        if winner:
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
                            "username": current_player.username,
                            "color": current_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        return db_game.status == "playing" and db_game.current_turn is not None
                return False

            next_player = next((p for p in db_game.players if p.color == db_game.current_turn), None)
            return (
                db_game.status == "playing"
                and next_player is not None
                and next_player.username.startswith("Computer (Bot)")
            )
    return False


async def handle_bot_turns(game_id: str):
    """Execute consecutive bot turns sequentially without holding a DB connection during sleep."""
    import asyncio

    if game_id in active_bot_games:
        return
    active_bot_games.add(game_id)
    try:
        while True:
            await asyncio.sleep(0.6)
            should_continue = await _execute_single_bot_turn(game_id)
            if not should_continue:
                break
    except Exception as e:
        print(f"Bot turn error for game {game_id}: {e}")
    finally:
        active_bot_games.discard(game_id)

class _DefaultGameConfig(TypedDict):
    is_public: bool
    modes_enabled: List[str]


DEFAULT_GAME_CONFIGS: Dict[str, _DefaultGameConfig] = {
    "ludo": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "snake-ladder": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "go": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "chess": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "tic-tac-toe": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "bingo": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "monopoly": {"is_public": True, "modes_enabled": ["local", "online"]},  # monopoly doesn't have AI
    "checkers": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "shogi": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "chaturanga": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "catan": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "risk": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "clue": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "backgammon": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "carcassonne": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "ticket-to-ride": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "azul": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "cascadia": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "gloomhaven": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "brass-birmingham": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "pachisi": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "scrabble": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "cluedo": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "jenga": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "mindicoat": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
    "teen-patti": {"is_public": True, "modes_enabled": ["local", "online", "ai"]},
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables on startup
    init_db()
    
    # Seed default game configs
    from models import GameConfig

    with Session(engine) as session:
        for game_id, defaults in DEFAULT_GAME_CONFIGS.items():
            db_config = session.get(GameConfig, game_id)
            if not db_config:
                new_config = GameConfig(
                    id=game_id,
                    is_public=defaults["is_public"],
                    modes_enabled=defaults["modes_enabled"]
                )
                session.add(new_config)
        session.commit()
    yield

app = FastAPI(lifespan=lifespan)
app.include_router(go_router, prefix="/go")
app.include_router(chess_router, prefix="/chess")
app.include_router(ttt_router, prefix="/tic-tac-toe")
app.include_router(checkers_router, prefix="/checkers")
app.include_router(shogi_router, prefix="/shogi")
app.include_router(chaturanga_router, prefix="/chaturanga")
app.include_router(catan_router, prefix="/catan")
app.include_router(risk_router, prefix="/risk")
app.include_router(clue_router, prefix="/clue")
app.include_router(backgammon_router, prefix="/backgammon")
app.include_router(carcassonne_router, prefix="/carcassonne")
app.include_router(ttr_router, prefix="/ticket-to-ride")
app.include_router(azul_router, prefix="/azul")
app.include_router(cascadia_router, prefix="/cascadia")
app.include_router(gloomhaven_router, prefix="/gloomhaven")
app.include_router(brass_router, prefix="/brass-birmingham")
app.include_router(pachisi_router, prefix="/pachisi")
app.include_router(scrabble_router, prefix="/scrabble")
app.include_router(cluedo_router, prefix="/cluedo")
app.include_router(jenga_router, prefix="/jenga")
app.include_router(mindicoat_router, prefix="/mindicoat")
app.include_router(teen_patti_router, prefix="/teen-patti")

_raw_cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
CORS_ORIGINS = [origin.strip() for origin in _raw_cors_origins.split(",") if origin.strip()]
CORS_ORIGIN_REGEX = os.getenv("CORS_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Return JSON 500 inside CORSMiddleware so browsers still receive CORS headers."""
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

class GameConfigUpdate(BaseModel):
    is_public: bool
    modes_enabled: List[str]

@app.get("/admin/configs")
def get_admin_configs(session: Session = Depends(get_session)):
    from models import GameConfig
    configs = session.exec(select(GameConfig)).all()
    return configs

@app.get("/admin/configs/{game_id}")
def get_admin_config(game_id: str, session: Session = Depends(get_session)):
    from models import GameConfig
    config = session.get(GameConfig, game_id)
    if not config:
        defaults = DEFAULT_GAME_CONFIGS.get(game_id)
        if not defaults:
            raise HTTPException(status_code=404, detail="Game config not found")
        config = GameConfig(
            id=game_id,
            is_public=defaults["is_public"],
            modes_enabled=defaults["modes_enabled"],
        )
        session.add(config)
        session.commit()
        session.refresh(config)
    return config

ADMIN_PASSCODE = os.getenv("ADMIN_PASSCODE", "").strip()
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "").strip()
if not ADMIN_PASSCODE or not ADMIN_TOKEN:
    raise RuntimeError("ADMIN_PASSCODE and ADMIN_TOKEN must be configured in .env")

def get_current_admin(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization.split(" ", 1)[1]
    if not secrets.compare_digest(token, ADMIN_TOKEN):
        raise HTTPException(status_code=401, detail="Invalid token")
    return True

class AdminLoginRequest(BaseModel):
    passcode: str

@app.post("/admin/login")
def admin_login(req: AdminLoginRequest):
    if not secrets.compare_digest(req.passcode, ADMIN_PASSCODE):
        raise HTTPException(status_code=401, detail="Incorrect admin passcode")
    return {"status": "success", "token": ADMIN_TOKEN}

@app.post("/admin/logout")
def admin_logout(is_admin: bool = Depends(get_current_admin)):
    # In a stateless setup, the client dropping the token is sufficient, 
    # but having this endpoint is a good practice.
    return {"status": "success"}

@app.put("/admin/configs/{game_id}")
def update_admin_config(game_id: str, update_data: GameConfigUpdate, session: Session = Depends(get_session), is_admin: bool = Depends(get_current_admin)):
    from models import GameConfig
    config = session.get(GameConfig, game_id)
    if not config:
        raise HTTPException(status_code=404, detail="Game config not found")
    config.is_public = update_data.is_public
    config.modes_enabled = update_data.modes_enabled
    session.add(config)
    session.commit()
    session.refresh(config)
    return config

class CreateGameRequest(BaseModel):
    username: str
    color: str
    game_type: str = "ludo"
    board_size: int = 9      # For Go: 9, 13, 19
    difficulty: str = "medium" # For Chess/Tic-Tac-Toe/Bingo: easy, medium, hard
    num_players: int = 4     # For custom Ludo
    num_pawns: int = 4       # For custom Ludo (4 to 10)

class JoinGameRequest(BaseModel):
    username: str
    color: str = "AUTO"


def _get_game(session: Session, game_id: str) -> Optional[Game]:
    """Resolve a game case-insensitively by ID."""
    clean_id = game_id.strip()
    return session.get(Game, clean_id) or session.get(Game, clean_id.lower())


def _pick_available_ludo_color(taken_colors: set[str], max_players: int) -> Optional[str]:
    candidates = ["RED", "GREEN", "YELLOW", "BLUE"] + [f"COLOR_{i}" for i in range(4, max(4, max_players))]
    return next((c for c in candidates if c not in taken_colors), None)

@app.get('/')
def read_root():
    return {"message": "Arcade Backend is running!"}


@app.get("/games/{game_id}")
def get_game_state(game_id: str, session: Session = Depends(get_session)):
    game = _get_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    return serialize_game(game)

@app.post("/games/create")
def create_game(req: CreateGameRequest, session: Session = Depends(get_session)):
    color_upper = req.color.upper()
    game_type_lower = req.game_type.lower()
    
    if game_type_lower not in ["ludo", "snake-ladder", "bingo", "monopoly", "checkers", "shogi", "chaturanga", "catan", "risk", "clue", "backgammon", "carcassonne", "ticket-to-ride", "azul", "cascadia", "gloomhaven", "brass-birmingham", "pachisi", "scrabble", "cluedo", "jenga"]:
        raise HTTPException(status_code=400, detail="Game type must be ludo, snake-ladder, bingo, monopoly, checkers, shogi, chaturanga, catan, risk, clue, backgammon, carcassonne, ticket-to-ride, azul, cascadia, gloomhaven, brass-birmingham, pachisi, scrabble, cluedo, or jenga")
        
    if game_type_lower in ["go", "chess"]:
        if color_upper not in ["BLACK", "WHITE"]:
            raise HTTPException(status_code=400, detail="Color for Go or Chess must be BLACK or WHITE")
    elif game_type_lower == "tic-tac-toe":
        if color_upper not in ["X", "O"]:
            raise HTTPException(status_code=400, detail="Color for Tic-Tac-Toe must be X or O")
    elif game_type_lower == "bingo":
        if color_upper not in ["BLUE", "RED"]:
            raise HTTPException(status_code=400, detail="Color for Bingo must be BLUE or RED")
    elif game_type_lower == "checkers":
        if color_upper not in ["RED", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Checkers must be RED or BLACK")
    elif game_type_lower == "shogi":
        if color_upper not in ["SENTE", "GOTE"]:
            raise HTTPException(status_code=400, detail="Color for Shogi must be SENTE or GOTE")
    elif game_type_lower == "chaturanga":
        if color_upper not in ["WHITE", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Chaturanga must be WHITE or BLACK")
    elif game_type_lower == "catan":
        if color_upper not in ["RED", "BLUE", "ORANGE", "WHITE"]:
            raise HTTPException(status_code=400, detail="Color for Catan must be RED, BLUE, ORANGE, or WHITE")
    elif game_type_lower in ("risk", "jenga"):
        if color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"]:
            raise HTTPException(status_code=400, detail=f"Invalid color for {game_type_lower.title()}")
    elif game_type_lower == "clue":
        if color_upper not in ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"]:
            raise HTTPException(status_code=400, detail="Invalid suspect color for Clue")
    elif game_type_lower == "cluedo":
        if color_upper not in ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"]:
            raise HTTPException(status_code=400, detail="Invalid suspect color for Cluedo")
    elif game_type_lower == "backgammon":
        if color_upper not in ["WHITE", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Backgammon must be WHITE or BLACK")
    elif game_type_lower == "carcassonne":
        if color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"]:
            raise HTTPException(status_code=400, detail="Invalid meeple color for Carcassonne")
    elif game_type_lower == "ticket-to-ride":
        if color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"]:
            raise HTTPException(status_code=400, detail="Invalid color for Ticket to Ride")
    elif game_type_lower in ("azul", "cascadia", "gloomhaven", "brass-birmingham", "pachisi", "scrabble"):
        if color_upper not in ["RED", "BLUE", "GREEN", "YELLOW"]:
            raise HTTPException(status_code=400, detail=f"Invalid color for {game_type_lower.title()}")
    else:
        if color_upper not in ["RED", "GREEN", "YELLOW", "BLUE"] and not color_upper.startswith("COLOR_"):
            raise HTTPException(status_code=400, detail="Invalid color for Ludo")
        
    # Store initial board_size inside board_state or initialize chess/tic-tac-toe/bingo board
    initial_board_state: Dict[str, Any]
    if game_type_lower == "go":
        initial_board_state = {"size": req.board_size}
    elif game_type_lower == "chess":
        from chess_game.logic import initialize_board as chess_init
        initial_board_state = chess_init(req.difficulty)
    elif game_type_lower == "tic-tac-toe":
        from tic_tac_toe.logic import initialize_board as ttt_init
        initial_board_state = ttt_init(req.difficulty)
    elif game_type_lower == "bingo":
        from bingo.logic import initialize_board as bingo_init
        initial_board_state = bingo_init(req.difficulty)
    elif game_type_lower == "checkers":
        from checkers.logic import initialize_board as checkers_init
        initial_board_state = checkers_init(req.difficulty)
    elif game_type_lower == "shogi":
        from shogi.logic import initialize_board as shogi_init
        initial_board_state = shogi_init(req.difficulty)
    elif game_type_lower == "chaturanga":
        from chaturanga.logic import initialize_board as chaturanga_init
        initial_board_state = chaturanga_init(req.difficulty)
    elif game_type_lower == "catan":
        from catan.logic import initialize_board as catan_init
        initial_board_state = catan_init([color_upper], req.difficulty)
    elif game_type_lower == "risk":
        from risk.logic import initialize_board as risk_init
        initial_board_state = risk_init([color_upper], req.difficulty)
    elif game_type_lower == "clue":
        from clue.logic import initialize_board as clue_init
        initial_board_state = clue_init([color_upper, "MUSTARD"], req.difficulty)
    elif game_type_lower == "backgammon":
        from backgammon.logic import initialize_board as bg_init
        initial_board_state = bg_init(req.difficulty)
    elif game_type_lower == "carcassonne":
        from carcassonne.logic import initialize_board as carc_init
        initial_board_state = carc_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "ticket-to-ride":
        from ticket_to_ride.logic import initialize_board as ttr_init
        initial_board_state = ttr_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "azul":
        from azul.logic import initialize_board as azul_init
        initial_board_state = azul_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "cascadia":
        from cascadia.logic import initialize_board as cascadia_init
        initial_board_state = cascadia_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "gloomhaven":
        from gloomhaven.logic import initialize_board as gh_init
        initial_board_state = gh_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "brass-birmingham":
        from brass.logic import initialize_board as brass_init
        initial_board_state = brass_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "pachisi":
        from pachisi.logic import initialize_board as pachisi_init
        initial_board_state = pachisi_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "scrabble":
        from scrabble.logic import initialize_board as scrabble_init
        initial_board_state = scrabble_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "cluedo":
        from cluedo.logic import initialize_board as cluedo_init
        initial_board_state = cluedo_init([color_upper, "MUSTARD"], req.difficulty)
    elif game_type_lower == "jenga":
        from jenga.logic import initialize_board as jenga_init
        initial_board_state = jenga_init([color_upper, "BLUE"], req.difficulty)
    elif game_type_lower == "ludo":
        initial_board_state = {"num_players": req.num_players, "num_pawns": req.num_pawns}
    else:
        initial_board_state = {}
        
    game = Game(game_type=game_type_lower, board_state=initial_board_state)
    session.add(game)
    player = Player(game_id=game.id, username=req.username, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)
    
    return serialize_game(game)

@app.post("/games/{game_id}/join")
async def join_game(game_id: str, req: JoinGameRequest, session: Session = Depends(get_session)):
    game = _get_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot join a game that has already started or finished")
        
    max_players = 2 if game.game_type in ["go", "chess", "tic-tac-toe", "bingo", "checkers", "shogi", "chaturanga", "backgammon"] else 4
    if game.game_type == "ludo":
        max_players = game.board_state.get("num_players", 4)
    elif game.game_type in ("risk", "clue", "cluedo", "jenga"):
        max_players = 6
    elif game.game_type in ("carcassonne", "ticket-to-ride"):
        max_players = 5
    if len(game.players) >= max_players:
        raise HTTPException(status_code=400, detail=f"Game is full (max {max_players} players)")
        
    clean_username = req.username.strip()
    if not clean_username:
        raise HTTPException(status_code=400, detail="Username is required")

    color_upper = req.color.strip().upper()
    taken_colors = {p.color for p in game.players}

    if game.game_type in ["go", "chess"]:
        if color_upper not in ["BLACK", "WHITE"]:
            raise HTTPException(status_code=400, detail="Color for Go or Chess must be BLACK or WHITE")
    elif game.game_type == "tic-tac-toe":
        if color_upper not in ["X", "O"]:
            raise HTTPException(status_code=400, detail="Color for Tic-Tac-Toe must be X or O")
    elif game.game_type == "bingo":
        if color_upper not in ["BLUE", "RED"]:
            raise HTTPException(status_code=400, detail="Color for Bingo must be BLUE or RED")
    elif game.game_type == "checkers":
        if color_upper not in ["RED", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Checkers must be RED or BLACK")
    elif game.game_type == "shogi":
        if color_upper in ("", "AUTO"):
            color_upper = "GOTE" if "SENTE" in taken_colors else "SENTE"
        elif color_upper not in ["SENTE", "GOTE"]:
            raise HTTPException(status_code=400, detail="Color for Shogi must be SENTE or GOTE")
    elif game.game_type == "chaturanga":
        if color_upper in ("", "AUTO"):
            color_upper = "BLACK" if "WHITE" in taken_colors else "WHITE"
        elif color_upper not in ["WHITE", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Chaturanga must be WHITE or BLACK")
    elif game.game_type == "backgammon":
        if color_upper in ("", "AUTO"):
            color_upper = "BLACK" if "WHITE" in taken_colors else "WHITE"
        elif color_upper not in ["WHITE", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Backgammon must be WHITE or BLACK")
    elif game.game_type in ("carcassonne", "ticket-to-ride"):
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 5 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"]:
            raise HTTPException(status_code=400, detail="Invalid color for game")
    elif game.game_type in ("azul", "cascadia", "gloomhaven", "brass-birmingham", "pachisi", "scrabble"):
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "GREEN", "YELLOW"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 4 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "GREEN", "YELLOW"]:
            raise HTTPException(status_code=400, detail=f"Invalid color for {game.game_type.title()}")
    elif game.game_type == "catan":
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "ORANGE", "WHITE"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 4 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "ORANGE", "WHITE"]:
            raise HTTPException(status_code=400, detail="Color for Catan must be RED, BLUE, ORANGE, or WHITE")
    elif game.game_type in ("risk", "jenga"):
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 6 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"]:
            raise HTTPException(status_code=400, detail=f"Invalid color for {game.game_type.title()}")
    elif game.game_type == "clue":
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 6 players)")
            color_upper = picked
        elif color_upper not in ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"]:
            raise HTTPException(status_code=400, detail="Invalid suspect color for Clue")
    elif game.game_type == "cluedo":
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 6 players)")
            color_upper = picked
        elif color_upper not in ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"]:
            raise HTTPException(status_code=400, detail="Invalid suspect color for Cluedo")
    elif game.game_type == "ludo":
        if color_upper in ("", "AUTO"):
            picked = _pick_available_ludo_color(taken_colors, max_players)
            if not picked:
                raise HTTPException(status_code=400, detail=f"Game is full (max {max_players} players)")
            color_upper = picked
        elif color_upper not in ["RED", "GREEN", "YELLOW", "BLUE"] and not color_upper.startswith("COLOR_"):
            raise HTTPException(status_code=400, detail="Invalid color for Ludo")
    else:
        if color_upper not in ["RED", "GREEN", "YELLOW", "BLUE"] and not color_upper.startswith("COLOR_"):
            raise HTTPException(status_code=400, detail="Invalid color for game")
        
    for p in game.players:
        if p.color == color_upper:
            raise HTTPException(status_code=400, detail=f"Color {color_upper} is already taken")
        if p.username == clean_username:
            raise HTTPException(status_code=400, detail=f"Username {clean_username} is already taken in this game")
            
    player = Player(game_id=game.id, username=clean_username, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)
    
    import asyncio
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "system",
        "message": f"{clean_username} ({color_upper}) has joined the lobby."
    }))
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game)
    }))
    
    return serialize_game(game)

@app.post("/games/{game_id}/add_bot")
async def add_bot(game_id: str, req: JoinGameRequest, session: Session = Depends(get_session)):
    game = _get_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Cannot add bot to a game that has already started or finished")
        
    max_players = 2 if game.game_type in ["go", "chess", "tic-tac-toe", "bingo", "checkers", "shogi", "chaturanga", "backgammon"] else 4
    if game.game_type == "ludo":
        max_players = game.board_state.get("num_players", 4)
    elif game.game_type in ("risk", "clue", "cluedo", "jenga"):
        max_players = 6
    elif game.game_type in ("carcassonne", "ticket-to-ride"):
        max_players = 5
    if len(game.players) >= max_players:
        raise HTTPException(status_code=400, detail=f"Game is full (max {max_players} players)")
        
    color_upper = req.color.strip().upper()
    taken_colors = {p.color for p in game.players}
    if game.game_type in ["go", "chess"]:
        if color_upper not in ["BLACK", "WHITE"]:
            raise HTTPException(status_code=400, detail="Color for Go or Chess must be BLACK or WHITE")
    elif game.game_type == "tic-tac-toe":
        if color_upper not in ["X", "O"]:
            raise HTTPException(status_code=400, detail="Color for Tic-Tac-Toe must be X or O")
    elif game.game_type == "bingo":
        if color_upper not in ["BLUE", "RED"]:
            raise HTTPException(status_code=400, detail="Color for Bingo must be BLUE or RED")
    elif game.game_type == "checkers":
        if color_upper not in ["RED", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Checkers must be RED or BLACK")
    elif game.game_type == "shogi":
        if color_upper in ("", "AUTO"):
            color_upper = "GOTE" if "SENTE" in taken_colors else "SENTE"
        elif color_upper not in ["SENTE", "GOTE"]:
            raise HTTPException(status_code=400, detail="Color for Shogi must be SENTE or GOTE")
    elif game.game_type == "chaturanga":
        if color_upper in ("", "AUTO"):
            color_upper = "BLACK" if "WHITE" in taken_colors else "WHITE"
        elif color_upper not in ["WHITE", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Chaturanga must be WHITE or BLACK")
    elif game.game_type == "backgammon":
        if color_upper in ("", "AUTO"):
            color_upper = "BLACK" if "WHITE" in taken_colors else "WHITE"
        elif color_upper not in ["WHITE", "BLACK"]:
            raise HTTPException(status_code=400, detail="Color for Backgammon must be WHITE or BLACK")
    elif game.game_type in ("carcassonne", "ticket-to-ride"):
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 5 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "BLACK"]:
            raise HTTPException(status_code=400, detail="Invalid color for game")
    elif game.game_type in ("azul", "cascadia", "gloomhaven", "brass-birmingham", "pachisi", "scrabble"):
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "GREEN", "YELLOW"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 4 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "GREEN", "YELLOW"]:
            raise HTTPException(status_code=400, detail=f"Invalid color for {game.game_type.title()}")
    elif game.game_type == "catan":
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "ORANGE", "WHITE"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 4 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "ORANGE", "WHITE"]:
            raise HTTPException(status_code=400, detail="Color for Catan must be RED, BLUE, ORANGE, or WHITE")
    elif game.game_type in ("risk", "jenga"):
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 6 players)")
            color_upper = picked
        elif color_upper not in ["RED", "BLUE", "GREEN", "YELLOW", "PURPLE", "ORANGE"]:
            raise HTTPException(status_code=400, detail=f"Invalid color for {game.game_type.title()}")
    elif game.game_type == "clue":
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 6 players)")
            color_upper = picked
        elif color_upper not in ["SCARLET", "MUSTARD", "WHITE", "GREEN", "PEACOCK", "PLUM"]:
            raise HTTPException(status_code=400, detail="Invalid suspect color for Clue")
    elif game.game_type == "cluedo":
        if color_upper in ("", "AUTO"):
            picked = next((c for c in ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"] if c not in taken_colors), None)
            if not picked:
                raise HTTPException(status_code=400, detail="Game is full (max 6 players)")
            color_upper = picked
        elif color_upper not in ["SCARLET", "MUSTARD", "ORCHID", "GREEN", "PEACOCK", "PLUM"]:
            raise HTTPException(status_code=400, detail="Invalid suspect color for Cluedo")
    elif game.game_type == "ludo":
        if color_upper in ("", "AUTO"):
            picked = _pick_available_ludo_color(taken_colors, max_players)
            if not picked:
                raise HTTPException(status_code=400, detail=f"Game is full (max {max_players} players)")
            color_upper = picked
        elif color_upper not in ["RED", "GREEN", "YELLOW", "BLUE"] and not color_upper.startswith("COLOR_"):
            raise HTTPException(status_code=400, detail="Invalid color for Ludo")
    else:
        if color_upper not in ["RED", "GREEN", "YELLOW", "BLUE"] and not color_upper.startswith("COLOR_"):
            raise HTTPException(status_code=400, detail="Invalid color for game")
        
    for p in game.players:
        if p.color == color_upper:
            raise HTTPException(status_code=400, detail=f"Color {color_upper} is already taken")
            
    bot_name = f"Computer (Bot) {color_upper}"
    player = Player(game_id=game.id, username=bot_name, color=color_upper)
    session.add(player)
    session.commit()
    session.refresh(game)
    
    import asyncio
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "system",
        "message": f"{bot_name} ({color_upper}) has joined the lobby."
    }))
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game)
    }))
    
    return serialize_game(game)

@app.post("/games/{game_id}/start")
async def start_game(game_id: str, session: Session = Depends(get_session)):
    game = _get_game(session, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.status != "waiting":
        raise HTTPException(status_code=400, detail="Game has already started or finished")
    if len(game.players) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 players to start")
        
    active_colors = [p.color for p in game.players]
    if game.game_type == "snake-ladder":
        from snake_ladder.logic import initialize_board
        game.board_state = initialize_board(active_colors)
        if "RED" in active_colors:
            game.current_turn = "RED"
        else:
            game.current_turn = active_colors[0]
    elif game.game_type == "go":
        from go.logic import initialize_board
        size = game.board_state.get("size", 9)
        game.board_state = initialize_board(size)
        game.current_turn = "BLACK"  # Black always plays first
    elif game.game_type == "chess":
        from chess_game.logic import initialize_board as chess_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = chess_init(difficulty=difficulty)
        game.current_turn = "WHITE"  # White always plays first
    elif game.game_type == "tic-tac-toe":
        from tic_tac_toe.logic import initialize_board as ttt_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = ttt_init(difficulty=difficulty)
        game.current_turn = "X"      # X always plays first
    elif game.game_type == "bingo":
        from bingo.logic import setup_game_boards
        game.board_state = setup_game_boards(game.board_state, active_colors)
        if "BLUE" in active_colors:
            game.current_turn = "BLUE"
        else:
            game.current_turn = active_colors[0]
    elif game.game_type == "monopoly":
        from monopoly.logic import initialize_board as monopoly_init
        game.board_state = monopoly_init(active_colors)
        if "RED" in active_colors:
            game.current_turn = "RED"
        else:
            game.current_turn = active_colors[0]
    elif game.game_type == "checkers":
        from checkers.logic import initialize_board as checkers_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = checkers_init(difficulty=difficulty)
        game.current_turn = "RED"  # Red always plays first in checkers
    elif game.game_type == "shogi":
        from shogi.logic import initialize_board as shogi_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = shogi_init(difficulty=difficulty)
        game.current_turn = "SENTE"  # Sente always moves first in Shogi
    elif game.game_type == "chaturanga":
        from chaturanga.logic import initialize_board as chaturanga_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = chaturanga_init(difficulty=difficulty)
        game.current_turn = "WHITE"  # White moves first in Chaturanga
    elif game.game_type == "catan":
        from catan.logic import initialize_board as catan_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = catan_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "risk":
        from risk.logic import initialize_board as risk_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = risk_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "clue":
        from clue.logic import initialize_board as clue_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = clue_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "backgammon":
        from backgammon.logic import initialize_board as bg_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = bg_init(difficulty=difficulty)
        game.current_turn = "WHITE"
    elif game.game_type == "carcassonne":
        from carcassonne.logic import initialize_board as carc_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = carc_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "ticket-to-ride":
        from ticket_to_ride.logic import initialize_board as ttr_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = ttr_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "azul":
        from azul.logic import initialize_board as azul_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = azul_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "cascadia":
        from cascadia.logic import initialize_board as cascadia_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = cascadia_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "gloomhaven":
        from gloomhaven.logic import initialize_board as gh_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = gh_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "brass-birmingham":
        from brass.logic import initialize_board as brass_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = brass_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "pachisi":
        from pachisi.logic import initialize_board as pachisi_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = pachisi_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "scrabble":
        from scrabble.logic import initialize_board as scrabble_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = scrabble_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "cluedo":
        from cluedo.logic import initialize_board as cluedo_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = cluedo_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    elif game.game_type == "jenga":
        from jenga.logic import initialize_board as jenga_init
        difficulty = game.board_state.get("difficulty", "medium")
        game.board_state = jenga_init(active_colors, difficulty=difficulty)
        game.current_turn = active_colors[0]
    else:
        from ludo.logic import initialize_board
        # Preserve custom ludo config if present
        num_pawns = game.board_state.get("num_pawns", 4)
        num_players_intended = game.board_state.get("num_players", 4)
        game.board_state = initialize_board(active_colors, num_pawns=num_pawns)
        game.board_state["num_pawns"] = num_pawns
        game.board_state["num_players"] = num_players_intended
        
        if "RED" in active_colors:
            game.current_turn = "RED"
        else:
            game.current_turn = active_colors[0]
        
    game.status = "playing"
    game.has_rolled = False
    game.last_roll = None
    
    session.add(game)
    session.commit()
    session.refresh(game)
    
    import asyncio
    asyncio.create_task(manager.broadcast(game.id, {
        "type": "state",
        "game": serialize_game(game)
    }))
    asyncio.create_task(handle_bot_turns(game.id))
    
    return serialize_game(game)

@app.websocket("/games/{game_id}/ws")
async def websocket_endpoint(websocket: WebSocket, game_id: str, username: str):
    # Establish separate db transaction for verification
    with Session(engine) as session:
        game = _get_game(session, game_id)
        if not game:
            await websocket.accept()
            await websocket.close(code=4004, reason="Game not found")
            return
        game_id = game.id
            
        player = session.exec(
            select(Player).where(Player.game_id == game_id, Player.username == username)
        ).first()
        if not player:
            await websocket.accept()
            await websocket.close(code=4003, reason="Player not registered in this game")
            return
            
        player_color = player.color

    await manager.connect(game_id, websocket)
    
    # Broadcast join event
    await manager.broadcast(game_id, {
        "type": "system",
        "message": f"{username} ({player_color}) has connected to the game."
    })
    
    # Send current state
    should_trigger_bot = False
    with Session(engine) as session:
        db_game = session.get(Game, game_id)
        if db_game:
            await manager.broadcast(game_id, {
                "type": "state",
                "game": serialize_game(db_game)
            })
            if db_game.status == "playing":
                curr_p = next((p for p in db_game.players if p.color == db_game.current_turn), None)
                should_trigger_bot = curr_p is not None and curr_p.username.startswith("Computer (Bot)")

    if should_trigger_bot:
        import asyncio
        asyncio.create_task(handle_bot_turns(game_id))
    
    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")
            
            with Session(engine) as db:
                db_game = db.get(Game, game_id)
                db_player = db.exec(
                    select(Player).where(Player.game_id == game_id, Player.username == username)
                ).first()
                
                if not db_game or not db_player:
                    await websocket.send_json({"type": "error", "message": "Game or player context lost."})
                    continue
                    
                if db_game.status == "waiting" and action in ["roll_dice", "move_token"]:
                    await websocket.send_json({"type": "error", "message": "Game has not started yet."})
                    continue
                if db_game.status == "finished" and action in ["roll_dice", "move_token"]:
                    await websocket.send_json({"type": "error", "message": "Game is already finished."})
                    continue
                    
                if action == "roll_dice":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    if db_game.game_type == "snake-ladder":
                        # Snakes & Ladders automatic move logic
                        roll = random.randint(1, 6)
                        from snake_ladder import make_move as sl_make_move, check_winner as sl_check_winner
                        from ludo import get_next_turn
                        
                        new_board_state, move_desc = sl_make_move(db_game.board_state, db_player.color, roll)
                        db_game.board_state = new_board_state
                        db_game.last_roll = roll
                        db_game.has_rolled = False
                        
                        winner = sl_check_winner(new_board_state)
                        if winner:
                            db_game.status = "finished"
                            db_game.winner = winner
                            db_game.current_turn = None
                            move_desc += f" {db_player.username} HAS WON THE GAME!"
                        else:
                            if roll == 6:
                                move_desc += f" {db_player.username} rolled a 6 and gets another turn!"
                            else:
                                active_colors = [p.color for p in db_game.players]
                                next_color = get_next_turn(db_player.color, active_colors)
                                db_game.current_turn = next_color
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",  # broadcast as a move event
                            "username": db_player.username,
                            "color": db_player.color,
                            "roll": roll,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        import asyncio
                        asyncio.create_task(handle_bot_turns(game_id))
                    else:
                        # Ludo standard roll logic
                        if db_game.has_rolled:
                            await websocket.send_json({"type": "error", "message": "You have already rolled. Move a token."})
                            continue
                            
                        roll = random.randint(1, 6)
                        db_game.last_roll = roll
                        db_game.has_rolled = True
                        
                        tokens = db_game.board_state[db_player.color]
                        msg = f"{db_player.username} ({db_player.color}) rolled a {roll}."
                        
                        from ludo.rules import has_valid_moves, get_next_turn
                        active_colors = [p.color for p in db_game.players]
                        if not has_valid_moves(db_player.color, tokens, roll, active_colors):
                            db_game.has_rolled = False
                            active_colors = [p.color for p in db_game.players]
                            next_color = get_next_turn(db_player.color, active_colors)
                            db_game.current_turn = next_color
                            msg += f" No valid moves available. Turn passes to {next_color}."
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "roll",
                            "username": db_player.username,
                            "color": db_player.color,
                            "roll": roll,
                            "message": msg,
                            "game": serialize_game(db_game)
                        })
                        import asyncio
                        asyncio.create_task(handle_bot_turns(game_id))
                    
                elif action == "move_token":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    if not db_game.has_rolled or db_game.last_roll is None:
                        await websocket.send_json({"type": "error", "message": "You need to roll the dice first."})
                        continue
                        
                    token_idx = data.get("token_idx")
                    num_pawns = db_game.board_state.get("num_pawns", 4)
                    if token_idx is None or not (0 <= token_idx < num_pawns):
                        await websocket.send_json({"type": "error", "message": f"Invalid token index (must be 0 to {num_pawns - 1})."})
                        continue
                        
                    from ludo.logic import make_move, check_winner
                    from ludo.rules import get_next_turn
                    
                    board_copy = {k: (list(v) if isinstance(v, list) else v) for k, v in db_game.board_state.items()}
                    active_colors = [p.color for p in db_game.players]
                    new_board_state, captured, move_desc = make_move(
                        board_copy, db_player.color, token_idx, db_game.last_roll, active_colors
                    )
                    
                    if new_board_state[db_player.color][token_idx] == db_game.board_state[db_player.color][token_idx]:
                        await websocket.send_json({"type": "error", "message": f"Invalid move: {move_desc}"})
                        continue
                        
                    db_game.board_state = new_board_state
                    
                    winner = check_winner(new_board_state, active_colors)
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        move_desc += f" {winner} HAS WON THE GAME!"
                    else:
                        if db_game.last_roll == 6 or captured:
                            move_desc += f" {db_player.color} gets another roll!"
                        else:
                            active_colors = [p.color for p in db_game.players]
                            next_color = get_next_turn(db_player.color, active_colors)
                            db_game.current_turn = next_color
                            
                    db_game.has_rolled = False
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "token_idx": token_idx,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                    
                elif action == "place_stone":
                    if db_game.game_type != "go":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                        
                    pass_turn = data.get("pass_turn", False)
                    
                    if pass_turn:
                        db_game.board_state = {**db_game.board_state, "consecutive_passes": db_game.board_state.get("consecutive_passes", 0) + 1}
                        from go.rules import get_next_turn_go as go_get_next_turn
                        from go.logic import calculate_score
                        
                        msg = f"{db_player.username} ({db_player.color}) passed."
                        
                        if db_game.board_state["consecutive_passes"] >= 2:
                            score = calculate_score(db_game.board_state)
                            db_game.status = "finished"
                            db_game.winner = score["winner"]
                            db_game.current_turn = None
                            msg += f" Both players passed. Game ended! Scores - Black: {score['BLACK']}, White: {score['WHITE']}. Winner: {score['winner']}!"
                        else:
                            db_game.current_turn = go_get_next_turn(db_player.color)
                            
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": db_player.username,
                            "color": db_player.color,
                            "message": msg,
                            "game": serialize_game(db_game)
                        })
                        import asyncio
                        asyncio.create_task(handle_bot_turns(game_id))
                        
                    else:
                        row = data.get("row")
                        col = data.get("col")
                        if row is None or col is None:
                            await websocket.send_json({"type": "error", "message": "Row and Col are required."})
                            continue
                            
                        from go.logic import make_move as go_make_move
                        from go.rules import get_next_turn_go as go_get_next_turn
                        
                        new_board_state, success, move_desc = go_make_move(db_game.board_state, db_player.color, row, col)
                        if not success:
                            await websocket.send_json({"type": "error", "message": move_desc})
                            continue
                            
                        db_game.board_state = new_board_state
                        db_game.current_turn = go_get_next_turn(db_player.color)
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": db_player.username,
                            "color": db_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        import asyncio
                        asyncio.create_task(handle_bot_turns(game_id))
                elif action == "move_piece":
                    if db_game.game_type != "chess":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                        
                    from_square = data.get("from_square")
                    to_square = data.get("to_square")
                    promotion = data.get("promotion")
                    
                    if not from_square or not to_square:
                        await websocket.send_json({"type": "error", "message": "from_square and to_square are required."})
                        continue
                        
                    move_uci = f"{from_square}{to_square}{promotion or ''}"
                    
                    from chess_game.logic import make_move as chess_make_move
                    from chess_game.rules import get_next_turn_chess, is_game_over as chess_is_game_over
                    
                    new_board_state, success, move_desc = chess_make_move(db_game.board_state, move_uci)
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue
                        
                    db_game.board_state = new_board_state
                    
                    is_over, winner = chess_is_game_over(new_board_state["fen"])
                    if is_over:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        move_desc += f" Game Over! Winner: {winner}"
                    else:
                        db_game.current_turn = get_next_turn_chess(db_player.color)
                        
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "place_mark":
                    if db_game.game_type != "tic-tac-toe":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                        
                    position = data.get("position")
                    if position is None:
                        await websocket.send_json({"type": "error", "message": "Position is required."})
                        continue
                        
                    from tic_tac_toe.logic import make_move as ttt_make_move
                    from tic_tac_toe.rules import get_next_turn_ttt, check_winner_ttt
                    
                    new_board_state, success, move_desc = ttt_make_move(db_game.board_state, db_player.color, position)
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue
                        
                    db_game.board_state = new_board_state
                    
                    winner = check_winner_ttt(new_board_state["board"])
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        if winner == "DRAW":
                            move_desc += " Game Over! It's a DRAW!"
                        else:
                            move_desc += f" Game Over! Winner: {winner}"
                    else:
                        db_game.current_turn = get_next_turn_ttt(db_player.color)
                        
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "choose_number":
                    if db_game.game_type != "bingo":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                        
                    number = data.get("number")
                    if number is None:
                        await websocket.send_json({"type": "error", "message": "Number is required."})
                        continue
                        
                    from bingo.logic import make_move as bingo_make_move
                    from bingo.rules import get_next_turn_bingo, check_winner_bingo
                    
                    new_board_state, success, move_desc = bingo_make_move(db_game.board_state, db_player.color, number)
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue
                        
                    db_game.board_state = new_board_state
                    
                    winner = check_winner_bingo(new_board_state)
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        if winner == "DRAW":
                            move_desc += " Game Over! It's a DRAW!"
                        else:
                            move_desc += f" Game Over! Winner: {winner}"
                    else:
                        db_game.current_turn = get_next_turn_bingo(db_player.color)
                        
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "move_piece":
                    if db_game.game_type != "checkers":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                        
                    from_pos = data.get("from_pos")
                    to_pos = data.get("to_pos")
                    if from_pos is None or to_pos is None:
                        await websocket.send_json({"type": "error", "message": "from_pos and to_pos are required."})
                        continue
                        
                    from checkers.logic import make_move as checkers_make_move
                    from checkers.rules import get_next_turn_checkers, check_winner_checkers
                    
                    new_board_state, success, move_desc = checkers_make_move(
                        db_game.board_state, db_player.color, from_pos, to_pos
                    )
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue
                        
                    db_game.board_state = new_board_state
                    
                    # Check for chain jumps
                    if new_board_state.get("chain_from") is not None:
                        db_game.has_rolled = False
                        db_game.last_roll = None
                        db.add(db_game)
                        db.commit()
                        db.refresh(db_game)
                        await manager.broadcast(game_id, {
                            "type": "move",
                            "username": db_player.username,
                            "color": db_player.color,
                            "message": move_desc,
                            "game": serialize_game(db_game)
                        })
                        continue
                    
                    winner = check_winner_checkers(new_board_state)
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        if winner == "DRAW":
                            move_desc += " Game Over! It's a DRAW!"
                        else:
                            move_desc += f" Game Over! Winner: {winner}"
                    else:
                        db_game.current_turn = get_next_turn_checkers(db_player.color)
                        
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "move_shogi":
                    if db_game.game_type != "shogi":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    from_pos = data.get("from_pos")
                    to_pos = data.get("to_pos")
                    promote = bool(data.get("promote", False))
                    drop_piece = data.get("drop_piece")
                    if to_pos is None or (from_pos is None and not drop_piece):
                        await websocket.send_json({"type": "error", "message": "Invalid Shogi move payload."})
                        continue
                    from shogi.logic import make_move as shogi_make_move
                    from shogi.rules import get_next_turn_shogi, check_winner_shogi
                    new_board_state, success, move_desc = shogi_make_move(
                        db_game.board_state,
                        db_player.color,
                        from_pos,
                        to_pos,
                        promote=promote,
                        drop_piece=drop_piece,
                    )
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue
                    db_game.board_state = new_board_state
                    next_color = get_next_turn_shogi(db_player.color)
                    winner = check_winner_shogi(new_board_state, next_color)
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        move_desc += f" Checkmate! Winner: {winner}"
                    else:
                        db_game.current_turn = next_color
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "move_chaturanga":
                    if db_game.game_type != "chaturanga":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    from_pos = data.get("from_pos")
                    to_pos = data.get("to_pos")
                    if from_pos is None or to_pos is None:
                        await websocket.send_json({"type": "error", "message": "from_pos and to_pos are required."})
                        continue
                    from chaturanga.logic import make_move as chaturanga_make_move
                    from chaturanga.rules import get_next_turn_chaturanga, check_winner_chaturanga
                    new_board_state, success, move_desc = chaturanga_make_move(
                        db_game.board_state,
                        db_player.color,
                        from_pos,
                        to_pos,
                    )
                    if not success:
                        await websocket.send_json({"type": "error", "message": move_desc})
                        continue
                    db_game.board_state = new_board_state
                    next_color = get_next_turn_chaturanga(db_player.color)
                    winner, reason = check_winner_chaturanga(new_board_state, next_color)
                    if winner:
                        db_game.status = "finished"
                        db_game.winner = winner
                        db_game.current_turn = None
                        if reason:
                            move_desc += f" {reason}"
                    else:
                        db_game.current_turn = next_color
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "catan_action":
                    if db_game.game_type != "catan":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from catan.logic import make_action as catan_make_action
                    new_board_state, success, move_desc, next_col = catan_make_action(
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
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "risk_action":
                    if db_game.game_type != "risk":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from risk.logic import make_action as risk_make_action
                    new_board_state, success, move_desc, next_col = risk_make_action(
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
                    elif next_col is not None:
                        db_game.current_turn = next_col
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "clue_action":
                    if db_game.game_type != "clue":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from clue.logic import make_action as clue_make_action
                    new_board_state, success, move_desc, next_col = clue_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "backgammon_action":
                    if db_game.game_type != "backgammon":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from backgammon.logic import make_action as bg_make_action
                    new_board_state, success, move_desc, next_col = bg_make_action(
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
                    elif next_col is not None:
                        db_game.current_turn = next_col
                    db_game.has_rolled = False
                    db_game.last_roll = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "carcassonne_action":
                    if db_game.game_type != "carcassonne":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from carcassonne.logic import make_action as carc_make_action
                    new_board_state, success, move_desc, next_col = carc_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "ttr_action":
                    if db_game.game_type != "ticket-to-ride":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from ticket_to_ride.logic import make_action as ttr_make_action
                    new_board_state, success, move_desc, next_col = ttr_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "azul_action":
                    if db_game.game_type != "azul":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from azul.logic import make_action as azul_make_action
                    new_board_state, success, move_desc, next_col = azul_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "cascadia_action":
                    if db_game.game_type != "cascadia":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from cascadia.logic import make_action as cascadia_make_action
                    new_board_state, success, move_desc, next_col = cascadia_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "gloomhaven_action":
                    if db_game.game_type != "gloomhaven":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from gloomhaven.logic import make_action as gh_make_action
                    new_board_state, success, move_desc, next_col = gh_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "brass_action":
                    if db_game.game_type != "brass-birmingham":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from brass.logic import make_action as brass_make_action
                    new_board_state, success, move_desc, next_col = brass_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "pachisi_action":
                    if db_game.game_type != "pachisi":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from pachisi.logic import make_action as pachisi_make_action
                    new_board_state, success, move_desc, next_col = pachisi_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "scrabble_action":
                    if db_game.game_type != "scrabble":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from scrabble.logic import make_action as scrabble_make_action
                    new_board_state, success, move_desc, next_col = scrabble_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "cluedo_action":
                    if db_game.game_type != "cluedo":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from cluedo.logic import make_action as cluedo_make_action
                    new_board_state, success, move_desc, next_col = cluedo_make_action(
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "jenga_action":
                    if db_game.game_type != "jenga":
                        await websocket.send_json({"type": "error", "message": "Action not allowed for this game type."})
                        continue
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    action_type = data.get("action_type")
                    payload = data.get("payload") or {}
                    if not action_type:
                        await websocket.send_json({"type": "error", "message": "action_type is required."})
                        continue
                    from jenga.logic import make_action as jenga_make_action
                    new_board_state, success, move_desc, next_col = jenga_make_action(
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
                    if new_board_state.get("phase") == "collapsed":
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
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": move_desc,
                        "game": serialize_game(db_game)
                    })
                    import asyncio
                    asyncio.create_task(handle_bot_turns(game_id))
                elif action == "roll_dice_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    if db_game.board_state.get("phase") != "roll":
                        await websocket.send_json({"type": "error", "message": "You have already rolled this turn."})
                        continue
                    roll1 = random.randint(1, 6)
                    roll2 = random.randint(1, 6)
                    from monopoly.logic import make_move as mono_make_move
                    new_board_state, msg = mono_make_move(db_game.board_state, db_player.color, roll1, roll2)
                    db_game.board_state = new_board_state
                    db_game.last_roll = roll1 + roll2
                    if new_board_state.get("phase") == "finished":
                        db_game.status = "finished"
                        active_players = [col for col, p in new_board_state["players"].items() if not p["bankrupt"]]
                        if active_players:
                            db_game.winner = active_players[0]
                        db_game.current_turn = None
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "buy_property_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    property_idx = data.get("property_idx")
                    if property_idx is None:
                        await websocket.send_json({"type": "error", "message": "Property index is required."})
                        continue
                    from monopoly.logic import buy_property as mono_buy
                    new_board_state, success, msg = mono_buy(db_game.board_state, db_player.color, property_idx)
                    if not success:
                        await websocket.send_json({"type": "error", "message": msg})
                        continue
                    db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "build_house_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    property_idx = data.get("property_idx")
                    if property_idx is None:
                        await websocket.send_json({"type": "error", "message": "Property index is required."})
                        continue
                    from monopoly.logic import build_house as mono_build_house
                    new_board_state, success, msg = mono_build_house(db_game.board_state, db_player.color, property_idx)
                    if not success:
                        await websocket.send_json({"type": "error", "message": msg})
                        continue
                    db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "sell_house_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    property_idx = data.get("property_idx")
                    if property_idx is None:
                        await websocket.send_json({"type": "error", "message": "Property index is required."})
                        continue
                    from monopoly.logic import sell_house as mono_sell_house
                    new_board_state, success, msg = mono_sell_house(db_game.board_state, db_player.color, property_idx)
                    if not success:
                        await websocket.send_json({"type": "error", "message": msg})
                        continue
                    db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "mortgage_property_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    property_idx = data.get("property_idx")
                    if property_idx is None:
                        await websocket.send_json({"type": "error", "message": "Property index is required."})
                        continue
                    from monopoly.logic import mortgage_property as mono_mortgage
                    new_board_state, success, msg = mono_mortgage(db_game.board_state, db_player.color, property_idx)
                    if not success:
                        await websocket.send_json({"type": "error", "message": msg})
                        continue
                    db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "pay_jail_fine_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    from monopoly.logic import pay_jail_fine as mono_pay_jail
                    new_board_state, success, msg = mono_pay_jail(db_game.board_state, db_player.color)
                    if not success:
                        await websocket.send_json({"type": "error", "message": msg})
                        continue
                    db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "declare_bankruptcy_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    from monopoly.logic import declare_bankruptcy as mono_bankrupt
                    new_board_state, success, msg = mono_bankrupt(db_game.board_state, db_player.color)
                    if not success:
                        await websocket.send_json({"type": "error", "message": msg})
                        continue
                    db_game.board_state = new_board_state
                    if new_board_state.get("phase") == "finished":
                        db_game.status = "finished"
                        active_players = [col for col, p in new_board_state["players"].items() if not p["bankrupt"]]
                        if active_players:
                            db_game.winner = active_players[0]
                        db_game.current_turn = None
                    else:
                        from monopoly.logic import end_turn as mono_end_turn
                        active_colors = [p.color for p in db_game.players]
                        new_board_state, pass_msg = mono_end_turn(db_game.board_state, active_colors)
                        db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "end_turn_monopoly":
                    if db_game.current_turn != db_player.color:
                        await websocket.send_json({"type": "error", "message": "It is not your turn."})
                        continue
                    if db_game.board_state.get("phase") == "roll":
                        await websocket.send_json({"type": "error", "message": "You must roll the dice first."})
                        continue
                    from monopoly.logic import end_turn as mono_end_turn
                    active_colors = [p.color for p in db_game.players]
                    new_board_state, msg = mono_end_turn(db_game.board_state, active_colors)
                    db_game.board_state = new_board_state
                    db.add(db_game)
                    db.commit()
                    db.refresh(db_game)
                    await manager.broadcast(game_id, {
                        "type": "move",
                        "username": db_player.username,
                        "color": db_player.color,
                        "message": msg,
                        "game": serialize_game(db_game)
                    })
                elif action == "chat":
                    msg = data.get("message", "")
                    if msg:
                        await manager.broadcast(game_id, {
                            "type": "chat",
                            "username": db_player.username,
                            "color": db_player.color,
                            "message": msg
                        })
                        
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"WebSocket error: {e}")
    finally:
        manager.disconnect(game_id, websocket)
        await manager.broadcast(game_id, {
            "type": "system",
            "message": f"{username} has disconnected."
        })