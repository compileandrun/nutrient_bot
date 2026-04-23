"""
Telegram bot — webhook mode for Cloud Run.

Accepts:
  - Photo only
  - Photo + caption
  - Text only (treated as meal description)

Limits:
  - Max 10 inputs per user per day
  - Questions and other non-meal text get a friendly redirect

Commands:
  /start      - welcome message
  /today      - today's nutrient summary
  /recommend  - meal recommendations based on today's gaps
"""

import logging
import os
from flask import Flask, request
from telegram import Update
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    ContextTypes, filters,
)
from config import TELEGRAM_BOT_TOKEN, WEBHOOK_SECRET
from vision import analyze_food_image
from text_handler import estimate_nutrients_from_text
from bigquery import (
    get_engine, init_tables, log_meal,
    get_daily_nutrient_summary, get_meal_and_daily_summary,
    is_over_daily_limit, get_daily_input_count, DAILY_INPUT_LIMIT,
)
from recommender import get_recommendations

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

flask_app = Flask(__name__)
tg_app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
engine = get_engine()
init_tables(engine)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_user_info(update: Update) -> tuple[str, str]:
    """Returns (display_name, user_id_string)"""
    u = update.effective_user
    name = u.username or u.full_name or str(u.id)
    return name, str(u.id)


_NUTRIENT_KEYWORDS = {
    "calories":    ["calorie", "calories", "energy"],
    "protein_g":   ["protein"],
    "carbs_g":     ["carb", "carbs", "carbohydrate"],
    "fat_g":       ["fat"],
    "fiber_g":     ["fiber", "fibre"],
    "vitamin_a":   ["vitamin a"],
    "vitamin_c":   ["vitamin c"],
    "vitamin_d":   ["vitamin d"],
    "vitamin_b12": ["vitamin b12", "b12"],
    "magnesium":   ["magnesium"],
    "iron":        ["iron"],
    "calcium":     ["calcium"],
}


def _build_source_map(contributors: list) -> dict:
    mapping = {}
    for nc in (contributors or []):
        ingredient = nc.get("ingredient", "")
        emoji = nc.get("emoji", "🍽️")
        for part in nc.get("contributes", "").split("&"):
            mapping[part.strip().lower()] = (ingredient, emoji)
    return mapping


def _src(nutrient_key: str, source_map: dict) -> str:
    for kw in _NUTRIENT_KEYWORDS.get(nutrient_key, []):
        if kw in source_map:
            ing, emoji = source_map[kw]
            return f"  · {emoji} {ing}"
    return ""


def build_meal_reply(vision_result: dict, summary: dict) -> str:
    meal = summary["meal"]
    day  = summary["day"]
    lim  = summary["limits"]
    desc = vision_result.get("meal_description", "Meal")
    ingredients = vision_result.get("ingredients", [])
    ing_list = ", ".join(i["name"] for i in ingredients) if ingredients else "unknown"
    confidence = vision_result.get("confidence", "?")
    source_map = _build_source_map(vision_result.get("nutrient_contributors", []))

    def pct(val, limit):
        try:
            return round(val / limit * 100, 1) if limit else 0.0
        except (TypeError, ZeroDivisionError):
            return 0.0

    def s(key):
        return _src(key, source_map)

    lines = [
        "✅ *Meal logged!*",
        f"📝 {desc}",
        f"🥗 {ing_list}",
        f"🔍 Confidence: {confidence}",
        "",
        "─────────────────────────",
        "📊 *THIS MEAL — Macros*",
        f"  • Calories: `{meal['calories']:.0f} kcal` ({pct(meal['calories'], lim['calories']):.0f}%){s('calories')}",
        f"  • Protein:  `{meal['protein_g']:.1f} g`   ({pct(meal['protein_g'], lim['protein_g']):.0f}%){s('protein_g')}",
        f"  • Carbs:    `{meal['carbs_g']:.1f} g`   ({pct(meal['carbs_g'], lim['carbs_g']):.0f}%){s('carbs_g')}",
        f"  • Fat:      `{meal['fat_g']:.1f} g`   ({pct(meal['fat_g'], lim['fat_g']):.0f}%){s('fat_g')}",
        f"  • Fiber:    `{meal['fiber_g']:.1f} g`   ({pct(meal['fiber_g'], lim['fiber_g']):.0f}%){s('fiber_g')}",
        "",
        "📅 *TODAY — Macros*",
        f"  • Calories: `{day['calories']:.0f} kcal` ({pct(day['calories'], lim['calories']):.0f}%)",
        f"  • Protein:  `{day['protein_g']:.1f} g`   ({pct(day['protein_g'], lim['protein_g']):.0f}%)",
        f"  • Carbs:    `{day['carbs_g']:.1f} g`   ({pct(day['carbs_g'], lim['carbs_g']):.0f}%)",
        f"  • Fat:      `{day['fat_g']:.1f} g`   ({pct(day['fat_g'], lim['fat_g']):.0f}%)",
        f"  • Fiber:    `{day['fiber_g']:.1f} g`   ({pct(day['fiber_g'], lim['fiber_g']):.0f}%)",
        "",
        "🔬 *THIS MEAL — Micronutrients*",
        f"  • Vit A:   `{meal['vitamin_a_pct']:.0f}%`{s('vitamin_a')}",
        f"  • Vit C:   `{meal['vitamin_c_pct']:.0f}%`{s('vitamin_c')}",
        f"  • Vit D:   `{meal['vitamin_d_pct']:.0f}%`{s('vitamin_d')}",
        f"  • Vit B12: `{meal['vitamin_b12_pct']:.0f}%`{s('vitamin_b12')}",
        f"  • Mg:      `{meal['magnesium_pct']:.0f}%`{s('magnesium')}",
        f"  • Fe:      `{meal['iron_pct']:.0f}%`{s('iron')}",
        f"  • Ca:      `{meal['calcium_pct']:.0f}%`{s('calcium')}",
        "",
        "🔬 *TODAY — Micronutrients*",
        f"  • Vit A:   `{day['vitamin_a_pct']:.0f}%`",
        f"  • Vit C:   `{day['vitamin_c_pct']:.0f}%`",
        f"  • Vit D:   `{day['vitamin_d_pct']:.0f}%`",
        f"  • Vit B12: `{day['vitamin_b12_pct']:.0f}%`",
        f"  • Mg:      `{day['magnesium_pct']:.0f}%`",
        f"  • Fe:      `{day['iron_pct']:.0f}%`",
        f"  • Ca:      `{day['calcium_pct']:.0f}%`",
        "",
        "_% = share of recommended daily intake_",
    ]

    if vision_result.get("notes"):
        lines.append(f"\n💬 _{vision_result['notes']}_")

    return "\n".join(lines)


def build_summary_reply(summary_rows: list[dict]) -> str:
    if not summary_rows:
        return "No meals logged today yet."
    lines = ["📅 *Today's progress:*\n"]
    for row in summary_rows:
        pct = row["pct_covered"]
        bar = "🟩" if pct >= 80 else ("🟨" if pct >= 40 else "🟥")
        lines.append(
            f"{bar} *{row['nutrient']}*: {row['consumed']:.1f}/{row['daily_limit']:.0f}"
            f" {row['unit']} ({pct:.0f}%)"
        )
    return "\n".join(lines)


async def process_meal(update, username, user_id, vision_result):
    """Shared logic after nutrients are estimated — log, reply, recommend."""
    meal_id = log_meal(
        engine,
        telegram_user=username,
        telegram_user_id=user_id,
        vision_result=vision_result,
    )
    logger.info(f"Logged meal {meal_id} for {username} (id: {user_id})")

    summary = get_meal_and_daily_summary(engine, meal_id=meal_id, telegram_user_id=user_id)
    await update.message.reply_text(
        build_meal_reply(vision_result, summary), parse_mode="Markdown"
    )

    daily_summary = get_daily_nutrient_summary(engine, telegram_user_id=user_id)
    rec = get_recommendations(daily_summary)
    await update.message.reply_text(
        f"💡 *Based on today so far:*\n\n{rec}", parse_mode="Markdown"
    )


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 *Nutrition Bot ready!*\n\n"
        "📸 Send a photo of your meal to log it.\n"
        "✍️ Or describe your meal in text.\n"
        "You can combine both — photo with a caption.\n\n"
        f"Limit: {DAILY_INPUT_LIMIT} meals per day.\n\n"
        "Commands:\n"
        "  /today — see today's nutrient summary\n"
        "  /recommend — get meal recommendations for the rest of the day",
        parse_mode="Markdown",
    )


async def today_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, user_id = get_user_info(update)
    await update.message.reply_text("⏳ Fetching today's data...")
    try:
        summary = get_daily_nutrient_summary(engine, telegram_user_id=user_id)
        await update.message.reply_text(build_summary_reply(summary), parse_mode="Markdown")
    except Exception as e:
        logger.exception("Error fetching daily summary")
        await update.message.reply_text(f"❌ Error: {e}")


async def recommend_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, user_id = get_user_info(update)
    await update.message.reply_text("🤔 Generating recommendations...")
    try:
        summary = get_daily_nutrient_summary(engine, telegram_user_id=user_id)
        rec = get_recommendations(summary)
        await update.message.reply_text(f"🍽️ *Recommendations:*\n\n{rec}", parse_mode="Markdown")
    except Exception as e:
        logger.exception("Error generating recommendation")
        await update.message.reply_text(f"❌ Error: {e}")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, user_id = get_user_info(update)

    # Check daily limit
    if is_over_daily_limit(engine, user_id):
        count = get_daily_input_count(engine, user_id)
        await update.message.reply_text(
            f"⛔ You've reached today's limit of {DAILY_INPUT_LIMIT} meals. "
            f"You've logged {count} meals today. See you tomorrow! 🌙"
        )
        return

    caption = update.message.caption or ""
    await update.message.reply_text("📸 Got your photo! Analysing...")

    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    image_bytes = bytes(await file.download_as_bytearray())

    try:
        vision_result = analyze_food_image(image_bytes, caption)
        await process_meal(update, username, user_id, vision_result)
    except ValueError as e:
        logger.error(f"Vision parse error: {e}")
        await update.message.reply_text(
            "⚠️ I had trouble analysing the photo. Please try again or send a clearer image."
        )
    except Exception as e:
        logger.exception("Unexpected error handling photo")
        await update.message.reply_text(f"❌ Unexpected error: {e}")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, user_id = get_user_info(update)
    text = update.message.text.strip()

    if not text:
        return

    # Check daily limit
    if is_over_daily_limit(engine, user_id):
        count = get_daily_input_count(engine, user_id)
        await update.message.reply_text(
            f"⛔ You've reached today's limit of {DAILY_INPUT_LIMIT} meals. "
            f"You've logged {count} meals today. See you tomorrow! 🌙"
        )
        return

    await update.message.reply_text("🍽️ Estimating nutrients from your description...")

    try:
        vision_result = estimate_nutrients_from_text(text)
        await process_meal(update, username, user_id, vision_result)
    except ValueError as e:
        logger.error(f"Text parse error: {e}")
        await update.message.reply_text(
            "⚠️ I had trouble parsing that. Try describing your meal more clearly, "
            "e.g. 'a bowl of oatmeal with berries and honey'."
        )
    except Exception as e:
        logger.exception("Unexpected error in handle_text")
        await update.message.reply_text(f"❌ Unexpected error: {e}")


# Register handlers
tg_app.add_handler(CommandHandler("start", start))
tg_app.add_handler(CommandHandler("today", today_cmd))
tg_app.add_handler(CommandHandler("recommend", recommend_cmd))
tg_app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))


# ---------------------------------------------------------------------------
# Flask routes
# ---------------------------------------------------------------------------

@flask_app.post(f"/webhook/{WEBHOOK_SECRET}")
async def webhook():
    data = request.get_json(force=True)
    async with tg_app:
        update = Update.de_json(data, tg_app.bot)
        await tg_app.process_update(update)
    return "ok", 200


@flask_app.get("/health")
def health():
    return "healthy", 200


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    flask_app.run(host="0.0.0.0", port=port)
