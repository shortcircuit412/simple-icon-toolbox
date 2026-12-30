# Simple ICO Toolbox 🎨

A modern, user-friendly Python GUI application to convert standard images into high-quality `.ico` files. Perfect for developers and designers who need to create professional icons with smooth, anti-aliased rounded corners and multiple size exports in one click.

## ✨ Features

- **Multi-Format Support**: Convert `.png`, `.jpg`, `.jpeg`, `.bmp`, `.webp`, `.tiff`, and `.tga` to `.ico`.
- **One-Click Multi-Size Export**: Export icons in common sizes: `16x16`, `32x32`, `48x48`, `64x64`, `128x128`, and `256x256`.
- **Modern "Pre-Edit" Mode**:
    - **Auto-Square**: Automatically center-crops images into perfect squares.
    - **Rounded Corners**: Apply smooth, anti-aliased rounded corners (adjustable radius).
- **Smart Scaling**: Choose between "Source", specific presets (e.g., 512px), or a fully custom pixel dimension.
- **Conversion History**: Automatically saves your recent conversions to `ico_history.json` for easy access and re-loading.
- **Modern UI**: Built with `customtkinter` for a native-looking experience on Windows, macOS, and Linux.

## 🚀 Getting Started

### Prerequisites
- **Python 3.x** installed on your system.

### Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/shortcircuit412/simple-icon-toolbox.git
   cd simple-icon-toolbox
   ```

2. **Install dependencies**:
   ```bash
   pip install customtkinter Pillow
   ```

## 📖 Usage

1. Run the application:
   ```bash
   python simple_ico_toolbox.pyw
   ```
2. **Input**: Select your source image.
3. **Scale**: Choose your desired input scale (optional).
4. **Pre-Edit**: Toggle "Pre-edit" to enable square cropping and rounded corners. Adjust the radius slider as needed.
5. **Sizes**: Select the icon sizes you want to include in the `.ico` file.
6. **Convert**: Click "Convert to ICO" and choose your destination.

## 🛠 Technical Details
- **GUI**: [customtkinter](https://github.com/TomSchimansky/customtkinter)
- **Image Processing**: [Pillow (PIL)](https://python-pillow.org/)

## 📄 License
See the LICENSE file for details.

<img width="962" height="722" alt="grafik" src="https://github.com/user-attachments/assets/6d1e6f72-c265-43bb-94a9-f592d8568270" />

