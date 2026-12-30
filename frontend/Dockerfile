FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .

# Sem estes dois, o `args: VITE_API_URL` do compose e ignorado e o build cai no
# frontend/.env (http://localhost:8000) -- o bundle de producao chama a maquina
# de quem abriu o navegador, e o proxy /api do nginx nunca e usado.
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
