
import requests

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "qwen2.5:3b"


def generate_ball_commentary(ball):
    prompt = f"""
You are a professional cricket commentator.
Write one short, exciting commentary sentence using ONLY these facts.

Batter: {ball.batter}
Bowler: {ball.bowler}
Runs: {ball.runs}
Extras: {ball.extras}
Total runs: {ball.total_runs}
Wicket: {ball.wicket}
Innings: {ball.innings}
Over: {ball.over}
Ball: {ball.ball_number}

Do not invent any additional match facts.
If wicket is true, describe a wicket.
Return only one sentence.
"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.3}
            },
            timeout=20
        )
        response.raise_for_status()
        return response.json().get("response", "").strip()

    except requests.RequestException:
        return (
            f"{ball.batter} scores {ball.total_runs} "
            f"runs against {ball.bowler}."
        )
