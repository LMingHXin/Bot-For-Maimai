import re

from nonebot import get_driver, get_plugin_config, on_command, on_message
from nonebot.adapters.onebot.v11 import Bot, Event, GroupMessageEvent, Message, MessageSegment
from nonebot.params import Arg, CommandArg
from nonebot.plugin import PluginMetadata
from nonebot.rule import to_me
from nonebot.typing import T_State

from .config import Config
from .main import dates, parse_draft
from .schedule import delete_activity, reminder_time, schedule_activity

__plugin_meta__ = PluginMetadata(
    name="date",
    description="群活动报名和定时提醒",
    usage="发送 约帮助 查看用法",
    config=Config,
)

config = get_plugin_config(Config)


async def enabled_group(event: Event) -> bool:
    return isinstance(event, GroupMessageEvent) and event.group_id in config.date_group


command_prefixes = sorted(get_driver().config.command_start | {""}, key=len, reverse=True)
CREATE_COMMAND = re.compile(
    r"(?:"
    + "|".join(re.escape(prefix) for prefix in command_prefixes)
    + r")(?:月|🈷|约(?!帮助|设置|列表))"
)


async def create_command(event: Event, state: T_State) -> bool:
    if not await enabled_group(event):
        return False
    message = event.get_message()
    if not message or not message[0].is_text():
        return False
    first = str(message[0].data["text"]).lstrip()
    match = CREATE_COMMAND.match(first)
    if not match:
        return False
    args = Message(MessageSegment.text(first[match.end():]))
    args.extend(message[1:])
    state["date_args"] = args
    return True


date = on_message(rule=create_command, priority=5, block=False)
join_date = on_command(
    "join_date", aliases={"参加约", "jdate"}, rule=to_me() & enabled_group, priority=5, block=False,
)
quit_date = on_command(
    "quit_date", aliases={"退出约", "qdate"}, rule=to_me() & enabled_group,
    priority=5, block=False,
)
list_date = on_command(
    "list_date", aliases={"约列表", "ldate"}, rule=to_me() & enabled_group,
    priority=5, block=False,
)
my_date = on_command("my_date", aliases={"我的约会", "mdate", "md"}, rule=to_me(), priority=5, block=False)
date_setting = on_command(
    "date_setting", aliases={"约设置", "dsetting"}, rule=to_me(), priority=4, block=False,
)

def describe(activity):
    text = f"#{activity.id} {activity.topic}"
    if activity.start_at is not None:
        text += f"，北京时间 {activity.start_at:%Y-%m-%d %H:%M:%S} 开始"
    text += f"，{activity.expires_at:%Y-%m-%d %H:%M:%S} 过期"
    if activity.notation:
        text += f"，备注：{activity.notation}"
    if activity.capacity is not None:
        text += f"，报名 {len(activity.participants)}/{activity.capacity} 人"
    return text


async def create_activity(bot, event, draft, invitees):
    try:
        activity = dates.create(event.group_id, event.user_id, draft, invitees)
    except ValueError as error:
        await date.finish(str(error))
        return

    schedule_activity(bot, activity)
    message = f"已发起活动 {describe(activity)}。发送「@机器人 参加约 {activity.id}」报名。"
    reminder = reminder_time(activity)
    if reminder is not None:
        message += f" 提醒时间为北京时间 {reminder:%Y-%m-%d %H:%M:%S}。"
    await date.finish(message)


@date.handle()
async def handle_create(bot: Bot, event: GroupMessageEvent, state: T_State):
    args = state["date_args"]
    invitees = tuple(dict.fromkeys(
        int(segment.data["qq"])
        for segment in args
        if segment.type == "at" and str(segment.data.get("qq", "")).isdigit()
        and str(segment.data["qq"]) != bot.self_id
    ))
    try:
        draft = parse_draft(args.extract_plain_text())
    except ValueError as error:
        await date.finish(str(error))
        return

    matches = [activity.id for activity in dates.for_group(event.group_id) if activity.topic == draft.topic]
    if not matches:
        await create_activity(bot, event, draft, invitees)
        return

    state["draft"] = draft
    state["invitees"] = invitees
    state["matches"] = matches
    state["prompt"] = (
        f"已有同主题活动，ID 为 {', '.join(map(str, matches))}。"
        "回复 yes ID 参加、new 另建或 no 取消。只有一个活动时可直接回复 yes。"
    )


@date.got("confirm", prompt="{prompt}")
async def handle_confirmation(
    bot: Bot, event: GroupMessageEvent, state: T_State, confirm: Message = Arg("confirm"),
):
    parts = confirm.extract_plain_text().lower().split()
    if parts and parts[0] in {"new", "创建新的", "创建新约会"}:
        await create_activity(bot, event, state["draft"], state["invitees"])
        return
    if parts and parts[0] in {"no", "n", "取消"}:
        await date.finish("已取消。")
    matches = state["matches"]
    if parts and parts[0] in {"yes", "y", "是", "参加", "加入"}:
        if len(parts) == 1 and len(matches) == 1:
            target = matches[0]
        elif len(parts) == 2 and parts[1] in {str(item) for item in matches}:
            target = int(parts[1])
        else:
            await date.reject(state["prompt"])
            return
        await date.finish(change_participation(event, str(target), joining=True))
    await date.reject(state["prompt"])


def change_participation(event, text, *, joining):
    try:
        date_id = int(text.strip())
    except ValueError:
        return "请输入有效的活动 ID。"

    activity = dates.get(date_id)
    if activity is None or activity.group_id != event.group_id:
        return f"当前群没有有效的活动 #{date_id}。"
    is_participant = event.user_id in activity.participants
    if joining:
        if is_participant:
            return f"你已报名活动 #{date_id}。"
        if activity.capacity is not None and len(activity.participants) >= activity.capacity:
            return f"活动 #{date_id} 的报名人数已满。"
        activity.participants.add(event.user_id)
        return f"已报名活动 #{date_id}。"
    if not is_participant:
        return f"你尚未报名活动 #{date_id}。"
    activity.participants.remove(event.user_id)
    return f"已退出活动 #{date_id}。"


@join_date.handle()
async def handle_join(event: GroupMessageEvent, args: Message = CommandArg()):
    await join_date.finish(change_participation(event, args.extract_plain_text(), joining=True))


@quit_date.handle()
async def handle_quit(event: GroupMessageEvent, args: Message = CommandArg()):
    await quit_date.finish(change_participation(event, args.extract_plain_text(), joining=False))


@list_date.handle()
async def handle_list(event: GroupMessageEvent):
    lines = [
        f"{describe(activity)}，参与人员 {', '.join(map(str, sorted(activity.participants))) or '无'}"
        for activity in dates.for_group(event.group_id)
    ]
    await list_date.finish("\n".join(lines) or "当前群没有有效活动。")


@my_date.handle()
async def handle_my_dates(event: Event):
    lines = [
        f"{describe(activity)}，群 {activity.group_id}，"
        f"参与人员 {', '.join(map(str, sorted(activity.participants)))}"
        for activity in dates.for_user(int(event.get_user_id()))
    ]
    await my_date.finish("\n".join(lines) or "你还没有报名有效活动。")


@date_setting.handle()
async def handle_settings(event: Event, args: Message = CommandArg()):
    if int(event.get_user_id()) not in config.admin:
        await date_setting.finish("你没有管理权限。")
    text = args.extract_plain_text().strip()
    if text == "查看设置":
        await date_setting.finish(
            f"启用群：{config.date_group}\n管理群：{config.admin_group}\n管理员：{config.admin}"
        )
    parts = text.split()
    if len(parts) == 2 and parts[0] == "删除约会" and parts[1].isdecimal():
        date_id = int(parts[1])
        if delete_activity(date_id):
            await date_setting.finish(f"已删除活动 #{date_id}。")
        await date_setting.finish(f"活动 #{date_id} 不存在。")
    await date_setting.finish("请输入「查看设置」或「删除约会 ID」。")
