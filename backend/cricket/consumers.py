
import json
from urllib.parse import parse_qs

from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async

from .models import Ball


class MatchConsumer(AsyncWebsocketConsumer):

    async def connect(self):

        query_params = parse_qs(
            self.scope["query_string"].decode()
        )

        self.match_id = query_params.get(
            "matchId",
            [self.scope["url_route"]["kwargs"].get("match_id", "demo")]
        )[0]

        try:
            self.last_seq = int(
                query_params.get("since", ["0"])[0]
            )

            if self.last_seq < 0:
                raise ValueError

        except (TypeError, ValueError):
            await self.close(code=4400)
            return

        self.group_name = f"match_{self.match_id}"

        self.replaying = True
        self.pending_events = []

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.accept()

        await self.send(text_data=json.dumps({
            "type": "connection",
            "message": "Connected to Krikbuzz Live",
            "match_id": self.match_id
        }))

        missed_balls = await self.get_missed_balls(
            self.match_id,
            self.last_seq
        )

        for ball in missed_balls:
            await self.send(text_data=json.dumps(ball))
            self.last_seq = ball["seq"]

        while self.pending_events:

            events = self.pending_events
            self.pending_events = []

            for event in events:

                data = event["data"]

                if data["type"] == "ball":
                    if data["seq"] > self.last_seq:
                        await self.send(
                            text_data=json.dumps(data)
                        )
                        self.last_seq = data["seq"]

                elif data["type"] == "commentary":
                    await self.send(
                        text_data=json.dumps(data)
                    )

        self.replaying = False

    @database_sync_to_async
    def get_missed_balls(self, match_id, since):

        balls = Ball.objects.filter(
            match_id=match_id,
            seq__gt=since
        ).order_by("seq")

        result = []

        for ball in balls:

            result.append({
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
                "legal_delivery": ball.legal_delivery,
                "commentary": ball.commentary
            })

        return result

    async def disconnect(self, close_code):

        if hasattr(self, "group_name"):

            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )

    async def ball_update(self, event):

        data = event["data"]

        if self.replaying:
            self.pending_events.append(event)
            return

        if data["seq"] > self.last_seq:

            await self.send(
                text_data=json.dumps(data)
            )

            self.last_seq = data["seq"]

    async def commentary_update(self, event):

        data = event["data"]

        if self.replaying:
            self.pending_events.append(event)
            return

        await self.send(
            text_data=json.dumps(data)
        )
