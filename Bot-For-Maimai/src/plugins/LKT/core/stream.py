from ..libraries import roomdata, constantdata, userdata
from .divide import role

class Main_step:
    def __init__(self, user_id: str, group_id: str):  
        self.user_id = user_id
        self.group_id = group_id
        self.room_api = roomdata.Room_api(group_id, user_id)
        
    def create(self):
        result = self.room_api.create_room()
        if result is None:
            self.room_token = self.room_api.room.room_token
        return result

    def confirm(self):
        user_ids = self.room_api.lock_room(self.room_token, len(constantdata.generals))
        if user_ids is None:
            return False
        self.user_ids = user_ids
        self.room_step = 1
        return True

    def divide(self): #STEP1-2: Divide roles and load cards
        self.divide_role = role(self.user_ids)
        assigned_roles = self.divide_role.assign_roles()
        self.players = {
            uid: userdata.Player(uid, player_role)
            for uid, player_role in assigned_roles.items()
        }
        self.cards = constantdata.handcards + constantdata.equipment
        self.room_step = 2  # Update room step to 2
        return assigned_roles
    
    def select(self, user_id, name):
        if self.room_step != 2 or user_id not in self.players:
            return "INVALID_STEP"
        if name not in constantdata.generals or any(p.general == name for p in self.players.values()):
            return "INVALID_GENERAL"
        self.players[user_id].select(name)
        return "SUCCESS"

    def start_game(self):
        if self.room_step != 2 or not all(p.general for p in self.players.values()):
            return "UNSELECTED_GENERAL"
        self.room_step = 3
        return "SUCCESS"

    def end_game(self, alive_user_ids: list[str]):
        """返回胜方玩家 ID 列表，对局继续时返回 None。"""
        alive_ids = list(dict.fromkeys(alive_user_ids))
        alive_roles = [self.players[uid].role for uid in alive_ids]
        if "主公" not in alive_roles:
            if alive_roles == ["内奸"]:
                self.room_step = 4
                return alive_ids
            winning_roles = {"反贼"}
        elif "反贼" in alive_roles or "内奸" in alive_roles:
            return None
        else:
            winning_roles = {"主公", "忠臣"}

        self.room_step = 4
        return [uid for uid, player in self.players.items() if player.role in winning_roles]
    
#TODO： 游戏流程管理（Main_step）
