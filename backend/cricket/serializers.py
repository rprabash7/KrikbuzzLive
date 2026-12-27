
from rest_framework import serializers

from .models import (
    Match,
    Ball,
    Prediction,
    ChatMessage
)


class MatchSerializer(serializers.ModelSerializer):

    class Meta:
        model = Match
        fields = "__all__"


class BallSerializer(serializers.ModelSerializer):

    class Meta:
        model = Ball
        fields = "__all__"


class PredictionSerializer(serializers.ModelSerializer):

    user_name = serializers.CharField(
        source="user.first_name",
        read_only=True
    )

    class Meta:
        model = Prediction
        fields = "__all__"
        read_only_fields = [
            "user",
            "points",
            "actual_bucket",
            "created_at"
        ]


class ChatMessageSerializer(serializers.ModelSerializer):

    user_name = serializers.CharField(
        source="user.first_name",
        read_only=True
    )

    class Meta:
        model = ChatMessage
        fields = "__all__"
        read_only_fields = [
            "user",
            "created_at"
        ]
