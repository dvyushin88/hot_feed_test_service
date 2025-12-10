from django.conf.urls import url
from django.contrib import admin
from feed import views

urlpatterns = [
    # url(r"^admin/", admin.site.urls),
    url(r"^v1/feed/hot$", views.hot_feed, name="hot-feed"),
    url(r"^v1/post/like$", views.post_like, name="post-like"),
    url(r"^v1/feed/generate_test_data$", views.generate_hot_feed_test_data, name="generate-hot-feed-test-data"),
]
