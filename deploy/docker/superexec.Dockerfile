ARG FLWR_VERSION=1.35.0
FROM flwr/superexec:${FLWR_VERSION}

USER root
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY silo_safe_federated ./silo_safe_federated
RUN python -m pip install --no-cache-dir .
USER app

ENTRYPOINT ["flower-superexec"]
