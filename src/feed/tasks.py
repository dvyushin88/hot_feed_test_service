import logging
import random
from datetime import datetime, timedelta
from celery import shared_task
from celery.exceptions import Retry
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from feed.models import Post, Like


logger = logging.getLogger(__name__)


def clear_hot_feed_cache():
    """Helper function to clear hot feed cache in a backend-agnostic way"""
    # Try Redis-style keys() first
    if hasattr(cache, 'keys') and callable(cache.keys):
        try:
            cache.delete_many(cache.keys("hot_feed_*"))
            logger.info("Cleared hot feed cache using keys()")
            return
        except Exception as e:
            logger.warning(f"Error clearing cache with keys(): {e}")
    
    # Fallback: Clear the entire cache if we can't use keys()
    try:
        cache.clear()
        logger.info("Cleared entire cache (fallback)")
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")


@shared_task(bind=True, max_retries=3)
def post_like_task(self, post_id, user_id):
    import time
    time.sleep(0.1)  # Small delay to increase chance of concurrent access (for simulation/testing)
    try:
        post = Post.objects.get(pk=post_id)
    except Post.DoesNotExist:
        logger.error(f"Error creating like and post count update {post_id}: Post not exist")
        return
    if Like.objects.filter(post=post, user_id=user_id).exists():
        logger.info(f"Like already exists: post {post_id}, user {user_id}")
        return
    try:
        with transaction.atomic():
            like = Like(user_id=user_id, post_id=post_id).save()
            # Increment like count
            Post.objects.filter(pk=post_id).select_for_update().update(
                like_count=F("like_count") + 1
            )
        logger.info(f"Like created and post like_count updated: post {post_id}, user {user_id}")
        # Invalidate all hot feed cache entries
        clear_hot_feed_cache()
    except Exception as exc:
        logger.error(f"Error creating like and post count update {post_id}: {str(exc)}")
        # Exponential backoff: 2s, 8s, 18s
        countdown = 2 * (self.request.retries + 1) ** 2
        raise self.retry(exc=exc, countdown=countdown)


@shared_task
def generate_hot_feed_test_data_task(num_posts=50):
    """Generate test data for Posts and Likes."""
    likes_cnt = 0
    print(f"Creating hot feed test data -> Posts: {num_posts} ...")
    for i in range(1, num_posts):
        post = Post.objects.create(like_count=0)
        num_likes = random.randint(0, 100)
        print(f" Post {post.id}: Creating {num_likes} likes ...")
        user_user_ids = set()
        likes_to_create = []
        for _ in range(num_likes):
            user_id = random.randint(1, 100000)
            if user_id in user_user_ids:
                print(f"Skipping duplicate like from user {user_id}, post {post.id}")
                continue
            likes_to_create.append(Like(post=post, user_id=user_id))
            user_user_ids.add(user_id)
        Like.objects.bulk_create(likes_to_create)
        post.like_count=num_likes
        post.save()
        likes_cnt += num_likes
    return f"Generated hot feed test data -> Posts: {num_posts}, Likes: {likes_cnt}"
