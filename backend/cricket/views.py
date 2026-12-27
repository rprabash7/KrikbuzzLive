
from django.contrib.auth import get_user_model, authenticate
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import Http404
from django.utils import timezone

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from rest_framework_simplejwt.tokens import RefreshToken

from .models import Match, Ball, Prediction, ChatMessage
from .serializers import (
    MatchSerializer,
    BallSerializer,
    PredictionSerializer,
    ChatMessageSerializer,
)

User = get_user_model()


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def get_match_or_404(match_id):
    try:
        return Match.objects.get(pk=match_id)
    except Match.DoesNotExist:
        raise Http404("Match not found")


def get_current_cycle(match):
    last_ball = Ball.objects.filter(
        match=match
    ).order_by("-seq").first()

    return last_ball.cycle if last_ball else 1


def get_current_innings(match, cycle):
    last_ball = Ball.objects.filter(
        match=match,
        cycle=cycle
    ).order_by("-seq").first()

    return last_ball.innings if last_ball else 1


def get_bucket(runs):
    if runs <= 5:
        return "0-5"
    elif runs <= 10:
        return "6-10"
    return "11+"


def bucket_distance(first, second):
    buckets = ["0-5", "6-10", "11+"]
    return abs(buckets.index(first) - buckets.index(second))


def score_completed_predictions(match):

    predictions = Prediction.objects.filter(
        match=match,
        actual_bucket=""
    )

    for prediction in predictions:

        balls = Ball.objects.filter(
            match=match,
            cycle=prediction.cycle,
            innings=prediction.innings,
            over=prediction.over
        )

        legal_balls = balls.filter(
            legal_delivery=True
        ).count()

        innings_finished = (
            Ball.objects.filter(
                match=match,
                cycle__gt=prediction.cycle
            ).exists()
            or
            Ball.objects.filter(
                match=match,
                cycle=prediction.cycle,
                innings__gt=prediction.innings
            ).exists()
        )

        if legal_balls < 6 and not innings_finished:
            continue

        actual_runs = balls.aggregate(
            total=Sum("total_runs")
        )["total"] or 0

        actual_bucket = get_bucket(actual_runs)

        distance = bucket_distance(
            prediction.bucket,
            actual_bucket
        )

        if distance == 0:
            points = 10
        elif distance == 1:
            points = 3
        else:
            points = 0

        Prediction.objects.filter(
            pk=prediction.pk,
            actual_bucket=""
        ).update(
            actual_bucket=actual_bucket,
            points=points
        )


# ==========================================
# HEALTH API
# ==========================================

@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):

    return Response({
        "status": "ok"
    })


# ==========================================
# SIGNUP API
# ==========================================

@api_view(["POST"])
@permission_classes([AllowAny])
def signup(request):

    name = request.data.get("name", "").strip()
    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")

    if not name or not email or not password:
        return Response(
            {"error": "All fields are required"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if "@" not in email or "." not in email:
        return Response(
            {"error": "Enter a valid email address"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if len(password) < 8:
        return Response(
            {"error": "Password must contain at least 8 characters"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if User.objects.filter(username__iexact=email).exists():
        return Response(
            {"error": "Email already registered"},
            status=status.HTTP_400_BAD_REQUEST
        )

    user = User.objects.create_user(
        username=email,
        email=email,
        password=password,
        first_name=name
    )

    refresh = RefreshToken.for_user(user)

    return Response(
        {
            "token": str(refresh.access_token),
            "user": {
                "id": user.id,
                "name": user.first_name,
                "email": user.email,
                "role": "admin" if user.is_staff else "fan"
            }
        },
        status=status.HTTP_201_CREATED
    )


# ==========================================
# LOGIN API
# ==========================================

@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):

    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")

    if not email or not password:
        return Response(
            {"error": "Email and password are required"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Find the user using email address.
    try:
        user_record = User.objects.get(
            email__iexact=email
        )
    except User.DoesNotExist:
        return Response(
            {"error": "Invalid email or password"},
            status=status.HTTP_401_UNAUTHORIZED
        )

    # Authenticate using the actual Django username.
    user = authenticate(
        request,
        username=user_record.username,
        password=password
    )

    if user is None:
        return Response(
            {"error": "Invalid email or password"},
            status=status.HTTP_401_UNAUTHORIZED
        )

    refresh = RefreshToken.for_user(user)

    return Response(
        {
            "token": str(refresh.access_token),
            "user": {
                "id": user.id,
                "name": user.first_name or user.username,
                "email": user.email,
                "role": "admin" if user.is_staff else "fan"
            }
        },
        status=status.HTTP_200_OK
    )


# ==========================================
# MATCHES API
# ==========================================

@api_view(["GET"])
@permission_classes([AllowAny])
def matches(request):

    match_list = Match.objects.all()

    serializer = MatchSerializer(
        match_list,
        many=True
    )

    return Response(serializer.data)


# ==========================================
# BALL LIST API
# ==========================================

@api_view(["GET"])
@permission_classes([AllowAny])
def ball_list(request, match_id):

    match = get_match_or_404(match_id)

    since = request.query_params.get("since", "0")

    try:
        since = int(since)

        if since < 0:
            raise ValueError

    except (TypeError, ValueError):
        return Response(
            {"error": "Invalid sequence number"},
            status=status.HTTP_400_BAD_REQUEST
        )

    balls = Ball.objects.filter(
        match=match,
        seq__gt=since
    ).order_by("seq")

    serializer = BallSerializer(
        balls,
        many=True
    )

    return Response({
        "balls": serializer.data
    })


# ==========================================
# CREATE PREDICTION API
# ==========================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_prediction(request, match_id):

    match = get_match_or_404(match_id)

    innings = request.data.get("innings")
    over = request.data.get("over")
    bucket = request.data.get("bucket")

    if innings is None or over is None or bucket is None:
        return Response(
            {"error": "innings, over and bucket are required"},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        innings = int(innings)
        over = int(over)
    except (TypeError, ValueError):
        return Response(
            {"error": "Invalid innings or over"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if innings < 1 or over < 0:
        return Response(
            {"error": "Invalid innings or over"},
            status=status.HTTP_400_BAD_REQUEST
        )

    valid_buckets = ["0-5", "6-10", "11+"]

    if bucket not in valid_buckets:
        return Response(
            {"error": "Bucket must be 0-5, 6-10 or 11+"},
            status=status.HTTP_400_BAD_REQUEST
        )

    cycle = get_current_cycle(match)

    current_innings = get_current_innings(
        match,
        cycle
    )

    if innings != current_innings:
        return Response(
            {"error": "Prediction is for the current innings only"},
            status=status.HTTP_400_BAD_REQUEST
        )

    latest_ball = Ball.objects.filter(
        match=match,
        cycle=cycle,
        innings=innings
    ).order_by("-seq").first()

    expected_over = (
        latest_ball.over + 1
        if latest_ball else 0
    )

    if over != expected_over:
        return Response(
            {
                "error": (
                    "Prediction is allowed only before "
                    "the next over starts"
                )
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        with transaction.atomic():

            prediction = Prediction.objects.create(
                match=match,
                user=request.user,
                cycle=cycle,
                innings=innings,
                over=over,
                bucket=bucket
            )

    except IntegrityError:
        return Response(
            {"error": "You have already predicted for this over"},
            status=status.HTTP_409_CONFLICT
        )

    serializer = PredictionSerializer(prediction)

    return Response(
        {
            "message": "Prediction submitted successfully",
            "prediction": serializer.data
        },
        status=status.HTTP_201_CREATED
    )


# ==========================================
# LEADERBOARD API
# ==========================================

@api_view(["GET"])
@permission_classes([AllowAny])
def leaderboard(request, match_id):

    match = get_match_or_404(match_id)

    score_completed_predictions(match)

    predictions = Prediction.objects.filter(
        match=match
    ).values(
        "user_id",
        "user__first_name",
        "user__username"
    ).annotate(
        total_points=Sum("points")
    ).order_by(
        "-total_points",
        "user_id"
    )

    results = []

    for index, item in enumerate(predictions, start=1):

        results.append({
            "rank": index,
            "user_id": item["user_id"],
            "name": (
                item["user__first_name"]
                or item["user__username"]
            ),
            "points": item["total_points"] or 0
        })

    return Response({
        "match_id": match_id,
        "leaderboard": results
    })


# ==========================================
# CHAT API
# ==========================================

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def chat(request, match_id):

    match = get_match_or_404(match_id)

    if request.method == "GET":

        messages = ChatMessage.objects.filter(
            match=match
        ).select_related("user").order_by("-created_at")[:50]

        messages = list(reversed(messages))

        serializer = ChatMessageSerializer(
            messages,
            many=True
        )

        return Response({
            "messages": serializer.data
        })

    text = request.data.get("text", "").strip()

    if not text:
        return Response(
            {"error": "Message cannot be empty"},
            status=status.HTTP_400_BAD_REQUEST
        )

    if len(text) > 500:
        return Response(
            {"error": "Message cannot exceed 500 characters"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Basic moderation placeholder.
    blocked_words = [
        "threaten",
        "kill yourself"
    ]

    normalized_text = text.lower()

    if any(word in normalized_text for word in blocked_words):
        return Response(
            {"error": "Message blocked by moderation"},
            status=422
        )

    # Five messages per user in a rolling 10-second window.
    cache_key = f"chat_rate_{request.user.pk}_{match_id}"

    timestamps = cache.get(cache_key, [])

    now = timezone.now().timestamp()

    timestamps = [
        timestamp
        for timestamp in timestamps
        if now - timestamp < 10
    ]

    if len(timestamps) >= 5:
        return Response(
            {"error": "Rate limit exceeded. Try again shortly."},
            status=status.HTTP_429_TOO_MANY_REQUESTS
        )

    timestamps.append(now)

    cache.set(
        cache_key,
        timestamps,
        timeout=10
    )

    message = ChatMessage.objects.create(
        match=match,
        user=request.user,
        text=text
    )

    serializer = ChatMessageSerializer(message)

    channel_layer = get_channel_layer()

    if channel_layer is not None:

        async_to_sync(channel_layer.group_send)(
            f"match_{match_id}",
            {
                "type": "chat.message",
                "data": serializer.data
            }
        )

    return Response(
        {
            "message": "Chat message sent",
            "chat": serializer.data
        },
        status=status.HTTP_201_CREATED
    )


# ==========================================
# ASK THE MATCH API
# ==========================================

@api_view(["POST"])
@permission_classes([AllowAny])
def ask_match(request, match_id):

    match = get_match_or_404(match_id)

    question = request.data.get(
        "question",
        ""
    ).strip().lower()

    if not question:
        return Response(
            {"error": "Question is required"},
            status=status.HTTP_400_BAD_REQUEST
        )

    balls = Ball.objects.filter(
        match=match
    )

    if not balls.exists():
        return Response({
            "answer": "There is no ball data available yet."
        })

    if "top scorer" in question or "most runs" in question:

        scorer = balls.values(
            "batter"
        ).annotate(
            total_runs=Sum("runs")
        ).order_by(
            "-total_runs"
        ).first()

        if scorer:
            answer = (
                f"{scorer['batter']} is the top scorer "
                f"with {scorer['total_runs']} runs "
                f"in the stored match data."
            )
        else:
            answer = "Top scorer information is unavailable."

    elif "total score" in question or "current score" in question:

        latest_ball = balls.order_by("-seq").first()

        answer = (
            f"The latest stored score is "
            f"{latest_ball.total_runs} runs on that delivery. "
            f"The match scoreboard currently shows "
            f"{match.runs}/{match.wickets}."
        )

    elif "top bowler" in question or "most wickets" in question:

        bowler = balls.filter(
            wicket=True
        ).values(
            "bowler"
        ).annotate(
            total_wickets=Sum("wicket")
        ).order_by(
            "-total_wickets"
        ).first()

        if bowler:
            answer = (
                f"{bowler['bowler']} has taken "
                f"{bowler['total_wickets']} wickets "
                f"in the stored match data."
            )
        else:
            answer = "No wicket data is available yet."

    else:
        answer = (
            "I cannot answer that from the stored match data. "
            "Please ask about the top scorer, top bowler or score."
        )

    return Response({
        "answer": answer
    })


# ==========================================
# ADMIN SIMULATOR API
# ==========================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def simulate_match(request, match_id):

    if not request.user.is_staff:
        return Response(
            {"error": "Admin access required"},
            status=status.HTTP_403_FORBIDDEN
        )

    get_match_or_404(match_id)

    return Response(
        {
            "status": "accepted",
            "message": (
                "Use 'python manage.py simulate_match' "
                "to run the background simulator."
            )
        },
        status=status.HTTP_202_ACCEPTED
    )


# ==========================================
# TEST REAL-TIME BALL BROADCAST
# ==========================================

@api_view(["GET"])
@permission_classes([AllowAny])
def test_ball(request):

    channel_layer = get_channel_layer()

    if channel_layer is None:
        return Response(
            {"error": "Channel layer is not configured"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )

    ball_data = {
        "type": "ball",
        "seq": 1,
        "runs": 4,
        "wickets": 0,
        "commentary": "FOUR! Beautiful shot!"
    }

    async_to_sync(channel_layer.group_send)(
        "match_demo",
        {
            "type": "ball.update",
            "data": ball_data
        }
    )

    return Response({
        "status": "success",
        "message": "Test ball broadcasted",
        "ball": ball_data
    })
