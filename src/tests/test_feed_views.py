import json
import pytest
from django.test import RequestFactory
from feed.views import hot_feed, post_like
from feed.models import Post, Like

@pytest.mark.django_db
class TestHotFeedView:
    def test_get_hot_feed_empty(self, db, rf):
        request = rf.get('/v1/feed/hot/')
        response = hot_feed(request)
        
        assert response.status_code == 200
        data = json.loads(response.content)
        assert data['results'] == []
        assert data['next'] is None
        assert data['previous'] is None

    def test_get_hot_feed_with_posts(self, db, rf, post):
        Like.objects.create(post=post, user_id=1)
        
        request = rf.get('/v1/feed/hot/')
        response = hot_feed(request)
        
        data = json.loads(response.content)
        assert len(data['results']) == 1
        assert data['results'][0]['id'] == post.id

    def test_pagination(self, db, rf):
        # Create multiple posts
        for i in range(3):
            post = Post.objects.create(like_count=1)
            Like.objects.create(post=post, user_id=i+1)
        
        # Test limit
        request = rf.get('/v1/feed/hot/', {'limit': 2})
        response = hot_feed(request)
        data = json.loads(response.content)
        assert len(data['results']) == 2
        assert data['next'] == '/v1/feed/hot?limit=2&offset=2'
        assert data['previous'] is None
        
        # Test offset
        request = rf.get('/v1/feed/hot/', {'limit': 2, 'offset': 2})
        response = hot_feed(request)
        data = json.loads(response.content)
        assert len(data['results']) == 1
        assert data['next'] is None
        assert data['previous'] == '/v1/feed/hot?limit=2&offset=0'

@pytest.mark.django_db
class TestPostLikeView:
    def test_post_like(self, db, rf, mocker):
        post = Post.objects.create(like_count=0)
        mock_task = mocker.patch('feed.views.post_like_task.apply_async')
        
        data = {'post_id': post.id, 'user_id': 1}
        request = rf.post('/v1/feed/like/', data)
        
        response = post_like(request)
        
        assert response.status_code == 201
        data = json.loads(response.content)
        assert data['message'] == "Post Like queued"
        mock_task.assert_called_once_with(args=(post.id, 1))

    def test_post_like_missing_parameters(self, db, rf):
        request = rf.post('/v1/feed/like/', {'user_id': 1})
        response = post_like(request)
        assert response.status_code == 400

        request = rf.post('/v1/feed/like/', {'post_id': 1})
        response = post_like(request)
        assert response.status_code == 400