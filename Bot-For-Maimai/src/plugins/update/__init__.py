from nonebot import get_plugin_config, logger, on_command
from nonebot.adapters.onebot.v11 import Event
from nonebot.plugin import PluginMetadata

from .config import Config

import git

__plugin_meta__ = PluginMetadata(
    name="update",
    description="",
    usage="",
    config=Config,
)

config = get_plugin_config(Config)

update = on_command("update", priority=0, block=True, aliases={"更新"})

class GitRepo():
    def __init__(self, path: str):
        self.repo = git.Repo(path)

    def pull(self):
        origin = self.repo.remotes.origin
        self.repo.git.stash()
        origin.pull()

@update.handle()
async def handle_update(event: Event):
    user_id = event.get_user_id()
    if int(user_id) not in config.master_qq:
        await update.finish("非管理员权限，无法更新")

    try:
        repo = GitRepo(path="/home/sa/Bot-For-Maimai")
        repo.pull()
    except (git.GitError, OSError) as error:
        logger.error(f"代码更新失败，触发用户 QQ {user_id}，异常类型 {type(error).__name__}")
        await update.finish("更新失败，请查看后台日志。")

    logger.info(f"代码更新成功，触发用户 QQ {user_id}")
    await update.finish("更新成功。")
