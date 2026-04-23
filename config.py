import os
from dotenv import load_dotenv

load_dotenv()

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "change-me-to-a-random-string")

# --- OpenAI ---
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = "gpt-4o"

# --- BigQuery ---
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID")
BQ_DATASET = os.getenv("BQ_DATASET", "nutrition")
BQ_MEALS_TABLE = "meal_logs"
BQ_REFERENCE_TABLE = "daily_limits"

# --- Daily nutrient limits ---
# Source: WHO/FDA RDA for adult woman ~35 years, ~65kg, moderately active
# Calories: FDA standard 2000 kcal DV
# Macros: FDA Daily Values
# Vitamins/minerals: WHO/NIH RDA for women 19-50


DAILY_CALORIE_TARGET = int(os.getenv("DAILY_CALORIE_TARGET", 2000))

DAILY_LIMITS = {
    # Macros
    "calories":        DAILY_CALORIE_TARGET,  # kcal — FDA DV
    "protein_g":       50.0,                  # g    — FDA DV
    "carbs_g":         275.0,                 # g    — FDA DV
    "fat_g":           78.0,                  # g    — FDA DV
    "fiber_g":         28.0,                  # g    — FDA DV
    # Vitamins
    "vitamin_a_mcg":   700.0,                 # mcg  — RDA women
    "vitamin_c_mg":    75.0,                  # mg   — RDA women
    "vitamin_d_mcg":   15.0,                  # mcg  — RDA adults <70
    "vitamin_b12_mcg": 2.4,                   # mcg  — RDA adults
    # Minerals
    "magnesium_mg":    315.0,                 # mg   — RDA women 19-50 avg
    "iron_mg":         18.0,                  # mg   — RDA women 19-50
    "calcium_mg":      1000.0,                # mg   — RDA women 19-50
}
