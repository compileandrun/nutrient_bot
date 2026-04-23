"""
Handles plain text messages as meal descriptions only.
Estimates nutrients via GPT-4o text and returns same structure as vision.py.
"""

import json
from openai import OpenAI
from config import OPENAI_API_KEY, OPENAI_MODEL

client = OpenAI(api_key=OPENAI_API_KEY)

MEAL_SYSTEM_PROMPT = """You are a professional nutritionist.
The user will describe a meal in text. Estimate the nutrients as accurately as possible.
Return ONLY a valid JSON object — no markdown, no explanation, no backticks.

JSON schema (all numeric values are floats):
{
  "meal_description": "brief clean description of the meal",
  "ingredients": [
    {"name": "ingredient name", "estimated_amount_g": 0.0}
  ],
  "nutrients": {
    "calories": 0.0,
    "protein_g": 0.0,
    "carbs_g": 0.0,
    "fat_g": 0.0,
    "fiber_g": 0.0,
    "vitamin_a_mcg": 0.0,
    "vitamin_c_mg": 0.0,
    "vitamin_d_mcg": 0.0,
    "vitamin_b12_mcg": 0.0,
    "magnesium_mg": 0.0,
    "iron_mg": 0.0,
    "calcium_mg": 0.0
  },
  "nutrient_contributors": [
    {
      "ingredient": "main ingredient name",
      "emoji": "🍗",
      "contributes": "protein & B12"
    }
  ],
  "confidence": "high | medium | low",
  "notes": "any caveats, e.g. portion size assumed"
}

Rules for nutrient_contributors:
- Only include 3-4 major ingredients
- Only mention 1-2 standout nutrients per ingredient
- Use short readable labels like 'protein & iron', 'carbs & fiber', 'vitamin C'
- Skip minor contributions"""


def estimate_nutrients_from_text(text: str) -> dict:
    """
    Ask GPT-4o to estimate nutrients from a text meal description.
    Returns the same dict structure as vision.analyze_food_image().
    """
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": MEAL_SYSTEM_PROMPT},
            {"role": "user", "content": f"Meal description: {text}"},
        ],
        max_tokens=1000,
        temperature=0.2,
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        return json.loads(raw)
    except Exception as e:
        raise ValueError(f"GPT-4o returned invalid JSON: {e}\nRaw: {raw}")
