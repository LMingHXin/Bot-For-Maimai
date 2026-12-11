"""Update the checkout watched by the deployment process."""

import asyncio
from uuid import uuid4
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

from nonebot import get_driver, get_loaded_plugins, logger
from nonebot.adapters.onebot.v11 import Bot, Event, GroupMessageEvent
from nonebot.exception import ActionFailed

from .._data_paths import data_path, write_data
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


_PENDING_FILE = "bot-update-pending.json"
_HISTORY_FILE = "bot-update-history.json"


def _update_read_path(filename: str) -> Path:
    path = data_path(filename)
    if path.exists():
        return path
    return Path(_git("rev-parse", "--absolute-git-dir")) / filename


def _read_history() -> list[dict]:
    path = _update_read_path(_HISTORY_FILE)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def _store_update(pending: Path, data: dict) -> dict:
    entry = {
        "time": data.get("time") or datetime.fromtimestamp(
            pending.stat().st_mtime, timezone.utc
        ).isoformat(timespec="seconds"),
        "previous": data["previous"],
        "target": data["target"],
        "commits": data.get("commits"),
    }
    history = _read_history()
    if entry not in history:
        history.append(entry)
        write_data(_HISTORY_FILE, history)
    return entry


def _format_entry(entry: dict) -> list[str]:
    revision = f"{entry['previous'][:12]} → {entry['target'][:12]}"
    timestamp = datetime.fromisoformat(entry["time"]).astimezone()
    commits = entry["commits"]
    lines = [f"{timestamp:%Y-%m-%d %H:%M %Z}｜{revision}"]
    if not commits:
        lines.append("这次更新未保存提交说明。")
    else:
        lines.extend(line[:240] for line in commits[:15])
        if len(commits) > 15:
            lines.append(f"另有 {len(commits) - 15} 条提交。")
    return ["\n".join(lines[:6]), *(
        "\n".join(lines[index:index + 5]) for index in range(6, len(lines), 5)
    )]


async def _send_forward(bot: Bot, group_id: int | None, user_id: int, texts: list[str]):
    # LLBot's group forward example names the sender with uin/name.
    sender = {"uin": int(bot.self_id), "name": "更新日志"} if group_id is not None else {}
    nodes = [
        {
            "type": "node",
            "data": {
                **sender,
                "content": [{"type": "text", "data": {"text": text}}],
            },
        }
        for text in texts
    ]
    if group_id is None:
        await bot.call_api("send_private_forward_msg", user_id=str(user_id), messages=nodes)
    else:
        await bot.call_api("send_group_forward_msg", group_id=group_id, messages=nodes)


async def send_update_history(bot: Bot, event: Event, page: int) -> str | None:
    try:
        history = await asyncio.to_thread(_read_history)
        if not history:
            return "暂无更新日志。"
        page_size = 5
        pages = (len(history) + page_size - 1) // page_size
        if page > pages:
            return f"没有第 {page} 页。更新日志共 {pages} 页。"
        start = (page - 1) * page_size
        texts = [f"更新日志｜第 {page}/{pages} 页\n查看其他页请发送「更新日志 页码」。"]
        for entry in history[::-1][start:start + page_size]:
            texts.extend(_format_entry(entry))
        group_id = event.group_id if isinstance(event, GroupMessageEvent) else None
        await _send_forward(bot, group_id, int(event.get_user_id()), texts)
    except (ActionFailed, OSError, ValueError, subprocess.SubprocessError) as error:
        logger.warning(f"发送更新日志失败：{type(error).__name__}")
        return "暂时无法发送合并转发更新日志。"
    return None


def _ready_notification(bot_id: str):
    pending = _update_read_path(_PENDING_FILE)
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
            entry = await asyncio.to_thread(_store_update, pending, data)
            message = f"更新成功（{revision}），机器人已重新上线。"
            try:
                await _send_forward(
                    bot, data["group_id"], data["user_id"], [message, *_format_entry(entry)]
                )
            except ActionFailed as error:
                logger.warning(f"更新日志合并转发失败：{type(error).__name__}")
                message += " 可发送「更新日志」重试查看。"
                if data["group_id"] is None:
                    await bot.send_private_msg(user_id=data["user_id"], message=message)
                else:
                    await bot.send_group_msg(group_id=data["group_id"], message=message)
            pending.unlink()
        except Exception as error:
            logger.warning(f"更新通知处理失败，将在下次连接时重试：{type(error).__name__}")


_REQUEST = "updater-request.json"
_RESULT = "updater-result.json"
_tasks = {}


def _mark_ready():
    # This hook runs only after OneBot connects. Check directory plugins as well:
    # NoneBot can keep running after an individual plugin fails to import.
    from pkgutil import iter_modules

    loaded = set()
    for plugin in get_loaded_plugins():
        filename = getattr(plugin.module, "__file__", None)
        if filename:
            loaded.add(Path(filename).resolve())

    missing = []
    for directory in (Path("/app/plugins"), Path("/app/maimai_plugins")):
        for module in iter_modules([str(directory)]):
            if module.name.startswith("_"):
                continue
            spec = module.module_finder.find_spec(module.name)
            if spec and spec.origin and Path(spec.origin).resolve() not in loaded:
                missing.append(f"{directory.name}/{module.name}")
    write_data("updater-ready.json", {"ready": not missing, "missing": missing})
    if missing:
        logger.error(f"插件未就绪：{', '.join(missing)}")


async def _deliver_results(bot: Bot):
    while True:
        try:
            path = data_path(_RESULT)
            if path.is_file():
                job = json.loads(path.read_text(encoding="utf-8"))
                if job["bot_id"] == bot.self_id:
                    texts = [job["message"]]
                    if "target" in job:
                        entry = _store_update(path, job)
                        texts.extend(_format_entry(entry))
                        logger.info(f"{job['message']} {job['target'][:12]}，操作者 QQ {job['user_id']}")
                    try:
                        await _send_forward(bot, job["group_id"], job["user_id"], texts)
                    except ActionFailed:
                        message = "\n".join(texts)
                        if job["group_id"] is None:
                            await bot.send_private_msg(user_id=job["user_id"], message=message)
                        else:
                            await bot.send_group_msg(group_id=job["group_id"], message=message)
                    data_path(_REQUEST).unlink(missing_ok=True)
                    path.unlink()
        except Exception as error:
            logger.warning(f"更新结果暂未送达：{type(error).__name__}")
        await asyncio.sleep(3)


@get_driver().on_bot_connect
async def start_manager(bot: Bot):
    try:
        _mark_ready()
    except Exception:
        logger.exception("无法写入更新就绪报告")
    task = _tasks.get(bot.self_id)
    if task is None or task.done():
        _tasks[bot.self_id] = asyncio.create_task(_deliver_results(bot))


@get_driver().on_bot_disconnect
async def stop_manager(bot: Bot):
    task = _tasks.pop(bot.self_id, None)
    if task:
        task.cancel()


async def manager_command(event: Event, config: Config, op: str, ref: str = "") -> str:
    if op == "status":
        path = data_path("updater-status.json")
        if not path.exists():
            return "机器人在线，尚未收到宿主机 updater 的状态。"
        state = json.loads(path.read_text(encoding="utf-8"))
        return f"机器人在线｜当前提交 {state['revision'][:12]}｜执行器最近状态：{state['phase']}"
    if int(event.get_user_id()) not in config.master_qq:
        return "非管理员权限，无法执行。"
    if not data_path("updater-status.json").exists():
        return "尚未连接宿主机 updater，请检查服务和 BOT_DATA_DIR 挂载。"
    async with _update_lock:
        if data_path(_REQUEST).exists() or data_path(_RESULT).exists():
            return "已有任务或待发送的结果，可发送 status 查看状态。"
        write_data(_REQUEST, {
            "id": uuid4().hex, "op": op, "ref": ref,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "bot_id": str(event.self_id), "user_id": int(event.get_user_id()),
            "group_id": event.group_id if isinstance(event, GroupMessageEvent) else None,
        })
    return "任务已提交给宿主机 updater，可发送 status 查看进度。"
