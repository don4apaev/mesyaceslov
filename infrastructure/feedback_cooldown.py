from datetime import datetime, timezone


class FeedbackCooldown:
    MAX_SIZE = 1000
    TTL = 300

    def __init__(self, cooldown_sec: int = TTL):
        self._cooldown = cooldown_sec
        self._last_seen: dict[int, datetime] = {}

    def check_and_update(self, user_id: int) -> tuple[bool, int]:
        now = datetime.now(timezone.utc)
        last_seen = self._last_seen.get(user_id)
        if last_seen is not None:
            elapsed = (now - last_seen).total_seconds()
            if elapsed < self._cooldown:
                return False, int(self._cooldown - elapsed)
        self._last_seen[user_id] = now
        self._maybe_cleanup(now)
        return True, 0

    def _maybe_cleanup(self, now: datetime) -> None:
        if len(self._last_seen) < self.MAX_SIZE:
            return
        expired = [
            uid for uid, ts in self._last_seen.items()
            if (now - ts).total_seconds() > self.TTL
        ]
        for uid in expired:
            self._last_seen.pop(uid, None)
