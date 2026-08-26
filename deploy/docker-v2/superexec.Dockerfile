ARG FLWR_VERSION=1.35.0
FROM flwr/superexec:${FLWR_VERSION}

USER root
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY silo_safe_federated_v2 ./silo_safe_federated_v2

RUN python -m pip install --no-cache-dir uv==0.11.33 \
    && uv export --frozen --no-dev --no-emit-project --no-hashes \
       --format requirements-txt --output-file /tmp/requirements.txt \
    && python -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && python -m pip install --no-cache-dir --no-deps .

ENV SILOSAFE_NLI_MODEL_DIR=/opt/silo-safe/nli-model
RUN python -m silo_safe_federated_v2.bake_nli \
    && chown -R app:app /opt/silo-safe

ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    TOKENIZERS_PARALLELISM=false \
    SILOSAFE_NLI_THREADS=2
RUN python -m silo_safe_federated_v2.nli

USER app
ENTRYPOINT ["flower-superexec"]
