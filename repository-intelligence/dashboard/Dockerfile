FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir streamlit==1.51.0 psycopg2-binary==2.9.11
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp PYTHONPATH=/app:/project
USER 10001
CMD ["streamlit","run","app.py","--server.address=0.0.0.0","--server.headless=true","--browser.gatherUsageStats=false","--server.fileWatcherType=none","--client.showErrorDetails=none"]
