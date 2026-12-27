
from django.contrib import admin
from .models import Match, Ball, Prediction, ChatMessage


# ==========================================
# MATCH ADMIN
# ==========================================

@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "team_a",
        "team_b",
        "format",
        "status",
        "runs",
        "wickets",
        "overs",
    )

    search_fields = (
        "id",
        "team_a",
        "team_b",
    )

    list_filter = (
        "status",
        "format",
    )


# ==========================================
# BALL ADMIN
# ==========================================

@admin.register(Ball)
class BallAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "match",
        "cycle",
        "seq",
        "innings",
        "over",
        "ball_number",
        "batter",
        "bowler",
        "total_runs",
        "wicket",
    )

    search_fields = (
        "batter",
        "bowler",
        "match__id",
        "commentary",
    )

    list_filter = (
        "match",
        "cycle",
        "innings",
        "wicket",
        "legal_delivery",
    )

    readonly_fields = (
        "created_at",
    )


# ==========================================
# PREDICTION ADMIN
# ==========================================

@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "match",
        "user",
        "cycle",
        "innings",
        "over",
        "bucket",
        "actual_bucket",
        "points",
        "created_at",
    )

    search_fields = (
        "user__username",
        "user__first_name",
        "match__id",
    )

    list_filter = (
        "match",
        "cycle",
        "innings",
        "bucket",
        "actual_bucket",
    )

    readonly_fields = (
        "points",
        "actual_bucket",
        "created_at",
    )


# ==========================================
# CHAT MESSAGE ADMIN
# ==========================================

@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "match",
        "user",
        "text",
        "created_at",
    )

    search_fields = (
        "text",
        "user__username",
        "match__id",
    )

    list_filter = (
        "match",
        "created_at",
    )

    readonly_fields = (
        "created_at",
    )
