import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageOps, ImageTk
import os, math, subprocess, random, threading, sys


def _res(filename):
    """Ruta a recurso: funciona tanto en desarrollo como en .exe PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, filename)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)

# ═══════════════════════════════════════════════════════════════════
#  META
# ═══════════════════════════════════════════════════════════════════
APP_NAME  = "Photo Collage Studio"
APP_YEAR  = "2026"
COPYRIGHT = "© 2026 Renzo Felipe Trinidad de la Puente  ·  Todos los derechos reservados"

THUMB_W, THUMB_H = 162, 122
ESPACIO          = 5
ANCHO_CELDA      = 1000

# ── Paleta "Slate Studio" ────────────────────────────────────────────
BG    = "#f1f5f9"
S1    = "#ffffff"
S2    = "#f8fafc"
S3    = "#e2e8f0"
BORD  = "#cbd5e1"
BORD2 = "#94a3b8"

HDR   = "#0f172a"
HDR2  = "#1e293b"
HDRA  = "#334155"

ACC   = "#2563eb"
ACCH  = "#1d4ed8"
ACCL  = "#eff6ff"
ACCM  = "#bfdbfe"

EMR   = "#059669"
EMRH  = "#047857"
GRN   = "#16a34a"
GRNH  = "#15803d"
GRNL  = "#f0fdf4"
RED   = "#dc2626"
REDH  = "#b91c1c"
YEL   = "#d97706"
ORG   = "#ea580c"
PURP  = "#7c3aed"

TXT   = "#0f172a"
TXT2  = "#334155"
MUT   = "#64748b"
DIM   = "#94a3b8"
WHT   = "#ffffff"

HTXT  = "#f1f5f9"
HMUT  = "#64748b"
HACC  = "#60a5fa"

PRESETS = [
    ("2×2", 2, 2, "4 fotos"),
    ("2×3", 2, 3, "6 fotos"),
    ("3×3", 3, 3, "9 fotos"),
    ("3×4", 3, 4, "12 fotos"),
    ("4×4", 4, 4, "16 fotos"),
    ("1×3", 1, 3, "Pano."),
]


def F(size, bold=False):
    return ("Segoe UI", size, "bold" if bold else "normal")


# ═══════════════════════════════════════════════════════════════════
#  TOOLTIP
# ═══════════════════════════════════════════════════════════════════
class Tooltip:
    def __init__(self, w, text):
        self._tw = None
        w.bind("<Enter>", lambda _: self._show(w, text))
        w.bind("<Leave>", lambda _: self._hide())

    def _show(self, w, txt):
        x = w.winfo_rootx() + w.winfo_width() // 2
        y = w.winfo_rooty() + w.winfo_height() + 6
        self._tw = tw = tk.Toplevel(w)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tk.Label(tw, text=txt, font=F(9), fg=HTXT, bg=HDR,
                 padx=10, pady=5).pack()

    def _hide(self):
        if self._tw:
            self._tw.destroy()
            self._tw = None


# ═══════════════════════════════════════════════════════════════════
#  BOTÓN FLAT
# ═══════════════════════════════════════════════════════════════════
def mk_btn(parent, text, cmd, bg=ACC, fg=WHT, hover=ACCH,
           fs=10, px=16, py=7, tip=None, **kw):
    b = tk.Button(parent, text=text, command=cmd,
                  font=F(fs, True), bg=bg, fg=fg,
                  activebackground=hover, activeforeground=fg,
                  relief="flat", bd=0, cursor="hand2",
                  padx=px, pady=py, **kw)
    b.bind("<Enter>", lambda _: b.config(bg=hover)
           if str(b.cget("state")) != "disabled" else None)
    b.bind("<Leave>", lambda _: b.config(bg=bg)
           if str(b.cget("state")) != "disabled" else None)
    if tip:
        Tooltip(b, tip)
    return b


# ═══════════════════════════════════════════════════════════════════
#  COVER FILL
# ═══════════════════════════════════════════════════════════════════
def cover_fill(img, tw, th):
    iw, ih = img.size
    sc     = max(tw / iw, th / ih)
    nw, nh = max(1, round(iw * sc)), max(1, round(ih * sc))
    img    = img.resize((nw, nh), Image.Resampling.LANCZOS)
    l, t   = (nw - tw) // 2, (nh - th) // 2
    return img.crop((l, t, l + tw, t + th))


# ═══════════════════════════════════════════════════════════════════
#  LÓGICA DE COLLAGE (BATCH)
# ═══════════════════════════════════════════════════════════════════
def _img_size_exif(ruta):
    """Devuelve (w, h) corregido por EXIF sin abrir el pixel data."""
    try:
        with Image.open(ruta) as p:
            w, h = p.size
            try:
                o = p.getexif().get(274, 1)
                if o in (6, 8):
                    w, h = h, w
            except Exception:
                pass
            return (max(1, w), max(1, h))
    except Exception:
        return (4, 3)


def crear_collages(filas, columnas, archivos, barra,
                   lbl_estado, lbl_det, on_fin, on_error, on_progress=None):
    slots      = filas * columnas
    total      = len(archivos)
    n_collages = math.ceil(total / slots)

    # Ancho fijo del lienzo: columnas × ANCHO_CELDA + separadores
    ancho = columnas * ANCHO_CELDA + (columnas - 1) * ESPACIO

    barra["maximum"] = total
    guardados  = []
    directorio = os.path.dirname(archivos[0])
    gidx       = 0

    for batch in range(n_collages):
        lote = archivos[batch * slots:(batch + 1) * slots]

        lbl_estado.config(text=f"Analizando proporciones — collage {batch + 1}/{n_collages}…")
        lbl_estado.update_idletasks()

        # Paso 1: obtener tamaños reales (solo metadatos, rápido)
        sizes = [_img_size_exif(r) for r in lote]

        # Paso 2: altura de cada fila = layout justificado
        # Cada imagen en la fila se escala a la misma altura rh,
        # de modo que la suma de anchos = ancho total del lienzo.
        # rh = ancho_disponible / sum(wi/hi)
        row_heights = []
        for r in range(filas):
            row_sizes = sizes[r * columnas:(r + 1) * columnas]
            if not row_sizes:
                break
            n_img     = len(row_sizes)
            espacio_h = (n_img - 1) * ESPACIO
            ratio_sum = sum(w / h for w, h in row_sizes)
            rh = max(1, round((ancho - espacio_h) / ratio_sum)) if ratio_sum > 0 else ANCHO_CELDA * 3 // 4
            row_heights.append(rh)

        alto   = sum(row_heights) + max(0, len(row_heights) - 1) * ESPACIO
        lienzo = Image.new("RGB", (ancho, alto), "#ffffff")

        lbl_estado.config(text=f"Generando collage {batch + 1} de {n_collages}…")
        lbl_estado.update_idletasks()

        # Paso 3: pegar imágenes escaladas exactas (sin recorte)
        y = 0
        for r, rh in enumerate(row_heights):
            row_lote  = lote[r * columnas:(r + 1) * columnas]
            row_sizes = sizes[r * columnas:(r + 1) * columnas]
            x = 0
            for ruta, (iw, ih) in zip(row_lote, row_sizes):
                try:
                    lbl_det.config(
                        text=f"Procesando: {os.path.basename(ruta)}  ({gidx + 1}/{total})")
                    lbl_det.update_idletasks()
                    cw  = max(1, round(rh * iw / ih))
                    img = Image.open(ruta)
                    img = ImageOps.exif_transpose(img)
                    img = img.resize((cw, rh), Image.Resampling.LANCZOS)
                    lienzo.paste(img, (x, y))
                    x += cw + ESPACIO
                except Exception as e:
                    print(f"Error: {ruta}: {e}")
                    x += ANCHO_CELDA + ESPACIO
                gidx += 1
                barra["value"] = gidx
                barra.update_idletasks()
                if on_progress:
                    on_progress(gidx, total)
            y += rh + ESPACIO

        suf    = f"_{batch + 1:02d}" if n_collages > 1 else ""
        nombre = f"collage_{filas}x{columnas}{suf}.jpg"
        ruta_f = os.path.join(directorio, nombre)
        n = 1
        while os.path.exists(ruta_f):
            base, ext = os.path.splitext(nombre)
            ruta_f    = os.path.join(directorio, f"{base}_{n}{ext}")
            n += 1
        try:
            lienzo.save(ruta_f, "JPEG", quality=95)
            guardados.append(ruta_f)
        except Exception as e:
            on_error(str(e))
            return

    on_fin(guardados)


# ═══════════════════════════════════════════════════════════════════
#  STEP BAR
# ═══════════════════════════════════════════════════════════════════
class StepBar(tk.Canvas):
    _STEPS = ["Cuadrícula", "Fotos", "Generar"]

    def __init__(self, parent, **kw):
        super().__init__(parent, height=64, bg=HDR,
                         highlightthickness=0, **kw)
        self._step = 0
        self.bind("<Configure>", lambda _: self._draw())

    def set_step(self, n):
        self._step = n
        self._draw()

    def _draw(self):
        self.delete("all")
        W = self.winfo_width()
        if W < 60:
            return
        H  = self.winfo_height()
        cy = H // 2 - 4
        n  = len(self._STEPS)
        r  = 14
        xs = [int(W * (i + 1) / (n + 1)) for i in range(n)]

        for i in range(n - 1):
            done = i < self._step
            self.create_line(xs[i] + r + 2, cy, xs[i + 1] - r - 2, cy,
                             fill=HACC if done else HDRA, width=2)

        for i, (x, lbl) in enumerate(zip(xs, self._STEPS)):
            done    = i < self._step
            current = i == self._step
            if current:
                self.create_oval(x-r-4, cy-r-4, x+r+4, cy+r+4,
                                 fill="#1e3a6e", outline="")
            fill_c = ACC if (done or current) else HDRA
            out_c  = HACC if current else (ACC if done else HDRA)
            self.create_oval(x-r, cy-r, x+r, cy+r,
                             fill=fill_c, outline=out_c, width=2)
            self.create_text(x, cy, text="✓" if done else str(i+1),
                             fill=WHT, font=F(9, True))
            lc = HTXT if current else (HACC if done else HMUT)
            self.create_text(x, cy+r+10, text=lbl, fill=lc,
                             font=F(8, current))


# ═══════════════════════════════════════════════════════════════════
#  CARD (sombra simulada)
# ═══════════════════════════════════════════════════════════════════
def card(parent, padx=20, pady=18, **kw):
    shadow = tk.Frame(parent, bg=BORD, **kw)
    inner  = tk.Frame(shadow, bg=S1, padx=padx, pady=pady)
    inner.pack(padx=(0, 1), pady=(0, 1), fill="both", expand=True)
    return shadow, inner


# ═══════════════════════════════════════════════════════════════════
#  APLICACIÓN
# ═══════════════════════════════════════════════════════════════════
class CollageApp(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} {APP_YEAR}")
        self.geometry("1200x840")
        self.minsize(920, 660)
        self.configure(bg=BG)

        sty = ttk.Style(self)
        sty.theme_use("clam")
        sty.configure("Studio.Horizontal.TProgressbar",
                       troughcolor=S3, background=ACC,
                       bordercolor=S3, lightcolor=ACC,
                       darkcolor=ACCH, thickness=20)
        sty.configure("Thin.Vertical.TScrollbar",
                       troughcolor=S2, background=BORD,
                       arrowcolor=MUT, bordercolor=S2,
                       lightcolor=S2, darkcolor=S2)

        self.filas    = 3
        self.columnas = 3
        self.items    = []       # [ruta, PhotoImage, BooleanVar]
        self.placement = []

        # Estado interno (galería incremental)
        self._sel_cell       = None
        self._prev_imgs      = []
        self._gal_cols       = 4
        self._gal_resize_job = None
        self._cell_order     = []    # [ruta,...] — orden actual en galería
        self._cell_cvs       = {}    # ruta -> canvas widget
        self._prev_gal_cols  = 4

        # Cache de previsualización: (ruta, tw, th) -> PhotoImage
        self._prev_cache      = {}
        self._prev_render_job = None

        self._build_shell()
        self.paso1()

    # ─────────────────────────────────────────────────────────
    #  Shell
    # ─────────────────────────────────────────────────────────
    def _build_shell(self):
        hdr = tk.Frame(self, bg=HDR, height=120)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        lf = tk.Frame(hdr, bg=HDR)
        lf.pack(side="left", padx=28, pady=0)

        # ── Logo de marca (PNG con fondo transparente) ──
        LOGO_PATH = _res("superbid_exchange.png")
        self._logo_photo = None
        if os.path.exists(LOGO_PATH):
            try:
                logo_img = Image.open(LOGO_PATH).convert("RGBA")
                # Altura objetivo: 96 px (dentro de la barra de 120 px)
                target_h = 96
                ratio    = target_h / logo_img.height
                target_w = max(1, int(logo_img.width * ratio))
                logo_img = logo_img.resize((target_w, target_h),
                                           Image.Resampling.LANCZOS)
                # Componer sobre el fondo del header (evita bordes blancos)
                bg_img = Image.new("RGBA", (target_w, target_h),
                                   tuple(int(HDR.lstrip("#")[i:i+2], 16)
                                         for i in (0, 2, 4)) + (255,))
                bg_img.alpha_composite(logo_img)
                self._logo_photo = ImageTk.PhotoImage(bg_img.convert("RGB"))
                tk.Label(lf, image=self._logo_photo,
                         bg=HDR, cursor="hand2").pack(
                         side="left", pady=12)
            except Exception as e:
                print(f"Logo no cargado: {e}")
                self._logo_photo = None

        # Fallback: texto si no hay logo
        if self._logo_photo is None:
            tk.Label(lf, text="▣", font=F(20), fg=HACC, bg=HDR).pack(side="left")
            nl = tk.Frame(lf, bg=HDR)
            nl.pack(side="left", padx=(8, 0))
            tk.Label(nl, text=APP_NAME, font=F(13, True), fg=HTXT, bg=HDR).pack(anchor="w")
            tk.Label(nl, text=APP_YEAR, font=F(8),        fg=HACC, bg=HDR).pack(anchor="w")

        mk_btn(hdr, "? Ayuda", self._show_help,
               bg=HDR2, fg=HMUT, hover=HDRA, fs=9, px=12, py=5,
               tip="Guía de uso").pack(side="right", padx=18, pady=12)

        self._step_bar = StepBar(hdr)
        self._step_bar.pack(expand=True, fill="both", padx=20, side="left")

        tk.Frame(self, bg=ACC, height=3).pack(fill="x")

        foot = tk.Frame(self, bg=S2, height=28)
        foot.pack(fill="x", side="bottom")
        foot.pack_propagate(False)
        tk.Frame(foot, bg=BORD, height=1).pack(fill="x")
        tk.Label(foot, text=COPYRIGHT, font=F(8), fg=DIM,  bg=S2).pack(side="right", padx=18, pady=5)
        self._lbl_status = tk.Label(foot, text="● Listo",
                                     font=F(8, True), fg=GRN, bg=S2)
        self._lbl_status.pack(side="left", padx=18, pady=5)

        self._content = tk.Frame(self, bg=BG)
        self._content.pack(expand=True, fill="both")

    def _clear(self, step_n):
        for w in self._content.winfo_children():
            w.destroy()
        self._step_bar.set_step(step_n)

    def _status(self, text, color=GRN):
        self._lbl_status.config(text=f"● {text}", fg=color)

    def _show_help(self):
        messagebox.showinfo(
            f"{APP_NAME} {APP_YEAR} — Guía de uso",
            "Crea collages fotográficos en 3 pasos:\n\n"
            "① CUADRÍCULA — Elige plantilla o personaliza filas × columnas.\n\n"
            "② FOTOS — Carga fotos y organiza la previsualización.\n"
            "  · Clic en una miniatura para incluir/excluir.\n"
            "  · Clic en 2 celdas del preview para intercambiar posición.\n"
            "  · Modifica filas/columnas directamente en el panel derecho.\n\n"
            "③ GENERAR — El collage se guarda junto a las fotos originales.\n"
            "  · Si hay más fotos que celdas, se crean varios collages.\n\n"
            f"{COPYRIGHT}"
        )

    # ═══════════════════════════════════════════════════════
    #  PASO 1
    # ═══════════════════════════════════════════════════════
    def paso1(self):
        self._clear(0)
        self._status("Configura la cuadrícula", YEL)
        self.bind("<Return>", lambda _: self._p1_next())

        root = self._content

        hero = tk.Frame(root, bg=HDR2, height=72)
        hero.pack(fill="x")
        hero.pack_propagate(False)
        tk.Label(hero,
                 text="Diseña tu collage · elige plantilla o personaliza la cuadrícula",
                 font=F(12), fg=HMUT, bg=HDR2).pack(pady=22)

        outer = tk.Frame(root, bg=BG)
        outer.pack(expand=True, fill="both", padx=36, pady=24)
        outer.columnconfigure(0, minsize=320)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(0, weight=1)

        sh, lft = card(outer, padx=28, pady=24)
        sh.grid(row=0, column=0, sticky="nsew", padx=(0, 16))

        tk.Label(lft, text="Configurar cuadrícula",
                 font=F(17, True), fg=TXT, bg=S1).pack(anchor="w")
        tk.Label(lft, text="Plantilla rápida o controles personalizados",
                 font=F(9), fg=MUT, bg=S1).pack(anchor="w", pady=(3, 18))

        tk.Label(lft, text="PLANTILLAS", font=F(8, True), fg=DIM, bg=S1).pack(anchor="w")
        tk.Frame(lft, bg=BORD, height=1).pack(fill="x", pady=(4, 10))
        for row_i in range(2):
            pf = tk.Frame(lft, bg=S1)
            pf.pack(anchor="w", pady=(0, 4))
            for ci, (lbl, fi, co, desc) in enumerate(PRESETS):
                if (ci < 3) != (row_i == 0):
                    continue
                btn = tk.Frame(pf, bg=S3, cursor="hand2")
                btn.pack(side="left", padx=(0, 6))
                tk.Label(btn, text=lbl,  font=F(11, True), fg=TXT2, bg=S3, padx=12, pady=4).pack()
                tk.Label(btn, text=desc, font=F(7),         fg=MUT,  bg=S3, padx=12, pady=2).pack()
                fi_, co_ = fi, co
                for w in btn.winfo_children():
                    w.bind("<Button-1>", lambda _, f=fi_, c=co_: self._apply_preset(f, c))
                    w.bind("<Enter>",    lambda _, b=btn: b.config(bg=ACCM))
                    w.bind("<Leave>",    lambda _, b=btn: b.config(bg=S3))
                btn.bind("<Button-1>", lambda _, f=fi_, c=co_: self._apply_preset(f, c))
                btn.bind("<Enter>",    lambda _, b=btn: b.config(bg=ACCM))
                btn.bind("<Leave>",    lambda _, b=btn: b.config(bg=S3))
                Tooltip(btn, f"Cuadrícula {fi}×{co} — {fi*co} fotos por collage")

        tk.Frame(lft, bg=BORD, height=1).pack(fill="x", pady=(12, 14))
        tk.Label(lft, text="PERSONALIZAR", font=F(8, True), fg=DIM, bg=S1).pack(anchor="w")
        tk.Frame(lft, bg=BORD, height=1).pack(fill="x", pady=(4, 12))

        self._var_f = tk.StringVar(value=str(self.filas))
        self._var_c = tk.StringVar(value=str(self.columnas))
        cf = tk.Frame(lft, bg=S1)
        cf.pack(anchor="w")

        for ci, (label, sv) in enumerate([("Filas", self._var_f), ("Columnas", self._var_c)]):
            cell = tk.Frame(cf, bg=S2, padx=18, pady=12)
            cell.grid(row=0, column=ci, padx=(0 if ci == 0 else 10, 0), sticky="nsew")
            tk.Label(cell, text=label.upper(), font=F(8, True), fg=MUT, bg=S2).pack(anchor="w")
            sp = tk.Frame(cell, bg=S2)
            sp.pack(pady=(6, 0))
            v = sv

            def _dec(v=v):
                try:    v.set(str(max(1,  int(v.get()) - 1))); self._refresh_p1()
                except ValueError: pass

            def _inc(v=v):
                try:    v.set(str(min(20, int(v.get()) + 1))); self._refresh_p1()
                except ValueError: pass

            mk_btn(sp, "−", _dec, bg=S3, fg=TXT2, hover=BORD2, fs=14, px=10, py=3).pack(side="left")
            ent = tk.Entry(sp, textvariable=v, width=3, font=F(18, True),
                           fg=TXT, bg=S1, insertbackground=ACC, justify="center",
                           relief="flat", bd=4, highlightthickness=2,
                           highlightbackground=BORD, highlightcolor=ACC)
            ent.pack(side="left", padx=6)
            ent.bind("<KeyRelease>", lambda _: self._refresh_p1())
            mk_btn(sp, "+", _inc, bg=S3, fg=TXT2, hover=BORD2, fs=14, px=10, py=3).pack(side="left")

        self._lbl_p1 = tk.Label(lft, text="", font=F(10, True), fg=ACC, bg=S1)
        self._lbl_p1.pack(anchor="w", pady=(16, 2))
        tk.Frame(lft, bg=BORD, height=1).pack(fill="x", pady=(10, 16))
        mk_btn(lft, "  Siguiente  →  ", self._p1_next,
               bg=ACC, hover=ACCH, fs=12, px=28, py=10,
               tip="Ir al Paso 2 (Enter)").pack(anchor="w")

        sh2, rgt = card(outer, padx=22, pady=20)
        sh2.grid(row=0, column=1, sticky="nsew")
        tk.Label(rgt, text="Vista previa", font=F(13, True), fg=TXT, bg=S1).pack(anchor="w")
        tk.Label(rgt, text="Número = posición de cada foto",
                 font=F(9), fg=MUT, bg=S1).pack(anchor="w", pady=(2, 12))
        self._grid_cv = tk.Canvas(rgt, bg=BG, highlightthickness=1, highlightbackground=BORD)
        self._grid_cv.pack(expand=True, fill="both")
        self._grid_cv.bind("<Configure>", lambda _: self._refresh_p1())
        self.after(120, self._refresh_p1)

    def _apply_preset(self, fi, co):
        self._var_f.set(str(fi))
        self._var_c.set(str(co))
        self._refresh_p1()

    def _refresh_p1(self, _=None):
        try:
            fi, co = int(self._var_f.get()), int(self._var_c.get())
            if fi > 0 and co > 0:
                self._lbl_p1.config(text=f"Cuadrícula {fi} × {co}  →  {fi*co} fotos/collage", fg=ACC)
                self._draw_grid_preview(fi, co)
                self._status(f"Cuadrícula {fi} × {co}", GRN)
            else:
                self._lbl_p1.config(text="Los valores deben ser mayores a 0", fg=YEL)
        except ValueError:
            self._lbl_p1.config(text="Ingresa números enteros válidos", fg=RED)

    def _draw_grid_preview(self, filas, cols):
        cv  = self._grid_cv
        cv.delete("all")
        W, H = cv.winfo_width() or 380, cv.winfo_height() or 320
        pad, gap = 16, 5
        cw = max(1, (W - 2*pad - (cols  - 1)*gap) / cols)
        ch = max(1, (H - 2*pad - (filas - 1)*gap) / filas)
        for r in range(filas):
            for c in range(cols):
                x1 = pad + c*(cw+gap)
                y1 = pad + r*(ch+gap)
                cv.create_rectangle(x1+2, y1+2, x1+cw+2, y1+ch+2, fill=BORD, outline="")
                cv.create_rectangle(x1, y1, x1+cw, y1+ch, fill=ACCL, outline=ACC, width=1)
                cx2, cy2 = x1+cw/2, y1+ch/2
                cv.create_text(cx2, cy2-6,  text=str(r*cols+c+1), fill=ACC,  font=F(12, True))
                cv.create_text(cx2, cy2+10, text="foto",            fill=ACCM, font=F(7))

    def _p1_next(self):
        self.unbind("<Return>")
        try:
            fi, co = int(self._var_f.get()), int(self._var_c.get())
            if fi <= 0 or co <= 0: raise ValueError
            self.filas, self.columnas = fi, co
        except ValueError:
            messagebox.showerror("Error", "Filas y columnas deben ser enteros positivos.")
            return
        self.paso2()

    # ═══════════════════════════════════════════════════════
    #  PASO 2
    # ═══════════════════════════════════════════════════════
    def paso2(self):
        self._clear(1)
        self._sel_cell  = None
        self._prev_imgs = []
        self._cell_order = []
        self._cell_cvs   = {}
        self._prev_cache = {}
        self._status("Carga y organiza tus fotos", YEL)
        self.bind("<Escape>", lambda _: self.paso1())

        root = self._content

        # Toolbar
        tb = tk.Frame(root, bg=HDR2, height=52)
        tb.pack(fill="x")
        tb.pack_propagate(False)
        for txt, cmd, bg, hv, tip in [
            ("  ＋ Imágenes  ", self._load_files,  ACC,  ACCH, "Cargar imágenes"),
            ("  ＋ Carpeta  ",  self._load_folder, EMR,  EMRH, "Cargar carpeta completa"),
            ("  ✔ Todas  ",    lambda: self._toggle(True),  GRN,  GRNH, "Seleccionar todas"),
            ("  ✖ Ninguna  ",  lambda: self._toggle(False), RED,  REDH, "Deseleccionar todas"),
        ]:
            mk_btn(tb, txt, cmd, bg=bg, hover=hv, fs=9, px=6, py=6,
                   tip=tip).pack(side="left", padx=(0, 6), pady=11)
        self._lbl_cnt = tk.Label(tb, text="", font=F(10, True), fg=YEL, bg=HDR2)
        self._lbl_cnt.pack(side="right", padx=14)

        tk.Frame(root, bg=ACC, height=2).pack(fill="x")

        # PanedWindow — divisor arrastrable
        paned = tk.PanedWindow(root, orient="horizontal",
                               bg=BORD2, sashwidth=6,
                               sashrelief="flat", sashpad=0,
                               showhandle=True, handlesize=30)
        paned.pack(expand=True, fill="both")

        # ═══ Panel galería ═══
        gal_outer = tk.Frame(paned, bg=BG)
        paned.add(gal_outer, stretch="always", minsize=320)
        gal_outer.rowconfigure(1, weight=1)
        gal_outer.columnconfigure(0, weight=1)

        gal_top = tk.Frame(gal_outer, bg=S1, padx=14, pady=8)
        gal_top.grid(row=0, column=0, sticky="ew", padx=(8, 0), pady=(8, 0))
        tk.Label(gal_top, text="GALERÍA DE FOTOS", font=F(9, True), fg=MUT, bg=S1).pack(side="left")
        self._lbl_gal_info = tk.Label(gal_top, text="", font=F(8), fg=DIM, bg=S1)
        self._lbl_gal_info.pack(side="right")

        gal_scroll = tk.Frame(gal_outer, bg=S1)
        gal_scroll.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=(0, 8))
        self._canvas = tk.Canvas(gal_scroll, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(gal_scroll, orient="vertical",
                           command=self._canvas.yview,
                           style="Thin.Vertical.TScrollbar")
        self._canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._canvas.pack(side="left", expand=True, fill="both")
        self._inner = tk.Frame(self._canvas, bg=BG)
        self._canvas.create_window((0, 0), window=self._inner, anchor="nw")
        self._inner.bind("<Configure>", lambda _: self._canvas.configure(
            scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<MouseWheel>",
            lambda e: self._canvas.yview_scroll(-1*(e.delta//120), "units"))
        self._canvas.bind("<Configure>", self._on_gal_resize)

        # ═══ Panel previsualización ═══
        prev_outer = tk.Frame(paned, bg=BG)
        paned.add(prev_outer, stretch="always", minsize=260)
        prev_outer.rowconfigure(3, weight=1)
        prev_outer.columnconfigure(0, weight=1)
        paned.after(80, lambda: paned.sash_place(
            0, int(paned.winfo_width() * 0.58), 0))

        ph = tk.Frame(prev_outer, bg=HDR, padx=14, pady=10)
        ph.grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=(8, 0))
        tk.Label(ph, text="PREVISUALIZACIÓN",
                 font=F(10, True), fg=HTXT, bg=HDR).pack(side="left")
        tk.Label(ph, text="Clic en 2 celdas para intercambiar",
                 font=F(8), fg=HMUT, bg=HDR).pack(side="right")

        gc = tk.Frame(prev_outer, bg=S2, padx=12, pady=8)
        gc.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        tk.Label(gc, text="Cuadrícula:", font=F(9, True), fg=TXT2, bg=S2).pack(side="left", padx=(0, 10))

        self._p2_f_var = tk.StringVar(value=str(self.filas))
        self._p2_c_var = tk.StringVar(value=str(self.columnas))
        for label, sv in [("Filas", self._p2_f_var), ("Cols", self._p2_c_var)]:
            tk.Label(gc, text=label, font=F(8), fg=MUT, bg=S2).pack(side="left")
            cf2 = tk.Frame(gc, bg=S2)
            cf2.pack(side="left", padx=(3, 10))
            v = sv

            def _dm(v=v): self._p2_spin(v, -1)
            def _ip(v=v): self._p2_spin(v, +1)

            mk_btn(cf2, "−", _dm, bg=BORD, fg=TXT2, hover=BORD2, fs=10, px=6, py=2).pack(side="left")
            e = tk.Entry(cf2, textvariable=v, width=3, font=F(11, True),
                         fg=TXT, bg=S1, justify="center", relief="flat", bd=3,
                         highlightthickness=1, highlightbackground=BORD, highlightcolor=ACC)
            e.pack(side="left", padx=3)
            e.bind("<KeyRelease>", lambda _: self._p2_update_grid())
            mk_btn(cf2, "+", _ip, bg=BORD, fg=TXT2, hover=BORD2, fs=10, px=6, py=2).pack(side="left")

        self._lbl_gc_info = tk.Label(
            gc, text=f"= {self.filas * self.columnas} fotos/collage",
            font=F(9, True), fg=ACC, bg=S2)
        self._lbl_gc_info.pack(side="left")

        pbtns = tk.Frame(prev_outer, bg=S1, padx=10, pady=7)
        pbtns.grid(row=2, column=0, sticky="ew", padx=(0, 8))
        for txt, cmd, bg, hv, tip in [
            ("  🔀 Mezclar  ",    self._shuffle_preview, PURP, "#6d28d9", "Orden aleatorio"),
            ("  ↺ Restablecer  ", self._reset_preview,   S3,   BORD2,    "Orden original"),
        ]:
            mk_btn(pbtns, txt, cmd, bg=bg,
                   fg=WHT if bg != S3 else TXT2,
                   hover=hv, fs=9, px=6, py=5, tip=tip).pack(side="left", padx=(0, 6))
        self._lbl_prev_status = tk.Label(pbtns, text="", font=F(8), fg=YEL, bg=S1)
        self._lbl_prev_status.pack(side="right")

        self._prev_cv = tk.Canvas(prev_outer, bg=BG,
                                   highlightthickness=1, highlightbackground=BORD)
        self._prev_cv.grid(row=3, column=0, sticky="nsew", padx=(0, 8), pady=(4, 8))
        self._prev_cv.bind("<Button-1>", self._preview_click)
        self._prev_cv.bind("<Configure>", lambda _: self._schedule_preview())

        bot = tk.Frame(root, bg=S1, pady=10, padx=18)
        bot.pack(fill="x")
        tk.Frame(bot, bg=BORD, height=1).pack(fill="x", pady=(0, 10))
        bf = tk.Frame(bot, bg=S1)
        bf.pack(fill="x")
        mk_btn(bf, "  ← Anterior  ", self.paso1,
               bg=S3, fg=TXT2, hover=BORD2, fs=10,
               tip="Volver al Paso 1 (Escape)").pack(side="left")
        self._btn_crear = mk_btn(bf, "  Generar Collage  →  ", self._p2_next,
                                  bg=GRN, fg=WHT, hover=GRNH, fs=12, px=26, py=9,
                                  tip="Generar con la disposición actual")
        self._btn_crear.pack(side="right")
        self._btn_crear.config(state="disabled", bg=DIM, cursor="arrow")

        self._render_gallery()

    # ── Carga de imágenes — hilo de fondo ───────────────────
    def _load_files(self):
        rutas = filedialog.askopenfilenames(
            title="Selecciona imágenes",
            filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp *.gif *.webp")])
        if rutas:
            self._add_items(list(rutas))

    def _load_folder(self):
        carpeta = filedialog.askdirectory(title="Selecciona una carpeta")
        if not carpeta:
            return
        exts  = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp"}
        rutas = [os.path.join(carpeta, f)
                 for f in sorted(os.listdir(carpeta))
                 if os.path.splitext(f)[1].lower() in exts]
        if rutas:
            self._add_items(rutas)
        else:
            messagebox.showinfo("Sin imágenes", "No se encontraron imágenes en esa carpeta.")

    def _add_items(self, rutas):
        existing = {it[0] for it in self.items}
        new_rutas = [r for r in rutas if r not in existing]
        if not new_rutas:
            return

        self._status(f"Cargando {len(new_rutas)} foto(s)…", YEL)

        BATCH = 15  # procesar en lotes para mostrar progreso progresivo

        def worker():
            batch = []
            for ruta in new_rutas:
                try:
                    img   = Image.open(ruta)
                    img   = ImageOps.exif_transpose(img)
                    thumb = cover_fill(img, THUMB_W, THUMB_H)
                    batch.append((ruta, thumb))
                except Exception as e:
                    print(f"Error: {ruta}: {e}")
                if len(batch) >= BATCH:
                    b = batch[:]
                    batch.clear()
                    self.after(0, lambda ll=b: _add_batch(ll))
            if batch:
                self.after(0, lambda ll=batch: _add_batch(ll, final=True))
            elif new_rutas:
                self.after(0, lambda: self._status(
                    f"{len(new_rutas)} foto(s) cargada(s)", GRN))

        def _add_batch(loaded, final=False):
            for ruta, thumb in loaded:
                photo = ImageTk.PhotoImage(thumb)
                var   = tk.BooleanVar(value=True)
                self.items.append([ruta, photo, var])
            self._sync_placement()
            self._render_gallery()
            if final:
                self._status(f"{len(new_rutas)} foto(s) cargada(s)", GRN)

        threading.Thread(target=worker, daemon=True).start()

    # ── Placement ────────────────────────────────────────────
    def _sync_placement(self):
        slots   = self.filas * self.columnas
        sel_set = {r for r, _, v in self.items if v.get()}
        if len(self.placement) != slots:
            self.placement = [None] * slots
        for i in range(slots):
            if self.placement[i] not in sel_set:
                self.placement[i] = None
        in_pl = {p for p in self.placement if p}
        for ruta, _, var in self.items:
            if var.get() and ruta not in in_pl:
                for i in range(slots):
                    if self.placement[i] is None:
                        self.placement[i] = ruta
                        in_pl.add(ruta)
                        break

    def _reset_preview(self):
        slots = self.filas * self.columnas
        sel   = [r for r, _, v in self.items if v.get()]
        self.placement = (sel[:slots] + [None] * slots)[:slots]
        self._sel_cell = None
        self._schedule_preview()
        self._lbl_prev_status.config(text="Orden restablecido ✓", fg=GRN)

    def _shuffle_preview(self):
        filled = [r for r in self.placement if r]
        random.shuffle(filled)
        slots = self.filas * self.columnas
        self.placement = (filled + [None] * slots)[:slots]
        self._sel_cell = None
        self._schedule_preview()
        self._lbl_prev_status.config(text="Mezclado aleatoriamente ✓", fg=PURP)

    # ── Galería ─────────────────────────────────────────────
    def _on_gal_resize(self, _=None):
        if self._gal_resize_job:
            self.after_cancel(self._gal_resize_job)
        self._gal_resize_job = self.after(160, self._do_gal_resize)

    def _do_gal_resize(self):
        self._gal_resize_job = None
        w = self._canvas.winfo_width()
        if w < 10:
            return
        cols = max(1, (w - 12) // (THUMB_W + 10))
        if cols != self._gal_cols:
            self._gal_cols = cols
            self._render_gallery()

    def _p2_spin(self, var, delta):
        try:    var.set(str(max(1, min(20, int(var.get()) + delta))))
        except ValueError: pass
        self._p2_update_grid()

    def _p2_update_grid(self):
        try:
            fi, co = int(self._p2_f_var.get()), int(self._p2_c_var.get())
            if fi <= 0 or co <= 0: return
        except (ValueError, AttributeError):
            return
        self.filas, self.columnas = fi, co
        if hasattr(self, "_lbl_gc_info"):
            self._lbl_gc_info.config(text=f"= {fi*co} fotos/collage")
        # Resetear cache de preview al cambiar dimensiones
        self._prev_cache.clear()
        self._sync_placement()
        self._render_gallery()

    def _render_gallery(self):
        """Rebuild completo solo cuando cambia el orden/número de fotos o columnas.
        De lo contrario, hace actualización incremental de estados visuales."""
        current_order = [r for r, _, _ in self.items]
        need_rebuild  = (current_order != self._cell_order
                         or self._gal_cols != self._prev_gal_cols)

        total = len(self.items)
        if hasattr(self, "_lbl_gal_info"):
            self._lbl_gal_info.config(text=f"{total} foto(s)")

        if not self.items:
            for w in self._inner.winfo_children():
                w.destroy()
            self._cell_cvs.clear()
            self._cell_order    = []
            self._prev_gal_cols = self._gal_cols
            ef = tk.Frame(self._inner, bg=BG)
            ef.pack(expand=True, fill="both", pady=60)
            tk.Label(ef, text="📷",           font=("Segoe UI Emoji", 48), fg=DIM,  bg=BG).pack()
            tk.Label(ef, text="Sin fotos",    font=F(15, True),            fg=MUT,  bg=BG).pack(pady=6)
            tk.Label(ef, text="Usa los botones de arriba para agregar imágenes.",
                     font=F(10), fg=DIM, bg=BG, justify="center").pack()
            self._update_counter()
            return

        if need_rebuild:
            for w in self._inner.winfo_children():
                w.destroy()
            self._cell_cvs.clear()
            for idx, (ruta, photo, var) in enumerate(self.items):
                r, c = divmod(idx, self._gal_cols)
                cv = self._make_cell(r, c, ruta, photo, var)
                self._cell_cvs[ruta] = cv
            self._cell_order    = current_order
            self._prev_gal_cols = self._gal_cols
        else:
            # Actualización incremental: no toca widgets, solo visual
            self._sync_placement()
            for ruta, _, var in self.items:
                if ruta in self._cell_cvs:
                    self._refresh_cell(ruta, var, self._cell_cvs[ruta])

        self._sync_placement()
        self._update_counter()
        self._schedule_preview()

    def _make_cell(self, row, col, ruta, photo, var):
        """Crea una celda de galería y devuelve el canvas."""
        outer = tk.Frame(self._inner, bg=BG)
        outer.grid(row=row, column=col, padx=6, pady=6)

        cv = tk.Canvas(outer, width=THUMB_W, height=THUMB_H,
                       highlightthickness=2, highlightbackground=BORD,
                       cursor="hand2")
        cv.pack()
        cv.create_image(0, 0, image=photo, anchor="nw", tags="img")
        # Franja nombre
        cv.create_rectangle(0, THUMB_H-22, THUMB_W, THUMB_H,
                            fill=HDR, stipple="gray50", tags="strip")
        nombre = os.path.basename(ruta)
        if len(nombre) > 22: nombre = nombre[:19] + "…"
        cv.create_text(THUMB_W//2, THUMB_H-11, text=nombre,
                       fill=WHT, font=F(7), tags="namelbl")
        # Botón eliminar
        cv.create_oval(THUMB_W-22, 4, THUMB_W-4, 22,
                       fill=HDR, stipple="gray50", outline="", tags="rmbg")
        cv.create_text(THUMB_W-13, 13, text="✕", fill=WHT, font=F(8, True), tags="rm")

        def remove_photo():
            self.items[:] = [it for it in self.items if it[0] != ruta]
            self._cell_cvs.pop(ruta, None)
            self._sync_placement()
            self._render_gallery()

        def on_click(e):
            if e.x >= THUMB_W-26 and e.y <= 26:
                remove_photo()
            else:
                var.set(not var.get())
                # Incremental: sin reconstruir widgets
                self._sync_placement()
                for r2, _, v2 in self.items:
                    if r2 in self._cell_cvs:
                        self._refresh_cell(r2, v2, self._cell_cvs[r2])
                self._update_counter()
                self._schedule_preview()

        def on_motion(e):
            cv.itemconfig("rm", fill=RED if (e.x >= THUMB_W-26 and e.y <= 26) else WHT)

        cv.bind("<Button-1>", on_click)
        cv.bind("<Motion>",   on_motion)
        self._refresh_cell(ruta, var, cv)
        return cv

    def _refresh_cell(self, ruta, var, cv):
        """Actualiza estado visual (borde + badge) de una celda existente."""
        sel = var.get()
        cv.config(highlightthickness=3 if sel else 2,
                  highlightbackground=ACC if sel else BORD)
        cv.delete("badge")
        if sel:
            try:
                pos = next(i+1 for i, r in enumerate(self.placement) if r == ruta)
                cv.create_oval(4, 4, 24, 24, fill=ACC, outline=WHT, width=1, tags="badge")
                cv.create_text(14, 14, text=str(pos), fill=WHT, font=F(8, True), tags="badge")
            except StopIteration:
                pass

    def _toggle(self, valor):
        for _, _, v in self.items:
            v.set(valor)
        self._sync_placement()
        for ruta, _, var in self.items:
            if ruta in self._cell_cvs:
                self._refresh_cell(ruta, var, self._cell_cvs[ruta])
        self._update_counter()
        self._schedule_preview()

    def _update_counter(self):
        slots = self.filas * self.columnas
        sel   = sum(1 for _, _, v in self.items if v.get())
        if sel == 0:
            texto, clr = "Ninguna foto seleccionada", RED
        elif sel <= slots:
            r     = slots - sel
            texto = f"{sel} / {slots} fotos" + ("  ·  ¡lista!" if r == 0 else f"  ·  faltan {r}")
            clr   = GRN if r == 0 else YEL
        else:
            n = math.ceil(sel / slots)
            texto, clr = f"{sel} fotos → {n} collages de {slots} c/u", HACC
        if hasattr(self, "_lbl_cnt"):
            self._lbl_cnt.config(text=texto, fg=clr)
        activo = sel > 0
        if hasattr(self, "_btn_crear"):
            self._btn_crear.config(
                state="normal" if activo else "disabled",
                bg=GRN if activo else DIM,
                cursor="hand2" if activo else "arrow")

    # ── Preview — cache + debounce ─────────────────────────
    def _schedule_preview(self):
        """Debounce: evita re-renders redundantes en ráfagas de eventos."""
        if self._prev_render_job:
            self.after_cancel(self._prev_render_job)
        self._prev_render_job = self.after(40, self._render_preview)

    def _get_prev_photo(self, ruta, tw, th):
        """Devuelve thumbnail cacheado; evita leer disco en cada render."""
        # Redondear a múltiplos de 4 para maximizar reutilización
        tw4 = max(4, round(tw / 4) * 4)
        th4 = max(4, round(th / 4) * 4)
        key = (ruta, tw4, th4)
        if key not in self._prev_cache:
            # Evicción simple si el cache crece mucho
            if len(self._prev_cache) > 300:
                for k in list(self._prev_cache)[:40]:
                    del self._prev_cache[k]
            try:
                img = Image.open(ruta)
                img = ImageOps.exif_transpose(img)
                img.thumbnail((tw4, th4), Image.Resampling.LANCZOS)
                self._prev_cache[key] = ImageTk.PhotoImage(img)
            except Exception:
                self._prev_cache[key] = None
        return self._prev_cache[key]

    def _render_preview(self):
        self._prev_render_job = None
        cv = self._prev_cv
        cv.delete("all")
        self._prev_imgs.clear()
        W, H = cv.winfo_width() or 400, cv.winfo_height() or 340
        fi, co = self.filas, self.columnas
        pad, gap = 10, 5
        cw = max(1, (W - 2*pad - (co - 1)*gap) / co)
        ch = max(1, (H - 2*pad - (fi - 1)*gap) / fi)

        for idx in range(fi * co):
            r, c = divmod(idx, co)
            x1 = pad + c*(cw+gap)
            y1 = pad + r*(ch+gap)
            x2, y2 = x1+cw, y1+ch
            cx, cy2 = (x1+x2)/2, (y1+y2)/2
            is_sel = (idx == self._sel_cell)
            ruta   = self.placement[idx] if idx < len(self.placement) else None

            # Sombra
            cv.create_rectangle(x1+2, y1+2, x2+2, y2+2, fill=BORD, outline="")

            if ruta:
                cell_bg = "#fff8ee" if is_sel else S1
                cv.create_rectangle(x1, y1, x2, y2, fill=cell_bg, outline="")
                # Imagen desde cache (sin disco si ya fue cargada)
                mw, mh = max(4, int(cw)-4), max(4, int(ch)-4)
                photo  = self._get_prev_photo(ruta, mw, mh)
                if photo:
                    self._prev_imgs.append(photo)
                    iw, ih = photo.width(), photo.height()
                    ix = int(x1 + (cw - iw) / 2)
                    iy = int(y1 + (ch - ih) / 2)
                    cv.create_image(ix, iy, image=photo, anchor="nw")
                # Borde
                cv.create_rectangle(x1, y1, x2, y2,
                                    fill="", outline=ORG if is_sel else ACC,
                                    width=3 if is_sel else 1)
                # Badge
                br = 11
                cv.create_oval(x1+4, y1+4, x1+4+2*br, y1+4+2*br,
                               fill=ACC, outline=WHT, width=1)
                cv.create_text(x1+4+br, y1+4+br, text=str(idx+1),
                               fill=WHT, font=F(8, True))
                if is_sel:
                    cv.create_rectangle(x1, y2-22, x2, y2, fill=ORG, outline="")
                    cv.create_text(cx, y2-11, text="↕ seleccionada",
                                   fill=WHT, font=F(7, True))
            else:
                cv.create_rectangle(x1, y1, x2, y2, fill=S2, outline=BORD, width=1)
                cv.create_text(cx, cy2-8,  text=str(idx+1), fill=DIM, font=F(12, True))
                cv.create_text(cx, cy2+10, text="vacío",     fill=DIM, font=F(8))

    def _preview_click(self, e):
        cv = self._prev_cv
        W, H = cv.winfo_width(), cv.winfo_height()
        fi, co = self.filas, self.columnas
        pad, gap = 10, 5
        cw = max(1, (W - 2*pad - (co-1)*gap) / co)
        ch = max(1, (H - 2*pad - (fi-1)*gap) / fi)
        c  = int((e.x - pad) / (cw+gap))
        r  = int((e.y - pad) / (ch+gap))
        if c < 0 or c >= co or r < 0 or r >= fi:
            return
        idx = r * co + c
        if self._sel_cell is None:
            self._sel_cell = idx
            self._lbl_prev_status.config(
                text=f"Celda {idx+1} seleccionada — clic en otra para intercambiar", fg=YEL)
        else:
            if self._sel_cell != idx:
                slots = len(self.placement)
                while max(self._sel_cell, idx) >= slots:
                    self.placement.append(None)
                self.placement[self._sel_cell], self.placement[idx] = \
                    self.placement[idx], self.placement[self._sel_cell]
                self._lbl_prev_status.config(
                    text=f"Celdas {self._sel_cell+1} y {idx+1} intercambiadas ✓", fg=GRN)
                # Refrescar badges sin rebuild de galería
                self._sync_placement()
                for ruta, _, var in self.items:
                    if ruta in self._cell_cvs:
                        self._refresh_cell(ruta, var, self._cell_cvs[ruta])
            self._sel_cell = None
        self._render_preview()

    def _p2_next(self):
        self.unbind("<Escape>")
        first = [r for r in self.placement if r]
        all_s = [r for r, _, v in self.items if v.get()]
        extra = [r for r in all_s if r not in set(first)]
        arch  = first + extra
        if not arch:
            messagebox.showerror("Sin fotos", "Selecciona al menos una imagen.")
            return
        self.paso3(arch)

    # ═══════════════════════════════════════════════════════
    #  PASO 3
    # ═══════════════════════════════════════════════════════
    def paso3(self, archivos):
        self._clear(2)
        self._status("Generando collage…", HACC)

        root  = self._content
        slots = self.filas * self.columnas
        n_col = math.ceil(len(archivos) / slots)

        hero = tk.Frame(root, bg=HDR2, height=60)
        hero.pack(fill="x")
        hero.pack_propagate(False)
        info = (f"Cuadrícula {self.filas} × {self.columnas}   ·   "
                f"{len(archivos)} fotos   ·   {n_col} collage(s)")
        tk.Label(hero, text=info, font=F(11), fg=HMUT, bg=HDR2).pack(
            side="left", padx=24, pady=18)

        outer = tk.Frame(root, bg=BG)
        outer.pack(expand=True, fill="both", padx=60, pady=28)
        sh, card_f = card(outer, padx=50, pady=36)
        sh.pack(expand=True, fill="both")

        tk.Label(card_f, text="Generando tu collage",
                 font=F(24, True), fg=TXT, bg=S1).pack(pady=(0, 6))
        tk.Label(card_f, text="Por favor espera mientras se procesa cada imagen",
                 font=F(10), fg=MUT, bg=S1).pack()
        tk.Frame(card_f, bg=BORD, height=1).pack(fill="x", pady=20)

        self._lbl_estado = tk.Label(card_f, text="Preparando…",
                                     font=F(13, True), fg=TXT, bg=S1)
        self._lbl_estado.pack()
        self._lbl_det = tk.Label(card_f, text="", font=F(9), fg=MUT,
                                  bg=S1, wraplength=540)
        self._lbl_det.pack(pady=(4, 16))

        self._barra = ttk.Progressbar(card_f, orient="horizontal", length=540,
                                       mode="determinate",
                                       style="Studio.Horizontal.TProgressbar")
        self._barra.pack()

        met = tk.Frame(card_f, bg=S1)
        met.pack(pady=16)
        self._lbl_pct = tk.Label(met, text="0 %",
                                  font=("Segoe UI", 44, "bold"),
                                  fg=ACC, bg=S1, width=5)
        self._lbl_pct.pack(side="left", padx=24)
        rm = tk.Frame(met, bg=S1)
        rm.pack(side="left", padx=12)
        self._lbl_cnt3 = tk.Label(rm, text="0 / 0",
                                   font=F(16, True), fg=TXT2, bg=S1)
        self._lbl_cnt3.pack(anchor="w")
        tk.Label(rm, text="fotos procesadas", font=F(9), fg=DIM, bg=S1).pack(anchor="w")

        tk.Frame(card_f, bg=BORD, height=1).pack(fill="x", pady=18)
        tk.Label(card_f,
                 text="El collage se guardará en la misma carpeta de las fotos  ·  JPG · Calidad 95 %",
                 font=F(9), fg=DIM, bg=S1).pack()

        self._act_frame = tk.Frame(card_f, bg=S1)
        self._act_frame.pack(pady=(20, 0))
        self.update_idletasks()

        def on_progress(val, total):
            pct = int(val / total * 100) if total > 0 else 0
            self._lbl_pct.config(text=f"{pct} %", fg=GRN if pct >= 100 else ACC)
            self._lbl_cnt3.config(text=f"{val} / {total}")
            self._lbl_pct.update_idletasks()

        def on_fin(rutas):
            on_progress(len(archivos), len(archivos))
            n    = len(rutas)
            dire = os.path.dirname(rutas[0])
            lista = "\n".join(f"  • {os.path.basename(r)}" for r in rutas)
            self._lbl_estado.config(text="¡Collage generado con éxito!  ✓", fg=GRN)
            self._lbl_det.config(text="")
            self._status(f"{n} collage(s) guardado(s)", GRN)

            def abrir():
                try: subprocess.run(["explorer", dire], check=False)
                except Exception: pass

            for txt, cmd, bg, hv, tip in [
                ("  📂  Abrir carpeta  ", abrir, EMR, EMRH,
                 "Abrir en el explorador"),
                ("  ↩  Crear otro  ",
                 lambda: [self.items.clear(), self.paso1()],
                 ACC, ACCH, "Volver al inicio"),
                ("  ✕  Salir  ", self.destroy, S3, RED, "Cerrar"),
            ]:
                mk_btn(self._act_frame, txt, cmd, bg=bg,
                       fg=WHT if bg != S3 else TXT2,
                       hover=hv, fs=11, px=18, py=8, tip=tip).pack(
                       side="left", padx=6)

            messagebox.showinfo(
                "¡Listo!",
                f"Se {'generó' if n == 1 else 'generaron'} {n} collage(s):\n\n"
                f"{lista}\n\n📂 Carpeta:\n{dire}")

        def on_error(msg):
            messagebox.showerror("Error al guardar",
                                  f"No se pudo guardar el collage.\n\n{msg}")
            self._status("Error al guardar", RED)
            self.paso2()

        crear_collages(self.filas, self.columnas, archivos,
                       self._barra, self._lbl_estado, self._lbl_det,
                       on_fin, on_error, on_progress)


# ═══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = CollageApp()
    app.mainloop()
