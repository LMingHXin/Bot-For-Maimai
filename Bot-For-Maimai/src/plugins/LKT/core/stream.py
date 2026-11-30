from ..libraries import roomdata, constantdata, userdata
from .divide import role
from nonebot.log import logger

class Main_step:
    def __init__(self, user_id: str, group_id: str):  
        self.user_id = user_id
        self.group_id = group_id
        self.room_api = roomdata.Room_api(group_id, user_id)
        
    def create(self):  #STEP0-1:create room
        self.room_token = self.room_api.room.get_token()
        try:
            self.room_id = self.room_api.room.get_id()
        except Exception as e:
            logger.error(f"获取房间ID失败：{e}")
            self.room_id = 1
        self.room_name = f"三国杀房间{self.room_id}"
        re = self.room_api.create_room(self.room_name)
        if re == "FAILED":
            logger.error("房间创建失败")
            return "FAILED"
        
    def quitr(self):  #QUIT: quit room
        re = self.room_api.quit_room(self.room_token, self.user_id)
        return re
        
    def gather(self):  #STEP0-2:gather players
        self.room_api.join_room(self.room_token, self.user_id)
        
    def format_data(self):
        self.user_ids = self.room.user_ids
        self.group_id = self.room.group_id
        self.status = self.room.status
        self.ID = self.room.ID
        self.room_name = self.room.room_name
        self.room_step = self.room.room_step
        logger.info(f"房间{self.room_token}数据格式化完成：{self.room.__dict__}")
    
    def confirm(self):  #STEP1-1: Confirm players
        rooms = self.room_api.seek_group_rooms(self.group_id)
        record = rooms.get(self.room_token)
        if not record or not record["status"] or "三国杀" not in record["room_name"]:
            return False
        if any(not r["status"] and "三国杀" in r["room_name"] for r in rooms.values()):
            return False
        self.user_ids = list(record["user_ids"])
        if not 2 <= len(self.user_ids) <= len(constantdata.generals) or self.user_ids[0] != self.user_id:
            return False
        self.room_api.lock_room(self.room_token)
        self.room_step = 1
        return True  # Enough players to start the game
    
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
