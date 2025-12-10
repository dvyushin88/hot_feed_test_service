import pytest
from datetime import timedelta
from django.utils import timezone
from django.core.cache import cache
from feed.models import Post, Like

@pytest.mark.django_db
class TestPostModel:
    def test_create_post(self, db):
        post = Post.objects.create(like_count=0)
        assert post.like_count == 0
        assert post.id is not None

    def test_get_hot_posts_empty(self, db):
        posts = Post.get_hot_posts()
        assert posts == []

    def test_get_hot_posts_with_recent_likes(self, db, post):
        # Create a recent like
        Like.objects.create(post=post, user_id=1, created_at=timezone.now())
        
        # Test cache miss
        posts = Post.get_hot_posts()
        assert len(posts) == 1
        assert posts[0]['id'] == post.id
        assert posts[0]['recent_likes'] == 1

        # Test cache hit
        posts_cached = Post.get_hot_posts()
        assert len(posts_cached) == 1
        assert posts_cached[0]['id'] == post.id

    def test_get_hot_posts_cache_stale_during_lock(self, db, post, mocker):
        # Mock cache.add to simulate lock
        mocker.patch('django.core.cache.cache.add', return_value=False)
        
        # Set stale cache
        cache_key = "hot_feed_0_50"
        stale_data = [{'id': post.id, 'recent_likes': 1, 'like_count': 1, 'created_at': '2023-01-01T00:00:00Z'}]
        cache.set(f'{cache_key}_stale', stale_data, timeout=300)
        
        posts = Post.get_hot_posts()
        assert posts == stale_data

    def test_get_hot_posts_pagination(self, db):
        # Create multiple posts with likes
        for i in range(5):
            p = Post.objects.create(like_count=1)
            Like.objects.create(post=p, user_id=i+1)
        
        # Test limit
        posts = Post.get_hot_posts(limit=2)
        assert len(posts) == 2
        
        # Test offset
        posts = Post.get_hot_posts(limit=2, offset=2)
        assert len(posts) == 2
        assert posts[0]['id'] == Post.objects.order_by('-id')[2].id

@pytest.mark.django_db
class TestLikeModel:
    def test_create_like(self, db, post):
        like = Like.objects.create(post=post, user_id=1)
        assert like.post == post
        assert like.user_id == 1
        assert like.id is not None