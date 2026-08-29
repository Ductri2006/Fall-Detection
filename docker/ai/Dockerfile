# syntax=docker/dockerfile:1.7
FROM python:3.11.13-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/huggingface-cache

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        ffmpeg \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

FROM base AS cpu
COPY docker/ai/requirements-cpu.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --requirement /tmp/requirements.txt
ENV EXPECT_CUDA=0

FROM base AS gpu
COPY docker/ai/requirements-gpu.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --requirement /tmp/requirements.txt
ENV EXPECT_CUDA=1
