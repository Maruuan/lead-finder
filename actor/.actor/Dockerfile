# Official Apify Python base image (Python 3.12, non-root user `myuser`,
# workdir /usr/src/app, default CMD `python -m src`). The SDK is not
# preinstalled, so it comes from requirements.txt (exported from uv.lock).
FROM apify/actor-python:3.12

COPY --chown=myuser:myuser requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=myuser:myuser src ./src

USER myuser
CMD ["python", "-m", "src"]
