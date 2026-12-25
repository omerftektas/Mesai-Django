FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 mesai
COPY --chown=mesai:mesai . .
RUN mkdir -p /app/var /app/staticfiles && chown -R mesai:mesai /app/var /app/staticfiles
USER mesai
CMD ["sh", "deploy/start.sh"]
