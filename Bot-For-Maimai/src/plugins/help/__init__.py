from pathlib import Path

from nonebot import get_plugin_config, on_message
from nonebot.adapters.onebot.v11 import GroupMessageEvent, MessageEvent, MessageSegment
from nonebot.plugin import PluginMetadata
from nonebot.typing import T_State

from .config import Config

__plugin_meta__ = PluginMetadata(
    name="help",
    description="查看机器人功能和常用命令。",
    usage="群里 @机器人 后发送 /help 或帮助。发送 /help 功能名 查看详情。",
    config=Config,
)

config = get_plugin_config(Config)


menu_image = Path(__file__).with_name("menu.png")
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

TOPICS = {
    "约会": DATE_HELP,
    "三国杀": (
        "三国杀｜在群里 @机器人 后发送以下命令。\n"
        "/开三国杀 创建房间，房主私聊收到 TOKEN 后转给同群玩家。\n"
        "/加入三国杀 TOKEN 加入，/退出三国杀 TOKEN 退出。\n"
        "至少两人到齐后，房主发 /开始游戏 TOKEN，玩家再发 /选择武将 武将名。\n"
        "/查找三国杀房间 查看本群三国杀房间。对局中发「@机器人 查询」，出牌按群内提示操作。"
    ),
    "房间": "房间｜在群里发「@机器人 /房间信息」查看本群各类房间的名称、状态和人数。只看三国杀房间用 /查找三国杀房间。",
    "舞萌": (
        "舞萌成绩｜私聊机器人发送 /maibind 舞萌TOKEN 和 /dfbind 水鱼TOKEN 完成绑定。\n"
        "然后发送 /导，将舞萌成绩同步到水鱼查分器。"
    ),
    "面包": (
        "面包｜/领取面包 领取面包，/偷面包 尝试偷取他人的面包，/吃面包 吃掉面包。\n"
        "/面包状态 查看当前状态，/切换面包保护 开关保护。"
    ),
    "积分": (
        "签到与积分｜发送 /签到，每天可签到一次。\n"
        "签到积分 = 基础积分 ×（1 + 面包等级 ÷ 20）。"
    ),
    "版本": "版本｜发送「@机器人 /版本」查看当前版本和开发者信息。",
    "更新": (
        "更新｜管理员直接发送「更新」，机器人重新上线后会通知更新结果。\n"
        "发送「更新日志」「日志」或 log 查看历史。发送「更新日志 2」查看第 2 页。"
    ),
}
TOPIC_ALIASES = {
    "约": "约会", "月": "约会", "活动": "约会", "date": "约会",
    "lkt": "三国杀", "ktt": "三国杀", "房间信息": "房间", "room": "房间",
    "舞萌成绩": "舞萌", "maimai": "舞萌", "maiscoreupdate": "舞萌",
    "bread": "面包", "签到": "积分", "points": "积分", "check_in": "积分",
    "version": "版本", "update": "更新", "日志": "更新", "log": "更新",
}


def parse_help_request(text: str, addressed: bool) -> str | None:
    text = text.strip()
    if addressed and text in {"/help", "帮助", "/帮助", "/h"}:
        return ""
    words = text.split(maxsplit=1)
    if len(words) == 2 and words[0] == "/help":
        return words[1].casefold()
    if addressed and text in {"/date_help", "/dhelp"}:
        return "约会"
    if text.endswith("帮助"):
        topic = text[:-2].removeprefix("/").strip().casefold()
        if topic in TOPICS or topic in TOPIC_ALIASES:
            return topic
    return None


def match_help(event: MessageEvent, state: T_State) -> bool:
    addressed = not isinstance(event, GroupMessageEvent)
    parts = []
    for segment in event.original_message:
        if segment.is_text():
            parts.append(segment.data["text"])
        elif segment.type == "at" and str(segment.data.get("qq")) == str(event.self_id):
            addressed = True
        else:
            return False
    request = parse_help_request("".join(parts), addressed)
    if request is None:
        return False
    state["help_topic"] = request
    return True


help = on_message(rule=match_help, priority=3, block=True)


@help.handle()
async def handle_help(state: T_State):
    topic = state["help_topic"]
    if not topic:
        response = MessageSegment.image(menu_image.read_bytes())
    else:
        response = TOPICS.get(TOPIC_ALIASES.get(topic, topic))
        if response is None:
            response = f"没有这个功能的帮助。可用主题：{'、'.join(TOPICS)}。"
    await help.finish(response)
