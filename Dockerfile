# syntax=docker/dockerfile:1
# NfoForge in a container, for a server with no desktop (Unraid, a seedbox, a NAS). With no command
# it serves the web UI on 8766; given one, it runs the command line. Carries the command line, its
# full-screen interface (Textual), the web UI and the tools it runs: FFmpeg and FFprobe, FrameForge,
# bdinfo-rs, mkbrr, dovi_tool, hdr10plus_tool and rclone. See docs/view/cli/docker.md.
#   docker build -t nfoforge .
#   docker run -d -p 8766:8766 -v /mnt/user/appdata/nfoforge:/config -v /mnt/user/data:/data nfoforge
#   docker run --rm -it -v /mnt/user/appdata/nfoforge:/config -v /mnt/user/data:/data nfoforge upload PATH ...

ARG PYTHON_IMAGE=python:3.13.15-slim-trixie
# static FFmpeg with zimg, which FrameForge's tonemapping (zscale) needs
ARG FFMPEG_IMAGE=mwader/static-ffmpeg:9.1-1
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.9
ARG NODE_IMAGE=node:24-slim

FROM ${FFMPEG_IMAGE} AS ffmpeg
FROM ${UV_IMAGE} AS uv

# --- the release binaries, checked against their sums ---
FROM debian:trixie-slim AS tools
ARG FRAMEFORGE_VERSION=3.0.1
ARG FRAMEFORGE_SHA256=b9478bf86f1b8e887e66d5b111a8bc2e6c9161453e4c3ea13b72b21467c905a4
ARG BDINFO_VERSION=5.0.0
ARG BDINFO_SHA256=1533c1abdc88fc557b50a6cee6255d1769b7d5998581a64a2417f3f1a8a0c184
ARG MKBRR_VERSION=1.30.0
ARG MKBRR_SHA256=d64d3783b1cd3c7a493aef33b26fa9ee623217cad373c084b6916909a3d5bf09
ARG DOVI_TOOL_VERSION=2.3.4
ARG DOVI_TOOL_SHA256=1844258e13c26607b32224bf1fa82b595d3b35949f5467405fda560daad32b3f
ARG HDR10PLUS_TOOL_VERSION=1.7.2
ARG HDR10PLUS_TOOL_SHA256=06385f37a639d61ba21d4be3150c863846933bc3b58110e094d8fc8f1c2249f2
ARG RCLONE_VERSION=1.76.1
ARG RCLONE_SHA256=76e009a1d5d9325eeec3f9e0f6140c48f7b06a8cc66cec4d8ce8f1024ffa6c31
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /dl
RUN set -eux; \
    fetch() { curl -fsSL -o "$1" "$2"; echo "$3  $1" | sha256sum -c -; }; \
    fetch ff.tar.gz "https://github.com/jessielw/FrameForge/releases/download/${FRAMEFORGE_VERSION}/FrameForge-${FRAMEFORGE_VERSION}-linux-x64.tar.gz" "${FRAMEFORGE_SHA256}"; \
    fetch bd.tar.gz "https://github.com/agentjp/bdinfo-rs/releases/download/v${BDINFO_VERSION}/bdinfo-rs-x86_64-unknown-linux-musl.tar.gz" "${BDINFO_SHA256}"; \
    fetch mk.tar.gz "https://github.com/autobrr/mkbrr/releases/download/v${MKBRR_VERSION}/mkbrr_${MKBRR_VERSION}_linux_x86_64.tar.gz" "${MKBRR_SHA256}"; \
    fetch dv.tar.gz "https://github.com/quietvoid/dovi_tool/releases/download/${DOVI_TOOL_VERSION}/dovi_tool-${DOVI_TOOL_VERSION}-x86_64-unknown-linux-musl.tar.gz" "${DOVI_TOOL_SHA256}"; \
    fetch hp.tar.gz "https://github.com/quietvoid/hdr10plus_tool/releases/download/${HDR10PLUS_TOOL_VERSION}/hdr10plus_tool-${HDR10PLUS_TOOL_VERSION}-x86_64-unknown-linux-musl.tar.gz" "${HDR10PLUS_TOOL_SHA256}"; \
    fetch rc.zip "https://github.com/rclone/rclone/releases/download/v${RCLONE_VERSION}/rclone-v${RCLONE_VERSION}-linux-amd64.zip" "${RCLONE_SHA256}"; \
    mkdir -p /out; \
    tar xzf ff.tar.gz --strip-components=1 -C /out "FrameForge-${FRAMEFORGE_VERSION}-linux-x64/frameforge"; \
    tar xzf bd.tar.gz --strip-components=1 -C /out bdinfo-rs-x86_64-unknown-linux-musl/bdinfo-rs; \
    tar xzf mk.tar.gz -C /out mkbrr; \
    tar xzf dv.tar.gz -C /out ./dovi_tool; \
    tar xzf hp.tar.gz -C /out ./hdr10plus_tool; \
    unzip -q -j rc.zip "rclone-v${RCLONE_VERSION}-linux-amd64/rclone" -d /out; \
    chmod 0755 /out/*

# --- the web UI, built to static files the server serves ---
FROM ${NODE_IMAGE} AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# --- NfoForge ---
FROM ${PYTHON_IMAGE}
LABEL org.opencontainers.image.title="NfoForge" \
      org.opencontainers.image.description="NfoForge's web UI and command line, with FFmpeg, FrameForge, bdinfo-rs, mkbrr, dovi_tool, hdr10plus_tool and rclone" \
      org.opencontainers.image.source="https://github.com/jesterr0/NfoForge" \
      org.opencontainers.image.licenses="GPL-3.0-or-later"

# libpsl is what pymediainfo's MediaInfo library is linked to and does not bring along;
# fontconfig and a font are what FFmpeg draws the labels of comparison screenshots with;
# tini reaps the tools' processes and passes Ctrl+C on; nano is `nfoforge config edit`'s editor
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates fontconfig fonts-dejavu-core libpsl5t64 tini nano \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/
# without a font FFmpeg draws no text and still succeeds, so its log is checked for the font it chose
RUN printf '1\n00:00:00,000 --> 00:00:09,000\nSource\n' > /tmp/label.srt \
    && ffmpeg -f lavfi -i color=s=320x180 -vf subtitles=filename=/tmp/label.srt -frames:v 1 -f null - 2>&1 \
        | grep -E 'fontselect: .* -> /' \
    && rm /tmp/label.srt
COPY --from=tools /out/ /usr/local/bin/
COPY --from=uv /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
# dependencies first, so a code change does not reinstall them
COPY pyproject.toml uv.lock ./
COPY packages/nfotokens/pyproject.toml packages/nfotokens/
RUN uv sync --locked --no-dev --extra tui --extra server --no-install-workspace
COPY . .
COPY --from=web /web/dist /app/web/dist
RUN uv sync --locked --no-dev --extra tui --extra server \
    && chmod -R a+rX /app /opt/venv
# a library MediaInfo misses shows only once a file is read, so it is loaded here
RUN /opt/venv/bin/python -c "from pymediainfo import MediaInfo; assert MediaInfo.can_parse()"

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY docker/config_permissions.py /usr/local/lib/nfoforge/config_permissions.py
RUN chmod 0755 /usr/local/bin/entrypoint.sh

# Everything the user owns (profiles, credentials, plugins, jobs, logs, tools of their own) is in
# /config; media goes in /data. The web UI (8766) and the review page (8765) are served on every
# address so a published port reaches them.
ENV PATH="/opt/venv/bin:${PATH}" \
    NFOFORGE_DATA_DIR=/config \
    RCLONE_CONFIG=/config/rclone/rclone.conf \
    NFOFORGE_REVIEW_HOST=0.0.0.0 \
    NFOFORGE_HOST=0.0.0.0 \
    HOME=/tmp/home \
    EDITOR=nano \
    TERM=xterm-256color \
    PUID=99 \
    PGID=100 \
    UMASK=022
VOLUME ["/config"]
EXPOSE 8766 8765
WORKDIR /data
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
CMD ["serve"]
