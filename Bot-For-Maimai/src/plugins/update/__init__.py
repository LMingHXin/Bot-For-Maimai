import re

from nonebot import get_plugin_config, on_message
from nonebot.adapters.onebot.v11 import Bot, MessageEvent
from nonebot.plugin import PluginMetadata

from .config import Config
from .update import send_update_history, update_checkout

__plugin_meta__ = PluginMetadata(
    name="update",
    description="由管理员拉取部署工作树的更新。",
    usage="直接发送「更新」或「更新日志」。",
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
async def handle_update(bot: Bot, event: MessageEvent):
    await update.finish(await update_checkout(bot, event, config))


def _log_request(event: MessageEvent):
    message = event.original_message
    if len(message) == 1 and message[0].is_text():
        return re.fullmatch(r"(?:log|更新日志|日志)(?: ([1-9][0-9]{0,5}))?", message[0].data["text"])
    return None


def is_update_log_message(event: MessageEvent) -> bool:
    return _log_request(event) is not None


update_log = on_message(rule=is_update_log_message, priority=0, block=True)


@update_log.handle()
async def handle_update_log(bot: Bot, event: MessageEvent):
    request = _log_request(event)
    if request is not None:
        response = await send_update_history(bot, event, int(request[1] or 1))
        if response:
            await update_log.finish(response)
