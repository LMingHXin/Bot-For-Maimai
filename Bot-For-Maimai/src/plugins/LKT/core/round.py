"""One synchronous rules engine per room. Only message delivery is asynchronous."""
import random
from dataclasses import dataclass

from ..libraries import constantdata as data


WEAPONS = {"诸葛连弩": 1, "青釭剑": 2, "雌雄双股剑": 2, "寒冰剑": 2,
           "青龙偃月刀": 3, "丈八蛇矛": 3, "贯石斧": 3, "方天画戟": 4, "麒麟弓": 5}
SLOTS = {name: "武器" for name in WEAPONS}
SLOTS.update(dict.fromkeys(("八卦阵", "仁王盾"), "防具"))
SLOTS.update(dict.fromkeys(("绝影", "爪黄飞电", "的卢"), "防御马"))
SLOTS.update(dict.fromkeys(("大宛", "赤兔", "紫骍"), "进攻马"))
SUITS = ("黑桃", "梅花", "红桃", "方块")
COUNTER_SECONDS = 15
TARGETED = {"杀", "顺手牵羊", "过河拆桥", "决斗", "乐不思蜀", "借刀杀人"}
FEMALE = {"甄姬", "黄月英", "大乔", "孙尚香", "貂蝉"}
WEI = {"曹操", "司马懿", "夏侯惇", "张辽", "许褚", "郭嘉", "甄姬"}
SHU = {"刘备", "关羽", "张飞", "诸葛亮", "赵云", "马超", "黄月英"}


@dataclass(eq=False)
class Card:
    name: str
    suit: str
    rank: int

    @property
    def red(self):
        return self.suit in ("红桃", "方块")

    def __str__(self):
        return f"{self.name}({self.suit}{self.rank})"


class Roundloop:
    def __init__(self, game, rng=None):
        if game.room_step != 3:
            raise ValueError("房间尚未进入回合阶段")
        self.game = game
        self.players = game.players
        self.rng = rng or random.Random()
        self.deck = [Card(n, self.rng.choice(SUITS), self.rng.randint(1, 13)) for n in game.cards]
        self.rng.shuffle(self.deck)
        self.discard = []
        self.delayed_names = {}
        self.seats = list(self.players)
        self.current = next(uid for uid in self.seats if self.players[uid].role == "主公")
        lord = self.players[self.current]
        lord.max_health += 1
        lord.change_health(1)
        self.messages = []
        self.counter_window = None
        self.counter_name = None
        self.card_window = None
        self.card_prompt = None
        self.choice_enabled = True
        self.response_prompt = None
        self.actions = []
        for player in self.players.values():
            self.draw(player, 4)
        self.flow = self.turns()
        self.allowed = set()
        self.advance()

    def say(self, message, uid=None):
        self.messages.append((uid, message))

    def take(self):
        if not self.deck:
            self.deck, self.discard = self.discard, []
            self.rng.shuffle(self.deck)
        return self.deck.pop() if self.deck else None

    def draw(self, player, count):
        cards = [card for _ in range(count) if (card := self.take()) is not None]
        player.hand.extend(cards)
        if cards:
            self.say("摸牌：" + "、".join(map(str, cards)), player.user_id)
            self.say(self.hand_text(player), player.user_id)

    @staticmethod
    def hand_text(player):
        return "当前手牌：" + ("、".join(map(str, player.hand)) or "无")

    def living(self):
        return [uid for uid in self.seats if self.players[uid].alive]

    def after(self, uid):
        index = self.seats.index(uid) + 1
        return [i for i in self.seats[index:] + self.seats[:index] if self.players[i].alive]

    def distance(self, source, target):
        seats = self.living()
        gap = abs(seats.index(source.user_id) - seats.index(target.user_id))
        distance = min(gap, len(seats) - gap)
        return max(1, distance + ("防御马" in target.equipment)
                   - ("进攻马" in source.equipment) - ("马术" in source.skill))

    def weapon(self, player):
        card = player.equipment.get("武器")
        return card.name if card else ""

    def status(self):
        rows = []
        for uid, p in self.players.items():
            lord = " 主公" if p.role == "主公" else ""
            turn = " 当前回合" if uid == self.current and self.game.room_step == 3 else ""
            equipment = "、".join(f"{slot}={c.name}" for slot, c in p.equipment.items()) or "无"
            life = "阵亡" if not p.alive else ("濒死" if p.health <= 0 else "存活")
            rows.append(f"<@{uid}> {p.general}{lord} {p.health}/{p.max_health} {life}{turn} 装备：{equipment}")
        return "\n".join(rows)

    def advance(self, answer=None):
        self.response_prompt = None
        try:
            self.allowed = set(self.flow.send(answer))
        except StopIteration:
            self.allowed = set()
        for uid, player in self.players.items():
            player.IS_CARDING = uid in self.allowed and player.alive
        if answer is not None:
            self.actions.append(answer)

    def handle(self, uid, text):
        words = text.split()
        if self.card_window is not None or uid not in self.allowed or not words or self.game.room_step != 3:
            return
        if words[0] == "手牌":
            self.say(self.hand_text(self.players[uid]), uid)
            return
        if words[0] in self.commands:
            self.advance((uid, words))

    commands = set(data.handcards + data.equipment) | set(data.skill_effects) | {
        "酒", "结束", "结束回合", "弃牌", "过", "放弃", "发动", "手牌", "判定", "选择"}

    def ask(self, ids, prompt):
        self.response_prompt = prompt
        self.say(prompt)
        return (yield ids)

    def invoke(self, player, skill):
        if skill not in player.skill:
            return False
        self.say(f"{player.general} 可回复「{skill}」发动技能，或「过」。")
        while True:
            _, words = yield [player.user_id]
            if words in ([skill], ["发动", skill]):
                return True
            if words[0] in ("过", "放弃"):
                return False

    @staticmethod
    def find(player, name):
        return next((c for c in player.hand if name in (c.name, str(c))), None)

    def choose_card(self, player, name, eligible=lambda card: True):
        cards = [c for c in player.hand if name in (c.name, str(c)) and eligible(c)]
        if not self.choice_enabled or len({c.suit for c in cards}) < 2:
            return cards[0] if cards else None
        self.card_window = object()
        self.card_prompt = "请选择要打出的牌，15 秒内私聊回复序号，超时随机出牌。\n" + "\n".join(
            f"{i}. {card}" for i, card in enumerate(cards, 1)
        )
        self.say(self.card_prompt, player.user_id)
        _, words = yield [player.user_id]
        while words != ["card_timeout"]:
            if words[0] in {str(i) for i in range(1, len(cards) + 1)}:
                card = cards[int(words[0]) - 1]
                break
            _, words = yield [player.user_id]
        else:
            card = self.rng.choice(cards)
        self.card_window = self.card_prompt = None
        return card

    def spend(self, player, card):
        self.remove_hand(player, card)
        self.discard.append(card)

    def remove_hand(self, player, card):
        player.hand.remove(card)
        if not player.hand and "连营" in player.skill and player.alive:
            self.draw(player, 1)

    def unequip(self, player, slot):
        card = player.equipment.pop(slot)
        if "枭姬" in player.skill and player.alive:
            self.draw(player, 2)
        return card

    def canceled(self, name):
        canceled = False
        while True:
            ids = {i for i in self.living() if self.find(self.players[i], "无懈可击")}
            if ids:
                self.counter_window = object()
                self.counter_name = name
                self.say(f"{name} 等待无懈可击。持牌者可在群内或私聊回复「无懈可击」或「过」。"
                         f"{COUNTER_SECONDS} 秒后未响应者自动跳过。")
            while ids:
                uid, words = yield ids
                if words[0] in ("过", "放弃"):
                    ids.remove(uid)
                elif words[0] == "无懈可击":
                    player = self.players[uid]
                    card = yield from self.choose_card(player, "无懈可击")
                    self.spend(player, card)
                    canceled = not canceled
                    self.say(f"<@{uid}> 打出了无懈可击。")
                    break
            else:
                self.counter_window = None
                self.counter_name = None
                return canceled

    def expire_counter(self, window):
        """仅跳过同一次无懈窗口，后续出杀、救援等响应仍由玩家决定。"""
        for uid in tuple(self.allowed):
            if window is not self.counter_window or window is None:
                break
            self.handle(uid, "过")

    def judge(self, player, keep_black=False):
        card = self.take()
        if card is None:
            return None
        self.say(f"{player.general} 判定：{card}")
        for uid in self.living():
            wizard = self.players[uid]
            if "鬼才" in wizard.skill and wizard.hand:
                _, words = yield from self.ask([uid], "鬼才：回复「鬼才 手牌名」改判，或「过」。")
                replacement = self.find(wizard, words[-1])
                if words[0] == "鬼才" and replacement:
                    replacement = yield from self.choose_card(wizard, words[-1])
                    self.remove_hand(wizard, replacement)
                    self.discard.append(card)
                    card = replacement
                    self.say(f"改判为 {card}")
        if (keep_black and not card.red) or (yield from self.invoke(player, "天妒")):
            player.hand.append(card)
        else:
            self.discard.append(card)
        return card

    def damage(self, player, amount, source=None, cause=None):
        state = player.change_health(-amount)
        self.say(f"{player.general} 失去 {amount} 点体力，当前 {player.health}/{player.max_health}")
        if state != "DYING":
            yield from self.after_damage(player, amount, source, cause)
            return
        rescuers = set(self.living())
        while rescuers and player.health <= 0:
            uid, words = yield from self.ask(rescuers, f"{player.general} 濒死，全场可出桃、酒或回复「过」。")
            rescuer = self.players[uid]
            if words[0] in ("放弃", "过"):
                rescuers.remove(uid)
                continue
            card = self.find(rescuer, words[-1])
            emergency = words[0] == "急救" and "急救" in rescuer.skill and uid != self.current
            def eligible(card):
                return card.name in ("桃", "酒") or emergency and card.red

            if self.choice_enabled:
                card = yield from self.choose_card(rescuer, words[-1], eligible)
            if card and eligible(card):
                self.spend(rescuer, card)
                bonus = (player.role == "主公" and "救援" in player.skill and rescuer is not player
                         and rescuer.general in {"孙权", "甘宁", "吕蒙", "黄盖", "周瑜", "大乔", "陆逊", "孙尚香"}
                         and card.name == "桃")
                player.change_health(1 + bonus)
                self.say(f"<@{uid}> 救援，{player.general} 当前体力 {player.health}")
        if player.health > 0:
            yield from self.after_damage(player, amount, source, cause)
            return
        player.alive = False
        self.discard.extend(player.hand + list(player.equipment.values()) + player.delayed)
        player.hand.clear()
        player.equipment.clear()
        player.delayed.clear()
        self.say(f"{player.general} 阵亡，身份为{player.role}。")
        winners = self.game.end_game(self.living())
        if winners is None:
            self.say("游戏继续。")
            if source and source.alive and player.role == "反贼":
                self.draw(source, 3)
            elif source and source.role == "主公" and player.role == "忠臣":
                self.discard.extend(source.hand + list(source.equipment.values()))
                source.hand.clear()
                source.equipment.clear()
        else:
            roles = "、".join(f"<@{i}>（{p.general}，{p.role}）" for i, p in self.players.items())
            winner_mentions = "、".join(f"<@{i}>" for i in winners)
            self.say(f"游戏结束。胜者：{winner_mentions}。身份：{roles}")

    def after_damage(self, p, amount, source, cause):
        if source is None:
            return
        if cause in self.discard and (yield from self.invoke(p, "奸雄")):
            self.discard.remove(cause)
            p.hand.append(cause)
        if (source.hand or source.equipment) and (yield from self.invoke(p, "反馈")):
            card = self.rng.choice(source.hand + list(source.equipment.values()))
            if card in source.hand:
                self.remove_hand(source, card)
            else:
                self.unequip(source, SLOTS[card.name])
            p.hand.append(card)
        if (yield from self.invoke(p, "遗计")):
            for _ in range(amount):
                cards = [c for _ in range(2) if (c := self.take())]
                for card in cards:
                    self.say(f"遗计分配 {card}：回复「选择 玩家ID」，或「过」自己保留。", p.user_id)
                    _, words = yield [p.user_id]
                    recipient = self.players.get(words[-1], p) if words[0] == "选择" else p
                    (recipient if recipient.alive else p).hand.append(card)
        if source.alive and (yield from self.invoke(p, "刚烈")):
            result = yield from self.judge(p)
            if result and result.suit != "红桃":
                if len(source.hand) >= 2:
                    _, words = yield from self.ask([source.user_id], "刚烈：弃牌 牌名 牌名，或「过」受到伤害。")
                    cards = self.select_cards(source, words[1:])
                    if words[0] == "弃牌" and len(cards) == 2:
                        for card in cards:
                            self.spend(source, card)
                        return
                yield from self.damage(source, 1, p)

    def respond(self, player, needed, armor=True, helpers=True):
        tried = False
        while True:
            _, words = yield from self.ask([player.user_id], f"{player.general} 请出{needed}或回复「过」。")
            if words[0] in ("放弃", "过"):
                return False
            card = self.find(player, words[-1])
            lord_skill = "护驾" if needed == "闪" else "激将"
            if helpers and words[0] == lord_skill and player.role == "主公" and lord_skill in player.skill:
                faction = WEI if needed == "闪" else SHU
                for uid in self.after(player.user_id):
                    ally = self.players[uid]
                    if ally is not player and ally.general in faction:
                        if (yield from self.respond(ally, needed, helpers=False)):
                            return True
            if words[0] == "丈八蛇矛" and needed == "杀" and self.weapon(player) == words[0]:
                cards = self.select_cards(player, words[1:])
                if len(cards) == 2:
                    for c in cards:
                        self.spend(player, c)
                    return True
            if words[0] == "八卦阵" and needed == "闪" and armor and not tried:
                equipped = player.equipment.get("防具")
                if equipped and equipped.name == "八卦阵":
                    tried = True
                    result = yield from self.judge(player)
                    if result and result.red:
                        return True
            if not card:
                continue
            normal = words[0] == needed and card.name == needed
            dragon = words[0] == "龙胆" and "龙胆" in player.skill and {needed, card.name} == {"闪", "杀"}
            conversion = (needed, words[0]) in (("杀", "武圣"), ("闪", "倾国"))
            if normal or dragon or (conversion and words[0] in player.skill and (self.choice_enabled or card.red == (needed == "杀"))):
                card = yield from self.choose_card(
                    player, words[-1], lambda c: not conversion or c.red == (needed == "杀")
                )
                if card:
                    self.spend(player, card)
                    return True

    def attack(self, source, target, card):
        weapon = self.weapon(source)
        if "流离" in target.skill and target.hand:
            _, words = yield from self.ask([target.user_id], "流离：回复「流离 手牌名 新目标ID」或「过」。")
            other = self.players.get(words[-1])
            cost = self.find(target, words[1]) if len(words) == 3 else None
            if (words[0] == "流离" and cost and other and other.alive and other not in (source, target)
                    and self.distance(target, other) <= WEAPONS.get(self.weapon(target), 1)):
                self.spend(target, cost)
                target = other
        if weapon == "雌雄双股剑" and (source.general in FEMALE) != (target.general in FEMALE):
            _, words = yield from self.ask([target.user_id], "雌雄双股剑：回复「弃牌 牌名」或「过」让对方摸一张。")
            cost = self.find(target, words[-1])
            if words[0] == "弃牌" and cost:
                self.spend(target, cost)
            else:
                self.draw(source, 1)
        armor = self.weapon(source) != "青釭剑"
        shield = target.equipment.get("防具")
        if armor and shield and shield.name == "仁王盾" and card.suit in ("黑桃", "梅花"):
            self.say("仁王盾抵消黑色杀。")
            return
        if (yield from self.invoke(source, "铁骑")):
            judgment = yield from self.judge(source)
            if judgment and judgment.red:
                yield from self.damage(target, 1 + ("裸衣" in self.used and source.user_id == self.current), source, card)
                return
        for _ in range(2 if "无双" in source.skill else 1):
            if not (yield from self.respond(target, "闪", armor)):
                if weapon == "寒冰剑" and (target.hand or target.equipment):
                    _, words = yield from self.ask([source.user_id], "回复「寒冰剑」改为弃目标两张牌，或「过」。")
                    if words[0] == weapon:
                        for _ in range(2):
                            pool = target.hand + list(target.equipment.values())
                            if not pool:
                                break
                            removed = self.rng.choice(pool)
                            if removed in target.hand:
                                self.spend(target, removed)
                            else:
                                self.discard.append(self.unequip(target, SLOTS[removed.name]))
                        return
                if weapon == "麒麟弓":
                    horses = [s for s in ("进攻马", "防御马") if s in target.equipment]
                    if horses:
                        _, words = yield from self.ask([source.user_id], "回复「麒麟弓 进攻马/防御马」弃马，或「过」。")
                        if words[0] == weapon and words[-1] in horses:
                            self.discard.append(self.unequip(target, words[-1]))
                yield from self.damage(target, 1 + ("裸衣" in self.used and source.user_id == self.current), source, card)
                return
        self.say(f"{target.general} 闪避成功。")
        if weapon == "青龙偃月刀" and self.find(source, "杀"):
            _, words = yield from self.ask([source.user_id], "青龙偃月刀：可再出一张杀，或回复「过」。")
            if words[0] == "杀":
                follow = yield from self.choose_card(source, "杀")
                self.spend(source, follow)
                yield from self.attack(source, target, follow)
        if weapon == "贯石斧" and len(source.hand) >= 2:
            _, words = yield from self.ask([source.user_id], "回复「贯石斧 手牌名 手牌名」强制命中，或「过」。")
            cards = self.select_cards(source, words[1:])
            if words[0] == weapon and len(cards) == 2:
                for cost in cards:
                    self.spend(source, cost)
                yield from self.damage(target, 1, source, card)

    def trick(self, source, name, target, extra):
        if name == "无中生有":
            self.draw(source, 2)
        elif name in ("顺手牵羊", "过河拆桥"):
            pool = target.hand + list(target.equipment.values()) + target.delayed
            card = self.rng.choice(pool)
            if card in target.hand:
                self.remove_hand(target, card)
            elif card in target.delayed:
                target.delayed.remove(card)
                self.delayed_names.pop(card, None)
            else:
                self.unequip(target, SLOTS[card.name])
            if name == "顺手牵羊":
                source.hand.append(card)
                self.say(f"获得 {card}", source.user_id)
            else:
                self.discard.append(card)
                self.say(f"弃置 {card}")
        elif name == "桃园结义":
            for uid in self.living():
                if not (yield from self.canceled(name)):
                    self.players[uid].change_health(1)
        elif name == "五谷丰登":
            pool = [c for _ in self.living() if (c := self.take())]
            for uid in [source.user_id] + [i for i in self.after(source.user_id) if i != source.user_id]:
                if (yield from self.canceled(name)):
                    continue
                while pool:
                    _, words = yield from self.ask([uid], f"<@{uid}> 输入「选择 牌名」：" + "、".join(map(str, pool)))
                    choice = next((c for c in pool if words[-1] in (c.name, str(c))), None)
                    if choice and words[0] == "选择":
                        self.players[uid].hand.append(choice)
                        pool.remove(choice)
                        break
            self.discard.extend(pool)
        elif name in ("南蛮入侵", "万箭齐发"):
            for uid in self.after(source.user_id):
                if uid == source.user_id or self.game.room_step != 3:
                    continue
                p = self.players[uid]
                if (yield from self.canceled(name)):
                    continue
                if not (yield from self.respond(p, "杀" if name == "南蛮入侵" else "闪")):
                    yield from self.damage(p, 1, source)
        elif name == "决斗":
            defender, attacker = target, source
            while True:
                required = 2 if "无双" in attacker.skill else 1
                for number in range(1, required + 1):
                    if required == 2:
                        self.say(f"无双：{defender.general} 需要打出第 {number}/2 张杀。")
                    if not (yield from self.respond(defender, "杀")):
                        yield from self.damage(defender, 1 + ("裸衣" in self.used and attacker.user_id == self.current), attacker)
                        return
                defender, attacker = attacker, defender
        elif name == "借刀杀人":
            _, words = yield from self.ask([target.user_id], f"{target.general} 对 {extra.general} 出杀，或回复「过」交出武器。")
            while words[0] not in ("过", "放弃") and not (words[0] == "杀" and self.find(target, "杀")):
                _, words = yield [target.user_id]
            if words[0] == "杀":
                card = yield from self.choose_card(target, "杀")
                self.spend(target, card)
                yield from self.attack(target, extra, card)
            else:
                source.hand.append(self.unequip(target, "武器"))

    def use(self, p, words):
        name = words[0]
        card = self.find(p, name)
        spear_cost = []
        if name == "丈八蛇矛" and self.weapon(p) == name and len(words) == 4:
            spear_cost = self.select_cards(p, words[1:3])
            if len(spear_cost) != 2:
                return
            name = "杀"
            card = Card(name, spear_cost[0].suit if spear_cost[0].red == spear_cost[1].red else "无色", 0)
            words = [name, words[-1]]
        if name == "发动":
            words = words[1:]
            if not words:
                return
            name = words[0]
        delegated = False
        if name == "激将" and name in p.skill and p.role == "主公" and len(words) == 2:
            delegated = True
            name = "杀"
            card = Card(name, "无色", 0)
        if name in data.skill_effects:
            if name not in p.skill:
                self.say("该武将没有此技能。")
                return
            if name == "苦肉":
                yield from self.damage(p, 1)
                if p.alive and self.game.room_step == 3:
                    self.draw(p, 2)
                return
            if name in ("仁德", "青囊", "结姻", "反间", "离间") and len(words) >= 2:
                target = self.players.get(words[-1])
                if not target or not target.alive or (target is p and name != "青囊"):
                    return
                if name in self.used:
                    return
                costs = self.select_cards(p, words[1:-1])
                if name == "仁德" and costs:
                    for cost in costs:
                        self.remove_hand(p, cost)
                        target.hand.append(cost)
                    if self.given < 2 <= self.given + len(costs):
                        p.change_health(1)
                    self.given += len(costs)
                elif name in ("青囊", "结姻") and target.health < target.max_health:
                    if len(costs) != (1 if name == "青囊" else 2) or (name == "结姻" and target.general in FEMALE):
                        return
                    for cost in costs:
                        self.spend(p, cost)
                    target.change_health(1)
                    if name == "结姻":
                        p.change_health(1)
                    self.used.add(name)
                elif name == "反间" and p.hand:
                    self.used.add(name)
                    _, guess = yield from self.ask([target.user_id], "反间：回复「选择 花色」（黑桃、红桃、梅花、方块）。")
                    while guess[-1] not in SUITS:
                        _, guess = yield [target.user_id]
                    gift = self.rng.choice(p.hand)
                    self.remove_hand(p, gift)
                    target.hand.append(gift)
                    self.say(f"反间展示 {gift}")
                    if gift.suit != guess[-1]:
                        yield from self.damage(target, 1, p)
                elif name == "离间" and len(words) == 4:
                    other = self.players.get(words[2])
                    cost = self.find(p, words[1])
                    if cost and other and other.alive and other not in (target,p) and all(x.general not in FEMALE for x in (other,target)):
                        self.used.add(name)
                        self.spend(p, cost)
                        yield from self.trick(other, "决斗", target, None)
                return
            if name == "制衡" and name not in self.used:
                cards = self.select_cards(p, words[1:])
                if cards:
                    self.used.add(name)
                    for c in cards:
                        self.spend(p, c)
                    self.draw(p, len(cards))
                return
            if name in ("武圣", "龙胆", "奇袭", "国色") and len(words) >= 3:
                def eligible(card):
                    return {"武圣": card.red, "龙胆": card.name == "闪",
                            "奇袭": not card.red, "国色": card.suit == "方块"}[name]

                if self.choice_enabled:
                    card = yield from self.choose_card(p, words[1], eligible)
                else:
                    card = self.find(p, words[1])
                    if card and not eligible(card):
                        card = None
                if not card:
                    return
                name = {"武圣": "杀", "龙胆": "杀", "奇袭": "过河拆桥", "国色": "乐不思蜀"}[name]
                words = [name, *words[2:]]
            else:
                self.say("此技能当前无法主动发动。")
                return
        if not card:
            return
        target = self.players.get(words[1]) if len(words) > 1 else None
        if name in TARGETED and (not target or not target.alive or target is p):
            self.say("请在牌名后填写其他存活玩家的 ID。")
            return
        extra = self.players.get(words[2]) if len(words) > 2 else None
        if name == "借刀杀人" and (not self.weapon(target) or not extra or not extra.alive or extra is target
                                or self.distance(target, extra) > WEAPONS[self.weapon(target)]):
            self.say("用法：借刀杀人 持武器者ID 其攻击范围内的目标ID")
            return
        if name in ("顺手牵羊", "乐不思蜀") and "谦逊" in target.skill:
            return
        if name in ("杀", "决斗") and not target.hand and "空城" in target.skill:
            return
        if name in ("顺手牵羊", "过河拆桥") and not (target.hand or target.equipment or target.delayed):
            return
        if name == "顺手牵羊" and "奇才" not in p.skill and self.distance(p, target) > 1:
            self.say("距离不足。")
            return
        if name in SLOTS:
            card = yield from self.choose_card(p, card.name)
            slot = SLOTS[name]
            if slot in p.equipment:
                self.discard.append(self.unequip(p, slot))
            self.remove_hand(p, card)
            p.equipment[slot] = card
            self.say(f"{p.general} 装备了{name}。")
        elif name == "杀":
            if self.attacks and "咆哮" not in p.skill and self.weapon(p) != "诸葛连弩":
                self.say("本回合的杀已用完。")
                return
            if self.distance(p, target) > WEAPONS.get(self.weapon(p), 1):
                self.say("目标超出攻击范围。")
                return
            targets = [target]
            if len(words) > 2:
                if self.weapon(p) != "方天画戟" or len(p.hand) != 1 or len(words) > 4:
                    return
                targets = [self.players.get(uid) for uid in dict.fromkeys(words[1:])]
                if any(t is None or not t.alive or t is p or self.distance(p, t) > 4
                       or (not t.hand and "空城" in t.skill) for t in targets):
                    return
            self.attacks += 1
            if delegated:
                for uid in self.after(p.user_id):
                    ally = self.players[uid]
                    if ally is not p and ally.general in SHU and (yield from self.respond(ally, "杀", helpers=False)):
                        break
                else:
                    self.attacks -= 1
                    return
            else:
                if not spear_cost and words[0] == card.name:
                    card = yield from self.choose_card(p, card.name)
                for cost in spear_cost or [card]:
                    self.spend(p, cost)
            for victim in targets:
                if p.alive and victim.alive and self.game.room_step == 3:
                    self.say(f"{p.general} 对 {victim.general} 使用杀。")
                    yield from self.attack(p, victim, card)
        elif name == "桃":
            if p.health < p.max_health:
                card = yield from self.choose_card(p, name)
                self.spend(p, card)
                p.change_health(1)
                self.say(f"{p.general} 使用桃，当前体力 {p.health}/{p.max_health}。")
        elif name in ("闪电", "乐不思蜀"):
            target = p if name == "闪电" else target
            if not any(self.delayed_names.get(c, c.name) == name for c in target.delayed):
                if name == card.name:
                    card = yield from self.choose_card(p, name)
                self.remove_hand(p, card)
                self.delayed_names[card] = name
                target.delayed.append(card)
                self.say(f"{p.general} 对 {target.general} 使用{name}。")
        elif name not in ("闪", "无懈可击", "酒"):
            if name == card.name:
                card = yield from self.choose_card(p, name)
            self.spend(p, card)
            self.say(f"{p.general} 使用{name}。")
            if (yield from self.invoke(p, "集智")):
                self.draw(p, 1)
            if name in ("南蛮入侵", "万箭齐发", "桃园结义", "五谷丰登") or not (yield from self.canceled(name)):
                yield from self.trick(p, name, target, extra)
            if name == "决斗" and p.alive and self.game.room_step == 3:
                self.say(f"决斗结算完毕，<@{p.user_id}>（{p.general}）可继续出牌或回复「结束」。")

    def select_cards(self, player, names):
        remaining = player.hand.copy()
        chosen = []
        for name in names:
            card = next((c for c in remaining if name in (c.name, str(c))), None)
            if card is None:
                return []
            chosen.append(card)
            remaining.remove(card)
        return chosen

    def turns(self):
        while self.game.room_step == 3:
            p = self.players[self.current]
            self.say(f"<@{self.current}>（{p.general}）的回合开始。")
            self.attacks = 0
            self.given = 0
            self.used = set()
            if "观星" in p.skill:
                cards = [c for _ in range(min(5, len(self.living()))) if (c := self.take())]
                self.say("观星：" + "、".join(f"{i+1}.{c}" for i,c in enumerate(cards))
                         + "；回复「选择 顶部序号... / 底部序号...」按从上到下排列，或「过」。", p.user_id)
                while True:
                    _, words = yield [self.current]
                    if words[0] in ("过","放弃"):
                        self.deck.extend(reversed(cards))
                        break
                    if words[0] == "选择" and "/" in words:
                        split = words.index("/")
                        order = words[1:split] + words[split+1:]
                        if sorted(order) == sorted(str(i+1) for i in range(len(cards))):
                            self.deck[:0] = [cards[int(i)-1] for i in reversed(words[split+1:])]
                            self.deck.extend(cards[int(i)-1] for i in reversed(words[1:split]))
                            break
            if "洛神" in p.skill:
                while True:
                    _, words = yield from self.ask([self.current], "回复「洛神」判定，或「过」。")
                    if words[0] != "洛神":
                        break
                    result = yield from self.judge(p, keep_black=True)
                    if not result or result.red:
                        break
            skip = False
            for delayed in reversed(p.delayed.copy()):
                p.delayed.remove(delayed)
                kind = self.delayed_names.pop(delayed, delayed.name)
                canceled = yield from self.canceled(kind)
                result = None if canceled else (yield from self.judge(p))
                if kind == "闪电" and not (result and result.suit == "黑桃" and 2 <= result.rank <= 9):
                    recipient = next((self.players[i] for i in self.after(self.current)
                                      if not any(c.name == "闪电" for c in self.players[i].delayed)), p)
                    recipient.delayed.append(delayed)
                else:
                    self.discard.append(delayed)
                    if kind == "闪电":
                        yield from self.damage(p, 3)
                    else:
                        skip = not canceled and (not result or result.suit != "红桃")
                if not p.alive or self.game.room_step != 3:
                    break
            if p.alive and self.game.room_step == 3:
                count = 2 + (yield from self.invoke(p, "英姿"))
                if "突袭" in p.skill or "裸衣" in p.skill:
                    _, words = yield from self.ask([self.current], "摸牌阶段：回复「突袭 目标ID [目标ID]」「裸衣」或「过」。")
                    if words[0] == "突袭" and "突袭" in p.skill:
                        ids = list(dict.fromkeys(words[1:]))
                        if 1 <= len(ids) <= 2 and all(i in self.living() and i != self.current and self.players[i].hand for i in ids):
                            for uid in ids:
                                hand = self.players[uid].hand
                                c = self.rng.choice(hand)
                                self.remove_hand(self.players[uid], c)
                                p.hand.append(c)
                            count = 0
                    elif words[0] == "裸衣" and "裸衣" in p.skill:
                        self.used.add("裸衣")
                        count -= 1
                self.draw(p, count)
                if not skip:
                    self.say("出牌阶段：牌名 [目标ID]，或「发动 技能名」，回复「结束」进入弃牌阶段。")
                while not skip and p.alive and self.game.room_step == 3:
                    _, words = yield [self.current]
                    if words[0] in ("结束", "结束回合"):
                        break
                    yield from self.use(p, words)
            if self.game.room_step != 3:
                return
            while p.alive and len(p.hand) > p.max_health and not ("克己" in p.skill and not self.attacks):
                excess = len(p.hand) - p.max_health
                _, words = yield from self.ask([self.current], f"{p.general} 请回复「弃牌 牌名 …」，共 {excess} 张。")
                chosen = self.select_cards(p, words[1:])
                if words[0] == "弃牌" and len(chosen) == excess:
                    for card in chosen:
                        self.spend(p, card)
            if p.alive and (yield from self.invoke(p, "闭月")):
                self.draw(p, 1)
            self.say(f"{p.general} 回合结束。")
            self.current = self.after(self.current)[0]
