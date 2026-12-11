import time

from .._data_paths import read_data, write_data

class Time:
    def __init__(self, usr_id: int, group_id: int):
        self.usr_id = usr_id
        self.group_id = group_id
        self.timestamp = int(time.time())
    
    def check_time(self) -> bool:
        """Check if the given timestamp is on the same day as the stored timestamp."""
        local_time = time.localtime(self.timestamp)
        ckid = CheckInData(self.usr_id, self.group_id)
        user_local_time = time.localtime(ckid.get_user_data())
        
        return (local_time.tm_year == user_local_time.tm_year and
                local_time.tm_yday == user_local_time.tm_yday)
    
        
class CheckInData:
    def __init__(self, usr_id: int, group_id: int):
        self.key = str((usr_id, group_id))
        self.timestamp = int(time.time())

    def get_user_data(self) -> int:
        return read_data("check_in_data.json").get(self.key, 0)

    def update_check_in(self):
        data = read_data("check_in_data.json")
        data[self.key] = self.timestamp
        write_data("check_in_data.json", data)
