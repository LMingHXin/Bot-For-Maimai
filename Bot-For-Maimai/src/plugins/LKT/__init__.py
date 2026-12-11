import asyncio
import random
import re
from collections import defaultdict

from nonebot import get_bots, get_driver, get_plugin_config, on_command, on_fullmatch, on_message
from nonebot.log import logger
from nonebot.plugin import PluginMetadata
from nonebot.typing import T_State
from nonebot.adapters.onebot.v11 import Message, MessageSegment, Bot, GroupMessageEvent, PrivateMessageEvent
from nonebot_plugin_alconna.uniseg import message_recall
from nonebot.rule import Rule, to_me
from nonebot.params import CommandArg

from .core import stream
from .core.round import COUNTER_SECONDS, Roundloop
from .libraries import constantdata, saved_games
from ..room import room_delete_handlers
from .config import Config

__plugin_meta__ = PluginMetadata(
    name="ktt",
    description="",
    usage="",
    config=Config,
)

config = get_plugin_config(Config)

PLAY_GROUP_ID = 1060336528


async def in_play_group(event: GroupMessageEvent) -> bool:
    return event.group_id == PLAY_GROUP_ID


play_group = Rule(in_play_group)
group_command = play_group & to_me()
gather = on_command("ktt", priority=5, block=False, aliases={"开三国杀", "开始三国杀"}, rule=group_command)
start = on_command("start_ktt", priority=5, block=False, aliases={"开始游戏", "开始ktt"}, rule=group_command)
join = on_command("join_ktt", priority=5, block=False, aliases={"加入三国杀", "加入ktt"}, rule=group_command)
quit = on_command("quit_ktt", priority=5, block=False, aliases={"退出三国杀", "退出ktt"}, rule=group_command)
choose_general = on_command("choose_general", priority=5, block=False, aliases={"选择武将"}, rule=group_command)
seek_room = on_command("seek_ktt", priority=5, block=False, aliases={"查找三国杀房间", "查找ktt房间"}, rule=group_command)
query = on_fullmatch("查询", priority=5, block=False, rule=group_command)
general_help = on_command("武将池", aliases={"武将帮助"}, priority=5, rule=group_command)
card = on_fullmatch(("card", "手牌", "/card", "/手牌"), priority=5, block=True, rule=play_group)
round_messages = on_message(priority=20, block=False, rule=play_group)
private_responses = on_message(priority=20, block=False)
games = {}
rounds = {}
locks = defaultdict(asyncio.Lock)
counter_timers = {}
records = saved_games.read_data(saved_games.FILENAME)


def mentions(text):
    message = Message()
    for index, part in enumerate(re.split(r"<@(\d+)>", text)):
        if part:
            message.append(MessageSegment.at(part) if index % 2 else MessageSegment.text(part))
    return message


def checkpoint(gid, engine=None):
    record = records[gid]
    if engine is not None:
        record["actions"] = engine.actions
        record["position"] = [engine.game.room_step, engine.current, sorted(engine.allowed), engine.counter_name, bool(engine.card_window)]
        record["messages"] = engine.messages.copy()
    saved_games.save(gid, record)


async def expire_counter(bot, gid, engine, window):
    async with locks[gid]:
        if rounds.get(gid) is not engine or (engine.card_window or engine.counter_window) is not window:
            return
        if engine.card_window is window:
            engine.advance((next(iter(engine.allowed)), ["card_timeout"]))
        else:
            engine.expire_counter(window)
        checkpoint(gid, engine)
        await broadcast(bot, gid, engine)
        if engine.game.room_step == 4:
            close_game(gid)


async def broadcast(bot, gid, engine):
    try:
        while engine.messages:
            uid, text = engine.messages[0]
            if uid is None:
                await bot.send_group_msg(group_id=int(gid), message=mentions(text))
            else:
                await bot.send_private_msg(user_id=int(uid), message=text)
            engine.messages.pop(0)
    finally:
        if records[gid]["messages"] != engine.messages:
            checkpoint(gid, engine)
        schedule_counter(bot, gid, engine)


def schedule_counter(bot, gid, engine):
    window = engine.card_window or engine.counter_window
    pending = counter_timers.get(gid)
    if pending and pending[0] is window:
        return
    if pending:
        counter_timers.pop(gid)[1].cancel()
    if window is not None:
        def on_timeout():
            asyncio.create_task(expire_counter(bot, gid, engine, window))

        timer = asyncio.get_running_loop().call_later(COUNTER_SECONDS, on_timeout)
        counter_timers[gid] = (window, timer)


def close_game(gid):
    game = games[gid]
    game.room_api.close_room(game.room_token)
    saved_games.save(gid, None)
    timer = counter_timers.pop(gid, None)
    if timer:
        timer[1].cancel()
    records.pop(gid, None)
    rounds.pop(gid, None)
    games.pop(gid, None)


async def delete_saved_game(gid, token):
    async with locks[gid]:
        record = records.get(gid)
        if not record or record["token"] != token:
            return
        if gid in games:
            close_game(gid)
        else:
            saved_games.save(gid, None)
            records.pop(gid, None)


room_delete_handlers[:] = [handler for handler in room_delete_handlers if handler.__module__ != __name__]
room_delete_handlers.append(delete_saved_game)


@general_help.handle()
async def handle_general_help(args: Message = CommandArg()):
    name = args.extract_plain_text().strip()
    if not name:
        pool = "\n".join(f"{name} · {info['health']} 体力 · {'、'.join(info['skills'])}"
                         for name, info in constantdata.generals.items())
        await general_help.finish("武将池\n" + pool + "\n发送「武将帮助 武将名」查看技能效果。")
    info = constantdata.generals.get(name)
    if info is None:
        await general_help.finish("未找到这个武将，可发送「武将池」查看名单。")
    skills = "\n".join(f"{skill}：{constantdata.skill_effects[skill]}" for skill in info["skills"])
    await general_help.finish(f"{name} · {info['health']} 体力\n{skills}")


@card.handle()
async def handle_card(bot: Bot, event: GroupMessageEvent):
    engine = rounds.get(str(event.group_id))
    uid = event.get_user_id()
    if engine and uid in engine.players:
        await bot.send_private_msg(user_id=int(uid), message=engine.hand_text(engine.players[uid]))


@seek_room.handle()
async def handle_seek(bot: Bot, event: GroupMessageEvent, state: T_State, args: Message = CommandArg()):
    uid = event.get_user_id()
    gid = event.group_id # type: ignore
    room_api = stream.Main_step(str(uid), str(gid)).room_api
    active_rooms = room_api.seek_group_rooms()
    if not active_rooms:
        await seek_room.finish("当前群内暂无三国杀房间~", at_sender=True)
    msg = "当前群内的三国杀房间有：\n"
    for data in active_rooms.values():
        status = "进行中" if not data["status"] else "等待中"
        msg += f"房间名称：{data['room_name']}\n房间状态：{status}\n当前玩家数：{len(data['user_ids'])}\n---\n"
    await seek_room.finish(msg, reply=True)

@gather.handle()
async def handle_gather(bot: Bot, event: GroupMessageEvent, state: T_State, args: Message = CommandArg()):
    uid = event.get_user_id()
    gid = event.group_id # type: ignore
    main_step = stream.Main_step(str(uid), str(gid))
    re = main_step.create()
    if re == "FAILED":
        await gather.finish("房间创建失败，可能是以下两个原因：\n1.您已加入/创建房间，无法创建新的房间\n2.您所在的群内可能有房间正在进行三国杀游戏，请您等待结束后再创建三国杀房间", reply=True)
    state["room_token"] = main_step.room_token
    await bot.send_private_msg(user_id=int(uid), message=f"创建成功~\n房间TOKEN为{main_step.room_token}\n请复制token给群聊以便其他玩家加入~")
    await gather.send(group_id=int(gid), message=f"创建了三国杀房间~\n已经私信通知他力！他将复制TOKEN给大家加入！", at_sender=True)
    
@join.handle()
async def handle_join(bot: Bot, event: GroupMessageEvent, state: T_State, args: Message = CommandArg()):
    uid = event.get_user_id()
    gid = event.group_id # type: ignore
    room_token = args.extract_plain_text().strip()
    if not room_token:
        await join.finish("请提供房间TOKEN以加入房间~", at_sender=True)
    room_api = stream.Main_step(str(uid), str(gid)).room_api
    success = room_api.join_room(room_token)
    if success:
        id = str(event.message_id)  # type: ignore
        await message_recall(id)
        await join.send(group_id=int(gid), message=f"加入了房间~", at_sender=True)
    else:
        await join.finish("加入房间失败，请检查TOKEN是否正确或您是否已在房间中~\n当然，这个房间可能已经开始游戏了，无法加入新的玩家", at_sender=True)
        
@quit.handle()
async def handle_quit(bot: Bot, event: GroupMessageEvent, state: T_State, args: Message = CommandArg()):
    uid = event.get_user_id()
    gid = event.group_id # type: ignore
    room_token = args.extract_plain_text().strip()
    if not room_token:
        await quit.finish("请提供房间TOKEN以退出房间~", at_sender=True)
    room_api = stream.Main_step(str(uid), str(gid)).room_api
    re = room_api.quit_room(room_token)
    if re == "ROOM_CLOSED":
        await quit.finish("房间已关闭，无法退出~", at_sender=True)
    if re == "NOT_IN_ROOM":
        await quit.finish("你未加入本群的这个三国杀房间。", at_sender=True)
    id = str(event.message_id)
    await message_recall(id)
    await quit.send(mentions(f"<@{uid}> 退出了房间。"))
    if re == "DISBANDED":
        await quit.send(group_id=int(gid), message="房间已无玩家，已解散。")
        
@start.handle()
async def handle_start(bot: Bot, event: GroupMessageEvent, args: Message = CommandArg()):
    gid, uid = str(event.group_id), event.get_user_id()
    async with locks[gid]:
        if gid in games:
            await start.finish("群内已有进行中的对局。")
        if gid in records:
            await start.finish("本群有未能加载的对局存档，请管理员检查机器人日志。")
        game = stream.Main_step(uid, gid)
        game.room_token = args.extract_plain_text().strip()
        if not game.confirm():
            await start.finish("请房主提供本群的房间 TOKEN。房间至少需要两名玩家，且群内不能有其他已锁定的对局。")
        roles = game.divide()
        records[gid] = saved_games.new_record(game, bot.self_id)
        checkpoint(gid)
        games[gid] = game
        for player_id, identity in roles.items():
            await bot.send_private_msg(user_id=int(player_id), message=f"你的身份是{identity}。")
        lord = next(i for i, identity in roles.items() if identity == "主公")
        await start.finish(mentions(f"主公是 <@{lord}>。请各位 @机器人 选择武将 武将名。"))


@choose_general.handle()
async def handle_choose_general(bot: Bot, event: GroupMessageEvent, args: Message = CommandArg()):
    gid, uid = str(event.group_id), event.get_user_id()
    async with locks[gid]:
        game = games.get(gid)
        if not game or uid not in game.players or game.room_step != 2:
            return
        if game.select(uid, args.extract_plain_text().strip()) != "SUCCESS":
            await choose_general.finish("请选择武将表中尚未被选用的武将。")
        player = game.players[uid]
        record = records[gid]
        record["generals"][uid] = [player.general, player.health, player.skill.copy()]
        if game.start_game() != "SUCCESS":
            checkpoint(gid)
            await choose_general.finish("已选将，等待其他玩家。")
        record["started"] = True
        rounds[gid] = Roundloop(game, random.Random(record["seed"]))
        checkpoint(gid, rounds[gid])
        await broadcast(bot, gid, rounds[gid])


@query.handle()
async def handle_query(event: GroupMessageEvent):
    gid = str(event.group_id)
    engine = rounds.get(gid)
    if engine:
        await query.finish(mentions(engine.status()))
    if gid in records and gid not in games:
        await query.finish("本群有未能加载的对局存档，请管理员检查机器人日志。")
    if gid not in games:
        rooms = stream.Main_step(event.get_user_id(), gid).room_api.seek_group_rooms()
        if any(not record["status"] for record in rooms.values()):
            await query.finish("房间仍在，但本局状态已丢失。请房主用原 TOKEN 执行「开始游戏 TOKEN」重新开局。")


@round_messages.handle()
async def handle_round(bot: Bot, event: GroupMessageEvent):
    gid, uid = str(event.group_id), event.get_user_id()
    engine = rounds.get(gid)
    if not engine:
        return
    parts = []
    for segment in event.message:
        if segment.type == "text":
            parts.append(segment.data["text"])
        elif segment.type == "at":
            parts.append(" " + str(segment.data["qq"]) + " ")
        else:
            return
    async with locks[gid]:
        if rounds.get(gid) is not engine:
            return
        if engine.card_window is not None:
            return
        player = engine.players.get(uid)
        if player and player.IS_CARDING:
            previous = len(engine.actions)
            engine.handle(uid, "".join(parts).strip())
            if len(engine.actions) != previous:
                checkpoint(gid, engine)
        await broadcast(bot, gid, engine)
        if engine.game.room_step == 4:
            close_game(gid)


@private_responses.handle()
async def handle_private_counter(bot: Bot, event: PrivateMessageEvent):
    words = event.get_plaintext().split()
    if not words or len(words) > 2:
        return
    choosing = words[0].isascii() and words[0].isdigit()
    if not choosing and words[0] not in ("无懈可击", "过", "放弃"):
        return
    uid = event.get_user_id()
    gid = str(PLAY_GROUP_ID)
    if len(words) == 2 and words[1] != gid:
        return
    engine = rounds.get(gid)
    if engine is None or uid not in engine.allowed:
        return
    window = engine.card_window if choosing else engine.counter_window
    if window is None:
        return
    async with locks[gid]:
        if rounds.get(gid) is not engine or (engine.card_window or engine.counter_window) is not window or uid not in engine.allowed:
            return
        if choosing:
            engine.advance((uid, [words[0]]))
        else:
            engine.handle(uid, words[0])
        checkpoint(gid, engine)
        await broadcast(bot, gid, engine)
        if engine.game.room_step == 4:
            close_game(gid)


@get_driver().on_bot_connect
async def resume_saved_games(bot: Bot):
    for gid in list(restored):
        async with locks[gid]:
            if gid not in restored or gid not in records or records[gid]["bot_id"] != bot.self_id:
                continue
            engine = rounds.get(gid)
            try:
                if engine is None:
                    await bot.send_group_msg(group_id=int(gid), message="选将进度已恢复，未选将的玩家可继续发送选将命令。")
                else:
                    await broadcast(bot, gid, engine)
                    if engine.game.room_step == 4:
                        close_game(gid)
                    elif engine.card_window is not None:
                        uid = next(iter(engine.allowed))
                        await bot.send_private_msg(user_id=int(uid), message=engine.card_prompt)
                    elif engine.counter_window is not None:
                        await bot.send_group_msg(
                            group_id=int(gid),
                            message=f"已恢复{engine.counter_name}的无懈可击窗口。尚未响应的持牌者可在 {COUNTER_SECONDS} 秒内回复「无懈可击」或「过」。",
                        )
                    else:
                        responders = "、".join(f"<@{uid}>" for uid in engine.seats if uid in engine.allowed)
                        prompt = engine.response_prompt or "可发送「@机器人 查询」查看状态。"
                        await bot.send_group_msg(
                            group_id=int(gid), message=mentions(f"对局已恢复。当前等待 {responders} 操作。{prompt}"),
                        )
            except Exception:
                logger.exception("发送 LKT 对局恢复通知失败")
            finally:
                restored.discard(gid)


restored = set()
for gid, record in records.items():
    if gid != str(PLAY_GROUP_ID):
        continue
    try:
        game, engine = saved_games.restore(gid, record)
    except (KeyError, TypeError, ValueError):
        logger.exception(f"无法恢复群 {gid} 的 LKT 对局")
        continue
    games[gid] = game
    if engine is not None:
        rounds[gid] = engine
    restored.add(gid)

if restored and get_bots():
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        for connected_bot in get_bots().values():
            loop.create_task(resume_saved_games(connected_bot))
