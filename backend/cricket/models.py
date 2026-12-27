
from django.db import models
from django.conf import settings


# ==========================================
# MATCH MODEL
# ==========================================

class Match(models.Model):

    id = models.CharField(
        primary_key=True,
        max_length=50
    )

    team_a = models.CharField(max_length=100)

    team_b = models.CharField(max_length=100)

    format = models.CharField(max_length=50)

    status = models.CharField(
        max_length=20,
        default="LIVE"
    )

    runs = models.IntegerField(default=0)

    wickets = models.IntegerField(default=0)

    overs = models.FloatField(default=0.0)

    def __str__(self):
        return f"{self.team_a} vs {self.team_b}"


# ==========================================
# BALL MODEL
# ==========================================

class Ball(models.Model):

    match = models.ForeignKey(
        Match,
        on_delete=models.CASCADE,
        related_name="balls"
    )

    cycle = models.PositiveIntegerField(
        default=1,
        db_index=True
    )

    seq = models.PositiveIntegerField()

    innings = models.PositiveIntegerField(default=1)

    over = models.PositiveIntegerField()

    ball_number = models.PositiveIntegerField()

    batter = models.CharField(max_length=100)

    bowler = models.CharField(max_length=100)

    runs = models.PositiveIntegerField(default=0)

    extras = models.PositiveIntegerField(default=0)

    total_runs = models.PositiveIntegerField(default=0)

    wicket = models.BooleanField(default=False)

    legal_delivery = models.BooleanField(default=True)

    commentary = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        ordering = ["seq"]

        constraints = [
            models.UniqueConstraint(
                fields=["match", "seq"],
                name="unique_match_ball_seq"
            )
        ]

    def __str__(self):

        return (
            f"{self.match_id} - "
            f"Cycle {self.cycle} - "
            f"Innings {self.innings} - "
            f"Ball {self.seq}"
        )


# ==========================================
# PREDICTION MODEL
# ==========================================

class Prediction(models.Model):

    BUCKET_CHOICES = [
        ("0-5", "0-5 Runs"),
        ("6-10", "6-10 Runs"),
        ("11+", "11+ Runs"),
    ]

    match = models.ForeignKey(
        Match,
        on_delete=models.CASCADE,
        related_name="predictions"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cricket_predictions"
    )

    cycle = models.PositiveIntegerField(default=1)

    innings = models.PositiveIntegerField()

    over = models.PositiveIntegerField()

    bucket = models.CharField(
        max_length=10,
        choices=BUCKET_CHOICES
    )

    points = models.PositiveIntegerField(default=0)

    actual_bucket = models.CharField(
        max_length=10,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "match",
                    "user",
                    "cycle",
                    "innings",
                    "over"
                ],
                name="unique_user_match_cycle_over_prediction"
            )
        ]

    def __str__(self):

        return (
            f"{self.user} - {self.match_id} - "
            f"Cycle {self.cycle} - "
            f"Innings {self.innings} - "
            f"Over {self.over}"
        )


# ==========================================
# CHAT MESSAGE MODEL
# ==========================================

class ChatMessage(models.Model):

    match = models.ForeignKey(
        Match,
        on_delete=models.CASCADE,
        related_name="chat_messages"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cricket_messages"
    )

    text = models.TextField(max_length=500)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        ordering = ["created_at"]

    def __str__(self):

        return f"{self.user} - {self.match_id}"
