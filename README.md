# nutrient_bot

A Telegram bot that logs meals via photos or text descriptions, analyses macros and micronutrients using AI vision, stores everything in BigQuery, and recommends what to eat for the rest of the day.
Runs on Google Cloud Run — serverless, always available, essentially free at personal scale.

---

## For the end user

### Goal

nutrient_bot helps you track your daily nutrition without any manual data entry. Take a photo of your meal (or just describe it in text), and nutrient_bot instantly logs the nutrients, shows how the meal fits into your day, and suggests what to eat next to meet your daily targets.

### How to access
In Telegram you can search for: @koraycan_bot. \
Alternatively, you can use this link: [https://t.me/koraycan_bot](https://t.me/koraycan_bot)

### How a typical interaction looks

```
You: [sends a photo of lunch]
nutrient_bot: ✅ Meal logged — Chicken rice bowl, ~650 kcal
              📊 This meal: 42 g protein, 70 g carbs, 18 g fat
              📅 Today so far: 1100 kcal (55% of daily)
              🔬 Micronutrients: Vitamin A 30%, Iron 25% ...
              💡 Based on today so far: you're low on calcium and fiber — consider a yogurt or a salad for dinner.
```

Everything is tracked per user — nutrient_bot handles multiple people independently in the same chat or group.

### Commands

| What you send | What happens |
|---|---|
| `/start` | Welcome message and quick-start instructions |
| `/today` | Shows your nutrient progress vs daily limits for today, with a colour-coded bar (🟩 ≥80%, 🟨 ≥40%, 🟥 <40%) for each nutrient |
| `/recommend` | nutrient_bot suggests what to eat for the rest of the day based on your current gaps |
| A photo | Logs the meal — AI analyses the image and returns macros + micronutrients |
| A photo with a caption | Caption is used as extra context for the analysis (e.g. "this is a large portion" or "no dressing") |
| A text description | Logs the meal by description alone — e.g. "a bowl of oatmeal with banana and honey" |

### What nutrient_bot tracks

**Macros:** Calories, Protein, Carbs, Fat, Fiber

**Micronutrients:** Vitamin A, Vitamin C, Vitamin D, Vitamin B12, Magnesium, Iron, Calcium

### Daily limits and how they are applied

The default daily limits are based on WHO/FDA recommended daily values for an adult woman (~35 years, ~65 kg, moderately active):

| Nutrient | Default limit |
|---|---|
| Calories | 2000 kcal |
| Protein | 50 g |
| Carbs | 275 g |
| Fat | 78 g |
| Fiber | 28 g |
| Vitamin A | 700 mcg |
| Vitamin C | 75 mg |
| Vitamin D | 15 mcg |
| Vitamin B12 | 2.4 mcg |
| Magnesium | 315 mg |
| Iron | 18 mg |
| Calcium | 1000 mg |

Limits reset at midnight every day (based on the date the meal was logged, in UTC).

### Specific conditions and constraints

**Sending two meals quickly in succession:** Both are logged independently and both count. The second reply will already include the first meal in "today so far". There is no debounce or merge — each message triggers a separate log entry.

**Can you overwrite or edit a logged meal?** No. There is no edit or delete command. Every submission adds a new row. If you log the wrong thing, it will simply inflate your daily totals. You can correct the data directly in BigQuery if needed.

**What if the photo is unclear?** nutrient_bot will still attempt an estimate and will report a lower confidence level in the reply. It will warn you if it cannot parse the response at all and ask for a clearer image.

**What if you send a non-food photo or a random text message?** nutrient_bot will attempt to treat it as a meal description. If no nutrition data can be extracted (e.g. the image is clearly not food), it will return a parse error and ask you to try again.

**Daily input limit:** Each user can log up to **50 meals per day**. If you hit the limit, nutrient_bot will tell you and block further logging until the next day. This is a hard cap to prevent runaway API costs.

**No history or editing across days:** `/today` only shows the current calendar day. There is no `/yesterday` or date-range query from the bot interface — you would need to query BigQuery directly for historical data.

---

## For developers — deployment

### Architecture overview

```
User sends message on Telegram
        ↓
Telegram POSTs to your Cloud Run webhook URL  ← bot wakes up
        ↓
vision.py    →  AI analyses photo/text → structured JSON nutrients
        ↓
bigquery.py  →  writes meal_logs row, queries daily totals vs limits
        ↓
recommender.py → AI reads today's gaps → personalised recommendations
        ↓
Telegram reply  ← bot sends results, then goes back to sleep
```

Cloud Run runs on **webhook mode** — Telegram pushes messages to your HTTPS URL, so the server only wakes up when there is a message. No always-on process needed.

### Files

| File | Purpose |
|---|---|
| `bot.py` | Flask server + all Telegram handlers |
| `vision.py` | AI vision call → nutrient JSON |
| `text_handler.py` | AI text call → nutrient JSON (for text-only descriptions) |
| `bigquery.py` | SQLAlchemy ORM, table setup, daily gap query |
| `recommender.py` | AI text call → recommendations |
| `config.py` | All env vars + WHO/FDA nutrient limits |
| `openai_costs.py` | Token cost utilities |
| `Dockerfile` | Container definition for Cloud Run |
| `deploy.sh` | One-command build + deploy + webhook registration |

### Prerequisites

- [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) installed and authenticated (`gcloud auth login`)
- [Docker](https://docs.docker.com/get-docker/) installed and running
- GCP project with BigQuery and Cloud Run APIs enabled
- Telegram bot token — create one via [@BotFather](https://t.me/BotFather)
- OpenAI API key

### Step 1 — Enable GCP APIs

```bash
gcloud services enable run.googleapis.com bigquery.googleapis.com \
  bigquerystorage.googleapis.com containerregistry.googleapis.com \
  --project YOUR_PROJECT_ID
```

### Step 2 — Grant Cloud Run access to BigQuery

Cloud Run uses the Compute Engine default service account. Give it BigQuery permissions:

```bash
# Find your project number
gcloud projects describe YOUR_PROJECT_ID --format="value(projectNumber)"

# Grant BigQuery access (replace PROJECT_NUMBER)
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/bigquery.dataEditor"

gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/bigquery.jobUser"
```

### Step 3 — Configure deploy.sh

Open `deploy.sh` and set your project ID and region at the top:

```bash
PROJECT_ID="your-gcp-project-id"
REGION="europe-west1"   # or us-central1, asia-east1, etc.
```

### Step 4 — Generate a webhook secret

```bash
python -c "import secrets; print(secrets.token_hex(32))"
# copy the output — you'll use it in the next step
```

This secret is part of your webhook URL path. It prevents random internet traffic from hitting your endpoint.

### Step 5 — Set environment variables and deploy

```bash
export TELEGRAM_BOT_TOKEN="your-token"
export OPENAI_API_KEY="sk-..."
export WEBHOOK_SECRET="your-generated-secret"
export GCP_PROJECT_ID="your-gcp-project-id"
export BQ_DATASET="nutrition"
export DAILY_CALORIE_TARGET="2000"   # optional, defaults to 2000

chmod +x deploy.sh
./deploy.sh
```

`deploy.sh` does four things automatically:
1. Builds the Docker image
2. Pushes it to Google Container Registry
3. Deploys it to Cloud Run with the env vars set above
4. Registers the webhook URL with Telegram

### Step 6 — Verify

```bash
# Check the webhook is registered correctly
curl "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getWebhookInfo"

# Check Cloud Run is healthy
curl "$(gcloud run services describe nutrition-bot \
  --region europe-west1 --format 'value(status.url)')/health"
```

Then open Telegram, find your bot, and send `/start`.

### Redeploying after code changes

```bash
./deploy.sh
```

The webhook URL does not change between deploys.

### Customising nutrient limits

Edit `DAILY_LIMITS` in `config.py` before deploying. The values are seeded into BigQuery's `daily_limits` table on first boot. To change them after first deployment, update the `daily_limits` table directly in the BigQuery Console (or redeploy — the seeder only inserts rows that don't already exist, so you'd need to delete the existing rows first to re-seed).

### Cost estimate (2 users, ~4 meals/day)

| Component | Monthly cost |
|---|---|
| AI vision (~250 photos/month) | ~$0.75 |
| AI recommendations (text only) | ~$0.50 |
| Cloud Run (within free tier) | $0.00 |
| BigQuery storage + queries | < $0.10 |
| **Total** | **~$1.35/month** |
