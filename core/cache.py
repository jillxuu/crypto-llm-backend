import json
import hashlib
from typing import Any, Optional
import redis.asyncio as redis
from datetime import datetime, timedelta

from .config import settings


class RedisCache:
    def __init__(self):
        self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
    
    async def get(self, key: str) -> Optional[Any]:
        try:
            cached_data = await self.redis_client.get(key)
            if cached_data:
                return json.loads(cached_data)
            return None
        except Exception:
            return None
    
    async def set(self, key: str, value: Any, ttl: int = 3600) -> bool:
        try:
            serialized_value = json.dumps(value, default=str)
            await self.redis_client.setex(key, ttl, serialized_value)
            return True
        except Exception:
            return False
    
    async def delete(self, key: str) -> bool:
        try:
            result = await self.redis_client.delete(key)
            return result > 0
        except Exception:
            return False
    
    async def exists(self, key: str) -> bool:
        try:
            result = await self.redis_client.exists(key)
            return result > 0
        except Exception:
            return False
    
    def generate_cache_key(self, prefix: str, *args) -> str:
        key_data = f"{prefix}:{':'.join(map(str, args))}"
        return hashlib.sha256(key_data.encode()).hexdigest()[:16]
    
    async def close(self):
        await self.redis_client.aclose()


# Global cache instance
cache = RedisCache()


class CacheManager:
    @staticmethod
    async def get_chatgpt_cache(ticker: str, questions_hash: str) -> Optional[dict]:
        key = cache.generate_cache_key("chatgpt", ticker, questions_hash)
        return await cache.get(key)
    
    @staticmethod
    async def set_chatgpt_cache(ticker: str, questions_hash: str, data: dict) -> bool:
        key = cache.generate_cache_key("chatgpt", ticker, questions_hash)
        return await cache.set(key, data, settings.cache_ttl_chatgpt)
    
    @staticmethod
    async def get_perplexity_cache(question: str) -> Optional[dict]:
        key = cache.generate_cache_key("perplexity", question)
        return await cache.get(key)
    
    @staticmethod
    async def set_perplexity_cache(question: str, data: dict) -> bool:
        key = cache.generate_cache_key("perplexity", question)
        return await cache.set(key, data, settings.cache_ttl_perplexity)
    
    @staticmethod
    async def check_rate_limit(service: str, identifier: str, limit: int, window: int) -> bool:
        key = cache.generate_cache_key("rate_limit", service, identifier)
        current_count = await cache.get(key) or 0
        
        if current_count >= limit:
            return False
        
        await cache.set(key, current_count + 1, window)
        return True