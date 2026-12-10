"""Update the checkout watched by the deployment process."""

import asyncio
import json
import os
from pathlib import Path
import subprocess

from nonebot import get_driver, logger
from nonebot.adapters.onebot.v11 import Bot, Event, GroupMessageEvent

from .config import Config

_update_lock = asyncio.Lock()


def _git(*args: str) -> str:
    checkout = Path(os.environ.get("BOT_UPDATE_REPO_PATH") or Path(__file__).resolve().parent)
    result = subprocess.run(
        ["git", *args],
        cwd=checkout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=90,
    )
    return result.stdout.strip()


def _pending_path() -> Path:
    return Path(_git("rev-parse", "--absolute-git-dir")) / "bot-update-pending.json"


def _pull_checkout(session: dict) -> tuple[str, str]:
    previous = _git("rev-parse", "HEAD")
    _git("fetch")
    target = _git("rev-parse", "@{upstream}")
    if _git("merge-base", previous, target) == target:
        return previous, previous

    # Record the destination before Git touches files watched by watchfiles.
    pending = _pending_path()
    temporary = pending.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({**session, "previous": previous, "target": target}),
        encoding="utf-8",
    )
    temporary.replace(pending)
    try:
        _git("merge", "--ff-only", target)
    except subprocess.CalledProcessError:
        pending.unlink(missing_ok=True)
        raise
    return previous, target


def _ready_notification(bot_id: str):
    pending = _pending_path()
    if not pending.is_file():
        return None
    data = json.loads(pending.read_text(encoding="utf-8"))
    if data["bot_id"] == bot_id and _git("rev-parse", "HEAD") == data["target"]:
        return pending, data
    return None


@get_driver().on_bot_connect
async def notify_update_after_restart(bot: Bot):
    async with _update_lock:
        try:
            ready = await asyncio.to_thread(_ready_notification, bot.self_id)
            if ready is None:
                return
            pending, data = ready
            revision = f"{data['previous'][:12]} → {data['target'][:12]}"
            logger.info(f"代码更新成功 {revision}，操作者 QQ {data['user_id']}")
            message = f"更新成功（{revision}），机器人已重新上线。"
            if data["group_id"] is None:
                await bot.send_private_msg(user_id=data["user_id"], message=message)
            else:
                await bot.send_group_msg(group_id=data["group_id"], message=message)
            pending.unlink()
        except Exception as error:
            logger.warning(f"更新通知处理失败，将在下次连接时重试：{type(error).__name__}")


async def update_checkout(event: Event, config: Config) -> str:
    user_id = event.get_user_id()
    if int(user_id) not in config.master_qq:
        return "非管理员权限，无法更新。"
    if _update_lock.locked():
        return "正在更新，请稍后再试。"

    async with _update_lock:
        try:
            session = {
                "bot_id": str(event.self_id),
                "user_id": int(user_id),
                "group_id": event.group_id if isinstance(event, GroupMessageEvent) else None,
            }
            previous, current = await asyncio.to_thread(_pull_checkout, session)
        except subprocess.CalledProcessError as error:
            logger.error(f"代码更新失败，操作者 QQ {user_id}，Git 退出码 {error.returncode}")
            return "更新失败，请查看后台日志。"
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.error(f"代码更新失败，操作者 QQ {user_id}，{type(error).__name__}")
            return "更新失败，请查看后台日志。"

        if previous == current:
            logger.info(f"代码已是最新版本 {current[:12]}，操作者 QQ {user_id}")
            return f"代码已是最新版本（{current[:12]}）。"

        return "更新已拉取，机器人重新上线后会发送结果。"
