# syntax=docker/dockerfile:1.7

##############################
# 1. Builder stage           #
##############################
FROM node:22-alpine AS builder

# Build-time tools only
RUN apk add --no-cache \
    g++ \
    make \
    python3 \
    git

WORKDIR /app

# Install deps with good cache usage
COPY package.json package-lock.json ./
COPY nuxt.config.ts tailwind.config.js tsconfig.json ./

# Install ALL deps (incl. dev) for build
RUN npm ci && npm cache clean --force

# Copy the rest of the source
COPY . .

# Build Nuxt & then drop dev deps
RUN npm run build && npm prune --omit=dev

##############################
# 2. Runtime stage           #
##############################
FROM node:22-alpine AS runtime

# Only runtime libraries here
# Keep Chromium & fonts *only* if you actually need them for SSR/Puppeteer
RUN apk add --no-cache \
    chromium \
    nss \
    freetype \
    harfbuzz \
    ca-certificates \
    ttf-freefont \
    fontconfig \
    udev \
    libstdc++ \
  && rm -rf /var/cache/apk/*

WORKDIR /app

ENV NODE_ENV=production \
    # Nitro / Nuxt usually respect PORT / HOST
    PORT=3000 \
    HOST=0.0.0.0

# Copy built output and runtime deps only
COPY --from=builder /app/.output ./.output
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/package-lock.json ./package-lock.json

EXPOSE 3000

# Production server
CMD ["node", ".output/server/index.mjs"]