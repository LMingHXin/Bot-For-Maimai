import re

from nonebot import get_plugin_config, on_message
from nonebot.adapters.onebot.v11 import Bot, MessageEvent
from nonebot.plugin import PluginMetadata

from .config import Config
from .update import manager_command, send_update_history

__plugin_meta__ = PluginMetadata(
    name="update",
    description="由管理员拉取部署工作树的更新。",
    usage="直接发送「更新」或「更新日志」。",
    config=Config,
)

config = get_plugin_config(Config)

_OPERATIONS = {
    "更新": "update", "update": "update", "检查更新": "check", "check": "check",
    "更新状态": "status", "status": "status",
}


def _operation(event: MessageEvent):
    message = event.original_message
    if len(message) != 1 or not message[0].is_text():
        return None
    text = message[0].data["text"]
    if text in _OPERATIONS:
        return _OPERATIONS[text], ""
    match = re.fullmatch(r"(?:回滚|rollback) ([0-9a-fA-F]{7,40})", text)
    if match:
        return "rollback", match[1].lower()
    return None


def is_update_message(event: MessageEvent) -> bool:
    return _operation(event) is not None


update = on_message(rule=is_update_message, priority=0, block=True)


@update.handle()
async def handle_update(event: MessageEvent):
    command = _operation(event)
    if command:
        await update.finish(await manager_command(event, config, *command))


def _log_request(event: MessageEvent):
    message = event.original_message
    if len(message) == 1 and message[0].is_text():
        return re.fullmatch(r"(?:history|log|更新日志|日志)(?: ([1-9][0-9]{0,5}))?", message[0].data["text"])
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
