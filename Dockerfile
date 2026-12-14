FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Cài thư viện hệ thống cần thiết cho healthcheck và trình điều khiển PostgreSQL
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt psycopg2-binary

COPY .streamlit ./.streamlit
COPY xu_ly_du_lieu ./xu_ly_du_lieu
COPY truy_van_sql ./truy_van_sql
COPY giao_dien ./giao_dien
COPY lap_lich_airflow ./lap_lich_airflow

RUN mkdir -p /app/du_lieu

EXPOSE 8501

# Kiểm tra tình trạng hoạt động của Streamlit định kỳ
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "giao_dien/ung_dung.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
