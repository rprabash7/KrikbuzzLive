
from django.urls import path
from . import consumers

websocket_urlpatterns = [
    path(
        "ws",
        consumers.MatchConsumer.as_asgi()
    ),
    path(
        "ws/<str:match_id>",
        consumers.MatchConsumer.as_asgi()
    ),
]
