FROM node:24-alpine AS build

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine

COPY --from=build /app/dist /usr/share/nginx/html
<<<<<<< HEAD
COPY nginx.conf /etc/nginx/conf.d/default.conf
=======
COPY nginx.conf /etc/nginx/radar.conf.template
COPY --chmod=755 docker-entrypoint.d/40-radar-upstream.sh /docker-entrypoint.d/40-radar-upstream.sh
>>>>>>> origin/develop

USER 101:101
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
