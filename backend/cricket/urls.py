
from django.urls import path
from . import views


urlpatterns = [

    # Health API
    path(
        "health",
        views.health,
        name="health"
    ),

    # Authentication APIs
    path(
        "auth/signup",
        views.signup,
        name="signup"
    ),

    path(
        "auth/login",
        views.login,
        name="login"
    ),

    # Match APIs
    path(
        "matches",
        views.matches,
        name="matches"
    ),

    # Ball List API
    path(
        "matches/<str:match_id>/balls",
        views.ball_list,
        name="ball-list"
    ),

    # Prediction API
    path(
        "matches/<str:match_id>/predictions",
        views.create_prediction,
        name="create-prediction"
    ),

    # Leaderboard API
    path(
        "matches/<str:match_id>/leaderboard",
        views.leaderboard,
        name="leaderboard"
    ),

    # Chat API
    path(
        "matches/<str:match_id>/chat",
        views.chat,
        name="chat"
    ),

    # Ask Match API
    path(
        "matches/<str:match_id>/ask",
        views.ask_match,
        name="ask-match"
    ),

    # Admin Simulator API
    path(
        "matches/<str:match_id>/simulate",
        views.simulate_match,
        name="simulate-match"
    ),

    # WebSocket Test API
    path(
        "test-ball",
        views.test_ball,
        name="test-ball"
    ),

]
