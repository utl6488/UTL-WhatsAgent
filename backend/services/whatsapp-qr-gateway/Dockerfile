# syntax=docker/dockerfile:1
FROM node:20-slim AS base
WORKDIR /app
ENV NODE_ENV=production

# Install deps in a dedicated layer so rebuilds after code changes are fast.
FROM base AS deps
COPY package.json ./
RUN npm install --omit=dev --ignore-scripts

# Build layer: compile TypeScript.
FROM base AS build
COPY package.json tsconfig.json ./
# Install all deps (including dev) for the build step.
RUN npm install --ignore-scripts
COPY src ./src
RUN npm run build

# Runtime layer: copy compiled output + prod node_modules only.
FROM base AS runtime
COPY --from=deps /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist

EXPOSE 8081
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD node -e "fetch('http://localhost:8081/healthz').then(r=>process.exit(r.ok?0:1))" || exit 1

CMD ["node", "dist/main.js"]
