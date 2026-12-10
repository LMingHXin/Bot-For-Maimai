from ...data_paths import read_data, write_data


_FILENAME = "maiscoreupdate_userlib.json"


class data:
    def get_user_token(self, user_id: int) -> str:
        return self._get_token(user_id, 0)

    def get_user_dftoken(self, user_id: int) -> str:
        return self._get_token(user_id, 1)

    def _get_token(self, user_id: int, index: int) -> str:
        tokens = read_data(_FILENAME).get(str(user_id), [])
        return tokens[index] if index < len(tokens) else ""

    def bind_token(self, user_id: int, index: int, token: str):
        users = read_data(_FILENAME)
        tokens = users.setdefault(str(user_id), ["", ""])
        while len(tokens) <= index:
            tokens.append("")
        tokens[index] = token
        write_data(_FILENAME, users)
