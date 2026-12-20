# SPDX-License-Identifier: GPL-3.0-or-later
# FART Racer web demo: the game is compiled to WebAssembly in the first stage,
# the second one is nginx with the static page and nothing else.

FROM emscripten/emsdk:7.0.5 AS build
WORKDIR /src
COPY Makefile ./
COPY upstream upstream
COPY src src
COPY web web
RUN make clean all \
 && find web -type f \( -name '*.wasm' -o -name '*.js' -o -name '*.css' -o -name '*.html' -o -name '*.svg' -o -name '*.glb' \) -exec gzip -9 -k {} +

FROM nginxinc/nginx-unprivileged:stable-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/web /usr/share/nginx/html
COPY LICENSE /usr/share/nginx/html/LICENSE.txt
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
