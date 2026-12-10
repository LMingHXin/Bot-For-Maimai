from ...data_paths import read_data, write_data


class PointsData:
    def __init__(self, usr_id: int, group_id: int):
        self.usr_id = usr_id
        self.group_id = str(group_id)
        self.key = str((self.usr_id, self.group_id))

    def update_points(self, points: int):
        data = read_data("points_data.json")
        bread_data = read_data("bread_data.json")
        level = bread_data.get(self.group_id, {}).get(str(self.usr_id), {}).get("level", 0)
        data[self.key] = data.get(self.key, 0) + points * (1 + level / 20)
        write_data("points_data.json", data)

    def get_points(self) -> float:
        return read_data("points_data.json").get(self.key, 0)
