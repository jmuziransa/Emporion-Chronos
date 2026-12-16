# The Node sidecar (tier 2) — AGPL glue over the unmodified LuxAlgo cores.
# The cores are vendored at assistance/ (D30) and built here from their
# unmodified source; nothing patches them.
FROM node:22-alpine AS core-build
WORKDIR /core
COPY assistance/PineTS/package*.json ./
RUN npm ci --no-audit --no-fund
COPY assistance/PineTS/ ./
RUN npm run generate:ta-index && npm run generate:math-index && npm run build:dev:cjs

FROM node:22-alpine
WORKDIR /srv
COPY sidecar/package.json sidecar/server.js ./
COPY --from=core-build /core/dist/pinets.dev.cjs /srv/assistance/PineTS/dist/pinets.dev.cjs

ENV SIDECAR_PORT=7777
# localhost-only inside the compose network: the Python core is the sole client
EXPOSE 7777
CMD ["node", "server.js"]
