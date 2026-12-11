from ...room.room import Room, RoomRecord


class Room_api:
    def __init__(self, group_id: str, user_id: str):
        self.room = Room(group_id, user_id)

    def seek_group_rooms(self) -> dict[str, RoomRecord]:
        return {
            token: record for token, record in self.room.get_room_info().items()
            if "三国杀" in record["room_name"]
        }

    def create_room(self) -> str | None:
        rooms = self.seek_group_rooms()
        if any(
            not record["status"] or self.room.user_id in record["user_ids"]
            for record in rooms.values()
        ):
            return "FAILED"
        room_id = max((record["ID"] for record in self.room.room_data.values()), default=0) + 1
        self.room.create_room(f"三国杀房间{room_id}", room_id)
        self.room.update_room_data()
        return None

    def join_room(self, room_token: str) -> bool:
        rooms = self.seek_group_rooms()
        record = rooms.get(room_token)
        user_id = self.room.user_id
        if not record or not record["status"]:
            return False
        if any(user_id in room["user_ids"] for room in rooms.values()):
            return False
        record["user_ids"].append(user_id)
        self.room.update_room_data()
        return True

    def lock_room(self, room_token: str, max_players: int) -> list[str] | None:
        rooms = self.seek_group_rooms()
        if any(token != room_token and not record["status"] for token, record in rooms.items()):
            return None
        record = rooms.get(room_token)
        if not record:
            return None
        user_ids = record["user_ids"]
        if not 2 <= len(user_ids) <= max_players or user_ids[0] != self.room.user_id:
            return None
        if record["status"]:
            record["status"] = False
            self.room.update_room_data()
        return list(user_ids)

    def quit_room(self, room_token: str) -> str | None:
        record = self.seek_group_rooms().get(room_token)
        if not record or self.room.user_id not in record["user_ids"]:
            return "NOT_IN_ROOM"
        if not record["status"]:
            return "ROOM_CLOSED"
        record["user_ids"].remove(self.room.user_id)
        if record["user_ids"]:
            self.room.update_room_data()
            return None
        del self.room.room_data[room_token]
        self.room.update_room_data()
        return "DISBANDED"

    def close_room(self, room_token: str):
        record = self.seek_group_rooms().get(room_token)
        if record and not record["status"]:
            del self.room.room_data[room_token]
            self.room.update_room_data()
