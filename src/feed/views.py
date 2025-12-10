import json
import logging

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.db import connection

from .models import Post
from .tasks import post_like_task, generate_hot_feed_test_data_task


logger = logging.getLogger(__name__)

CACHE_TIMEOUT = 300  # 5 minutes


@require_http_methods(["GET"])
@never_cache
def hot_feed(request):
    try:
        limit = min(int(request.GET.get('limit', 50)), 100)  # Max 100 items
        offset = max(0, int(request.GET.get('offset', 0)))

        posts = Post.get_hot_posts(limit=limit, offset=offset)
        
        response_data = {
            "results": posts,
            "next": None,
            "previous": None,
        }
        
        # Add pagination links if needed
        if len(posts) == limit:
            response_data['next'] = f"/v1/feed/hot?limit={limit}&offset={offset + limit}"
        if offset > 0:
            prev_offset = max(0, offset - limit)
            response_data['previous'] = f"/v1/feed/hot?limit={limit}&offset={prev_offset}"
        
        return JsonResponse(response_data)
        
    except Exception as e:
        logger.error(f"Error in hot_feed: {str(e)}", exc_info=True)
        return JsonResponse(
            {"error": "Internal server error"}, 
            status=500
        )


@require_http_methods(["POST"])
@csrf_exempt
def post_like(request):
    post_id = request.POST.get("post_id")
    user_id = request.POST.get("user_id")

    if not post_id or not user_id:
        return JsonResponse(
            {"error": "post_id and user_id are required"},
            status=400
        )
    
    if not post_id.isdigit() or not user_id.isdigit():
        return JsonResponse(
            {"error": "post_id and user_id must be integers"},
            status=400
        )

    post_like_task.apply_async(args=(int(post_id), int(user_id)))
    logger.info(f"Post Like task queued: post {post_id}, user {user_id}")
    
    return JsonResponse(
        {"message": "Post Like queued"},
        status=201
    )


@require_http_methods(["GET"])
def generate_hot_feed_test_data(request):
    num_posts = request.GET.get('num_posts', 50)
    result = generate_hot_feed_test_data_task.delay(num_posts=int(num_posts))
    return JsonResponse(
        {"task_id": result.id, "message": "Hot feed test data generation started"},
        status=202
    )
