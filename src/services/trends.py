"""Camera analytics derived from samples, not enforcement records."""

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from statistics import mean


def summarize(path):
    now = datetime.now()
    since = (now - timedelta(days=7)).isoformat()
    with closing(sqlite3.connect(path)) as db:
        heat = db.execute(
            """SELECT camera,substr(stamp,12,2),round(avg(vehicles),1),count(*)
                             FROM samples WHERE stamp>=? GROUP BY 1,2 ORDER BY 1,2""",
            (since,),
        ).fetchall()
        types = db.execute(
            """SELECT category,sum(n) FROM volumes WHERE stamp>=?
                              GROUP BY category ORDER BY 2 DESC""",
            (now.date().isoformat(),),
        ).fetchall()
        scores = db.execute("""SELECT camera,sum(matched),sum(predicted),sum(actual)
                               FROM reviews JOIN review_camera USING(id) GROUP BY camera""").fetchall()
        recent = db.execute(
            """SELECT camera,vehicles FROM samples WHERE stamp>=?
                               ORDER BY stamp DESC""",
            ((now - timedelta(minutes=10)).isoformat(),),
        ).fetchall()
        history = db.execute(
            """SELECT substr(created,1,10),status,count(*) FROM cases WHERE created>=?
                                GROUP BY 1,2 ORDER BY 1 DESC""",
            (since,),
        ).fetchall()
    forecast = {}
    for camera in {c for c, _ in recent}:
        data = [v for c, v in recent if c == camera][:12]
        if len(data) >= 6:
            forecast[camera] = round(0.7 * mean(data[:3]) + 0.3 * mean(data[3:]), 1)
    locations = json.loads(os.getenv("TRAFFIC_LOCATIONS", "{}"))
    return dict(
        heat=heat,
        categories=types,
        accuracy=scores,
        history=history,
        forecast=forecast,
        locations=locations,
        date=str(now.date()),
        summary=f"{sum(n for _, n in types)} vehicle observations today. "
        + (
            f"Most common category: {types[0][0]}." if types else "Waiting for samples."
        ),
    )


def daily_brief(path):
    """Let a local model select highlights. Never display unverified generated values."""
    from urllib.request import Request, urlopen

    data = summarize(path)
    facts = [data["summary"]]
    facts.extend(
        f"{name}: {count} observations today." for name, count in data["categories"]
    )
    facts.extend(
        f"{status}: {count} cases today."
        for day, status, count in data["history"]
        if day == data["date"]
    )
    model = os.getenv("PILOT_OLLAMA_MODEL")
    if model and len(facts) > 1:
        request = Request(
            "http://127.0.0.1:11434/api/generate",
            headers={"Content-Type": "application/json"},
            data=json.dumps(
                dict(
                    model=model,
                    stream=False,
                    format="json",
                    prompt="Select up to 3 highlights as JSON field ids, a list of zero-based indices. "
                    + json.dumps(facts),
                )
            ).encode(),
        )
        try:
            with urlopen(request, timeout=12) as response:
                indexes = json.loads(json.load(response)["response"])["ids"]
            selected = [
                facts[i] for i in indexes if type(i) is int and 0 <= i < len(facts)
            ]
            if selected:
                return {
                    "mode": "Local model",
                    "highlights": list(dict.fromkeys(selected))[:3],
                }
        except (ValueError, KeyError, TypeError, OSError):
            pass
    return {"mode": "Recorded totals", "highlights": facts[:3]}


def parking(detections, zones):
    """Estimate occupancy by vehicle bottom centre in configured 1280x720 bays."""
    occupied = {}
    for name, (left, top, right, bottom) in zones.items():
        occupied[name] = any(
            d["kind"] == "vehicle"
            and left <= (d["bbox"][0] + d["bbox"][2]) / 2 < right
            and top <= d["bbox"][3] < bottom
            for d in detections
        )
    return occupied
