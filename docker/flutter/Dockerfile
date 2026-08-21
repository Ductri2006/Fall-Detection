FROM ghcr.io/cirruslabs/flutter@sha256:46691e311715845de03a3ba4753a475476936805b29431b1f00f1816981033f8

USER root

ENV PUB_CACHE=/opt/flutter-pub-cache \
    GRADLE_USER_HOME=/opt/gradle-cache \
    FLUTTER_VERSION=3.44.8

WORKDIR /workspace

COPY docker/flutter/check.sh /usr/local/bin/flutter-check
RUN git -C /sdks/flutter fetch --depth 1 origin refs/tags/3.44.8:refs/tags/3.44.8 \
    && git -C /sdks/flutter checkout --detach 3.44.8 \
    && flutter precache --android \
    && flutter --version | grep 'Flutter 3.44.8' \
    && chmod +x /usr/local/bin/flutter-check \
    && mkdir -p "$PUB_CACHE" "$GRADLE_USER_HOME"

ENTRYPOINT ["/usr/local/bin/flutter-check"]
