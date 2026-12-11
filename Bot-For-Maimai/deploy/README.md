# 宿主机更新执行器

适用于当前 Debian 部署：Compose 项目在 `/opt/qqbot`，服务名为 `nonebot`，本地镜像为 `qqbot-nonebot:latest`。执行器需要 Python 3、Git、Docker Compose、仓库读取权限以及发布镜像所需的网络连接。

## 首次安装

先在服务器仓库拉取含本执行器的版本。在 `/opt/qqbot/docker-compose.yml` 的现有 `services.nonebot.environment` 中合并以下变量，并保留原有配置：

```yaml
BOT_DATA_DIR: /app/data
BOT_UPDATE_REPO_PATH: /app/maimai_repo
```

现有 `/opt/qqbot/nonebot/data:/app/data` 绑定挂载让插件与宿主机服务共享任务和结果。现有 watchfiles 监听参数可以继续使用。如果旧容器将插件数据保存在其他目录，请先从旧容器复制到宿主机数据目录，再重建容器。

```sh
cd /opt/qqbot
install -Dm755 Bot-For-Maimai/Bot-For-Maimai/deploy/updater.py /usr/local/lib/qqbot-updater/updater.py
install -Dm644 Bot-For-Maimai/Bot-For-Maimai/deploy/qqbot-updater.service /etc/systemd/system/qqbot-updater.service
docker compose up -d --no-deps --force-recreate nonebot
systemctl daemon-reload
systemctl enable --now qqbot-updater
journalctl -u qqbot-updater -n 40 --no-pager
```

在 QQ 中发送 `status` 确认机器人上线且执行器已启动。以后升级宿主机执行器本身时，等当前任务结束，再重新安装脚本并重启该 systemd 服务。

## 命令

| 输入 | 行为 |
| --- | --- |
| 更新 / update | 管理员提交更新。拉取 origin/main 最多三次，每次限时 120 秒。 |
| 检查更新 / check | 管理员检查当前和远端提交、近期提交说明以及部署构建文件变动。 |
| 更新状态 / status | 查看已运行的代码提交和执行器最近记录的阶段。 |
| 更新日志 / 日志 / log / history | 查看合并转发的部署记录，可追加页码。 |
| 回滚 提交号 / rollback 提交号 | 管理员选择已部署的提交，使用当时保存的本地镜像。支持至少七位的唯一前缀。 |

部署目录的 Dockerfile、bot.py 和 requirements.txt 参与构建输入校验。只修改宿主机 requirements.txt 也可触发重新构建。仓库的 Bot-For-Maimai/requirements.txt 用于安装可从包索引下载的依赖。候选镜像的依赖层只复制这份清单，基础镜像和清单未变化时可复用该层。依赖层需要重新构建时，BuildKit 会复用 pip 下载缓存。Git 更新不会替你同步仓库以外的宿主机文件。

宿主机先构建候选镜像并执行 pip check，再停止 nonebot、以 detached HEAD 切换到目标提交并重建容器。以后执行器继续从 origin/main 取版本。就绪条件是 OneBot 已连接且两个挂载的插件目录中的插件均已加载。90 秒内未就绪或切换过程出错时，使用之前的代码和镜像恢复。LLBot 服务与业务数据卷不参与回滚。保留本地 qqbot-backup 和 qqbot-candidate 镜像及 /var/lib/qqbot-updater 状态目录，以便回滚；同一提交构建多次时按最近的部署记录选取镜像。运行期间请勿同时在宿主机手动切换代码或清理镜像。
