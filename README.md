# Glucose Dash for Steam Deck (Decky Loader)

Your CGM glucose in the top-right corner of the screen while you play: the number, the trend arrow and its colour
(green in range, purple high, orange/red low). Always on screen, or for a few seconds every 5, 10 or 15 minutes,
staying on screen while you are low if you want.

![corner badge](assets/vista_esquina.png)

**Sources:** Nightscout · LibreLinkUp (FreeStyle Libre, follower account) · Dexcom Share (G6/G7/ONE+) ·
xDrip+ / Juggluco web server on a phone on the same Wi-Fi.

Menu in English or Spanish, following Steam's language. Readings once a minute. Passwords stay on the Deck
(`~/homebrew/settings/Glucose Dash/`) and only go to the service you choose. Part of
[Glucose Dash](https://pablomuelas.cc/glucose-dash/) (Karoo, Garmin, Android).

**Not a medical device.** Readings can be late or missing: don't make treatment decisions from them.

## How it draws over games
A small transparent X11 window tagged `GAMESCOPE_EXTERNAL_OVERLAY`, the same technique as
[OverLaid](https://github.com/TheLogicMaster/OverLaid), drawn with libX11 through Python's `ctypes`: no native binary.
Digits and arrows are plain shapes, so no fonts are needed. It hides while the Quick Access Menu is open.

## Build
```
pnpm i
pnpm run build
```
Plugin files: `dist/index.js`, `main.py`, `py_modules/`, `plugin.json`, `package.json`, `LICENSE`.

---

# Glucose Dash para Steam Deck (Decky Loader)

Tu glucosa del sensor en la esquina de arriba a la derecha mientras juegas: el número, la flecha y su color
(verde en rango, morado alta, naranja/rojo baja). Siempre en pantalla o unos segundos cada 5, 10 o 15 minutos,
y fija mientras estés bajo si quieres.

**Fuentes:** Nightscout · LibreLinkUp (FreeStyle Libre, cuenta que sigue) · Dexcom Share · servidor web de
xDrip+ / Juggluco en un móvil en la misma WiFi. Menú en español o inglés según el idioma de Steam.

**No es un producto sanitario.** Las lecturas pueden llegar tarde o faltar: no tomes decisiones de tratamiento con ellas.
