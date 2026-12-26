# syntax=docker/dockerfile:1

FROM debian:bookworm-slim AS runtime

LABEL org.opencontainers.image.title="Wisecow Application" \
      org.opencontainers.image.description="Containerized Wisecow HTTP wisdom server using fortune-mod, cowsay, and netcat" \
      org.opencontainers.image.source="https://github.com/nyrahul/wisecow" \
      org.opencontainers.image.licenses="Apache-2.0"

# Avoid interactive prompts during package installation
ENV DEBIAN_FRONTEND=noninteractive \
    PATH="/usr/games:${PATH}" \
    SRVPORT=4499

# Install only required runtime dependencies and clean apt cache in one layer
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        bash \
        cowsay \
        fortune-mod \
        fortunes-min \
        netcat-openbsd \
        tini && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Create a dedicated non-root user and group
RUN groupadd --gid 10001 wisecow && \
    useradd --uid 10001 --gid wisecow --no-create-home --shell /usr/sbin/nologin wisecow

WORKDIR /app
RUN chown wisecow:wisecow /app

# Copy application source and ensure Unix line endings and executable permissions
COPY --chown=wisecow:wisecow wisecow.sh /app/wisecow.sh
RUN sed -i 's/\r$//' /app/wisecow.sh && \
    chmod 0755 /app/wisecow.sh

# Switch to non-root user (wisecow.sh creates the 'response' FIFO inside /app)
USER 10001:10001

EXPOSE 4499

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD ["bash", "-c", "nc -z -w 2 127.0.0.1 4499 || exit 1"]

# Use tini as PID 1 so SIGTERM/SIGINT cleanly stop the bash loop
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/app/wisecow.sh"]
