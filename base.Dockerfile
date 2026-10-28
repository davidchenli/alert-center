# This is your custom base image.
# It is based on the official Python image and adds the Google Cloud SDK.
# Build this image once and push it to your registry.
FROM python:3.11-slim

# Install Google Cloud SDK and kubectl
USER root
# TARGETARCH is automatically supplied by buildx, e.g., amd64, arm64
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gnupg \
    && echo "deb [arch=${TARGETARCH} signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" > /etc/apt/sources.list.d/google-cloud-sdk.list \
    && curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg \
    && apt-get update && apt-get install -y --no-install-recommends \
    google-cloud-cli \
    google-cloud-cli-gke-gcloud-auth-plugin \
    kubectl \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
