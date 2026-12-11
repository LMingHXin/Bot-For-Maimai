from nonebot import get_plugin_config, on_command
from nonebot.plugin import PluginMetadata
from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER
from nonebot.rule import to_me

from .config import Config
from .room import Room

__plugin_meta__ = PluginMetadata(
    name="room",
    description="",
    usage="",
    config=Config,
)

config = get_plugin_config(Config)

get_room = on_command("房间信息", rule=to_me(), priority=5, block=True, aliases={"查看房间", "roominfo", "ri"})
delete_room = on_command("删除房间", rule=to_me(), permission=SUPERUSER, priority=5, block=True, aliases={"delete_room"})
room_delete_handlers = []


@delete_room.handle()
async def handle_delete_room(event: GroupMessageEvent, args: Message = CommandArg()):
    room = Room(str(event.group_id), event.get_user_id())
    query = args.extract_plain_text().strip()
    if not query:
        await delete_room.finish("用法：删除房间 房间名或TOKEN")
    rooms = room.get_room_info()
    tokens = [token for token, record in rooms.items() if query in (token, record["room_name"])]
    if len(tokens) != 1:
        await delete_room.finish("没有找到唯一匹配的本群房间，请使用房间 TOKEN。")
    token = tokens[0]
    for handler in room_delete_handlers:
        await handler(room.group_id, token)
    room.download_room_data()
    if token in room.room_data:
        del room.room_data[token]
        room.update_room_data()
    await delete_room.finish(f"已删除房间「{rooms[token]['room_name']}」。")

@get_room.handle()
async def handle_room_info(event: GroupMessageEvent):
    rooms = Room(str(event.group_id), event.get_user_id()).get_room_info()
    if not rooms:
        await get_room.finish("本群暂无房间。", reply_message=True)
    lines = []
    for record in rooms.values():
        status = "等待中" if record["status"] else "进行中"
        lines.append(f"{record['room_name']}｜{status}｜{len(record['user_ids'])} 人")
    await get_room.finish("本群房间\n" + "\n".join(lines), reply_message=True)
