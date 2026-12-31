# Optional Polycalc runtime image for evaluating implementations on Linux.
# Not built or used automatically by the Python engines. See runtimes/README.md.
#
# Build:
#   docker build -t polycalc-runtime -f runtimes/docker/Dockerfile .
# Run (example, with isolation flags):
#   docker run --rm --network none --memory 1g --cpus 1 --pids-limit 256 \
#     -v "${PWD}:/work:ro" -w /work polycalc-runtime \
#     python3 tests/engine.py --lang python --no-gallery
#
# Toolchain versions come from Ubuntu packages and are not pinned for
# reproducible official benchmarks; pin versions/extend as needed.

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    DOTNET_CLI_TELEMETRY_OPTOUT=1 \
    DOTNET_NOLOGO=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

# Base utilities + Python (engine/reference) + Node.js/TypeScript
# + C/C++ + Rust + Java + .NET SDK.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        python3 \
        python3-psutil \
        nodejs \
        npm \
        gcc \
        g++ \
        libc6-dev \
        rustc \
        cargo \
        default-jdk-headless \
        dotnet-sdk-8.0 \
        bash \
        coreutils \
    && rm -rf /var/lib/apt/lists/*

# TypeScript implementation runs with Node's type stripping on modern Node;
# install typescript globally only if a manifest needs `tsc` (not required now).
# RUN npm install -g typescript

# Run as a non-root user by default; mount code read-only and provide a
# writable temp directory for builds.
RUN useradd --create-home --shell /bin/bash polycalc
USER polycalc
WORKDIR /work
