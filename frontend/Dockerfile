# use node 22.22 alpine image
FROM node:22.22-alpine

# create work directory in app folder
WORKDIR /app

# install required packages for node image
RUN apk --no-cache add \
    openssh \
    g++ \
    make \
    python3 \
    git \
    chromium \
    nss \
    freetype \
    harfbuzz \
    ca-certificates \
    ttf-freefont \
    fontconfig \
    udev \
    libstdc++ \
    # Clean up apk cache to keep image size down
    && rm -rf /var/cache/apk/*


# copy over dependency files
COPY package.json /app/
COPY package-lock.json /app/
COPY nuxt.config.ts /app/
COPY tailwind.config.js /app/
COPY tsconfig.json /app/


# install all depencies
RUN npm ci && npm cache clean --force

# copy over all files to the work directory
ADD . /app

# build the project
RUN npm run build

# expose the host and port 3000 to the server
EXPOSE 3000

# run the app in development mode
ENTRYPOINT ["node", ".output/server/index.mjs", "--host", "0.0.0.0"]
