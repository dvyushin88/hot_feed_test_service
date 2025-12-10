import pytest
from unittest.mock import patch
from fakeredis import FakeRedis, FakeStrictRedis
from django.core.cache import cache, caches
from django.db import connections
# from django.test import override_settings
from celery.contrib.testing.worker import start_worker
from config.celery import app as celery_app
import redis
from redis.connection import ConnectionPool


@pytest.fixture(scope='session', autouse=True)
def mock_redis():
    """Patch Redis connection to use FakeRedis for all tests"""
    fake_redis = FakeRedis()
    fake_strict_redis = FakeStrictRedis()
    
    # Patch the Redis client
    with patch('redis.Redis', return_value=fake_redis), \
         patch('redis.StrictRedis', return_value=fake_strict_redis), \
         patch('django_redis.get_redis_connection', return_value=fake_strict_redis), \
         patch('django_redis.client.DefaultClient.get_client', return_value=fake_strict_redis):
        
        # Also patch any direct Redis connection pools
        with patch('redis.ConnectionPool', ConnectionPool):
            # Clear fake Redis before each test
            fake_redis.flushall()
            yield fake_redis
            fake_redis.flushall()

# This fixture will handle database connections properly
@pytest.fixture(autouse=True)
def db_setup_teardown(mock_redis, django_db_setup, django_db_blocker):
    """Setup and teardown for database tests"""
    # Setup: Ensure the database is ready
    with django_db_blocker.unblock():
        # Any setup code here
        pass
    
    yield  # This is where the test runs
    
    # Teardown: Clean up after each test
    with django_db_blocker.unblock():
        # Clear cache between tests
        cache.clear()
        mock_redis.flushall()
        
        # Close all database connections
        for conn in connections.all():
            conn.close()

@pytest.fixture(autouse=True)
def setup_redis(mock_redis):
    """Setup Redis for each test"""
    yield
    # Clear cache between tests
    cache.clear()
    mock_redis.flushall()

@pytest.fixture(autouse=True)
def setup_celery(celery_app, celery_worker):
    """Setup Celery for testing"""
    yield

@pytest.fixture(scope='session')
def celery_config():
    """Celery configuration for tests"""
    return {
        'broker_url': 'memory://',
        'result_backend': 'cache+memory://',
        'task_always_eager': False,
    }

@pytest.fixture
def celery_worker_parameters():
    """Celery worker configuration for testing"""
    return {
        'queues': ['celery'],
        'perform_ping_check': False,
    }

@pytest.fixture
def post(db):
    """Create a test post"""
    from feed.models import Post
    return Post.objects.create(like_count=0)

@pytest.fixture
def like(post):
    """Create a test like for a post"""
    from feed.models import Like
    return Like.objects.create(post=post, user_id=1)