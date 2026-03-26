FROM node:20-alpine
WORKDIR /app/pallet_analyzer/web_next
COPY . /app
RUN npm ci
EXPOSE 3000
CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0", "--port", "3000"]
