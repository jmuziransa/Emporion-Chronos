# The Node sidecar (tier 2) — AGPL glue over the unmodified LuxAlgo cores.
# The cores are vendored at assistance/ (D30) and loaded through their
# built bundle; nothing here patches them.
FROM node:22-alpine

WORKDIR /srv
COPY sidecar/package.json sidecar/server.js ./
COPY assistance/PineTS/dist/pinets.dev.cjs /srv/assistance/PineTS/dist/pinets.dev.cjs

ENV SIDECAR_PORT=7777
# localhost-only inside the compose network: the Python core is the sole client
EXPOSE 7777
CMD ["node", "server.js"]
