FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

# Install Node.js (for agent-browser) and curl (for Docker healthcheck), plus uv.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    gnupg \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

# Install agent-browser and Chromium (Chrome for Testing on amd64; Debian chromium on arm64).
RUN npm install -g agent-browser \
    && if [ "$(uname -m)" = "aarch64" ]; then \
         apt-get update && apt-get install -y --no-install-recommends chromium && rm -rf /var/lib/apt/lists/*; \
       else \
         agent-browser install --with-deps; \
       fi

# Copy dependency manifest and install Python dependencies.
COPY pyproject.toml ./
RUN uv pip install --system --no-cache -r pyproject.toml

# Copy application source.
COPY src ./src

RUN mkdir -p /profiles/default

EXPOSE 8787

CMD ["uvicorn", "main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8787"]
