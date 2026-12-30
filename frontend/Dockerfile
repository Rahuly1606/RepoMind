FROM node:22.16.0-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY app app
COPY tsconfig.json next.config.mjs ./
ENV BACKEND_URL=http://backend:8080 NEXT_TELEMETRY_DISABLED=1
RUN npm run build
FROM node:22.16.0-alpine
WORKDIR /app
COPY --from=build /app ./
ENV BACKEND_URL=http://backend:8080 NEXT_TELEMETRY_DISABLED=1
USER node
CMD ["node_modules/.bin/next","start","-H","0.0.0.0"]
