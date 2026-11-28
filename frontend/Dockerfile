# syntax=docker/dockerfile:1

# Stage 1: Build frontend
FROM node:26-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci --no-audit --no-fund

COPY . .

RUN npm run build


# Stage 2: Secure Nginx production image
FROM nginxinc/nginx-unprivileged:1-alpine3.24

USER root

RUN apk update \
    && apk upgrade --no-cache \
    && apk add --no-cache libxml2 \
    && rm -rf /var/cache/apk/*

COPY infrastructure-spa.conf /etc/nginx/conf.d/default.conf

COPY --from=build /app/dist /usr/share/nginx/html

USER nginx

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s \
    CMD wget -qO- http://127.0.0.1:8080/ >/dev/null || exit 1