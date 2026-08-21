FROM ghcr.io/cirruslabs/flutter:3.44.8

USER root

ENV PUB_CACHE=/opt/flutter-pub-cache \
    GRADLE_USER_HOME=/opt/gradle-cache

WORKDIR /workspace

COPY docker/flutter/check.sh /usr/local/bin/flutter-check
RUN chmod +x /usr/local/bin/flutter-check \
    && mkdir -p "$PUB_CACHE" "$GRADLE_USER_HOME"

ENTRYPOINT ["/usr/local/bin/flutter-check"]
