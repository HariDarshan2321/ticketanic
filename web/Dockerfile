FROM node:24-slim AS deps
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM node:24-slim AS build
RUN corepack enable
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
# API URLs come from deploy.env (scripts/deploy-web.sh); an ENV here would override .env.production.
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN if [ -f deploy.env ]; then cp deploy.env .env.production; fi && pnpm build

FROM node:24-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
# Standalone output leaves out public/; the mic worklet lives there.
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
