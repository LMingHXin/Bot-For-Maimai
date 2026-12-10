# Bot-For-Maimai

## How to start

1. generate project using `nb create` .
2. install plugins using `nb plugin install` .
3. run your bot using `nb run` .

## Documentation

See [Docs](https://nonebot.dev/)

## 插件数据与服务器迁移

签到、积分、面包、房间、舞萌绑定和更新记录使用同一个数据目录。
默认是项目根目录下的 `data/`，可以用 `BOT_DATA_DIR` 覆盖。
相对路径以项目根目录为基准。Docker 部署可将持久化数据卷挂载到容器内，
并让 `BOT_DATA_DIR` 指向挂载目录。使用 watchfiles 时，请只监视代码目录，
或将数据目录从监视范围中排除，避免数据写入触发重启。

迁移时，连同数据目录一起复制以下文件。仅复制实际存在的文件即可。

- `check_in_data.json`、`points_data.json`、`bread_data.json`
- `room_data.json`、`maiscoreupdate_userlib.json`
- `bot-update-history.json`、`bot-update-pending.json`

新目录缺少某个文件时，程序会逐个尝试读取旧位置的数据。旧签到等 JSON
位于 `/home/sa/`，房间也兼容旧的 `BOT_ROOM_DATA_PATH`，更新记录则兼容
原 Git 元数据目录。后续写入统一进入新数据目录。搬到另一台服务器前，
还需复制仍只存在于旧位置的文件。
