FROM python:3.13-slim

# System dependencies for WeasyPrint (Pango, Cairo, fonts)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libpangocairo-1.0-0 \
    libglib2.0-0t64 \
    libcairo2 \
    libfontconfig1 \
    libharfbuzz0b \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/media /app/staticfiles

# Pre-collect static files (WhiteNoise needs staticfiles.json at runtime)
RUN SECRET_KEY=build-dummy python manage.py collectstatic --noinput

EXPOSE 8080

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["sh", "/entrypoint.sh"]
