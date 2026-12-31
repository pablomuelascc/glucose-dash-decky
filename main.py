import asyncio
import json
import os
import threading
import time

import decky

import glucose_layout
import glucose_sources as src

DEFAULTS = {
    "source": "nightscout",      # nightscout | librelinkup | dexcom | xdrip
    "ns_url": "", "ns_token": "",
    "llu_email": "", "llu_password": "",
    "dx_user": "", "dx_password": "", "dx_region": "ous",
    "xdrip_host": "",
    "unit": "mgdl", "low": 70, "high": 180,
    "enabled": True,
    "mode": "always",            # always | 5 | 10 | 15 (minutes between appearances)
    "show_seconds": 10,
    "always_when_low": True,     # in the timed modes, stay on screen while low
    "size": 1.0,
}
SECRETS = ("ns_token", "llu_password", "dx_password")
POLL_S = 60


class Plugin:
    # ------------------------------------------------------------ called from the frontend

    async def get_settings(self):
        """Settings for the menu; secrets are never sent back, only whether one is saved."""
        s = dict(self.settings)
        for k in SECRETS:
            s["has_" + k] = bool(s[k])
            s[k] = ""
        return s

    async def save_settings(self, new: dict):
        for k, v in new.items():
            if k not in DEFAULTS or (k in SECRETS and v == ""):  # empty secret = keep the saved one
                continue
            self.settings[k] = type(DEFAULTS[k])(v)
        self._write()
        self.next_show = 0
        self.wake.set()
        return await self.get_settings()

    async def get_status(self):
        r = self.reading
        return {"mgdl": r[0] if r else None, "time": r[1] if r else None, "direction": r[2] if r else None,
                "error": self.error, "overlay_error": self.overlay_error}

    async def refresh(self):
        await self._poll_once()
        return await self.get_status()

    async def set_menu_open(self, is_open: bool):
        """The Quick Access Menu covers the corner: hide while it is open."""
        self.menu_open = bool(is_open)

    async def preview(self):
        """Show the badge now for show_seconds, whatever the mode."""
        self.show_until = time.time() + self.settings["show_seconds"]

    # ------------------------------------------------------------ lifecycle

    async def _main(self):
        self.path = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
        self.settings = dict(DEFAULTS)
        self.mtime = None
        self._reload_if_changed()
        self.llu = src.LibreLinkUp(os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "librelinkup_session.json"))
        self.dexcom = src.Dexcom()
        self.reading, self.error, self.overlay_error = None, None, None
        self.last_scan = 0
        self.menu_open, self.show_until, self.next_show = False, 0, 0
        self.wake = asyncio.Event()
        self.loop = asyncio.get_running_loop()
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._overlay_thread, daemon=True)
        self.thread.start()
        while not self.stopping.is_set():
            self._reload_if_changed()
            await self._poll_once()
            self.wake.clear()
            try:  # after a failure (e.g. Wi-Fi not back yet after sleep) try again sooner
                await asyncio.wait_for(self.wake.wait(), 10 if self.error else POLL_S)
            except asyncio.TimeoutError:
                pass

    async def _unload(self):
        self.stopping.set()
        self.wake.set()

    async def _uninstall(self):
        self.stopping.set()

    # ------------------------------------------------------------ internals

    def _write(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(self.settings, f)
        os.chmod(self.path, 0o600)
        self.mtime = os.path.getmtime(self.path)

    def _reload_if_changed(self):
        """settings.json edited from outside (e.g. from a PC over SSH): take it within a minute."""
        try:
            m = os.path.getmtime(self.path)
            if m == self.mtime:
                return
            with open(self.path) as f:
                self.settings.update({k: type(DEFAULTS[k])(v) for k, v in json.load(f).items() if k in DEFAULTS})
            self.mtime = m
        except (OSError, ValueError, TypeError):
            pass

    def _fetch(self):
        s = self.settings
        if s["source"] == "librelinkup":
            return self.llu.fetch(s["llu_email"], s["llu_password"])
        if s["source"] == "dexcom":
            return self.dexcom.fetch(s["dx_user"], s["dx_password"], s["dx_region"])
        if s["source"] == "xdrip":
            try:
                return src.xdrip(s["xdrip_host"])
            except src.SourceError as e:
                # the phone does not answer: it may have a new address on the Wi-Fi. Look for it, at most every 2 min
                if not str(e).startswith("network") or time.time() - self.last_scan < 120:
                    raise
                found = src.find_xdrip()  # raises "no network" if the Deck is offline: that does not count as a scan
                self.last_scan = time.time()
                if not found or found == s["xdrip_host"]:
                    raise
                decky.logger.info(f"xDrip+ found at {found} (was {s['xdrip_host']})")
                s["xdrip_host"] = found
                self._write()
                return src.xdrip(found)
        return src.nightscout(s["ns_url"], s["ns_token"])

    async def _poll_once(self):
        try:
            rows = await asyncio.get_event_loop().run_in_executor(None, self._fetch)
            if rows:
                self.reading, self.error = rows[-1], None
            else:
                self.error = "no readings"
        except Exception as e:
            self.error = str(e)
            decky.logger.warning(f"glucose: {e}")

    def _wanted(self, now):
        s, r = self.settings, self.reading
        if not s["enabled"] or self.menu_open:
            return False
        if s["mode"] == "always" or now < self.show_until:
            return True
        low = r and r[0] < s["low"] and now - r[1] / 1000 < 15 * 60
        if s["always_when_low"] and low:
            return True
        if now >= self.next_show:  # timed mode: appear every N minutes for show_seconds
            self.next_show = now + int(s["mode"]) * 60
            self.show_until = now + s["show_seconds"]
            return True
        return False

    def _overlay_thread(self):
        overlay = None
        last = time.time()
        while not self.stopping.wait(1.0):  # redraw every second: keeps the "minutes ago" right and survives redraws
            if time.time() - last > 5:  # the clock jumped: the Deck was asleep, read the glucose now
                self.loop.call_soon_threadsafe(self.wake.set)
            last = time.time()
            try:
                if overlay is None:
                    from xoverlay import Overlay
                    overlay = Overlay(decky.logger)
                    self.overlay_error = None
                now = time.time()
                if not self._wanted(now):
                    overlay.hide()
                    continue
                s, r = self.settings, self.reading
                scale = overlay.screen_h / 800 * s["size"]
                ops, size = glucose_layout.badge(r[0] if r else None, r[2] if r else None,
                                                 int((now - r[1] / 1000) // 60) if r else None,
                                                 s["unit"], s["low"], s["high"], scale)
                overlay.draw(ops, size, round(10 * scale))
            except Exception as e:
                if str(e) != self.overlay_error:  # log each new problem once, not every retry
                    decky.logger.error(f"overlay: {e}")
                self.overlay_error = str(e)
                if overlay:
                    overlay.close()
                overlay = None
                self.stopping.wait(10)
        if overlay:
            overlay.close()
