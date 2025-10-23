# Estegano: Invisible Watermarks Steganography (Image and PDF)

Estegano is a Python 3.x tool to insert and extract hidden text messages as invisible watermarks. It uses Least Significant Bit (LSB) steganography with bit repetition (redundancy) and CRC32 integrity check for basic robustness. It supports both images (JPG/PNG/BMP; output saved as PNG to preserve LSB) and PDF documents (adds an invisible image in a final page).

## Features
- Embed and extract hidden text messages in images and PDFs.
- LSB with configurable bit repetition and CRC32 to detect corruption.
- Converts JPG outputs to PNG to preserve least-significant bits.
- Self-contained CLI that auto-installs dependencies if missing: `Pillow`, `PyPDF2`, `reportlab`.
- Web interface (Flask) with secure endpoints and responsive UI (drag-and-drop, optional output base name).
- Validations and error handling: message size, file type, parameters.

## Requirements
- Python 3.8 or newer.
- On Windows: PowerShell and permission to install packages if needed.

Dependencies (auto-installed when running):
- `Pillow`
- `PyPDF2`
- `reportlab`
- `Flask` (only for the web interface)

## Installation
No prior setup needed beyond Python. Scripts will install dependencies automatically when run.

## CLI Usage
Main script: `estegano.py`

- Embed into image:
  - `python estegano.py embed -i base.png -o base_marked.png -m "Hidden message" --repeat 5`
  - If input is JPG: `-i photo.jpg`; output is saved as PNG.

- Extract from image:
  - `python estegano.py extract -i base_marked.png --repeat 5`

- Embed into PDF:
  - `python estegano.py embed -i base.pdf -o base_marked.pdf -m "Hidden message" --repeat 5`

- Extract from PDF:
  - `python estegano.py extract -i base_marked.pdf --repeat 5`

Notes:
- `--repeat` sets how many times each bit is repeated (1–16) to increase tolerance to small modifications at the cost of capacity.
- For JPG input, output is written in PNG to avoid lossy compression that would remove LSB.

## Quick Guide
- CLI (image): `python estegano.py embed -i base.png -o base_marked.png -m "Message" --repeat 5` and `python estegano.py extract -i base_marked.png --repeat 5`
- CLI (PDF): `python estegano.py embed -i base.pdf -o base_marked.pdf -m "Message" --repeat 5` and `python estegano.py extract -i base_marked.pdf --repeat 5`
- Web: `python server.py` and open `http://127.0.0.1:5000/`. Drag-and-drop your file, write the message, optionally set the “Base name”, and click Insert. To extract, upload the marked file and click Extract.
- Tips: use a higher `--repeat` (e.g., 5–9) for better tolerance; remember image outputs are saved as PNG.

## Web Interface
Server: `server.py`

- Start the server:
  - `python server.py`
  - Open `http://127.0.0.1:5000/`

- Frontend features:
  - Embed and extract forms.
  - Drag-and-drop and file picker.
  - Optional “Base name” to customize download name (`<name>_marked.png` / `<name>_marked.pdf`).
  - Simple CSRF protection and file type validation.

- Endpoints:
  - `POST /api/embed` (file + `msg` + `repeat` + optional `name`)
  - `POST /api/extract` (file + `repeat`)

## Robustness and Limitations
- LSB with repetition increases resistance to minor changes (e.g., slight PNG recompression, minimal edits). It does not guarantee survival under aggressive transformations, cropping, or lossy re-compression (JPEG).
- CRC32 detects message corruption; extraction reports an error if the check fails.
- In PDF, the watermark is stored as an invisible image on a new page; removing or altering that page loses the message.

## Security and Privacy
- By default, messages are only hidden (LSB) without encryption.
- Optionally, you can enable AES-256 encryption before embedding by passing `--password`.
- The server uses a simple CSRF token and security headers; it is not a production deployment.

## AES Encryption Layer (optional)
This project supports a symmetric encryption layer before embedding the message. Features:
- Secure key derivation using `PBKDF2-HMAC-SHA256` with a random `salt` (16 bytes).
- Default iterations: `200000`.
- `AES-256-CBC` encryption with a unique `IV` (16 bytes) per message.
- Base64 encoding for `salt`, `iv`, and `ct` (ciphertext).
- The encrypted package is serialized as JSON with format `ENCv1`.

CLI usage:
- Embed with encryption: `python estegano.py embed -i base.png -o base_marked.png -m "Message" --repeat 5 --password MySecret123`
- Extract and decrypt: `python estegano.py extract -i base_marked.png --repeat 5 --password MySecret123`

Web usage:
- Embed: add the `password` field in the form; if present, the message is encrypted before embedding.
- Extract: add `password` to attempt decryption when the extracted content is an `ENCv1` package.

Security notes:
- Use long, unique passwords; consider a password manager.
- Changing `--repeat` does not affect encryption, only LSB robustness.
- If you don’t provide a password during extraction, the JSON package will be returned as-is.
- PyCryptodome is used as the cryptographic backend (alternative: OpenSSL via `cryptography`).

Decryption process (reference):
1) Read the `ENCv1` JSON package.
2) Base64-decode `salt`, `iv`, and `ct`.
3) Derive the key with PBKDF2-HMAC-SHA256 using the same password and the provided `salt` and `iter`.
4) Decrypt with AES-256 in CBC mode and `unpad` (PKCS7).
5) Decode UTF-8 to obtain the original message.

## Project Structure
```
├── estegano.py      # CLI steganography (image and PDF)
├── server.py        # Flask server + endpoints + UI
├── index.html       # Web interface
└── static/
    ├── css/style.css
    └── js/app.js
```

## License
This software is distributed under **Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)**. You may use, share, and adapt the material **for non-commercial purposes only**, with **attribution**.

- Summary: https://creativecommons.org/licenses/by-nc/4.0/
- Full legal text: https://creativecommons.org/licenses/by-nc/4.0/legalcode

For commercial use, please contact the author for a different permission.

## Roadmap
- Optional encryption (AES) before embedding.
- Configurable error-correcting codes (Hamming / Reed–Solomon).
- Better JPEG robustness (DCT-based techniques) as an alternative.
- WAV audio support with LSB.
- UI: progress indicator, loading/success/error states, dark mode and i18n.
- Batch processing (multiple files).
- Unit tests and CI; coverage and linting.
- Dockerfile and deployment guide.
- PDF: embed in metadata/XMP or invisible background (without extra page).
- Security: rate limiting and additional validations.
- Performance: streaming for large PDFs and reduced memory footprint.

## Credits
- Python implementation using `Pillow`, `PyPDF2`, and `reportlab`.
- Web interface using `Flask` and a responsive frontend.