# Glucose Dash for Steam Deck (Decky Loader)

Your CGM glucose in the top-right corner of the screen while you play: the number, the trend arrow and its colour
(green in range, purple high, orange/red low). Always on screen, or for a few seconds every 5, 10 or 15 minutes,
staying on screen while you are low if you want.

![corner badge](assets/vista_esquina.png)

**Sources:** Nightscout · LibreLinkUp (FreeStyle Libre, follower account) · Dexcom Share (G6/G7/ONE+) ·
xDrip+ / Juggluco web server on a phone on the same Wi-Fi, or on the phone's own hotspot (no internet needed).

Menu in English or Spanish, following Steam's language. Readings once a minute. Passwords stay on the Deck
(`~/homebrew/settings/Glucose Dash/`) and only go to the service you choose. Part of
[Glucose Dash](https://pablomuelas.cc/glucose-dash/) (Karoo, Garmin, Android).

**Not a medical device.** Readings can be late or missing: don't make treatment decisions from them.

> **Beta.** Not yet tested on a Steam Deck. If the badge does not show over your game, the plugin menu shows the
> error: please open an issue with it.

## Install
1. In Decky: Settings › General › enable **Developer mode**.
2. Settings › Developer › **Install Plugin from URL**, and paste the ZIP link from the
   [latest release](https://github.com/pablomuelascc/glucose-dash-decky/releases)
   (or download the ZIP and use *Install Plugin from ZIP*).
3. Open the Quick Access Menu (…) › Glucose Dash, choose your source, **Save and test**.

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

> **Beta.** Aún sin probar en una Steam Deck.

**Instalar:** en Decky, Ajustes › General › activa el **modo desarrollador**; luego Ajustes › Desarrollador ›
**Instalar plugin desde URL** con el enlace del ZIP de la
[última versión](https://github.com/pablomuelascc/glucose-dash-decky/releases). Después, menú de acceso
rápido (…) › Glucose Dash › elige tu fuente › **Guardar y probar**.

**No es un producto sanitario.** Las lecturas pueden llegar tarde o faltar: no tomes decisiones de tratamiento con ellas.
