from nonebot import get_plugin_config, on_command
from nonebot.plugin import PluginMetadata
from nonebot.adapters.onebot.v11 import GroupMessageEvent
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
