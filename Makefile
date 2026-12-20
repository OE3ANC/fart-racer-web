# SPDX-License-Identifier: GPL-3.0-or-later
# FART Racer web demo: racer.c of LinHT-utils as WebAssembly.
#
#   make            needs emcc (the Dockerfile has it)
#   make wasm       the same, with emcc from the emscripten/emsdk image
#   make serve      a web server for web/ on port 8080, no Docker
EMCC ?= emcc
EMSDK_IMAGE ?= emscripten/emsdk:7.0.5
UP = upstream
OUT = web/racer.js

CFLAGS = -O2 -std=gnu17 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function \
	-I$(UP) --embed-dir=$(UP) -Wno-c23-extensions -DRACER_TEST -DRACER_BEST='"/racer-best"'
LDFLAGS = -sMODULARIZE=1 -sEXPORT_NAME=createRacer -sENVIRONMENT=web \
	-sINITIAL_MEMORY=192MB -sALLOW_MEMORY_GROWTH=1 -sSTACK_SIZE=1MB \
	-sEXPORTED_RUNTIME_METHODS=FS,HEAPU8,HEAP16 -sEXPORTED_FUNCTIONS=_malloc,_free \
	--no-entry

all: $(OUT)

$(OUT): src/web_main.c $(UP)/racer.c $(UP)/racer_snd.c $(UP)/racer_assets.bin $(wildcard $(UP)/*.h)
	$(EMCC) $(CFLAGS) src/web_main.c $(UP)/racer_snd.c $(LDFLAGS) -o $(OUT)

wasm:
	docker run --rm -u $$(id -u):$$(id -g) -v "$(CURDIR)":/src -w /src $(EMSDK_IMAGE) make

serve:
	python3 -m http.server -d web 8080

clean:
	rm -f web/racer.js web/racer.wasm

.PHONY: all wasm serve clean
