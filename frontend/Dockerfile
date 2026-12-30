FROM oven/bun:1.3.14@sha256:e10577f0db68676a7024391c6e5cb4b879ebd17188ab750cf10024a6d700e5c4 AS bun

FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS build
WORKDIR /app
COPY --from=bun /usr/local/bin/bun /usr/local/bin/bun
COPY package.json bun.lock bunfig.toml ./
RUN bun install --frozen-lockfile
COPY . .
# VITE_APP_ENV=production (build arg) turns off the mock API and the synthetic statement; empty keeps them for local runs
ARG VITE_APP_ENV=
# Google Analytics 4 measurement id (G-XXXXXXXXXX); empty: nothing of Google Analytics is loaded
ARG VITE_GA_ID=
RUN VITE_APP_ENV=$VITE_APP_ENV VITE_GA_ID=$VITE_GA_ID VITE_API_MODE=real VITE_API_URL=/api/v1 NITRO_PRESET=node-server bun run build

FROM node:24-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS runtime
WORKDIR /app
ENV NODE_ENV=production HOST=0.0.0.0 PORT=8080
# security fixes Debian released after the pinned base image
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
# the server needs only node: the tar bundled in npm fails the image scan
RUN rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
    /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn-*
COPY --from=build /app/.output ./.output
USER node
EXPOSE 8080
CMD ["node", ".output/server/index.mjs"]
