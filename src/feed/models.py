import logging
import time
from datetime import timedelta

from django.db import models
from django.utils import timezone
from django.core.cache import cache


logger = logging.getLogger(__name__)


class Post(models.Model):
    like_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['-created_at']),
        ]

    @classmethod
    def get_hot_posts(cls, limit=50, offset=0):
        """Get hot posts with cache stampede protection"""
        
        cache_key = f"hot_feed_{offset}_{limit}"
        lock_key = f"{cache_key}_lock"
        cache_ttl = 300  # 5 minutes

        result = cache.get(cache_key)
        if result is not None:
            logger.info(f"Hot posts feed cache hit: {cache_key}")
            return result

        # Use cache add for atomic lock
        if not cache.add(lock_key, '1', timeout=30):  # 30 seconds lock
            # Another process is updating, return stale data if available
            result = cache.get(f'{cache_key}_stale')
            if result is not None:
                logger.info(f"Hot posts feed stale cache hit during lock: {cache_key}")
                return result
            
            # If no stale data, wait a bit and try again
            time.sleep(0.1)
            return cls.get_hot_posts(limit=limit, offset=offset)

        try:
            time_threshold = timezone.now() - timedelta(hours=24)
            # Query hot posts by score based on recent likes by time_threshold (last 24h)
            hot_posts = Post.objects.annotate(
                recent_likes=models.Count(
                    models.Case(
                        models.When(likes__created_at__gte=time_threshold, then=1),
                        output_field=models.IntegerField(),
                    )
                )
            ).filter(
                recent_likes__gt=0
            ).order_by(
                '-recent_likes',
                '-created_at'
            ).prefetch_related('likes')[offset:offset + limit]

            result = list(hot_posts.values('id', 'recent_likes', 'like_count', 'created_at'))
            cache.set(cache_key, result, cache_ttl)
            # Set a longer TTL for stale data
            cache.set(f'{cache_key}_stale', result, cache_ttl * 2)
            logger.info(f"Hot posts feed generated from DB and cached: {cache_key}")
            return result
        except Exception as exc:
            logger.error(f"Error generating hot posts feed: {str(exc)}")
            raise
        finally:
            # Release the lock
            cache.delete(lock_key)


class Like(models.Model):
    post = models.ForeignKey(to=Post, related_name="likes", on_delete=models.CASCADE)
    user_id = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['created_at']),
            models.Index(fields=['post', 'created_at']),
        ]
