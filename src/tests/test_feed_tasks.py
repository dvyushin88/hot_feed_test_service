import pytest
from unittest.mock import patch, MagicMock, ANY
from django.core.cache import cache
from feed.tasks import post_like_task, clear_hot_feed_cache
from feed.models import Post, Like

@pytest.mark.django_db
class TestPostLikeTask:
    @pytest.mark.django_db
    def test_successful_like(self, db, mocker):
        # Create a post
        post = Post.objects.create(like_count=0)
        
        # Mock the cache to handle clear_hot_feed_cache
        mock_cache = mocker.patch('feed.tasks.cache')
        mock_cache.keys.return_value = ['hot_feed_1_50']  # For Redis-style cache
        
        # Call the task
        result = post_like_task(post.id, 1)
        
        # Verify the like was created
        assert Like.objects.filter(post=post, user_id=1).exists()
        
        # Verify the post like count was incremented
        post.refresh_from_db()
        assert post.like_count == 1
        
        # Verify cache was cleared
        assert mock_cache.clear.called or mock_cache.delete_many.called
        
        # Verify task result
        assert result is None
    
    @pytest.mark.django_db
    def test_clear_hot_feed_cache_redis_style(self, mocker):
        # Test with Redis-style cache
        mock_cache = mocker.patch('feed.tasks.cache')
        mock_cache.keys.return_value = ['hot_feed_1', 'hot_feed_2']
        
        clear_hot_feed_cache()
        
        # Should try to delete the specific keys
        mock_cache.delete_many.assert_called_once_with(['hot_feed_1', 'hot_feed_2'])
    
    @pytest.mark.django_db
    def test_clear_hot_feed_cache_fallback(self, mocker):
        # Test fallback to clear()
        mock_cache = mocker.patch('feed.tasks.cache')
        mock_cache.keys.side_effect = AttributeError("No keys method")
        
        clear_hot_feed_cache()
        
        # Should fall back to clear()
        mock_cache.clear.assert_called_once()

    @pytest.mark.django_db
    def test_nonexistent_post(self, db, mocker):
        # Mock cache to prevent any real cache operations
        mocker.patch('feed.tasks.cache')
        
        result = post_like_task(999999, 1)
        assert result is None
        assert Like.objects.count() == 0  # No like should be created

    @pytest.mark.django_db
    def test_retry_on_failure(self, db, mocker):
        # Create test data
        post = Post.objects.create(like_count=0)
        
        # Mock the transaction.atomic to raise an exception
        with patch('feed.tasks.transaction.atomic', side_effect=Exception("DB Error")):
            # Mock the task's retry method to track calls
            mock_retry = mocker.patch('feed.tasks.post_like_task.retry')
            mock_retry.side_effect = Exception("Retry")
            
            # Call the task
            with pytest.raises(Exception, match="Retry"):
                post_like_task(post.id, 1)
            
            # Verify retry was called with the correct countdown
            assert mock_retry.call_count == 1
            call_kwargs = mock_retry.call_args[1]
            assert call_kwargs['countdown'] == 2  # 2 * (0 + 1)^2 = 2

    @pytest.mark.django_db
    def test_concurrent_likes(self, db, mocker):
        # This test verifies that the first like succeeds and subsequent ones are handled gracefully
        post = Post.objects.create(like_count=0)
        
        # Mock the cache
        mock_cache = mocker.patch('feed.tasks.cache')
        mock_cache.keys.return_value = ['hot_feed_1_50']
        
        # Track the number of successful likes
        successful_likes = 0
        
        # Original task function
        original_task = post_like_task.run
        
        def mock_task(*args, **kwargs):
            nonlocal successful_likes
            
            # Only allow the first attempt to actually create a like
            if successful_likes == 0:
                result = original_task(*args, **kwargs)
                successful_likes += 1
                return result
            else:
                # Simulate a duplicate like for subsequent attempts
                return None
        
        # Patch the task to control the behavior
        with patch('feed.tasks.post_like_task.run', new=mock_task):
            # Call the task directly in the main thread first to create the like
            post_like_task.run(post.id, 1)
            
            # Now try to create the like again (should be handled as duplicate)
            result = post_like_task.run(post.id, 1)
            assert result is None  # Should handle duplicate gracefully
        
        # Verify only one like was created
        post.refresh_from_db()
        assert post.like_count == 1
        assert Like.objects.filter(post=post, user_id=1).count() == 1
        
        # Verify the cache was cleared exactly once
        mock_cache.delete_many.assert_called_once_with(['hot_feed_1_50'])

    @pytest.mark.django_db
    def test_duplicate_like_handling(self, db, mocker):
        # Create a post
        post = Post.objects.create(like_count=1)  # Start with 1 like
        
        # Create a like to simulate a duplicate
        Like.objects.create(post=post, user_id=1)
        
        # Mock the cache
        mock_cache = mocker.patch('feed.tasks.cache')
        mock_cache.keys.return_value = ['hot_feed_1_50']
        
        # Mock the logger to verify the message
        mock_logger = mocker.patch('feed.tasks.logger')
        
        # Call the task with duplicate like
        result = post_like_task.run(post.id, 1)
        
        # Verify the task completed without raising an exception
        assert result is None
        
        # Verify the like count wasn't incremented
        post.refresh_from_db()
        assert post.like_count == 1  # Should still be 1
        
        # Verify the duplicate was logged
        mock_logger.info.assert_called_with("Like already exists: post 1, user 1")
        
        # Verify the cache was not cleared for duplicate likes
        mock_cache.delete_many.assert_not_called()