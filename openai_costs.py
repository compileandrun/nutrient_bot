"""
OpenAI API Cost Fetcher
-----------------------
Fetches organization cost data from the OpenAI API.
Accepts a human-readable date, converts to Unix timestamp,
and stores the result in a pandas DataFrame.
Usage:
    python openai_costs.py --start 2024-11-01
    python openai_costs.py --start 2024-11-01 --end 2024-11-30 --limit 100
    python openai_costs.py --start 2024-11-01 --bucket_width 1d
Requirements:
    pip install requests pandas python-dotenv
"""
import os
import argparse
import requests
import pandas as pd
from datetime import datetime, timezone
from dotenv import load_dotenv  # optional: load from .env file

# Load .env file if present (OPENAI_ADMIN_KEY=sk-admin-...)
load_dotenv()

def to_unix(date_str: str) -> int:
    """Convert a date string (YYYY-MM-DD) to a Unix timestamp (UTC midnight)."""
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return int(dt.timestamp())

def fetch_costs(start_date: str, end_date: str = None, limit: int = 100, bucket_width: str = "1d") -> pd.DataFrame:
    api_key = os.getenv("OPENAI_ADMIN_KEY")
    if not api_key:
        raise EnvironmentError(
            "OPENAI_ADMIN_KEY not found. Set it as an environment variable or add it to a .env file."
        )

    start_time = to_unix(start_date)
    print(f"  Start date : {start_date}  →  Unix: {start_time}")

    params = {
        "start_time": start_time,
        "limit": limit,
        "bucket_width": bucket_width,
    }

    if end_date:
        end_time = to_unix(end_date)
        params["end_time"] = end_time
        print(f"  End date   : {end_date}  →  Unix: {end_time}")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    print(f"\nFetching costs from OpenAI API...")
    response = requests.get(
        "https://api.openai.com/v1/organization/costs",
        headers=headers,
        params=params,
    )

    if response.status_code != 200:
        raise Exception(f"API error {response.status_code}: {response.text}")

    data = response.json()

    # Parse the response into rows
    rows = []
    for bucket in data.get("data", []):
        start_ts = bucket.get("start_time")
        end_ts   = bucket.get("end_time")
        for result in bucket.get("results", []):
            rows.append({
                "period_start"     : datetime.fromtimestamp(start_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if start_ts else None,
                "period_end"       : datetime.fromtimestamp(end_ts,   tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if end_ts   else None,
                "start_unix"       : start_ts,
                "end_unix"         : end_ts,
                "project_id"       : result.get("project_id"),
                "model"            : result.get("model"),
                "operation"        : result.get("operation"),
                "amount_value"     : result.get("amount", {}).get("value"),
                "amount_currency"  : result.get("amount", {}).get("currency"),
                "input_tokens"     : result.get("input_tokens"),
                "output_tokens"    : result.get("output_tokens"),
                "total_tokens"     : (result.get("input_tokens") or 0) + (result.get("output_tokens") or 0),
            })

    if not rows:
        print("No cost data returned for the given date range.")
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    # Cast numeric columns
    for col in ["amount_value", "input_tokens", "output_tokens", "total_tokens"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df

def main():
    parser = argparse.ArgumentParser(description="Fetch OpenAI API cost data into a pandas DataFrame.")
    parser.add_argument("--start",        required=True,  help="Start date in YYYY-MM-DD format")
    parser.add_argument("--end",          default=None,   help="End date in YYYY-MM-DD format (optional)")
    parser.add_argument("--limit",        type=int, default=100, help="Max number of buckets to return (default: 100)")
    parser.add_argument("--bucket_width", default="1d",   help="Bucket width: 1m, 1h, or 1d (default: 1d)")
    parser.add_argument("--output",       default=None,   help="Optional: save results to a CSV file path")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"  OpenAI Cost Fetcher")
    print(f"{'='*50}")

    df = fetch_costs(
        start_date=args.start,
        end_date=args.end,
        limit=args.limit,
        bucket_width=args.bucket_width,
    )

    if df.empty:
        return

    print(f"\n✅ Retrieved {len(df)} row(s)\n")
    print(df.to_string(index=False))

    # Summary
    print(f"\n{'='*50}")
    print(f"  Summary")
    print(f"{'='*50}")
    print(f"  Total cost   : {df['amount_value'].sum():.6f} {df['amount_currency'].iloc[0] if 'amount_currency' in df.columns else ''}")
    print(f"  Total tokens : {int(df['total_tokens'].sum()):,}")

    if "model" in df.columns:
        print(f"\n  Cost by model:")
        model_summary = df.groupby("model")["amount_value"].sum().sort_values(ascending=False)
        for model, cost in model_summary.items():
            print(f"    {model:<40} ${cost:.6f}")

    # Optionally save to CSV
    if args.output:
        df.to_csv(args.output, index=False)
        print(f"\n💾 Saved to {args.output}")

    return df

if __name__ == "__main__":
    main()
