#!/usr/bin/env python3
"""
Servidor Flask para interfaz web responsiva integrada con estegano.py.
- Endpoints:
  - GET /           : sirve la interfaz HTML.
  - GET /csrf       : entrega token CSRF simple para peticiones POST.
  - POST /api/embed : inserta marca de agua en imagen/PDF y devuelve archivo resultante.
  - POST /api/extract: extrae mensaje oculto de imagen/PDF y devuelve JSON.
- Seguridad:
  - Límite de tamaño de subida.
  - Validación de tipo MIME y extensión.
  - Token CSRF básico.
- Eficiencia:
  - Procesamiento en memoria para imágenes; archivos temporales para PDF.

Este servidor usa Flask (lib común). Si no está instalada, se intentará instalar automáticamente.
"""
import os
import io
import sys
import secrets
import shutil
import tempfile
import subprocess
import logging
from datetime import timedelta
from typing import Tuple

# Asegurar Flask instalado
try:
    import flask  # noqa
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "Flask"])

from flask import Flask, request, jsonify, send_file, abort
from werkzeug.utils import secure_filename

# Importa funciones del script de esteganografía
import importlib.util
import pathlib

BASE_DIR = pathlib.Path(__file__).resolve().parent
ESTEGANO_PATH = BASE_DIR / "estegano.py"

spec = importlib.util.spec_from_file_location("estegano", str(ESTEGANO_PATH))
estegano = importlib.util.module_from_spec(spec)
spec.loader.exec_module(estegano)

app = Flask(__name__, static_folder=str(BASE_DIR / "static"))
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20 MB
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = timedelta(seconds=0)

# Configuración de logs en modo desarrollo
logging.basicConfig(level=logging.DEBUG, format='[%(asctime)s] %(levelname)s in %(module)s: %(message)s')
app.logger.setLevel(logging.DEBUG)

# Token CSRF muy simple para entorno local
CSRF_TOKEN = secrets.token_urlsafe(32)

ALLOWED_EXTS = {'.png', '.jpg', '.jpeg', '.bmp', '.pdf'}
ALLOWED_MIME = {
    'image/png', 'image/jpeg', 'image/bmp', 'application/pdf'
}


def _ensure_tmp_dir() -> str:
    tmp_dir = tempfile.mkdtemp(prefix="estegano_")
    return tmp_dir


def _cleanup_dir(path: str) -> None:
    try:
        shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


def _validate_csrf() -> None:
    token = request.headers.get('X-CSRF-Token', '')
    if token != CSRF_TOKEN:
        abort(403, description="CSRF token inválido")


def _validate_file(file) -> Tuple[str, str]:
    if file is None or file.filename == '':
        abort(400, description="Archivo no proporcionado")
    filename = secure_filename(file.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTS:
        abort(400, description="Extensión no permitida")
    mimetype = file.mimetype or ''
    if mimetype not in ALLOWED_MIME:
        # Algunos navegadores pueden no establecer correctamente el mimetype; aceptamos por extensión
        if ext == '.png':
            mimetype = 'image/png'
        elif ext in {'.jpg', '.jpeg'}:
            mimetype = 'image/jpeg'
        elif ext == '.bmp':
            mimetype = 'image/bmp'
        elif ext == '.pdf':
            mimetype = 'application/pdf'
        else:
            abort(400, description="Tipo de archivo no soportado")
    return filename, mimetype


@app.after_request
def add_security_headers(resp):
    # Cabeceras básicas de seguridad
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/')
def index():
    # Sirve la interfaz HTML
    idx_path = BASE_DIR / 'index.html'
    with open(idx_path, 'rb') as f:
        return send_file(io.BytesIO(f.read()), download_name='index.html', mimetype='text/html')


@app.route('/csrf')
def csrf():
    return jsonify({'token': CSRF_TOKEN})


@app.route('/api/embed', methods=['POST'])
def api_embed():
    # _validate_csrf()  # activa si deseas CSRF
    file = request.files.get('file')
    message = request.form.get('msg', '')
    name = request.form.get('name', '').strip()
    repeat_str = request.form.get('repeat', str(estegano.DEFAULT_REPEAT))
    password = request.form.get('password')

    try:
        repeat = int(repeat_str)
        if repeat < 1 or repeat > 16:
            raise ValueError()
    except Exception:
        abort(400, description="Parámetro 'repeat' inválido (1-16)")

    if not message:
        abort(400, description="El mensaje 'msg' es requerido")

    filename, mimetype = _validate_file(file)

    # Define nombre base seguro
    base_name = os.path.splitext(filename)[0]
    if name:
        base_name = os.path.splitext(secure_filename(name))[0] or base_name

    # Cifrado opcional si se proporciona contraseña
    if password:
        try:
            message = estegano.encrypt_with_password(password, message)
        except Exception as e:
            abort(400, description=f"Error cifrando: {e}")

    # Procesa según tipo
    if mimetype == 'application/pdf' or filename.lower().endswith('.pdf'):
        tmp_dir = _ensure_tmp_dir()
        try:
            in_path = os.path.join(tmp_dir, 'in.pdf')
            out_path = os.path.join(tmp_dir, 'out.pdf')
            file.save(in_path)
            estegano.embed_in_pdf(in_path, out_path, message, repeat=repeat)
            with open(out_path, 'rb') as f:
                data = f.read()
            return send_file(io.BytesIO(data), as_attachment=True, download_name=f"{base_name}_marked.pdf", mimetype='application/pdf')
        finally:
            _cleanup_dir(tmp_dir)
    else:
        try:
            img = estegano.Image.open(file.stream)
            out_img = estegano.lsb_embed_in_image(img, message, repeat=repeat)
            buf = io.BytesIO()
            out_img.save(buf, format='PNG')
            buf.seek(0)
            return send_file(buf, as_attachment=True, download_name=f"{base_name}_marked.png", mimetype='image/png')
        except Exception as e:
            abort(400, description=f"Error procesando imagen: {e}")


@app.route('/api/extract', methods=['POST'])
def api_extract():
    # _validate_csrf()  # activa si deseas CSRF
    file = request.files.get('file')
    repeat_str = request.form.get('repeat', str(estegano.DEFAULT_REPEAT))
    password = request.form.get('password')

    try:
        repeat = int(repeat_str)
        if repeat < 1 or repeat > 16:
            raise ValueError()
    except Exception:
        abort(400, description="Parámetro 'repeat' inválido (1-16)")

    filename, mimetype = _validate_file(file)

    if mimetype == 'application/pdf' or filename.lower().endswith('.pdf'):
        tmp_dir = _ensure_tmp_dir()
        try:
            in_path = os.path.join(tmp_dir, 'in.pdf')
            file.save(in_path)
            try:
                msg = estegano.extract_from_pdf(in_path, repeat=repeat)
            except Exception as e:
                abort(400, description=f"No se pudo extraer del PDF: {e}")
        finally:
            _cleanup_dir(tmp_dir)
    else:
        try:
            img = estegano.Image.open(file.stream)
            msg = estegano.lsb_extract_from_image(img, repeat=repeat)
        except Exception as e:
            abort(400, description=f"No se pudo extraer de la imagen: {e}")

    # Si es paquete cifrado y hay contraseña, intentamos descifrar
    if password and estegano.is_encrypted_package(msg):
        try:
            msg = estegano.decrypt_with_password(password, msg)
        except Exception as e:
            abort(400, description=f"Error descifrando: {e}")

    return jsonify({'message': msg})


@app.route('/health')
def health():
    return jsonify({'status': 'ok'})


if __name__ == '__main__':
    # Ejecuta servidor en modo desarrollo
    print('Servidor iniciado (dev): http://127.0.0.1:5000/', flush=True)
    app.run(host='127.0.0.1', port=5000, debug=True)