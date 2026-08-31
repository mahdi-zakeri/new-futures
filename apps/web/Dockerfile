FROM docker.arvancloud.ir/node:20-alpine AS deps
WORKDIR /web
COPY apps/web/package.json /web/package.json
RUN npm install

FROM docker.arvancloud.ir/node:20-alpine AS build
WORKDIR /web
COPY --from=deps /web/node_modules ./node_modules
COPY apps/web /web
ARG BUILD_ID=vol-expansion-v1
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
RUN npm run build

FROM docker.arvancloud.ir/node:20-alpine
WORKDIR /web
ENV NODE_ENV=production
COPY --from=build /web ./
EXPOSE 3000
CMD ["npm", "run", "start"]
