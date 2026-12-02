import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TypedDict
from uuid import uuid4


class RoomRecord(TypedDict):
    group_id: str
    user_ids: list[str]
    status: bool
    ID: int
    room_name: str


class Room:
    """各游戏共用的房间登记。status 为 True 时允许加入。"""

    def __init__(self, group_id: str, user_id: str):
        self.group_id = group_id
        self.user_id = user_id
        self.room_token = uuid4().hex
        self.path = Path(os.environ.get("BOT_ROOM_DATA_PATH", "/home/sa/room_data.json"))
        self.room_data: dict[str, RoomRecord] = {}

    def download_room_data(self):
        try:
            with self.path.open(encoding="utf-8") as file:
                self.room_data = json.load(file)
        except FileNotFoundError:
            self.room_data = {}

    def create_room(self, room_name: str, room_id: int):
        self.room_data[self.room_token] = {
            "group_id": self.group_id,
            "user_ids": [self.user_id],
            "status": True,
            "ID": room_id,
            "room_name": room_name,
        }

    def update_room_data(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as file:
                temporary_path = Path(file.name)
                json.dump(self.room_data, file, ensure_ascii=False)
            temporary_path.replace(self.path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def get_room_info(self) -> dict[str, RoomRecord]:
        self.download_room_data()
        return {
            token: record for token, record in self.room_data.items()
            if record["group_id"] == self.group_id
        }
