from nonebot import get_plugin_config, on_command
from nonebot.adapters.onebot.v11 import Event
from nonebot.plugin import PluginMetadata

from .config import Config
from .update import update_checkout

__plugin_meta__ = PluginMetadata(
    name="update",
    description="由管理员拉取部署工作树的更新。",
    usage="发送「更新」或 update。",
    config=Config,
)

config = get_plugin_config(Config)

update = on_command("update", priority=0, block=True, aliases={"更新"})


@update.handle()
async def handle_update(event: Event):
    await update.finish(await update_checkout(event, config))
