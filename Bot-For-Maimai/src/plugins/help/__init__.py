from pathlib import Path

from nonebot import get_plugin_config, on_command
from nonebot.adapters.onebot.v11 import Message, MessageSegment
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


DATE_HELP = (
    "群活动格式：月活动 [--时长] [--开始时间] [--备注] [--人数上限] [@邀请对象]\n"
    "例：月周末聚餐 --2h --2026-12-05T19:30 --门口集合 --6 @小明\n"
    "参数按顺序填写，任意一项均可省略，只发「月周末聚餐」也能创建。\n"
    "时长单位为 d（天）、h（小时）、min（分钟）、s（秒）。"
    "开始时间使用北京时间，格式为 YYYY-MM-DDTHH:MM，也可在日期和时间之间用空格。"
    "人数上限包含发起者。\n"
    "默认在开始前 1 小时 @ 已报名成员和邀请对象，距开始不足 1 小时则立即提醒。"
    "活动开始时再 @ 当时已报名的成员。未填开始时间时，只立即提醒邀请对象。\n"
    "活动在结束后 24 小时过期。未填时长时，以开始时间作为结束时间。"
    "未填开始时间时，从发起时起算。\n"
    "参加或退出：@机器人 参加约 ID / 退出约 ID\n"
    "查询：@机器人 约列表 / 我的约会\n"
    "管理：@机器人 约设置 查看设置 / 约设置 删除约会 ID"
)
date_help = on_command("date_help", aliases={"约帮助", "dhelp"}, rule=to_me(), priority=4, block=False)


@help.handle()
async def handle_help():
    message = Message(MessageSegment.image(menu_image.read_bytes()))
    message += MessageSegment.text("\n" + DATE_HELP)
    await help.finish(message)


@date_help.handle()
async def handle_date_help():
    await date_help.finish(DATE_HELP)
