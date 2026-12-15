FROM python:3.12-alpine
RUN apk add --no-cache openssh-client \
    && addgroup -g 1000 publisher \
    && adduser -D -u 1000 -G publisher publisher
WORKDIR /app
COPY tools/ /app/tools/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 1000:1000
ENTRYPOINT ["python", "/app/tools/publish_maps.py"]
