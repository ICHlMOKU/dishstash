"""How much AI people used: what the person themselves sees under AI usage, and what the admin sees of everyone.

Two counts. A "use" is what the daily limit counts (see quota.py): one recipe read, one translation, and so on. An "answer" is
one question an AI answered, and a use can take several; that is where the tokens are known.
"""

from datetime import date, timedelta

from . import ai_providers, db, quota

PERIODS = (7, 30, 90)
# how each kind of use is called, by the app and the web page
KINDS = {
    "recipe": "Reading recipes",
    "nutrition": "Nutrition",
    "translate": "Translating recipes",
    "subtitles": "Subtitles",
    "moments": "Finding steps in videos",
    "aloud": "Reading steps aloud",
    "question": "Cooking questions",
    "cheaper": "Make it cheaper",
    "week": "Planning a week",
    "sorting": "Sorting recipes",
}
EARLIER = {"kind": "earlier", "label": "Before this page was here"}


def look(days: int, user_id: int | None) -> dict:
    """The last [days] of one person, or of everyone when [user_id] is None."""
    today = date.fromisoformat(quota.today())
    first = today - timedelta(days=days - 1)
    whose, who = ("", ()) if user_id is None else (" AND user_id = ?", (user_id,))

    def rows(columns: str, table: str, since: date, before: date, group: str):
        return db.all_rows(f"SELECT {columns} FROM {table} WHERE day >= ? AND day < ?{whose} GROUP BY {group}",
                           (since.isoformat(), before.isoformat(), *who))

    end = today + timedelta(days=1)
    by_day = {r["day"]: r["n"] for r in rows("day, SUM(count) AS n", "ai_usage", first, end, "day")}
    before = db.one(f"SELECT SUM(count) AS n FROM ai_usage WHERE day >= ? AND day < ?{whose}",
                    ((first - timedelta(days=days)).isoformat(), first.isoformat(), *who))["n"]
    total = sum(by_day.values())
    what = [{"kind": r["kind"], "label": KINDS.get(r["kind"], r["kind"]), "uses": r["n"]}
            for r in rows("kind, SUM(count) AS n", "ai_uses", first, end, "kind") if r["n"] > 0]
    what.sort(key=lambda w: (-w["uses"], w["label"]))
    if (rest := total - sum(w["uses"] for w in what)) > 0:
        what.append({**EARLIER, "uses": rest})
    ais = [{"name": ai_providers.NAMES.get(r["provider"], r["provider"]), "model": r["model"], "own": bool(r["own"]),
            "answers": r["n"], "sent": r["sent"], "received": r["received"]}
           for r in rows("provider, model, own, SUM(answers) AS n, SUM(sent) AS sent, SUM(received) AS received", "ai_answers",
                         first, end, "provider, model, own")]
    ais.sort(key=lambda a: (-a["answers"], a["name"], a["model"]))
    return {
        "days": [{"day": day, "uses": by_day.get(day, 0)} for day in ((first + timedelta(days=i)).isoformat() for i in range(days))],
        "total": total, "before": before, "today": by_day.get(today.isoformat(), 0), "what": what, "ais": ais,
    }


def of_person(user_id: int, days: int) -> dict:
    """With what is left today, when their AI is the admin's and has a limit."""
    row = db.one("SELECT id, display_name, is_admin, ai_daily_limit, ai_allowed FROM users WHERE id = ?", (user_id,))
    source = ai_providers.source_of(user_id)
    found = look(days, user_id)
    limit = None if row["is_admin"] or source == "own" else row["ai_daily_limit"]
    return {
        **found, "id": row["id"], "name": row["display_name"], "source": source,
        "allowed": source == "own" or bool(row["is_admin"] or row["ai_allowed"]),
        "limit": limit, "left": None if limit is None else max(0, limit - found["today"]),
    }


def of_everyone(days: int) -> dict:
    first = date.fromisoformat(quota.today()) - timedelta(days=days - 1)
    people = db.all_rows(
        "SELECT u.id, u.display_name, COALESCE(SUM(a.count), 0) AS uses FROM users u "
        "LEFT JOIN ai_usage a ON a.user_id = u.id AND a.day >= ? GROUP BY u.id ORDER BY uses DESC, u.created_at, u.id", (first.isoformat(),))
    return {**look(days, None), "people": [{"id": p["id"], "name": p["display_name"], "uses": p["uses"]} for p in people]}
