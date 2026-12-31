"""Optional cache. Uses Redis only if REDIS_URL is set and the `redis`
package is installed; otherwise an in-memory dict. The app is fully
functional without Redis -- this is a latency optimisation, not a
dependency. (Honest status: Redis path is not exercised locally.)"""
import os


class Cache:
    def __init__(self):
        self.backend = "in_memory"
        self._store = {}
        self._redis = None
        url = os.environ.get("REDIS_URL")
        if url:
            try:
                import redis  # optional dependency, not in requirements
                self._redis = redis.Redis.from_url(url, socket_timeout=1)
                self._redis.ping()
                self.backend = "redis"
            except Exception:
                self._redis = None
                self.backend = "in_memory_fallback"

    def get(self, key):
        if self._redis:
            value = self._redis.get(key)
            return value.decode() if value else None
        return self._store.get(key)

    def set(self, key, value):
        if self._redis:
            self._redis.set(key, value)
        else:
            self._store[key] = value
