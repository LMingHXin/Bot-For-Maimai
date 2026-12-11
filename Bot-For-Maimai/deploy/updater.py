"""Run on the Debian host. Keep this executable outside the checkout it updates."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path("/opt/qqbot")
REPO = ROOT / "Bot-For-Maimai"
BUILD = ROOT / "nonebot"
DATA = BUILD / "data"
STATE = Path("/var/lib/qqbot-updater")
COMPOSE = ["docker", "compose"]  # Use the same project and default override as the operator.
IMAGE = "qqbot-nonebot:latest"
REQUEST = DATA / "updater-request.json"
RESULT = DATA / "updater-result.json"
READY = DATA / "updater-ready.json"
STATUS = DATA / "updater-status.json"
JOURNAL = STATE / "transaction.json"
RELEASES = STATE / "releases.json"


def save(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        json.dump(value, file, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    os.replace(file.name, path)


def read(path, default=None):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def run(*args, cwd=ROOT, timeout=180):
    result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, text=True,
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                            timeout=timeout, check=True)
    return result.stdout.strip()


def git(*args, timeout=180):
    return run("git", *args, cwd=REPO, timeout=timeout)


def status(phase):
    save(STATUS, {"phase": phase, "revision": git("rev-parse", "HEAD"), "time": time.time()})


def fetch():
    for attempt in range(1, 4):
        status(f"正在拉取远端 main（第 {attempt}/3 次）")
        try:
            git("fetch", "--no-tags", "origin", "refs/heads/main", timeout=120)
            return git("rev-parse", "FETCH_HEAD")
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            if attempt == 3:
                raise RuntimeError("连续三次拉取失败，请检查宿主机到 origin 的连接与凭据")
            time.sleep(3 * attempt)


def fingerprint():
    digest = hashlib.sha256()
    for name in ("Dockerfile", "bot.py", "requirements.txt"):
        digest.update((BUILD / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def restart(image):
    run("docker", "tag", image, IMAGE)
    run(*COMPOSE, "up", "-d", "--no-deps", "--no-build", "--force-recreate", "nonebot")


def wait_ready():
    for _ in range(90):
        probe = read(READY, {})
        if probe.get("ready") is True:
            return
        if probe.get("missing"):
            raise RuntimeError("NoneBot 已连接，但插件未加载：" + "、".join(probe["missing"]))
        time.sleep(1)
    raise RuntimeError("90 秒内没有收到 NoneBot 的就绪报告，请检查容器日志和数据挂载")


def recover(tx):
    status("正在恢复原代码和镜像")
    run(*COMPOSE, "stop", "nonebot")
    git("switch", "--detach", tx["before"])
    if tx["branch"]:
        git("switch", tx["branch"])
    READY.unlink(missing_ok=True)
    restart(tx["image"])
    wait_ready()


def execute(job):
    op = job["op"]
    if op not in ("check", "update", "rollback"):
        raise ValueError("未知操作")
    before = git("rev-parse", "HEAD")
    releases = read(RELEASES, [])
    build_hash = fingerprint()
    if op == "rollback":
        ref = job["ref"]
        if not re.fullmatch("[a-f0-9]{7,40}", ref):
            raise ValueError("回滚参数必须是提交号")
        matches = [r for r in releases if r["sha"].startswith(ref)]
        if len({r["sha"] for r in matches}) != 1:
            raise ValueError("未找到唯一的已部署版本")
        selected = matches[-1]
        target, image = selected["sha"], selected["image"]
    else:
        target = fetch()
        if git("merge-base", before, target) != before:
            raise ValueError("本地提交与远端 main 已分叉")
        changes = git("log", "-15", "--format=%h %s", f"{before}..{target}")
        same = (releases and releases[-1]["build"] == build_hash
                and releases[-1]["sha"] == before == target)
        if op == "check":
            return {"message": f"当前 {before[:12]}，远端 {target[:12]}。\n"
                    + (changes or "无新提交") + ("；构建输入已确认。" if same else "；更新时将检查构建依赖。")}
        if same:
            return {"message": f"已是最新版本 {before[:12]}。"}
        status("正在构建并检查候选镜像")
        image = "qqbot-candidate:" + job["id"]
        run("docker", "build", "-t", image, str(BUILD), timeout=1800)
        # If the application starts shipping a manifest, validate its dependencies
        # on top of the host-provided base, before touching the running container.
        manifest = "Bot-For-Maimai/requirements.txt"
        if git("ls-tree", "--name-only", target, "--", manifest):
            with tempfile.TemporaryDirectory(dir=STATE) as directory:
                checkout = Path(directory) / "candidate"
                git("worktree", "add", "--detach", str(checkout), target)
                try:
                    dockerfile = Path(directory) / "Dockerfile"
                    dockerfile.write_text(
                        f"FROM {image}\nCOPY . /tmp/qqbot-app/\n"
                        "RUN cd /tmp/qqbot-app && python -m pip install --no-cache-dir "
                        "-r requirements.txt && rm -rf /tmp/qqbot-app\n"
                    )
                    run("docker", "build", "-f", str(dockerfile), "-t", image,
                        str(checkout / "Bot-For-Maimai"), timeout=1800)
                finally:
                    git("worktree", "remove", str(checkout))
        run("docker", "run", "--rm", "--entrypoint", "python", image, "-m", "pip", "check")
        if fingerprint() != build_hash:
            raise ValueError("构建期间部署文件发生变化，请重试")
    if git("status", "--porcelain"):
        raise ValueError("部署仓库有未提交文件，请先处理")
    old_image = run("docker", "inspect", "--format", "{{.Image}}", "nonebot")
    backup = "qqbot-backup:" + job["id"]
    run("docker", "tag", old_image, backup)
    branch = git("branch", "--show-current")
    tx = {"before": before, "branch": branch, "image": backup}
    commits = git("log", "--format=%h %s", f"{before}..{target}").splitlines()
    save(JOURNAL, tx)
    status("正在切换版本")
    run(*COMPOSE, "stop", "nonebot")
    git("switch", "--detach", target)
    READY.unlink(missing_ok=True)
    restart(image)
    wait_ready()
    if not releases or releases[-1]["sha"] != before:
        releases.append({"sha": before, "image": backup, "build": None})
    releases.append({"sha": target, "image": image,
                     "build": selected["build"] if op == "rollback" else build_hash})
    save(RELEASES, releases)
    return {"message": "回滚成功" if op == "rollback" else "更新成功",
            "previous": before, "target": target, "commits": commits}


def process_job(job):
    try:
        if not re.fullmatch("[0-9a-f]{32}", job["id"]):
            raise ValueError("无效任务号")
        if JOURNAL.exists():
            raise RuntimeError("发现上次中断的切换")
        return execute(job)
    except Exception as error:
        print(f"任务失败：{error}", flush=True)
        message = f"任务失败：{error}"
        if JOURNAL.exists():
            try:
                recover(read(JOURNAL))
            except Exception as recovery_error:
                print(f"恢复未确认：{recovery_error}", flush=True)
                save(STATE / "failed-recovery.json", read(JOURNAL))
                message += f"。已停止自动重试，恢复未确认：{recovery_error}"
            else:
                message += "。原版本已恢复上线。"
        return {"message": message}


def main():
    import fcntl

    STATE.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    with (STATE / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status("执行器已启动")
        while True:
            if RESULT.exists():
                if JOURNAL.exists():
                    JOURNAL.unlink()
                time.sleep(1)
                continue
            if REQUEST.exists():
                job = read(REQUEST)
                result = process_job(job)
                save(RESULT, {**job, **result})
                JOURNAL.unlink(missing_ok=True)
                status(result["message"].splitlines()[0])
            time.sleep(1)


if __name__ == "__main__":
    main()
