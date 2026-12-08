FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# security fixes Debian released after the pinned base image
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
# pip goes away after the install: the server does not need it, and the libraries bundled in it
# (msgpack, urllib3, setuptools) fail the image scan
RUN pip install --no-cache-dir --require-hashes -r requirements.txt && pip uninstall -y pip
COPY app ./app
# the server runs without root: only data/ is writable for it, the code is not
RUN useradd --system --uid 10001 --no-create-home app && mkdir -p data && chown app data
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header"]
