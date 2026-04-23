import base64
import json
from openai import OpenAI
from config import OPENAI_API_KEY, OPENAI_MODEL

client = OpenAI(api_key=OPENAI_API_KEY)

SYSTEM_PROMPT = """You are a professional nutritionist and food analyst.
When given a food photo (and optional user description), you must:
1. Identify all visible ingredients and estimate portion sizes.
2. Calculate total macro and micronutrients for the entire meal.
3. For the 3-4 major ingredients only, note their main nutrient contributions.
4. Return ONLY a valid JSON object — no markdown, no explanation, no backticks.

JSON schema (all numeric values are floats):
{
  "meal_description": "brief human-readable description of the meal",
  "ingredients": [
    {
      "name": "ingredient name",
      "estimated_amount_g": 0.0
    }
  ],
  "nutrient_contributors": [
    {
      "ingredient": "main ingredient name",
      "emoji": "🍗",
      "contributes": "protein & B12"
    }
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
  "confidence": "high | medium | low",
  "notes": "any caveats about the estimate"
}

Rules for nutrient_contributors:
- Only include 3-4 major ingredients
- Only mention 1-2 standout nutrients per ingredient
- Use short readable labels like 'protein & iron', 'carbs & fiber', 'vitamin C'
- Skip minor contributions"""


def encode_image_bytes(image_bytes: bytes) -> str:
    return base64.b64encode(image_bytes).decode("utf-8")


def analyze_food_image(image_bytes: bytes, user_caption: str = "") -> dict:
    b64 = encode_image_bytes(image_bytes)

    user_text = "Please analyze this meal and return the JSON."
    if user_caption:
        user_text = f"User note: {user_caption}\n\n{user_text}"

    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{b64}",
                            "detail": "high",
                        },
                    },
                    {"type": "text", "text": user_text},
                ],
            },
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
    except json.JSONDecodeError as e:
        raise ValueError(f"GPT-4o returned invalid JSON: {e}\nRaw response:\n{raw}")
