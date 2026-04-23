"""
BigQuery interface using SQLAlchemy (sqlalchemy-bigquery).

Tables:
  - meal_logs       : one row per meal logged
  - daily_limits    : reference table, one row per nutrient with daily target
"""

from datetime import date, datetime, timezone
from sqlalchemy import (
    create_engine, text, Column, String, Float, DateTime, Date
)
from sqlalchemy.orm import declarative_base, Session
from config import (
    GCP_PROJECT_ID, BQ_DATASET, BQ_MEALS_TABLE, BQ_REFERENCE_TABLE, DAILY_LIMITS
)

Base = declarative_base()

# ---------------------------------------------------------------------------
# ORM Models
# ---------------------------------------------------------------------------

class MealLog(Base):
    __tablename__ = BQ_MEALS_TABLE
    __table_args__ = {"schema": f"{GCP_PROJECT_ID}.{BQ_DATASET}"}

    meal_id          = Column(String, primary_key=True)
    logged_at        = Column(DateTime)
    meal_date        = Column(Date)
    telegram_user    = Column(String)
    telegram_user_id = Column(String)
    meal_description = Column(String)
    confidence       = Column(String)
    notes            = Column(String)
    # Macros
    calories         = Column(Float)
    protein_g        = Column(Float)
    carbs_g          = Column(Float)
    fat_g            = Column(Float)
    fiber_g          = Column(Float)
    # Vitamins
    vitamin_a_mcg    = Column(Float)
    vitamin_c_mg     = Column(Float)
    vitamin_d_mcg    = Column(Float)
    vitamin_b12_mcg  = Column(Float)
    # Minerals
    magnesium_mg     = Column(Float)
    iron_mg          = Column(Float)
    calcium_mg       = Column(Float)


class DailyLimit(Base):
    __tablename__ = BQ_REFERENCE_TABLE
    __table_args__ = {"schema": f"{GCP_PROJECT_ID}.{BQ_DATASET}"}

    nutrient    = Column(String, primary_key=True)
    daily_limit = Column(Float)
    unit        = Column(String)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

def get_engine():
    return create_engine(
        f"bigquery://{GCP_PROJECT_ID}/{BQ_DATASET}",
        credentials_path=None,
    )


# ---------------------------------------------------------------------------
# Table init
# ---------------------------------------------------------------------------

NUTRIENT_UNITS = {
    "calories":        "kcal",
    "protein_g":       "g",
    "carbs_g":         "g",
    "fat_g":           "g",
    "fiber_g":         "g",
    "vitamin_a_mcg":   "mcg",
    "vitamin_c_mg":    "mg",
    "vitamin_d_mcg":   "mcg",
    "vitamin_b12_mcg": "mcg",
    "magnesium_mg":    "mg",
    "iron_mg":         "mg",
    "calcium_mg":      "mg",
}


def init_tables(engine):
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for nutrient, limit in DAILY_LIMITS.items():
            existing = session.get(DailyLimit, nutrient)
            if existing is None:
                session.add(DailyLimit(
                    nutrient=nutrient,
                    daily_limit=limit,
                    unit=NUTRIENT_UNITS.get(nutrient, ""),
                ))
        session.commit()
    print("Tables initialised and daily_limits seeded.")


# ---------------------------------------------------------------------------
# Daily input count — cap at 10 per user per day
# ---------------------------------------------------------------------------

DAILY_INPUT_LIMIT = 50


def get_daily_input_count(engine, telegram_user_id: str, for_date: date = None) -> int:
    """Returns how many meals this user has logged today."""
    if for_date is None:
        for_date = date.today()

    sql = text(f"""
        SELECT COUNT(*) AS cnt
        FROM `{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_MEALS_TABLE}`
        WHERE telegram_user_id = '{telegram_user_id}'
          AND meal_date = DATE('{for_date.isoformat()}')
    """)
    with engine.connect() as conn:
        row = conn.execute(sql).fetchone()
    return int(row[0]) if row else 0


def is_over_daily_limit(engine, telegram_user_id: str) -> bool:
    """Returns True if user has reached 10 inputs today."""
    return get_daily_input_count(engine, telegram_user_id) >= DAILY_INPUT_LIMIT


# ---------------------------------------------------------------------------
# Write a meal
# ---------------------------------------------------------------------------

def log_meal(engine, telegram_user: str, telegram_user_id: str,
             vision_result: dict) -> str:
    import uuid
    meal_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    n = vision_result.get("nutrients", {})

    row = MealLog(
        meal_id          = meal_id,
        logged_at        = now,
        meal_date        = now.date(),
        telegram_user    = telegram_user,
        telegram_user_id = telegram_user_id,
        meal_description = vision_result.get("meal_description", ""),
        confidence       = vision_result.get("confidence", ""),
        notes            = vision_result.get("notes", ""),
        calories         = n.get("calories", 0.0),
        protein_g        = n.get("protein_g", 0.0),
        carbs_g          = n.get("carbs_g", 0.0),
        fat_g            = n.get("fat_g", 0.0),
        fiber_g          = n.get("fiber_g", 0.0),
        vitamin_a_mcg    = n.get("vitamin_a_mcg", 0.0),
        vitamin_c_mg     = n.get("vitamin_c_mg", 0.0),
        vitamin_d_mcg    = n.get("vitamin_d_mcg", 0.0),
        vitamin_b12_mcg  = n.get("vitamin_b12_mcg", 0.0),
        magnesium_mg     = n.get("magnesium_mg", 0.0),
        iron_mg          = n.get("iron_mg", 0.0),
        calcium_mg       = n.get("calcium_mg", 0.0),
    )

    with Session(engine) as session:
        session.add(row)
        session.commit()

    return meal_id


# ---------------------------------------------------------------------------
# Daily summary (for /today and /recommend)
# ---------------------------------------------------------------------------

def get_daily_nutrient_summary(engine, telegram_user_id: str,
                                for_date: date = None) -> list[dict]:
    if for_date is None:
        for_date = date.today()

    sql = text(f"""
        WITH totals AS (
            SELECT
                SUM(calories)        AS calories,
                SUM(protein_g)       AS protein_g,
                SUM(carbs_g)         AS carbs_g,
                SUM(fat_g)           AS fat_g,
                SUM(fiber_g)         AS fiber_g,
                SUM(vitamin_a_mcg)   AS vitamin_a_mcg,
                SUM(vitamin_c_mg)    AS vitamin_c_mg,
                SUM(vitamin_d_mcg)   AS vitamin_d_mcg,
                SUM(vitamin_b12_mcg) AS vitamin_b12_mcg,
                SUM(magnesium_mg)    AS magnesium_mg,
                SUM(iron_mg)         AS iron_mg,
                SUM(calcium_mg)      AS calcium_mg
            FROM `{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_MEALS_TABLE}`
            WHERE meal_date = DATE('{for_date.isoformat()}')
              AND telegram_user_id = '{telegram_user_id}'
        ),
        unpivoted AS (
            SELECT 'calories'        AS nutrient, calories        AS consumed FROM totals UNION ALL
            SELECT 'protein_g',                   protein_g                   FROM totals UNION ALL
            SELECT 'carbs_g',                     carbs_g                     FROM totals UNION ALL
            SELECT 'fat_g',                       fat_g                       FROM totals UNION ALL
            SELECT 'fiber_g',                     fiber_g                     FROM totals UNION ALL
            SELECT 'vitamin_a_mcg',               vitamin_a_mcg               FROM totals UNION ALL
            SELECT 'vitamin_c_mg',                vitamin_c_mg                FROM totals UNION ALL
            SELECT 'vitamin_d_mcg',               vitamin_d_mcg               FROM totals UNION ALL
            SELECT 'vitamin_b12_mcg',             vitamin_b12_mcg             FROM totals UNION ALL
            SELECT 'magnesium_mg',                magnesium_mg                FROM totals UNION ALL
            SELECT 'iron_mg',                     iron_mg                     FROM totals UNION ALL
            SELECT 'calcium_mg',                  calcium_mg                  FROM totals
        )
        SELECT
            u.nutrient,
            dl.unit,
            ROUND(COALESCE(u.consumed, 0), 2)                                     AS consumed,
            dl.daily_limit,
            ROUND(SAFE_DIVIDE(COALESCE(u.consumed, 0), dl.daily_limit) * 100, 1)  AS pct_covered
        FROM unpivoted u
        JOIN `{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_REFERENCE_TABLE}` dl
          ON u.nutrient = dl.nutrient
        ORDER BY u.nutrient
    """)

    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(sql)]


# ---------------------------------------------------------------------------
# Meal + daily summary for rich reply message
# ---------------------------------------------------------------------------

def get_meal_and_daily_summary(engine, meal_id: str, telegram_user_id: str,
                                for_date: date = None) -> dict:
    if for_date is None:
        for_date = date.today()

    sql = text(f"""
        WITH limits AS (
            SELECT nutrient, daily_limit
            FROM `{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_REFERENCE_TABLE}`
        ),
        this_meal AS (
            SELECT
                calories, protein_g, carbs_g, fat_g, fiber_g,
                vitamin_a_mcg, vitamin_c_mg, vitamin_d_mcg, vitamin_b12_mcg,
                magnesium_mg, iron_mg, calcium_mg
            FROM `{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_MEALS_TABLE}`
            WHERE meal_id = '{meal_id}'
        ),
        day_totals AS (
            SELECT
                SUM(calories)        AS calories,
                SUM(protein_g)       AS protein_g,
                SUM(carbs_g)         AS carbs_g,
                SUM(fat_g)           AS fat_g,
                SUM(fiber_g)         AS fiber_g,
                SUM(vitamin_a_mcg)   AS vitamin_a_mcg,
                SUM(vitamin_c_mg)    AS vitamin_c_mg,
                SUM(vitamin_d_mcg)   AS vitamin_d_mcg,
                SUM(vitamin_b12_mcg) AS vitamin_b12_mcg,
                SUM(magnesium_mg)    AS magnesium_mg,
                SUM(iron_mg)         AS iron_mg,
                SUM(calcium_mg)      AS calcium_mg
            FROM `{GCP_PROJECT_ID}.{BQ_DATASET}.{BQ_MEALS_TABLE}`
            WHERE meal_date = DATE('{for_date.isoformat()}')
              AND telegram_user_id = '{telegram_user_id}'
        )
        SELECT
            m.calories        AS meal_calories,
            m.protein_g       AS meal_protein_g,
            m.carbs_g         AS meal_carbs_g,
            m.fat_g           AS meal_fat_g,
            m.fiber_g         AS meal_fiber_g,
            m.vitamin_a_mcg   AS meal_vitamin_a_mcg,
            m.vitamin_c_mg    AS meal_vitamin_c_mg,
            m.vitamin_d_mcg   AS meal_vitamin_d_mcg,
            m.vitamin_b12_mcg AS meal_vitamin_b12_mcg,
            m.magnesium_mg    AS meal_magnesium_mg,
            m.iron_mg         AS meal_iron_mg,
            m.calcium_mg      AS meal_calcium_mg,
            d.calories        AS day_calories,
            d.protein_g       AS day_protein_g,
            d.carbs_g         AS day_carbs_g,
            d.fat_g           AS day_fat_g,
            d.fiber_g         AS day_fiber_g,
            d.vitamin_a_mcg   AS day_vitamin_a_mcg,
            d.vitamin_c_mg    AS day_vitamin_c_mg,
            d.vitamin_d_mcg   AS day_vitamin_d_mcg,
            d.vitamin_b12_mcg AS day_vitamin_b12_mcg,
            d.magnesium_mg    AS day_magnesium_mg,
            d.iron_mg         AS day_iron_mg,
            d.calcium_mg      AS day_calcium_mg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'calories')        AS lim_calories,
            (SELECT daily_limit FROM limits WHERE nutrient = 'protein_g')       AS lim_protein_g,
            (SELECT daily_limit FROM limits WHERE nutrient = 'carbs_g')         AS lim_carbs_g,
            (SELECT daily_limit FROM limits WHERE nutrient = 'fat_g')           AS lim_fat_g,
            (SELECT daily_limit FROM limits WHERE nutrient = 'fiber_g')         AS lim_fiber_g,
            (SELECT daily_limit FROM limits WHERE nutrient = 'vitamin_a_mcg')   AS lim_vitamin_a_mcg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'vitamin_c_mg')    AS lim_vitamin_c_mg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'vitamin_d_mcg')   AS lim_vitamin_d_mcg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'vitamin_b12_mcg') AS lim_vitamin_b12_mcg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'magnesium_mg')    AS lim_magnesium_mg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'iron_mg')         AS lim_iron_mg,
            (SELECT daily_limit FROM limits WHERE nutrient = 'calcium_mg')      AS lim_calcium_mg
        FROM this_meal m
        CROSS JOIN day_totals d
    """)

    with engine.connect() as conn:
        row = dict(conn.execute(sql).mappings().fetchone())

    def pct(val, lim):
        try:
            return round((val or 0.0) / lim * 100, 1) if lim else 0.0
        except (TypeError, ZeroDivisionError):
            return 0.0

    def v(val):
        return round(val or 0.0, 1)

    return {
        "meal": {
            "calories":        v(row["meal_calories"]),
            "protein_g":       v(row["meal_protein_g"]),
            "carbs_g":         v(row["meal_carbs_g"]),
            "fat_g":           v(row["meal_fat_g"]),
            "fiber_g":         v(row["meal_fiber_g"]),
            "vitamin_a_pct":   pct(row["meal_vitamin_a_mcg"],   row["lim_vitamin_a_mcg"]),
            "vitamin_c_pct":   pct(row["meal_vitamin_c_mg"],    row["lim_vitamin_c_mg"]),
            "vitamin_d_pct":   pct(row["meal_vitamin_d_mcg"],   row["lim_vitamin_d_mcg"]),
            "vitamin_b12_pct": pct(row["meal_vitamin_b12_mcg"], row["lim_vitamin_b12_mcg"]),
            "magnesium_pct":   pct(row["meal_magnesium_mg"],    row["lim_magnesium_mg"]),
            "iron_pct":        pct(row["meal_iron_mg"],         row["lim_iron_mg"]),
            "calcium_pct":     pct(row["meal_calcium_mg"],      row["lim_calcium_mg"]),
        },
        "day": {
            "calories":        v(row["day_calories"]),
            "protein_g":       v(row["day_protein_g"]),
            "carbs_g":         v(row["day_carbs_g"]),
            "fat_g":           v(row["day_fat_g"]),
            "fiber_g":         v(row["day_fiber_g"]),
            "vitamin_a_pct":   pct(row["day_vitamin_a_mcg"],   row["lim_vitamin_a_mcg"]),
            "vitamin_c_pct":   pct(row["day_vitamin_c_mg"],    row["lim_vitamin_c_mg"]),
            "vitamin_d_pct":   pct(row["day_vitamin_d_mcg"],   row["lim_vitamin_d_mcg"]),
            "vitamin_b12_pct": pct(row["day_vitamin_b12_mcg"], row["lim_vitamin_b12_mcg"]),
            "magnesium_pct":   pct(row["day_magnesium_mg"],    row["lim_magnesium_mg"]),
            "iron_pct":        pct(row["day_iron_mg"],         row["lim_iron_mg"]),
            "calcium_pct":     pct(row["day_calcium_mg"],      row["lim_calcium_mg"]),
        },
        "limits": {
            "calories":  v(row["lim_calories"]),
            "protein_g": v(row["lim_protein_g"]),
            "carbs_g":   v(row["lim_carbs_g"]),
            "fat_g":     v(row["lim_fat_g"]),
            "fiber_g":   v(row["lim_fiber_g"]),
        }
    }
