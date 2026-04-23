FROM --platform=linux/amd64 python:3.11-slim

# Set working directory
WORKDIR /app

# Install dependencies first (cached layer if requirements don't change)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Cloud Run sets PORT automatically; Flask reads it in bot.py
ENV PORT=8080

# Run the Flask app
CMD ["python", "bot.py"]
