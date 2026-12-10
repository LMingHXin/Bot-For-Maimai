from nonebot import get_plugin_config, on_message
from nonebot.adapters.onebot.v11 import MessageEvent
from nonebot.plugin import PluginMetadata

from .config import Config
from .update import update_checkout

__plugin_meta__ = PluginMetadata(
    name="update",
    description="由管理员拉取部署工作树的更新。",
    usage="直接发送「更新」。",
    config=Config,
)

config = get_plugin_config(Config)

def is_update_message(event: MessageEvent) -> bool:
    # Inspect the original message, including any non-text segments.
    message = event.original_message
    return (
        len(message) == 1
        and message[0].is_text()
        and message[0].data["text"] == "更新"
    )


update = on_message(rule=is_update_message, priority=0, block=True)


@update.handle()
async def handle_update(event: MessageEvent):
    await update.finish(await update_checkout(event, config))
