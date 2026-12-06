FROM python:3.12-slim

# Prevent Python from buffering logs
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Keep apt/playwright dependency installs non-interactive
ENV DEBIAN_FRONTEND=noninteractive

# System dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates \
       ffmpeg \
       unzip \
       gcc \
       libc6-dev \
       git \
       curl \
       procps \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/

# Deno is the JS runtime used by yt-dlp's EJS challenges
ENV DENO_INSTALL=/usr/local/deno
RUN mkdir -p $DENO_INSTALL && \
    curl -fsSL https://deno.land/install.sh | sh
ENV PATH=$DENO_INSTALL/bin:$PATH

# Dependency layer: copy only requirements first so code edits do not
# invalidate the (slow) pip install layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Headless Chromium for yt-dlp-getpot-wpc / nodriver PO-Token minting.
# Without a browser the WPC provider silently disables itself and YouTube
# "Sign in to confirm you're not a bot" cannot be solved inside the container.
RUN playwright install --with-deps chromium \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Application code last so the layers above stay cached
COPY . /app/

CMD ["python3", "-m", "VenomX"]
