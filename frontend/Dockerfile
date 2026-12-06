FROM oven/bun:1.3.14 AS bun

FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY --from=bun /usr/local/bin/bun /usr/local/bin/bun
COPY package.json bun.lock bunfig.toml ./
RUN bun install --frozen-lockfile
COPY . .
# VITE_APP_ENV=production (build arg) removes the Демо mode from the bundle's behaviour; empty keeps it for local runs
ARG VITE_APP_ENV=
RUN VITE_APP_ENV=$VITE_APP_ENV VITE_API_MODE=real VITE_API_URL=/api/v1 NITRO_PRESET=node-server bun run build

FROM node:24-bookworm-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production HOST=0.0.0.0 PORT=8080
COPY --from=build /app/.output ./.output
USER node
EXPOSE 8080
CMD ["node", ".output/server/index.mjs"]
