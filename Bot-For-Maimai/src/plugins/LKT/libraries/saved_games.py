"""Replay committed inputs to restore the suspended round generator."""
import random

from ..._data_paths import read_data, write_data
from ..core import stream
from ..core.round import Roundloop
from .userdata import Player


FILENAME = "lkt_games.json"


def save(gid, record):
    records = read_data(FILENAME)
    if record is None:
        records.pop(gid, None)
    else:
        records[gid] = record
    write_data(FILENAME, records)


def new_record(game, bot_id):
    return {
        "version": 1,
        "bot_id": bot_id,
        "owner": game.user_id,
        "token": game.room_token,
        "players": [[uid, player.role] for uid, player in game.players.items()],
        "generals": {},
        "cards": game.cards,
        "seed": random.SystemRandom().getrandbits(128),
        "started": False,
        "actions": [],
        "choice_from": 0,
        "messages": [],
    }


def restore(gid, record):
    if record["version"] != 1:
        raise ValueError("不支持的 LKT 存档版本")
    game = stream.Main_step(record["owner"], gid)
    game.room_token = record["token"]
    game.cards = list(record["cards"])
    game.user_ids = [uid for uid, _ in record["players"]]
    game.players = {uid: Player(uid, role) for uid, role in record["players"]}
    game.room_step = 2
    for uid, state in record["generals"].items():
        player = game.players[uid]
        player.general, player.health, player.skill = state
        player.skill = list(player.skill)
        player.max_health = player.health
    if not record["started"]:
        return game, None
    if game.start_game() != "SUCCESS":
        raise ValueError("LKT 存档缺少已选武将")
    engine = Roundloop(game, random.Random(record["seed"]))
    choice_from = record.setdefault("choice_from", len(record["actions"]))
    for index, (uid, words) in enumerate(record["actions"]):
        engine.choice_enabled = index >= choice_from
        if uid not in engine.allowed or game.room_step != 3:
            raise ValueError("LKT 存档与当前回合规则不一致")
        engine.messages.clear()
        engine.advance((uid, words))
    engine.choice_enabled = True
    engine.messages.clear()
    engine.messages.extend(tuple(message) for message in record["messages"])
    position = [game.room_step, engine.current, sorted(engine.allowed), engine.counter_name, bool(engine.card_window)]
    if position[:len(record["position"])] != record["position"]:
        raise ValueError("LKT 存档无法恢复到原来的响应位置")
    return game, engine
