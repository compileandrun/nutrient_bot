"""
Generates meal recommendations based on:
- Today's nutrient gaps (from BigQuery)
- Time of day (determines which meals remain)
- Encouraging tone based on how well the day is going
"""

from datetime import datetime, timezone
from openai import OpenAI
from config import OPENAI_API_KEY, OPENAI_MODEL

client = OpenAI(api_key=OPENAI_API_KEY)


def get_time_context() -> tuple[str, str]:
    """
    Returns (time_period, instruction) based on current UTC hour.
    """
    hour = datetime.now(timezone.utc).hour

    if hour < 10:       # before 10am
        return (
            "early morning",
            "Give recommendations for lunch AND dinner today. "
            "Be specific with meal ideas for both."
        )
    elif hour < 14:     # 10am–2pm
        return (
            "midday",
            "Give recommendations for dinner only today. "
            "Be specific with one or two dinner ideas."
        )
    else:               # after 2pm
        return (
            "evening",
            "The day is mostly done. Give a brief, encouraging summary of today, "
            "then give general (not meal-by-meal) recommendations for tomorrow — "
            "what nutrients to focus on and what kinds of foods would help."
        )


def format_summary_for_prompt(summary_rows: list[dict]) -> str:
    lines = ["Today's nutrient intake:\n"]
    lines.append(f"{'Nutrient':<20} {'Consumed':>10} {'Limit':>10} {'% Covered':>12}")
    lines.append("-" * 56)
    for row in summary_rows:
        nutrient = row["nutrient"]
        unit     = row.get("unit", "")
        consumed = row["consumed"]
        limit    = row["daily_limit"]
        pct      = row["pct_covered"]
        lines.append(
            f"{nutrient:<20} {consumed:>8.1f}{unit:>2}  "
            f"{limit:>8.1f}{unit:>2}  {pct:>9.1f}%"
        )
    return "\n".join(lines)


def get_recommendations(summary_rows: list[dict]) -> str:
    """
    Call GPT-4o with today's nutrient summary + time context.
    Returns a plain-text recommendation string for Telegram.
    """
    if not summary_rows:
        return "No meals logged yet today — log your first meal to get recommendations! 🍽️"

    time_period, time_instruction = get_time_context()
    nutrient_table = format_summary_for_prompt(summary_rows)

    # Calculate overall score to guide tone
    pcts = [row["pct_covered"] for row in summary_rows]
    avg_coverage = sum(pcts) / len(pcts) if pcts else 0
    over_100 = [row["nutrient"] for row in summary_rows if row["pct_covered"] > 100]
    under_40  = [row["nutrient"] for row in summary_rows if row["pct_covered"] < 40]

    if avg_coverage >= 70 and not over_100:
        performance = "great"
    elif avg_coverage >= 40:
        performance = "decent"
    else:
        performance = "needs improvement"

    system_prompt = f"""You are a friendly nutritionist assistant sending a short Telegram message.

Current time: {time_period}
Task: {time_instruction}
Performance today: {performance}
Nutrients over limit (>110%): {over_100 if over_100 else 'none'}
Nutrients under (<40%): {under_40 if under_40 else 'none'}

Strict format — follow exactly:
1. One short encouraging line with 1-2 emojis (e.g. "Great job! 🎉", "Nutritious day! 💪", "Keep it up! 🌟")
2. Blank line
3. 3–5 bullet points, one line each, max 8 words per bullet, start each with •
   - Be specific: name actual foods (e.g. "• Add eggs or dairy for calcium")
   - Never shame or lecture

No paragraphs. No headers. No closing sentence. Total reply under 80 words."""

    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": nutrient_table},
        ],
        max_tokens=200,
        temperature=0.75,
    )

    return response.choices[0].message.content.strip()
