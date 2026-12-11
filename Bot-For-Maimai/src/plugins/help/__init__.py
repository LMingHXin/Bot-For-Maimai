from pathlib import Path

from nonebot import get_plugin_config, on_message
from nonebot.adapters.onebot.v11 import GroupMessageEvent, MessageEvent, MessageSegment
from nonebot.plugin import PluginMetadata
from nonebot.typing import T_State

from .config import Config

__plugin_meta__ = PluginMetadata(
    name="help",
    description="查看机器人功能和常用命令。",
    usage="群里 @机器人 后发送 /help 或帮助。功能详情可直接发送 /help 功能名 或 功能名帮助。",
    config=Config,
)

config = get_plugin_config(Config)


menu_image = Path(__file__).with_name("menu.png")
DATE_HELP = (
    "【创建群活动】仅在已启用约会功能的群内使用。\n"
    "月活动 [--时长] [--开始时间] [--备注] [--人数上限] [@邀请对象]\n"
    "例如：月周末聚餐 --2h --2027-01-09T19:30 --门口集合 --6 @小明\n"
    "也可以用「约」或「🈷」开头。可选参数按顺序写，可省略，只发「月周末聚餐」也能创建。\n"
    "时长支持 d、h、min、s。开始时间用北京时间，日期和时间之间可用 T 或空格。人数上限包含发起者。\n\n"
    "【报名与管理】以下命令在群里 @机器人，/ 为示例前缀。\n"
    "• /参加约 ID（/join_date、/jdate）报名，/退出约 ID（/quit_date、/qdate）退出。\n"
    "• /约列表（/list_date、/ldate）查看本群活动，/我的约会（/my_date、/mdate、/md）查看已报名活动。\n"
    "• 管理员可用 /约设置（/date_setting、/dsetting）。"
    "例如：/约设置 查看设置、/约设置 删除约会 ID。\n\n"
    "【提醒】默认开场前 1 小时提醒已报名成员和邀请对象。距开场不足 1 小时时立即提醒，"
    "开场时再提醒当时已报名的成员。未填开始时间时，只立即提醒邀请对象。"
    "未填时长时以开始时间作为结束时间，未填开始时间时从发起时算起。活动结束 24 小时后过期。"
)

TOPICS = {
    "约会": DATE_HELP,
    "三国杀": (
        "【房间与选将】在群里 @机器人。/ 为示例前缀，按部署配置使用。\n"
        "• /开三国杀（/ktt、/开始三国杀）建房，TOKEN 私发给房主。\n"
        "• /查找三国杀房间（/seek_ktt、/查找ktt房间）查看本群房间。\n"
        "• /加入三国杀 TOKEN（/join_ktt、/加入ktt）加入等待中的房间。\n"
        "• /退出三国杀 TOKEN（/quit_ktt、/退出ktt）退出等待中的房间。\n"
        "• /开始游戏 TOKEN（/start_ktt、/开始ktt）由房主在至少两人到齐后发送。\n"
        "• /选择武将 武将名（/choose_general），例如 /选择武将 关羽。\n"
        "• @机器人 查询：对局开始后查看武将、体力、装备和当前回合。\n\n"
        "【对局触发】在对局群直接发送，无需 @机器人 或加 /；私聊收到提示也回群操作。\n"
        "• 手牌：轮到你行动或响应时查看，结果私发。\n"
        "• 杀 目标QQ号 / 杀 @目标玩家：主动攻击。目标按提示回复「闪」「过」或「放弃」。\n"
        "• 牌名 [目标QQ号]：按牌的要求填写目标，例如「决斗 目标QQ号」、"
        "「借刀杀人 持武器者QQ号 受击者QQ号」。装备直接发装备名。\n"
        "• 结束 / 结束回合：结束出牌。按提示发「弃牌 闪 杀」，同名牌要弃两张就写两次。\n"
        "• 技能名 [参数] / 发动 技能名 [参数]：出牌阶段发动技能，例如「发动 制衡 闪 杀」。"
        "响应技能按提示输入，例如「鬼才 手牌名」。\n"
        "• 选择 牌名 / 选择 玩家QQ号 / 选择 花色：按窗口提示使用，例如「选择 红桃」。\n"
        "• 桃 / 酒：濒死提示时使用手中的救援牌；无懈可击：锦囊抵消提示时回复。"
        "可放弃的响应也可发「过」或「放弃」。\n"
        "同名牌可用私聊里显示的完整牌面指定，例如「弃牌 杀(红桃7)」。"
    ),
    "房间": (
        "房间｜在群里 @机器人 后发送 /房间信息（/查看房间、/roominfo、/ri），"
        "查看本群各类房间的名称、状态和人数。"
        "只看三国杀房间用 /查找三国杀房间（/seek_ktt、/查找ktt房间）。"
    ),
    "舞萌": (
        "【成绩同步】将机台上的舞萌 DX 成绩导入水鱼查分器。\n"
        "1. 私聊机器人发送 /maibind 舞萌TOKEN。\n"
        "2. 私聊发送 /dfbind 水鱼TOKEN。请勿在群里发送凭据。\n"
        "3. 发送 /导（/maiscoreupdate）请求同步。同步后可在水鱼查分器查看成绩。\n\n"
        "【舞萌 DX 查询】若服务器已启用第三方舞萌查询插件，可发送 b50 查看 Best 50。"
        "查询失败时请检查该插件的查分器配置与授权，尤其是在 /dfbind 有多个回复时。"
    ),
    "面包": (
        "面包｜以下为群聊命令。\n"
        "• /领取面包（/买面包、/gbread）：领取面包。\n"
        "• /偷面包（/sbread）：尝试偷取面包。\n"
        "• /吃面包（/ebread）：吃面包尝试提升等级。\n"
        "• /面包状态（/bstatus）：查看数量、等级和保护状态。\n"
        "• /切换面包保护（/switchbread）：开启或关闭保护。\n"
        "• 管理员 @机器人 后可用 /修改面包 用户QQ号 数量（/breadadmin）、"
        "/修改等级 用户QQ号 等级（/leveladmin）、/修改状态 用户QQ号 开启或关闭（/statusadmin）。"
    ),
    "积分": (
        "签到与积分｜发送 /签到（/check_in、/qd），每天可签到一次。\n"
        "签到积分 = 基础积分 ×（1 + 面包等级 ÷ 20）。"
    ),
    "版本": "版本｜群里 @机器人 后发送 /版本（/version、/v），查看当前版本和开发者信息。",
    "更新": (
        "【服务器更新】以下指令直接发送，不用加 / 或 @机器人。\n"
        "• status / 更新状态：查看当前提交和宿主机执行器最近的进度。\n"
        "• history / log / 更新日志 / 日志：以合并转发查看成功部署记录，"
        "每页 5 条。例如发送「更新日志 2」查看第 2 页。\n"
        "• check / 检查更新：管理员查看当前与远端提交及待更新摘要。这个操作不会切换容器。\n"
        "• update / 更新：管理员提交部署。执行器拉取远端、构建镜像并检查依赖，"
        "随后重建 NoneBot 容器。机器人重连并通过就绪检查后，向原会话发送更新结果。\n"
        "• rollback 提交号 / 回滚 提交号：管理员恢复已部署版本。"
        "输入完整提交号或至少 7 位的唯一前缀。\n\n"
        "收到「任务已提交」后可发送 status 等待结果。拉取或构建较慢时无需重复发起任务。"
        "失败原因会回复到会话，服务器端详细日志用 journalctl -u qqbot-updater.service 查看。"
    ),
}
TOPIC_ALIASES = {
    "约": "约会", "月": "约会", "活动": "约会", "date": "约会",
    "lkt": "三国杀", "ktt": "三国杀", "房间信息": "房间", "room": "房间",
    "舞萌成绩": "舞萌", "maimai": "舞萌", "maiscoreupdate": "舞萌",
    "bread": "面包", "签到": "积分", "points": "积分", "check_in": "积分",
    "version": "版本", "update": "更新", "更新日志": "更新", "更新状态": "更新",
    "检查更新": "更新", "回滚": "更新", "日志": "更新", "log": "更新",
    "history": "更新", "status": "更新", "check": "更新", "rollback": "更新",
}


def parse_help_request(text: str, addressed: bool) -> str | None:
    text = text.strip()
    if addressed and text in {"/help", "帮助", "/帮助", "/h"}:
        return ""
    words = text.split(maxsplit=1)
    if len(words) == 2 and words[0].casefold() in {"/help", "帮助", "/帮助"}:
        return words[1].casefold()
    legacy_help = {
        "/date_help": "约会", "/dhelp": "约会",
        "/breadhelp": "面包", "/points_help": "积分", "/jf_help": "积分",
    }
    if text in legacy_help:
        return legacy_help[text]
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
            response = f"没有这个功能的帮助。可用主题：{'、'.join(TOPICS)}。\n例如：/help 更新 或 更新帮助。"
    await help.finish(response)
