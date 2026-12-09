FROM python:3.12-slim
WORKDIR /app
RUN useradd -m app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e . "psycopg[binary]"
USER app
EXPOSE 8000
CMD ["crm-pyme"]
