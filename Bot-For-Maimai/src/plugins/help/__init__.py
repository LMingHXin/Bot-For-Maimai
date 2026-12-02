from pathlib import Path

from nonebot import get_plugin_config, on_command
from nonebot.adapters.onebot.v11 import MessageSegment
from nonebot.plugin import PluginMetadata
from nonebot.rule import to_me

from .config import Config

__plugin_meta__ = PluginMetadata(
    name="help",
    description="查看机器人功能和常用命令。",
    usage="群里 @机器人 后发送帮助。",
    config=Config,
)

config = get_plugin_config(Config)


menu_image = Path(__file__).with_name("menu.png")
help = on_command("help", priority=10, block=False, aliases={"帮助", "h"}, rule=to_me())


@help.handle()
async def handle_help():
    await help.finish(MessageSegment.image(menu_image.read_bytes()))
