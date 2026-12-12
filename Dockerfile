ARG NODE_IMAGE=node@sha256:048ed02c5fd52e86fda6fbd2f6a76cf0d4492fd6c6fee9e2c463ed5108da0e34
FROM ${NODE_IMAGE}
RUN apt-get update && apt-get install -y --no-install-recommends chromium git python3 python3-matplotlib ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /bench
COPY package.json package-lock.json ./
RUN npm ci
COPY runner ./runner
COPY analysis ./analysis
COPY configs ./configs
ENV CHROME=/usr/bin/chromium
