# FART Racer web demo

FART Racer is the kart game in the EXTRA menu of
[linht-menu](https://github.com/M17-Project/LinHT-utils/tree/main/linht-menu).
This is a demo of it for the browser: the game code of the radio, unchanged,
compiled to WebAssembly and shown on the display of a LinHT in 3D. The page
opens on the radio, which can be turned; Play flies to its display.

## Run it

```sh
docker compose up -d --build
```

Then open <http://localhost:8080>. Another port: `FART_RACER_PORT=9000 docker compose up -d --build`.

The image is nginx with static files on port 8080, nothing else. It runs
read-only and without privileges, and has a health check at `/healthz`. For the
public, put a reverse proxy with TLS in front of it: browsers give a page sound
only over https or on localhost. The game runs without it, silently.

For link previews, `og:image` in `web/index.html` should be an absolute URL
once the address of the site is known.

## What the demo is

- One driver (Mr. Nibble) and one track (SOTA HILLS). The other two drivers and
  six tracks can be looked at, grey and with a padlock, but not chosen. All
  four levels are open.
- Keys: Enter and Esc, the arrows or W A S D, 5, 0, Space for PTT, M for the
  music, Z to the display and back. Every key of the 3D radio can be clicked
  or tapped. While playing on a phone or tablet there are touch buttons, in
  portrait and in landscape.

## How it is built

| | |
|---|---|
| `upstream/` | the files of the game from LinHT-utils, unchanged, and the commit they are from (`COMMIT`) |
| `src/web_main.c` | includes `racer.c` and adds what the browser calls, and the demo lock |
| `web/` | the page: `app.js` (the 3D scene, keys, sound), `audio-worklet.js`, `style.css`, `assets/` |
| `scripts/linht_model.py` | the radio, modelled in Blender by a script, exported to `web/assets/linht.glb` |
| `web/vendor/` | three.js (MIT), taken by `scripts/fetch-three.sh`, so the page asks no other server for anything |
| `docker/nginx.conf`, `Dockerfile`, `docker-compose.yml` | the deployment |

Nothing in `upstream/` is patched: `web_main.c` includes `racer.c`, so it sees
the state of the game and can refuse a locked choice and draw over the picture.
A new version of the game is one command away:

```sh
scripts/update-upstream.sh          # main of M17-Project/LinHT-utils, or a ref
docker compose up -d --build
```

The page is a three.js scene: the model of the radio, with the 160 x 128 pixels
of the game as the texture of its display (sharp pixels, and the grid of the
panel when it is large). The page finds the display (`LCD`) and the keys
(`key_...`) in the model by name. The game makes its sound itself
(`racer_synth`), the page passes it to an AudioWorklet.

The model is made by a script, not by hand, so it can be changed and made
again (Blender 5, it is not needed to build the image):

```sh
blender -b --factory-startup --python scripts/linht_model.py -- web/assets/linht.glb
```

The game runs in one thread, so the page needs no special headers and can be
embedded anywhere. Building the track takes about a second, once, when the
page opens.

Without Docker: `make` with emcc 7 in the path (or `make wasm`, which takes emcc
from the emsdk image), then `make serve`.

## Assumptions to check

- P1 and P2 are taken as the left and right arrows, the green key as ENT and
  the red one as ESC. If the keypad of the LinHT is mapped differently, rename
  the `key_...` objects in `scripts/linht_model.py`.
- The model is drawn after photos of the LinHT in its Retevis C62 housing, not
  after measurements: sizes and details are close, not exact.

## Credits and licences

- The game: FART Racer from LinHT-utils, GPL-3.0-or-later, as is the code of
  this demo (`LICENSE`). Title picture by OE3ANC. The font is under the OFL
  (`upstream/font6x12-OFL.txt`).
- The 3D model is part of this demo and under the same licence. three.js is
  under the MIT licence (`web/vendor/LICENSE-three.txt`).
