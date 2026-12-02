import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from nonebot import logger
from nonebot.adapters.onebot.v11 import Bot, Message, MessageSegment

from .main import Date, dates, now

_tasks: Dict[int, List[asyncio.Task]] = {}


def reminder_time(activity: Date) -> Optional[datetime]:
    if activity.start_at is not None:
        return max(activity.created_at, activity.start_at - timedelta(hours=1))
    if activity.invitees:
        return activity.created_at
    return None


def schedule_activity(bot: Bot, activity: Date) -> None:
    deadlines = (
        ("expire", activity.expires_at),
        ("remind", reminder_time(activity)),
        ("start", activity.start_at),
    )
    _tasks[activity.id] = [
        asyncio.create_task(_run_deadline(bot, activity, kind, deadline))
        for kind, deadline in deadlines if deadline is not None
    ]


def delete_activity(date_id: int) -> bool:
    deleted = dates.delete(date_id)
    tasks = _tasks.pop(date_id, [])
    if tasks:
        current = asyncio.current_task()
        for task in tasks:
            if task is not current:
                task.cancel()
    return deleted


async def _run_deadline(bot: Bot, activity: Date, kind: str, deadline: datetime) -> None:
    await asyncio.sleep(max(0, (deadline - now()).total_seconds()))
    if kind == "expire":
        delete_activity(activity.id)
        return
    if dates.get(activity.id) is None:
        return

    label = f"活动「{activity.topic}」(#{activity.id})"
    if kind == "start":
        recipients = activity.participants
        text = f"{label}现在开始。"
    elif activity.start_at is not None:
        recipients = activity.participants.union(activity.invitees)
        text = f"{label}将于北京时间 {activity.start_at:%Y-%m-%d %H:%M:%S} 开始。"
    else:
        recipients = activity.invitees
        text = f"邀请你参加{label}。"
    if not recipients:
        return

    if kind == "remind" and activity.invitees:
        text += f"发送「@机器人 参加约 {activity.id}」报名。"
    message = Message()
    for user_id in sorted(recipients):
        message += MessageSegment.at(user_id)
        message += MessageSegment.text(" ")
    message += MessageSegment.text(text)
    try:
        await bot.send_group_msg(group_id=activity.group_id, message=message)
    except Exception:
        logger.exception(f"发送活动 #{activity.id} 的{kind}提醒失败")
