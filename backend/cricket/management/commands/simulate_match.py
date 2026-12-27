
import time
import random
import threading

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from django.core.management.base import BaseCommand
from django.db import transaction, close_old_connections

from cricket.models import Match, Ball
from cricket.ai_service import generate_ball_commentary


BALL_INTERVAL = 3
MAX_OVERS = 20
MAX_WICKETS = 10

# Avoid starting too many simultaneous AI requests.
AI_SEMAPHORE = threading.Semaphore(2)


def generate_commentary_background(ball_id, channel_layer, match_id):
    """Generate AI commentary without blocking live ball delivery."""

    if not AI_SEMAPHORE.acquire(blocking=False):
        print(f"AI queue busy. Ball {ball_id} commentary skipped.")
        return

    close_old_connections()

    try:
        ball = Ball.objects.get(id=ball_id)

        commentary = generate_ball_commentary(ball)

        if not commentary:
            return

        Ball.objects.filter(id=ball_id).update(
            commentary=commentary
        )

        event_data = {
            "type": "commentary",
            "seq": ball.seq,
            "commentary": commentary,
        }

        async_to_sync(channel_layer.group_send)(
            f"match_{match_id}",
            {
                "type": "commentary.update",
                "data": event_data,
            }
        )

        print(f"AI COMMENTARY [{ball.seq}]: {commentary}")

    except Exception as error:
        print(f"AI Commentary Error: {error}")

    finally:
        close_old_connections()
        AI_SEMAPHORE.release()


class Command(BaseCommand):

    help = "Run an always-live T20 cricket simulator"

    def handle(self, *args, **kwargs):

        match_id = "demo"
        channel_layer = get_channel_layer()

        if channel_layer is None:
            self.stdout.write(
                self.style.ERROR("Channel layer is not configured!")
            )
            return

        self.stdout.write(
            self.style.SUCCESS("Krikbuzz Live T20 Simulator Started!")
        )

        while True:

            try:
                ball_data = None
                ball_id = None

                with transaction.atomic():

                    match = Match.objects.select_for_update().get(
                        id=match_id
                    )

                    if match.status != "LIVE":
                        self.stdout.write("Match is not LIVE.")
                        break

                    last_ball = Ball.objects.filter(
                        match=match
                    ).order_by("-seq").first()

                    seq = last_ball.seq + 1 if last_ball else 1

                    if last_ball:
                        cycle = last_ball.cycle
                        innings = last_ball.innings
                    else:
                        cycle = 1
                        innings = 1

                    current_balls = Ball.objects.filter(
                        match=match,
                        cycle=cycle,
                        innings=innings,
                        legal_delivery=True
                    )

                    completed_balls = current_balls.count()

                    wickets = current_balls.filter(
                        wicket=True
                    ).count()

                    innings_runs = sum(
                        current_balls.values_list(
                            "total_runs",
                            flat=True
                        )
                    )

                    innings_complete = (
                        completed_balls >= MAX_OVERS * 6
                        or wickets >= MAX_WICKETS
                    )

                    if innings_complete:

                        if innings == 1:
                            innings = 2

                            self.stdout.write(
                                self.style.WARNING(
                                    f"Cycle {cycle}: Starting innings 2."
                                )
                            )

                        else:
                            cycle += 1
                            innings = 1

                            self.stdout.write(
                                self.style.WARNING(
                                    f"Match completed. Starting cycle {cycle}."
                                )
                            )

                        completed_balls = 0
                        wickets = 0
                        innings_runs = 0

                    over = completed_balls // 6
                    ball_number = (completed_balls % 6) + 1

                    runs = random.choice([
                        0, 0, 1, 1, 2, 3, 4, 4, 6
                    ])

                    wicket = (
                        wickets < MAX_WICKETS
                        and random.random() < 0.04
                    )

                    if wicket:
                        runs = 0

                    batter = random.choice([
                        "Virat Kohli",
                        "Rohit Sharma",
                        "Shubman Gill",
                        "KL Rahul",
                        "Suryakumar Yadav"
                    ])

                    bowler = random.choice([
                        "Pat Cummins",
                        "Mitchell Starc",
                        "Josh Hazlewood",
                        "Adam Zampa"
                    ])

                    temporary_commentary = (
                        "WICKET!"
                        if wicket
                        else f"{runs} runs scored"
                    )

                    ball = Ball.objects.create(
                        match=match,
                        cycle=cycle,
                        seq=seq,
                        innings=innings,
                        over=over,
                        ball_number=ball_number,
                        batter=batter,
                        bowler=bowler,
                        runs=runs,
                        extras=0,
                        total_runs=runs,
                        wicket=wicket,
                        legal_delivery=True,
                        commentary=temporary_commentary
                    )

                    ball_id = ball.id

                    innings_runs += runs

                    if wicket:
                        wickets += 1

                    completed_balls += 1

                    current_overs = (
                        completed_balls // 6
                        + (completed_balls % 6) / 10
                    )

                    run_rate = (
                        innings_runs / (completed_balls / 6)
                        if completed_balls else 0
                    )

                    match.runs = innings_runs
                    match.wickets = wickets
                    match.overs = current_overs

                    match.save(
                        update_fields=[
                            "runs",
                            "wickets",
                            "overs"
                        ]
                    )

                    ball_data = {
                        "type": "ball",
                        "seq": ball.seq,
                        "cycle": ball.cycle,
                        "innings": ball.innings,
                        "over": ball.over,
                        "ball_number": ball.ball_number,
                        "batter": ball.batter,
                        "bowler": ball.bowler,
                        "runs": ball.runs,
                        "extras": ball.extras,
                        "total_runs": ball.total_runs,
                        "wickets": int(ball.wicket),
                        "wicket": ball.wicket,
                        "legal_delivery": ball.legal_delivery,
                        "commentary": ball.commentary,
                        "score": match.runs,
                        "total_wickets": match.wickets,
                        "overs": match.overs,
                        "run_rate": round(run_rate, 2)
                    }

                    self.stdout.write(
                        self.style.SUCCESS(
                            f"Cycle {cycle} | "
                            f"Innings {innings} | "
                            f"Ball {seq} | "
                            f"{match.runs}/{match.wickets} | "
                            f"Overs {match.overs:.1f}"
                        )
                    )

                # Broadcast ball immediately.
                if ball_data:

                    async_to_sync(channel_layer.group_send)(
                        f"match_{match_id}",
                        {
                            "type": "ball.update",
                            "data": ball_data
                        }
                    )

                    # AI commentary runs independently.
                    threading.Thread(
                        target=generate_commentary_background,
                        args=(ball_id, channel_layer, match_id),
                        daemon=True
                    ).start()

                time.sleep(BALL_INTERVAL)

            except Match.DoesNotExist:

                self.stdout.write(
                    self.style.ERROR("Demo match not found!")
                )
                break

            except KeyboardInterrupt:

                self.stdout.write(
                    self.style.WARNING("Simulator stopped by user.")
                )
                break

            except Exception as error:

                self.stdout.write(
                    self.style.ERROR(f"Simulator Error: {error}")
                )

                time.sleep(BALL_INTERVAL)
