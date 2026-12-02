import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Tuple

LOCAL_TIMEZONE = timezone(timedelta(hours=8))
DURATION = re.compile(r"([0-9]+)(d|h|min|s)", re.IGNORECASE)
START_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2})?")
NUMBERS = re.compile(r"[0-9]+")


def now() -> datetime:
    return datetime.now(LOCAL_TIMEZONE)


@dataclass
class DateDraft:
    topic: str
    duration: timedelta = timedelta()
    start_at: Optional[datetime] = None
    notation: str = ""
    capacity: Optional[int] = None


def parse_draft(text: str) -> DateDraft:
    topic, *parameters = (part.strip() for part in re.split(r"--", text))
    if not topic:
        raise ValueError("请输入活动主题")
    draft = DateDraft(topic)
    previous = 0
    for value in filter(None, parameters):
        duration = DURATION.fullmatch(value)
        if duration:
            position = 1
            unit = {"d": 86400, "h": 3600, "min": 60, "s": 1}[duration[2].lower()]
            seconds = int(duration[1]) * unit
            if not 0 < seconds <= 365 * 86400:
                raise ValueError("活动时长须大于 0 且不超过 365 天")
            draft.duration = timedelta(seconds=seconds)
        elif START_TIME.fullmatch(value):
            position = 2
            try:
                draft.start_at = datetime.fromisoformat(value).replace(tzinfo=LOCAL_TIMEZONE)
            except ValueError:
                raise ValueError("开始时间无效，请使用 YYYY-MM-DDTHH:MM") from None
        elif NUMBERS.fullmatch(value):
            position = 4
            draft.capacity = int(value)
            if draft.capacity < 1:
                raise ValueError("人数上限须至少为 1")
        else:
            position = 3
            draft.notation = value

        if position <= previous:
            raise ValueError("参数顺序为 --时长 --开始时间 --备注 --人数上限，每项最多填写一次")
        previous = position
    return draft


@dataclass
class Date:
    id: int
    group_id: int
    topic: str
    created_at: datetime
    start_at: Optional[datetime]
    end_at: datetime
    expires_at: datetime
    notation: str
    capacity: Optional[int]
    invitees: Tuple[int, ...]
    participants: Set[int] = field(default_factory=set)


class DateStore:
    def __init__(self):
        self._next_id = 1
        self._dates: Dict[int, Date] = {}

    def create(self, group_id: int, user_id: int, draft: DateDraft, invitees: Tuple[int, ...]) -> Date:
        created_at = now()
        if draft.start_at is not None and draft.start_at <= created_at:
            raise ValueError("开始时间须晚于现在")
        try:
            end_at = (draft.start_at or created_at) + draft.duration
            expires_at = end_at + timedelta(days=1)
        except OverflowError:
            raise ValueError("活动的结束或过期时间超出有效范围") from None
        activity = Date(
            id=self._next_id,
            group_id=group_id,
            topic=draft.topic,
            created_at=created_at,
            start_at=draft.start_at,
            end_at=end_at,
            expires_at=expires_at,
            notation=draft.notation,
            capacity=draft.capacity,
            invitees=invitees,
            participants={user_id},
        )
        self._dates[activity.id] = activity
        self._next_id += 1
        return activity

    def get(self, date_id: int) -> Optional[Date]:
        activity = self._dates.get(date_id)
        if activity is not None and activity.expires_at > now():
            return activity
        return None

    def for_group(self, group_id: int) -> List[Date]:
        current = now()
        return [
            activity for activity in self._dates.values()
            if activity.group_id == group_id and activity.expires_at > current
        ]

    def for_user(self, user_id: int) -> List[Date]:
        current = now()
        return [
            activity for activity in self._dates.values()
            if user_id in activity.participants and activity.expires_at > current
        ]

    def delete(self, date_id: int) -> bool:
        return self._dates.pop(date_id, None) is not None


dates = DateStore()
