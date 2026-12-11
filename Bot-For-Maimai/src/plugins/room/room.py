import os
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

from .._data_paths import read_data, write_data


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
        self.room_data: dict[str, RoomRecord] = {}

    def download_room_data(self):
        legacy = os.environ.get("BOT_ROOM_DATA_PATH")
        self.room_data = read_data("room_data.json", legacy_path=Path(legacy) if legacy else None)

    def create_room(self, room_name: str, room_id: int):
        self.room_data[self.room_token] = {
            "group_id": self.group_id,
            "user_ids": [self.user_id],
            "status": True,
            "ID": room_id,
            "room_name": room_name,
        }

    def update_room_data(self):
        write_data("room_data.json", self.room_data)

    def get_room_info(self) -> dict[str, RoomRecord]:
        self.download_room_data()
        return {
            token: record for token, record in self.room_data.items()
            if record["group_id"] == self.group_id
        }
