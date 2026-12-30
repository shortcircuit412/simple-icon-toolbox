import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageChops, ImageDraw, ImageOps

# --- Configuration ---
ctk.set_appearance_mode("Dark")  # "System", "Dark", or "Light"
ctk.set_default_color_theme("blue")

HISTORY_FILE = Path(__file__).parent / "ico_history.json"
DEFAULT_SIZES = [16, 32, 48, 64, 128, 256]
SCALE_PRESETS = ["Source", "256", "512", "1024", "2048", "Custom"]
DEFAULT_RADIUS_RATIO = 0.22  # ~22% of side length for a modern rounded icon
SUPPORTED_INPUTS = [
    ("Image files", "*.png *.jpg *.jpeg *.bmp *.webp *.tiff *.tga"),
    ("All files", "*.*"),
]


def scale_input_image(img: Image.Image, target_side: int | None, keep_square: bool = False) -> Image.Image:
    """Scale input image to a target pixel size before icon masking/export."""
    rgba = img.convert("RGBA")
    if not target_side or target_side <= 0:
        return rgba
    if keep_square:
        return ImageOps.fit(rgba, (target_side, target_side), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    w, h = rgba.size
    if w == 0 or h == 0:
        return rgba
    scale = target_side / max(w, h)
    return rgba.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS)


def make_modern_square_icon(img: Image.Image, radius_ratio: float = DEFAULT_RADIUS_RATIO) -> Image.Image:
    """Center-crop to a square and apply an anti-aliased rounded-corner mask while keeping alpha."""
    rgba = img.convert("RGBA")
    side = max(rgba.size)
    # Work at a clean square resolution (at least 512px for crisp anti-aliased edges)
    work_size = max(side, 512)
    square = ImageOps.fit(rgba, (work_size, work_size), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))

    radius = max(1, int(work_size * radius_ratio))

    # Supersampled rounded-rectangle mask for smooth edges
    scale = 4
    mask_large = Image.new("L", (work_size * scale, work_size * scale), 0)
    draw = ImageDraw.Draw(mask_large)
    draw.rounded_rectangle(
        (0, 0, work_size * scale - 1, work_size * scale - 1),
        radius=radius * scale,
        fill=255,
    )
    mask = mask_large.resize((work_size, work_size), Image.Resampling.LANCZOS)

    existing_alpha = square.getchannel("A")
    square.putalpha(ImageChops.darker(existing_alpha, mask))
    return square


class IconConverterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Image to ICO Converter")
        self.geometry("960x690")
        self.minsize(820, 610)

        self.input_path: Path | None = None
        self.output_path: Path | None = None
        self.preview_ctk_image: ctk.CTkImage | None = None
        self.size_vars: dict[int, ctk.BooleanVar] = {}
        self.history: list[dict] = self._load_history()

        self.pre_edit_var = ctk.BooleanVar(value=True)
        self.radius_var = ctk.DoubleVar(value=DEFAULT_RADIUS_RATIO)

        self._build_layout()
        self._refresh_history_ui()

    # --- UI Layout ---
    def _build_layout(self):
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        # Left Panel: Controls & Preview
        self.main_frame = ctk.CTkFrame(self, corner_radius=10)
        self.main_frame.grid(row=0, column=0, padx=(16, 8), pady=16, sticky="nsew")
        self.main_frame.grid_columnconfigure(1, weight=1)

        header_row = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header_row.grid(row=0, column=0, columnspan=3, padx=16, pady=(16, 12), sticky="ew")
        header_row.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            header_row,
            text="ICO Converter",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title_label.grid(row=0, column=0, sticky="w")

        self.theme_switch = ctk.CTkSegmentedButton(
            header_row,
            values=["Dark", "Light", "System"],
            command=lambda mode: ctk.set_appearance_mode(mode),
        )
        self.theme_switch.set("Dark")
        self.theme_switch.grid(row=0, column=1, sticky="e")

        # Input File Row
        ctk.CTkLabel(self.main_frame, text="Input:").grid(row=1, column=0, padx=(16, 8), pady=6, sticky="w")
        self.input_entry = ctk.CTkEntry(self.main_frame, placeholder_text="Select an image file...")
        self.input_entry.grid(row=1, column=1, padx=4, pady=6, sticky="ew")
        ctk.CTkButton(self.main_frame, text="Browse", width=90, command=self._browse_input).grid(
            row=1, column=2, padx=(4, 16), pady=6
        )

        # Input Scale Row
        scale_frame = ctk.CTkFrame(self.main_frame, corner_radius=8)
        scale_frame.grid(row=2, column=0, columnspan=3, padx=16, pady=(2, 6), sticky="ew")

        ctk.CTkLabel(scale_frame, text="Input scale:").pack(side="left", padx=(12, 8), pady=8)
        self.scale_var = ctk.StringVar(value="1024")
        self.scale_menu = ctk.CTkOptionMenu(
            scale_frame,
            values=SCALE_PRESETS,
            variable=self.scale_var,
            width=110,
            command=self._on_scale_changed,
        )
        self.scale_menu.pack(side="left", padx=4, pady=8)

        self.custom_scale_entry = ctk.CTkEntry(scale_frame, width=80, placeholder_text="px")
        self.custom_scale_entry.insert(0, "1024")
        self.custom_scale_entry.pack(side="left", padx=4, pady=8)
        self.custom_scale_entry.configure(state="disabled")
        self.custom_scale_entry.bind("<KeyRelease>", lambda _e: self._refresh_preview_if_loaded())

        # Input Pre-Edit Option (Square + Rounded Edges)
        pre_edit_frame = ctk.CTkFrame(self.main_frame, corner_radius=8)
        pre_edit_frame.grid(row=3, column=0, columnspan=3, padx=16, pady=(2, 6), sticky="ew")
        pre_edit_frame.grid_columnconfigure(2, weight=1)

        self.pre_edit_cb = ctk.CTkCheckBox(
            pre_edit_frame,
            text="Pre-edit: Square + rounded edges",
            variable=self.pre_edit_var,
            command=self._on_pre_edit_changed,
        )
        self.pre_edit_cb.grid(row=0, column=0, padx=(12, 10), pady=8, sticky="w")

        self.radius_label = ctk.CTkLabel(pre_edit_frame, text="Radius: 22%", width=82)
        self.radius_label.grid(row=0, column=1, padx=(4, 4), pady=8, sticky="e")

        self.radius_slider = ctk.CTkSlider(
            pre_edit_frame,
            from_=0.05,
            to=0.50,
            variable=self.radius_var,
            command=self._on_radius_changed,
        )
        self.radius_slider.grid(row=0, column=2, padx=(4, 12), pady=8, sticky="ew")

        # Output File Row
        ctk.CTkLabel(self.main_frame, text="Output:").grid(row=4, column=0, padx=(16, 8), pady=6, sticky="w")
        self.output_entry = ctk.CTkEntry(self.main_frame, placeholder_text="Output .ico file path...")
        self.output_entry.grid(row=4, column=1, padx=4, pady=6, sticky="ew")
        ctk.CTkButton(self.main_frame, text="Save As", width=90, command=self._browse_output).grid(
            row=4, column=2, padx=(4, 16), pady=6
        )

        # Sizes Selection
        sizes_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        sizes_frame.grid(row=5, column=0, columnspan=3, padx=16, pady=(8, 4), sticky="ew")
        ctk.CTkLabel(sizes_frame, text="Icon Sizes:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 10))
        for size in DEFAULT_SIZES:
            var = ctk.BooleanVar(value=True)
            self.size_vars[size] = var
            cb = ctk.CTkCheckBox(sizes_frame, text=f"{size}px", variable=var, width=64)
            cb.pack(side="left", padx=4)

        # Preview Box
        self.preview_container = ctk.CTkFrame(self.main_frame, corner_radius=8)
        self.preview_container.grid(row=6, column=0, columnspan=3, padx=16, pady=12, sticky="nsew")
        self.main_frame.grid_rowconfigure(6, weight=1)

        self.preview_label = ctk.CTkLabel(
            self.preview_container,
            text="No image selected",
            text_color="gray",
        )
        self.preview_label.pack(expand=True, fill="both", padx=12, pady=(12, 4))

        self.info_label = ctk.CTkLabel(
            self.preview_container,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self.info_label.pack(pady=(0, 10))

        # Action Row
        action_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        action_frame.grid(row=7, column=0, columnspan=3, padx=16, pady=(4, 16), sticky="ew")
        action_frame.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(action_frame, text="Ready", anchor="w", text_color="gray")
        self.status_label.grid(row=0, column=0, sticky="w")

        self.convert_btn = ctk.CTkButton(
            action_frame,
            text="Convert to ICO",
            height=38,
            width=160,
            font=ctk.CTkFont(weight="bold"),
            command=self._convert_image,
        )
        self.convert_btn.grid(row=0, column=1, sticky="e")

        # Right Panel: History
        self.history_frame = ctk.CTkFrame(self, corner_radius=10)
        self.history_frame.grid(row=0, column=1, padx=(8, 16), pady=16, sticky="nsew")
        self.history_frame.grid_rowconfigure(1, weight=1)
        self.history_frame.grid_columnconfigure(0, weight=1)

        history_header = ctk.CTkFrame(self.history_frame, fg_color="transparent")
        history_header.grid(row=0, column=0, padx=12, pady=(14, 8), sticky="ew")
        history_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            history_header,
            text="History",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            history_header,
            text="Clear",
            width=64,
            height=26,
            fg_color="transparent",
            border_width=1,
            command=self._clear_history,
        ).grid(row=0, column=1, sticky="e")

        self.history_scroll = ctk.CTkScrollableFrame(self.history_frame, corner_radius=6)
        self.history_scroll.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")

    # --- Scale & Pre-Edit Controls ---
    def _resolve_target_scale(self) -> int | None:
        preset = self.scale_var.get()
        if preset == "Source":
            return None
        if preset == "Custom":
            raw = self.custom_scale_entry.get().strip()
            try:
                value = int(raw)
                return value if value > 0 else None
            except ValueError:
                return None
        try:
            value = int(preset)
            return value if value > 0 else None
        except ValueError:
            return None

    def _on_scale_changed(self, value: str):
        if value == "Custom":
            self.custom_scale_entry.configure(state="normal")
        else:
            self.custom_scale_entry.configure(state="normal")
            self.custom_scale_entry.delete(0, "end")
            if value != "Source":
                self.custom_scale_entry.insert(0, value)
            self.custom_scale_entry.configure(state="disabled")
        self._refresh_preview_if_loaded()

    def _on_pre_edit_changed(self):
        enabled = self.pre_edit_var.get()
        self.radius_slider.configure(state="normal" if enabled else "disabled")
        self._refresh_preview_if_loaded()

    def _on_radius_changed(self, value: float):
        self.radius_label.configure(text=f"Radius: {int(round(value * 100))}%")
        if self.pre_edit_var.get():
            self._refresh_preview_if_loaded()

    def _refresh_preview_if_loaded(self):
        if self.input_path and self.input_path.is_file():
            self._update_preview(self.input_path)

    # --- File Selection & Preview ---
    def _browse_input(self):
        path = filedialog.askopenfilename(title="Select Image", filetypes=SUPPORTED_INPUTS)
        if not path:
            return
        self.input_path = Path(path)
        self.input_entry.delete(0, "end")
        self.input_entry.insert(0, str(self.input_path))

        suggested_out = self.input_path.with_suffix(".ico")
        self.output_path = suggested_out
        self.output_entry.delete(0, "end")
        self.output_entry.insert(0, str(suggested_out))

        self._update_preview(self.input_path)

    def _browse_output(self):
        initial_dir = str(self.input_path.parent) if self.input_path else None
        initial_file = self.input_path.with_suffix(".ico").name if self.input_path else "icon.ico"
        path = filedialog.asksaveasfilename(
            title="Save ICO As",
            initialdir=initial_dir,
            initialfile=initial_file,
            defaultextension=".ico",
            filetypes=[("ICO icon", "*.ico")],
        )
        if not path:
            return
        self.output_path = Path(path)
        self.output_entry.delete(0, "end")
        self.output_entry.insert(0, str(self.output_path))

    def _update_preview(self, image_path: Path):
        try:
            use_modern = self.pre_edit_var.get()
            target_scale = self._resolve_target_scale()

            with Image.open(image_path) as img:
                orig_w, orig_h = img.size
                mode = img.mode
                scaled = scale_input_image(img, target_scale, keep_square=use_modern)

            work_w, work_h = scaled.size
            if use_modern:
                preview_img = make_modern_square_icon(scaled, radius_ratio=float(self.radius_var.get()))
                badge = f"Rounded {int(round(self.radius_var.get() * 100))}%"
            else:
                preview_img = scaled
                badge = "Raw"

            max_dim = 260
            preview_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            self.preview_ctk_image = ctk.CTkImage(
                light_image=preview_img,
                dark_image=preview_img,
                size=preview_img.size,
            )
            self.preview_label.configure(image=self.preview_ctk_image, text="")
            self.info_label.configure(
                text=f"{image_path.name}  •  {orig_w}×{orig_h} → {work_w}×{work_h} px  •  {mode}  •  {badge}"
            )
            self.status_label.configure(text="Ready to convert", text_color="gray")
        except Exception as exc:
            self.preview_label.configure(image=None, text="Could not load preview")
            self.info_label.configure(text=str(exc))

    # --- Conversion ---
    def _convert_image(self):
        in_text = self.input_entry.get().strip()
        out_text = self.output_entry.get().strip()

        if not in_text or not Path(in_text).is_file():
            messagebox.showwarning("Missing Input", "Please select a valid input image file.")
            return

        if not out_text:
            messagebox.showwarning("Missing Output", "Please specify an output .ico file path.")
            return

        selected_sizes = [(s, s) for s, var in self.size_vars.items() if var.get()]
        if not selected_sizes:
            messagebox.showwarning("No Sizes Selected", "Please select at least one icon size.")
            return

        in_path = Path(in_text)
        out_path = Path(out_text)
        if out_path.suffix.lower() != ".ico":
            out_path = out_path.with_suffix(".ico")

        use_modern = self.pre_edit_var.get()
        radius_ratio = float(self.radius_var.get())
        target_scale = self._resolve_target_scale()

        try:
            with Image.open(in_path) as img:
                scaled = scale_input_image(img, target_scale, keep_square=use_modern)
                prepared = (
                    make_modern_square_icon(scaled, radius_ratio=radius_ratio)
                    if use_modern
                    else scaled
                )
                prepared.save(out_path, format="ICO", sizes=selected_sizes)

            scale_label = "Source" if target_scale is None else f"{target_scale}px"
            entry = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "input": str(in_path),
                "output": str(out_path),
                "sizes": [s[0] for s in selected_sizes],
                "scale": scale_label,
                "modern_icon": use_modern,
                "radius_ratio": round(radius_ratio, 2) if use_modern else None,
            }
            self.history.insert(0, entry)
            self._save_history()
            self._refresh_history_ui()

            self.status_label.configure(text=f"Saved: {out_path.name}", text_color="#2ecc71")
        except Exception as exc:
            self.status_label.configure(text="Conversion failed", text_color="#e74c3c")
            messagebox.showerror("Conversion Error", str(exc))

    # --- History Persistence & UI ---
    def _load_history(self) -> list[dict]:
        if HISTORY_FILE.is_file():
            try:
                return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return []
        return []

    def _save_history(self):
        try:
            HISTORY_FILE.write_text(json.dumps(self.history[:50], indent=2), encoding="utf-8")
        except OSError:
            pass

    def _clear_history(self):
        self.history.clear()
        self._save_history()
        self._refresh_history_ui()

    def _refresh_history_ui(self):
        for widget in self.history_scroll.winfo_children():
            widget.destroy()

        if not self.history:
            ctk.CTkLabel(
                self.history_scroll,
                text="No conversions yet.",
                text_color="gray",
            ).pack(pady=24)
            return

        for item in self.history:
            card = ctk.CTkFrame(self.history_scroll, corner_radius=6)
            card.pack(fill="x", padx=4, pady=4)

            out_name = Path(item["output"]).name
            in_name = Path(item["input"]).name
            sizes_str = ", ".join(str(s) for s in item.get("sizes", []))
            scale_str = item.get("scale", "Source")
            mode_tag = (
                f"Rounded {int(round(item.get('radius_ratio', DEFAULT_RADIUS_RATIO) * 100))}%"
                if item.get("modern_icon")
                else "Raw"
            )

            ctk.CTkLabel(
                card,
                text=out_name,
                font=ctk.CTkFont(weight="bold"),
                anchor="w",
            ).pack(fill="x", padx=8, pady=(6, 0))

            ctk.CTkLabel(
                card,
                text=f"from {in_name}  •  {item['timestamp']}",
                font=ctk.CTkFont(size=11),
                text_color="gray",
                anchor="w",
            ).pack(fill="x", padx=8)

            ctk.CTkLabel(
                card,
                text=f"{scale_str}  •  {mode_tag}  •  Sizes: {sizes_str} px",
                font=ctk.CTkFont(size=11),
                text_color="gray",
                anchor="w",
            ).pack(fill="x", padx=8)

            btn_row = ctk.CTkFrame(card, fg_color="transparent")
            btn_row.pack(fill="x", padx=8, pady=(4, 6))

            ctk.CTkButton(
                btn_row,
                text="Open Folder",
                height=24,
                width=90,
                font=ctk.CTkFont(size=11),
                command=lambda p=item["output"]: self._open_folder(p),
            ).pack(side="left", padx=(0, 6))

            ctk.CTkButton(
                btn_row,
                text="Load Input",
                height=24,
                width=80,
                font=ctk.CTkFont(size=11),
                fg_color="transparent",
                border_width=1,
                command=lambda i=item["input"]: self._reload_input(i),
            ).pack(side="left")

    def _open_folder(self, file_path: str):
        path = Path(file_path)
        target = path if path.exists() else path.parent
        if not target.exists():
            messagebox.showinfo("Not Found", f"Path no longer exists:\n{file_path}")
            return
        if sys.platform == "win32":
            if target.is_file():
                subprocess.run(["explorer", "/select,", str(target)])
            else:
                os.startfile(str(target))
        elif sys.platform == "darwin":
            subprocess.run(["open", "-R", str(target)] if target.is_file() else ["open", str(target)])
        else:
            subprocess.run(["xdg-open", str(target.parent if target.is_file() else target)])

    def _reload_input(self, input_path: str):
        p = Path(input_path)
        if not p.is_file():
            messagebox.showinfo("Not Found", f"Input file no longer exists:\n{input_path}")
            return
        self.input_path = p
        self.input_entry.delete(0, "end")
        self.input_entry.insert(0, str(p))
        self.output_entry.delete(0, "end")
        self.output_entry.insert(0, str(p.with_suffix(".ico")))
        self._update_preview(p)


if __name__ == "__main__":
    app = IconConverterApp()
    app.mainloop()
