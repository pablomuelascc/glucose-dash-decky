"""A transparent X11 window that gamescope draws on top of games (GAMESCOPE_EXTERNAL_OVERLAY, as OverLaid does).

libX11 through ctypes, so there is no native binary to build. Every Xlib call happens on the thread that owns
the Overlay object.
"""
import ctypes
import ctypes.util
import glob
import os

c_ulong, c_int, c_long, c_uint = ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_uint


class XVisualInfo(ctypes.Structure):
    _fields_ = [("visual", ctypes.c_void_p), ("visualid", c_ulong), ("screen", c_int), ("depth", c_int),
                ("c_class", c_int), ("red_mask", c_ulong), ("green_mask", c_ulong), ("blue_mask", c_ulong),
                ("colormap_size", c_int), ("bits_per_rgb", c_int)]


class XSetWindowAttributes(ctypes.Structure):
    _fields_ = [("background_pixmap", c_ulong), ("background_pixel", c_ulong), ("border_pixmap", c_ulong),
                ("border_pixel", c_ulong), ("bit_gravity", c_int), ("win_gravity", c_int), ("backing_store", c_int),
                ("backing_planes", c_ulong), ("backing_pixel", c_ulong), ("save_under", c_int),
                ("event_mask", c_long), ("do_not_propagate_mask", c_long), ("override_redirect", c_int),
                ("colormap", c_ulong), ("cursor", c_ulong)]


class XPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short)]


CW_BACK_PIXEL, CW_BORDER_PIXEL, CW_OVERRIDE_REDIRECT, CW_COLORMAP = 1 << 1, 1 << 3, 1 << 9, 1 << 13
TRUE_COLOR, INPUT_OUTPUT, XA_CARDINAL, PROP_REPLACE, CONVEX, COORD_ORIGIN = 4, 1, 6, 0, 2, 0
SHAPE_INPUT, SHAPE_SET = 2, 0


def _lib(name, fallback):
    return ctypes.CDLL(ctypes.util.find_library(name) or fallback)


class Overlay:
    def __init__(self, logger=None):
        self.log = logger
        self.x = _lib("X11", "libX11.so.6")
        x = self.x
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        for name in ("XDefaultScreen", "XDisplayWidth", "XDisplayHeight"):
            getattr(x, name).argtypes = [ctypes.c_void_p] + ([] if name == "XDefaultScreen" else [c_int])
        x.XRootWindow.restype = c_ulong
        x.XRootWindow.argtypes = [ctypes.c_void_p, c_int]
        x.XMatchVisualInfo.argtypes = [ctypes.c_void_p, c_int, c_int, c_int, ctypes.POINTER(XVisualInfo)]
        x.XCreateColormap.restype = c_ulong
        x.XCreateColormap.argtypes = [ctypes.c_void_p, c_ulong, ctypes.c_void_p, c_int]
        x.XCreateWindow.restype = c_ulong
        x.XCreateWindow.argtypes = [ctypes.c_void_p, c_ulong, c_int, c_int, c_uint, c_uint, c_uint, c_int, c_uint,
                                    ctypes.c_void_p, c_ulong, ctypes.POINTER(XSetWindowAttributes)]
        x.XInternAtom.restype = c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, c_int]
        x.XChangeProperty.argtypes = [ctypes.c_void_p, c_ulong, c_ulong, c_ulong, c_int, c_int, ctypes.c_void_p, c_int]
        x.XStoreName.argtypes = [ctypes.c_void_p, c_ulong, ctypes.c_char_p]
        x.XCreateGC.restype = ctypes.c_void_p
        x.XCreateGC.argtypes = [ctypes.c_void_p, c_ulong, c_ulong, ctypes.c_void_p]
        x.XSetForeground.argtypes = [ctypes.c_void_p, ctypes.c_void_p, c_ulong]
        x.XFillRectangle.argtypes = [ctypes.c_void_p, c_ulong, ctypes.c_void_p, c_int, c_int, c_uint, c_uint]
        x.XFillArc.argtypes = [ctypes.c_void_p, c_ulong, ctypes.c_void_p, c_int, c_int, c_uint, c_uint, c_int, c_int]
        x.XFillPolygon.argtypes = [ctypes.c_void_p, c_ulong, ctypes.c_void_p, ctypes.POINTER(XPoint), c_int, c_int, c_int]
        x.XMoveResizeWindow.argtypes = [ctypes.c_void_p, c_ulong, c_int, c_int, c_uint, c_uint]
        for name in ("XMapRaised", "XUnmapWindow", "XClearWindow", "XDestroyWindow"):
            getattr(x, name).argtypes = [ctypes.c_void_p, c_ulong]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]

        self.dpy = self._open()
        dpy = self.dpy
        screen = x.XDefaultScreen(dpy)
        self.screen_w, self.screen_h = x.XDisplayWidth(dpy, screen), x.XDisplayHeight(dpy, screen)
        root = x.XRootWindow(dpy, screen)
        vinfo = XVisualInfo()
        if not x.XMatchVisualInfo(dpy, screen, 32, TRUE_COLOR, ctypes.byref(vinfo)):
            raise RuntimeError("no 32-bit (transparent) visual on this display")
        attrs = XSetWindowAttributes()
        attrs.colormap = x.XCreateColormap(dpy, root, vinfo.visual, 0)
        attrs.background_pixel = 0  # fully transparent
        attrs.override_redirect = 1
        self.win = x.XCreateWindow(dpy, root, 0, 0, 10, 10, 0, 32, INPUT_OUTPUT, vinfo.visual,
                                   CW_BACK_PIXEL | CW_BORDER_PIXEL | CW_OVERRIDE_REDIRECT | CW_COLORMAP, ctypes.byref(attrs))
        x.XStoreName(dpy, self.win, b"Glucose Dash overlay")
        one = c_ulong(1)  # format-32 property data is an array of C longs in Xlib
        x.XChangeProperty(dpy, self.win, x.XInternAtom(dpy, b"GAMESCOPE_EXTERNAL_OVERLAY", 0), XA_CARDINAL, 32,
                          PROP_REPLACE, ctypes.byref(one), 1)
        self._click_through()
        self.gc = x.XCreateGC(dpy, self.win, 0, None)
        self.shown = False
        self.size = None

    def _open(self):
        """DISPLAY :0 is gamescope's Xwayland with Steam; try its auth cookie if the plain connection is refused."""
        for d in (os.environ.get("DISPLAY"), ":0", ":1"):
            if not d:
                continue
            for auth in [os.environ.get("XAUTHORITY")] + sorted(glob.glob("/run/user/*/xauth_*")) + [None]:
                if auth:
                    os.environ["XAUTHORITY"] = auth
                dpy = self.x.XOpenDisplay(d.encode())
                if dpy:
                    if self.log:
                        self.log.info(f"overlay on display {d} (auth {auth})")
                    return dpy
        raise RuntimeError("cannot open the X display")

    def _click_through(self):
        try:  # empty input shape: touches and clicks go to the game underneath
            xext = _lib("Xext", "libXext.so.6")
            xext.XShapeCombineRectangles.argtypes = [ctypes.c_void_p, c_ulong, c_int, c_int, c_int, ctypes.c_void_p,
                                                     c_int, c_int, c_int]
            xext.XShapeCombineRectangles(self.dpy, self.win, SHAPE_INPUT, 0, 0, None, 0, SHAPE_SET, 0)
        except Exception as e:
            if self.log:
                self.log.warning(f"overlay: no click-through ({e})")

    def draw(self, ops, size, margin):
        """Show the shapes from glucose_layout.badge in the top-right corner."""
        x, dpy, win, gc = self.x, self.dpy, self.win, self.gc
        w, h = size
        # gamescope ignores where an overlay window is placed (it showed at top-left), so the window covers
        # the whole screen, transparent and click-through, and the badge is drawn at the top-right inside it
        ox, oy = self.screen_w - w - margin, margin
        if self.size is None:
            x.XMoveResizeWindow(dpy, win, 0, 0, self.screen_w, self.screen_h)
            self.size = (self.screen_w, self.screen_h)
        if not self.shown:
            x.XMapRaised(dpy, win)
            self.shown = True
        x.XClearWindow(dpy, win)
        for op in ops:
            kind = op[0]
            if kind == "round":
                _, rx, ry, rw, rh, r, argb = op
                x.XSetForeground(dpy, gc, argb)
                rx, ry = rx + ox, ry + oy
                x.XFillRectangle(dpy, win, gc, rx + r, ry, rw - 2 * r, rh)
                x.XFillRectangle(dpy, win, gc, rx, ry + r, rw, rh - 2 * r)
                for cx, cy in ((rx, ry), (rx + rw - 2 * r, ry), (rx, ry + rh - 2 * r), (rx + rw - 2 * r, ry + rh - 2 * r)):
                    x.XFillArc(dpy, win, gc, cx, cy, 2 * r, 2 * r, 0, 360 * 64)
            elif kind == "rect":
                _, rx, ry, rw, rh, rgb = op
                rx, ry = rx + ox, ry + oy
                x.XSetForeground(dpy, gc, 0xFF000000 | rgb)
                x.XFillRectangle(dpy, win, gc, round(rx), round(ry), max(1, round(rw)), max(1, round(rh)))
            elif kind == "poly":
                _, pts, rgb = op
                arr = (XPoint * len(pts))(*[XPoint(round(px + ox), round(py + oy)) for px, py in pts])
                x.XSetForeground(dpy, gc, 0xFF000000 | rgb)
                x.XFillPolygon(dpy, win, gc, arr, len(pts), CONVEX, COORD_ORIGIN)
        x.XFlush(dpy)

    def hide(self):
        if self.shown:
            self.x.XUnmapWindow(self.dpy, self.win)
            self.x.XFlush(self.dpy)
            self.shown = False

    def close(self):
        try:
            self.x.XDestroyWindow(self.dpy, self.win)
            self.x.XCloseDisplay(self.dpy)
        except Exception:
            pass
