"""Store renewable login sessions in Redis, with an in-process dev/test fallback."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from functools import lru_cache

from redis import Redis
from redis.exceptions import RedisError

from .config import get_settings


class SessionStoreUnavailable(RuntimeError):
    """Raised when the configured Redis session store cannot be reached."""


class SessionStore:
    def __init__(self, redis_url: str, ttl_seconds: int) -> None:
        self._redis = (
            Redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=3,
                socket_timeout=3,
            )
            if redis_url
            else None
        )
        self._ttl_seconds = ttl_seconds
        self._lock = threading.RLock()
        self._memory_sessions: dict[str, tuple[int, float]] = {}
        self._memory_refresh_tokens: dict[str, str] = {}

    @staticmethod
    def _refresh_digest(refresh_token: str) -> str:
        return hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()

    @staticmethod
    def _session_key(session_id: str) -> str:
        return f"cet:session:{session_id}"

    @classmethod
    def _refresh_key(cls, refresh_token: str) -> str:
        return f"cet:refresh:{cls._refresh_digest(refresh_token)}"

    def create_session(self, user_id: int) -> tuple[str, str]:
        session_id = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(48)

        if self._redis is not None:
            try:
                pipeline = self._redis.pipeline(transaction=True)
                pipeline.set(self._session_key(session_id), str(user_id), ex=self._ttl_seconds)
                pipeline.set(self._refresh_key(refresh_token), session_id, ex=self._ttl_seconds)
                pipeline.execute()
            except RedisError as exc:
                raise SessionStoreUnavailable("Redis is unavailable") from exc
        else:
            expires_at = time.monotonic() + self._ttl_seconds
            with self._lock:
                self._memory_sessions[session_id] = (user_id, expires_at)
                self._memory_refresh_tokens[self._refresh_digest(refresh_token)] = session_id

        return session_id, refresh_token

    def user_id_for_session(self, session_id: str) -> int | None:
        if self._redis is not None:
            try:
                user_id = self._redis.get(self._session_key(session_id))
            except RedisError as exc:
                raise SessionStoreUnavailable("Redis is unavailable") from exc
            return int(user_id) if user_id is not None else None

        with self._lock:
            session = self._memory_sessions.get(session_id)
            if session is None:
                return None
            user_id, expires_at = session
            if expires_at <= time.monotonic():
                self._memory_sessions.pop(session_id, None)
                return None
            return user_id

    def rotate_refresh_token(self, refresh_token: str) -> tuple[int, str, str] | None:
        next_refresh_token = secrets.token_urlsafe(48)

        if self._redis is not None:
            script = """
            local session_id = redis.call('GET', KEYS[1])
            if not session_id then return nil end
            local session_key = 'cet:session:' .. session_id
            local user_id = redis.call('GET', session_key)
            if not user_id then
                redis.call('DEL', KEYS[1])
                return nil
            end
            redis.call('DEL', KEYS[1])
            redis.call('SET', KEYS[2], session_id, 'EX', ARGV[1])
            redis.call('EXPIRE', session_key, ARGV[1])
            return {user_id, session_id}
            """
            try:
                result = self._redis.eval(
                    script,
                    2,
                    self._refresh_key(refresh_token),
                    self._refresh_key(next_refresh_token),
                    self._ttl_seconds,
                )
            except RedisError as exc:
                raise SessionStoreUnavailable("Redis is unavailable") from exc
            if not result:
                return None
            return int(result[0]), result[1], next_refresh_token

        old_digest = self._refresh_digest(refresh_token)
        next_digest = self._refresh_digest(next_refresh_token)
        with self._lock:
            session_id = self._memory_refresh_tokens.pop(old_digest, None)
            if session_id is None:
                return None
            session = self._memory_sessions.get(session_id)
            if session is None or session[1] <= time.monotonic():
                self._memory_sessions.pop(session_id, None)
                return None
            user_id = session[0]
            self._memory_sessions[session_id] = (
                user_id,
                time.monotonic() + self._ttl_seconds,
            )
            self._memory_refresh_tokens[next_digest] = session_id
            return user_id, session_id, next_refresh_token

    def revoke_refresh_token(self, refresh_token: str) -> None:
        if self._redis is not None:
            script = """
            local session_id = redis.call('GET', KEYS[1])
            redis.call('DEL', KEYS[1])
            if session_id then
                redis.call('DEL', 'cet:session:' .. session_id)
            end
            return 1
            """
            try:
                self._redis.eval(script, 1, self._refresh_key(refresh_token))
            except RedisError as exc:
                raise SessionStoreUnavailable("Redis is unavailable") from exc
            return

        digest = self._refresh_digest(refresh_token)
        with self._lock:
            session_id = self._memory_refresh_tokens.pop(digest, None)
            if session_id is not None:
                self._memory_sessions.pop(session_id, None)


@lru_cache(maxsize=1)
def get_session_store() -> SessionStore:
    settings = get_settings()
    ttl_seconds = settings.refresh_token_expire_days * 24 * 60 * 60
    return SessionStore(settings.redis_url, ttl_seconds)
