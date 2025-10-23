#!/usr/bin/env python3
"""
Script de esteganografía (marca de agua invisible) básico usando LSB.

Características:
- Inserta y extrae un mensaje secreto en imágenes (entrada JPG/PNG, salida PNG para preservar LSB).
- Inserta y extrae un mensaje secreto en documentos PDF añadiendo una página final
  que contiene una imagen aparentemente en blanco con el mensaje codificado en LSB.
- Robustece la codificación repitiendo bits y validando con CRC32.
- Autocontenido: intenta instalar dependencias comunes (Pillow, PyPDF2, reportlab)
  si no están disponibles automáticamente.

Advertencia sobre JPG/JPEG:
- El formato JPEG es con compresión con pérdida, lo que destruye los LSB.
  Por ello, cuando la entrada sea JPG, el script convertirá y guardará la salida
  en PNG para preservar la información.

Uso (CLI):
- Insertar en imagen:  python estegano.py embed --in imagen.jpg --out salida.png --msg "Texto secreto"
- Extraer de imagen:   python estegano.py extract --in salida.png
- Insertar en PDF:     python estegano.py embed --in documento.pdf --out salida.pdf --msg "Texto secreto"
- Extraer de PDF:      python estegano.py extract --in salida.pdf

Dependencias comunes:
- Pillow
- PyPDF2
- reportlab
"""
import argparse
import io
import os
import sys
import zlib
import subprocess
from typing import List, Tuple

# -------------------------------------------------------------
# Gestión de dependencias comunes de forma autocontenida
# -------------------------------------------------------------
REQUIRED_LIBS = ["Pillow", "PyPDF2", "reportlab", "pycryptodome"]

def ensure_libs():
    """Intenta importar las dependencias y, si faltan, las instala con pip."""
    missing = []
    for lib in REQUIRED_LIBS:
        try:
            if lib == "Pillow":
                __import__("PIL")
            elif lib == "pycryptodome":
                __import__("Crypto")
            else:
                __import__(lib)
        except ImportError:
            missing.append(lib)
    if not missing:
        return
    print(f"Instalando dependencias faltantes: {missing}")
    # Instala cada dependencia de forma individual para informar mejor de errores
    for lib in missing:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib])
        except Exception as e:
            print(f"Error al instalar {lib}: {e}")
            print("Por favor, instálala manualmente e inténtalo de nuevo.")
            sys.exit(1)

ensure_libs()

from PIL import Image
from PyPDF2 import PdfReader, PdfWriter, PdfMerger
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
# Cifrado AES-256 con PyCryptodome
import base64
import json
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes
from Crypto.Protocol.KDF import PBKDF2
from Crypto.Util.Padding import pad, unpad
from Crypto.Hash import SHA256

# -------------------------------------------------------------
# Utilidades LSB con redundancia y CRC
# -------------------------------------------------------------
SYNC_MARKER = 0xAA55AA55  # marcador para validar el inicio de la carga
DEFAULT_REPEAT = 3        # número de repeticiones por bit para robustez

def bytes_to_bits(data: bytes) -> List[int]:
    """Convierte bytes en una lista de bits (0/1)."""
    bits = []
    for b in data:
        for i in range(7, -1, -1):
            bits.append((b >> i) & 1)
    return bits

def bits_to_bytes(bits: List[int]) -> bytes:
    """Convierte una lista de bits (0/1) en bytes."""
    if len(bits) % 8 != 0:
        # Relleno con ceros si no es múltiplo de 8 (debería no ocurrir)
        bits = bits + [0] * (8 - (len(bits) % 8))
    out = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for j in range(8):
            byte = (byte << 1) | (bits[i + j] & 1)
        out.append(byte)
    return bytes(out)

def add_header_and_crc(payload: bytes) -> bytes:
    """Crea encabezado: SYNC(4 bytes) + LEN(4 bytes) + CRC32(4 bytes) + payload."""
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    header = SYNC_MARKER.to_bytes(4, "big") + len(payload).to_bytes(4, "big") + crc.to_bytes(4, "big")
    return header + payload

def parse_header_and_crc(data: bytes) -> Tuple[bytes, str]:
    """Parsa encabezado y devuelve el payload y un mensaje de estado.
    Retorna (payload, "ok") o (b"", motivo_error).
    """
    if len(data) < 12:
        return b"", "Datos insuficientes para encabezado"
    sync = int.from_bytes(data[0:4], "big")
    if sync != SYNC_MARKER:
        return b"", "Marcador de sincronización no encontrado"
    length = int.from_bytes(data[4:8], "big")
    crc = int.from_bytes(data[8:12], "big")
    if len(data) < 12 + length:
        return b"", "Longitud declarada mayor que datos disponibles"
    payload = data[12:12 + length]
    calc_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if calc_crc != crc:
        return b"", "CRC inválido: datos posiblemente alterados"
    return payload, "ok"

def repeat_bits(bits: List[int], repeat: int) -> List[int]:
    """Repite cada bit 'repeat' veces para robustez simple."""
    out = []
    for b in bits:
        out.extend([b] * repeat)
    return out

def majority_vote(group: List[int]) -> int:
    """Devuelve el bit por mayoría en un grupo."""
    ones = sum(group)
    zeros = len(group) - ones
    return 1 if ones >= zeros else 0

def derepeat_bits(bits: List[int], repeat: int) -> List[int]:
    """Reduce bits repetidos aplicando mayoría cada 'repeat' bits."""
    if repeat <= 1:
        return bits
    out = []
    for i in range(0, len(bits), repeat):
        group = bits[i:i+repeat]
        if len(group) < repeat:
            break
        out.append(majority_vote(group))
    return out

# -------------------------------------------------------------
# Codificación/decodificación LSB en imágenes
# -------------------------------------------------------------
def lsb_embed_in_image(img: Image.Image, message: str, repeat: int = DEFAULT_REPEAT) -> Image.Image:
    """Inserta mensaje en la imagen utilizando LSB con redundancia.
    - Convierte la imagen a RGB.
    - Usa 1 LSB por canal (3 bits por píxel).
    - Encapsula con encabezado + CRC.
    - Repite cada bit 'repeat' veces.
    """
    if repeat < 1:
        raise ValueError("repeat debe ser >= 1")
    rgb = img.convert("RGB")
    w, h = rgb.size
    capacity_bits = w * h * 3

    payload = add_header_and_crc(message.encode("utf-8"))
    payload_bits = bytes_to_bits(payload)
    payload_bits = repeat_bits(payload_bits, repeat)

    if len(payload_bits) > capacity_bits:
        raise ValueError(
            f"Mensaje demasiado grande para la imagen. Capacidad {capacity_bits} bits, requiere {len(payload_bits)} bits.")

    pixels = list(rgb.getdata())
    flat_channels = []
    for r, g, b in pixels:
        flat_channels.extend([r, g, b])

    # Inserta bits en LSB de cada canal
    for i, bit in enumerate(payload_bits):
        flat_channels[i] = (flat_channels[i] & 0xFE) | bit

    # Reconstruye imagen
    new_pixels = []
    for i in range(0, len(flat_channels), 3):
        new_pixels.append((flat_channels[i], flat_channels[i+1], flat_channels[i+2]))
    out = Image.new("RGB", (w, h))
    out.putdata(new_pixels)
    return out

def lsb_extract_from_image(img: Image.Image, repeat: int = DEFAULT_REPEAT) -> str:
    """Extrae mensaje desde imagen con LSB y redundancia.
    - Lee 1 LSB por canal para formar el stream de bits.
    - Aplica mayoría para reducir repeticiones.
    - Parsea encabezado y CRC.
    """
    rgb = img.convert("RGB")
    pixels = list(rgb.getdata())
    bits = []
    for r, g, b in pixels:
        bits.extend([r & 1, g & 1, b & 1])

    # Reduce por mayoría
    reduced = derepeat_bits(bits, repeat)
    data = bits_to_bytes(reduced)
    payload, status = parse_header_and_crc(data)
    if status != "ok":
        raise ValueError(f"No se pudo recuperar el mensaje: {status}")
    return payload.decode("utf-8", errors="replace")

# -------------------------------------------------------------
# Soporte PDF: insertar con página final con imagen oculta y extraer imagen
# -------------------------------------------------------------
def create_watermark_image(message: str, size=(1654, 2339), repeat: int = DEFAULT_REPEAT) -> Image.Image:
    """Crea una imagen blanca del tamaño dado (por defecto A4 a ~200 DPI) e inserta el mensaje en LSB."""
    # Imagen blanca (todos los canales en 255)
    img = Image.new("RGB", size, color=(255, 255, 255))
    return lsb_embed_in_image(img, message, repeat=repeat)

def append_image_page_to_pdf(input_pdf: str, watermark_img: Image.Image, output_pdf: str) -> None:
    """Crea un PDF de una sola página desde la imagen y lo añade al final del PDF original."""
    # Guarda temporalmente la imagen en PNG para que se incruste sin pérdidas
    tmp_png = os.path.join(os.path.dirname(output_pdf), "__wm_tmp__.png")
    watermark_img.save(tmp_png, format="PNG")

    # Crea un PDF con reportlab que coloca la imagen en una página A4 centrada
    tmp_pdf = os.path.join(os.path.dirname(output_pdf), "__wm_page__.pdf")
    c = canvas.Canvas(tmp_pdf, pagesize=A4)
    page_w, page_h = A4
    # Dimensiones de la imagen en puntos: asumimos 72 DPI de canvas, convertir píxeles a puntos
    # Para simplicidad, ajustamos la imagen a ocupar toda la página A4
    c.drawImage(tmp_png, 0, 0, width=page_w, height=page_h, preserveAspectRatio=True, mask='auto')
    c.showPage()
    c.save()

    # Combina el PDF original con la nueva página
    merger = PdfMerger()
    with open(input_pdf, 'rb') as f_in:
        merger.append(f_in)
    with open(tmp_pdf, 'rb') as f_wm:
        merger.append(f_wm)
    with open(output_pdf, 'wb') as f_out:
        merger.write(f_out)
    merger.close()

    # Limpieza temporal
    try:
        os.remove(tmp_png)
    except Exception:
        pass
    try:
        os.remove(tmp_pdf)
    except Exception:
        pass

def embed_in_pdf(input_pdf: str, output_pdf: str, message: str, repeat: int = DEFAULT_REPEAT) -> None:
    """Inserta el mensaje en el PDF añadiendo una página final con una imagen en blanco con LSB."""
    # Validación básica
    if not os.path.isfile(input_pdf):
        raise FileNotFoundError(f"No existe el archivo PDF: {input_pdf}")
    try:
        # Verifica que el PDF se puede leer
        _ = PdfReader(input_pdf)
    except Exception as e:
        raise ValueError(f"PDF inválido o no legible: {e}")

    wm_img = create_watermark_image(message, repeat=repeat)
    append_image_page_to_pdf(input_pdf, wm_img, output_pdf)

def extract_from_pdf(input_pdf: str, repeat: int = DEFAULT_REPEAT) -> str:
    """Extrae el mensaje desde el PDF buscando la imagen de la última página y decodificando LSB.
    - Intenta obtener la imagen principal incrustada en la última página.
    - Si está comprimida con DCTDecode (JPEG), usa PIL para abrir desde bytes.
    - Si es un stream sin compresión JPEG (p.ej., FlateDecode), reconstruye con mode/width/height.
    """
    if not os.path.isfile(input_pdf):
        raise FileNotFoundError(f"No existe el archivo PDF: {input_pdf}")
    reader = PdfReader(input_pdf)
    if len(reader.pages) == 0:
        raise ValueError("El PDF no contiene páginas")
    page = reader.pages[-1]

    # Navega recursos buscando XObject imagen
    try:
        resources = page["/Resources"].get_object()
        xobj_dict = resources.get("/XObject")
        if xobj_dict is None:
            raise KeyError("No se encontró /XObject en recursos de la página")
        xobjs = xobj_dict.get_object()
    except Exception as e:
        raise ValueError(f"No se pudo acceder a la imagen incrustada: {e}")

    # Toma la primera imagen válida
    for name in xobjs:
        xobj = xobjs[name]
        subtype = xobj.get("/Subtype")
        if subtype != "/Image":
            continue
        # Datos decodificados del stream
        data = xobj.get_data()
        width = xobj.get("/Width")
        height = xobj.get("/Height")
        bpc = xobj.get("/BitsPerComponent")
        color_space = xobj.get("/ColorSpace")
        filt = xobj.get("/Filter")

        img = None
        try:
            # Si es JPEG, PIL puede abrirlo directamente
            if filt == "/DCTDecode" or (hasattr(filt, "__iter__") and "/DCTDecode" in filt):
                img = Image.open(io.BytesIO(data))
                img = img.convert("RGB")
            else:
                # Reconstrucción desde bytes crudos
                mode = None
                if color_space == "/DeviceRGB" and bpc == 8:
                    mode = "RGB"
                elif color_space == "/DeviceGray" and bpc == 8:
                    mode = "L"
                elif color_space == "/DeviceCMYK" and bpc == 8:
                    # Convertiremos luego a RGB
                    mode = "CMYK"
                else:
                    # Caso no soportado simple
                    continue
                img = Image.frombytes(mode, (int(width), int(height)), data)
                if mode == "CMYK":
                    img = img.convert("RGB")
            # Intentar extraer mensaje
            return lsb_extract_from_image(img, repeat=repeat)
        except Exception:
            continue

    raise ValueError("No se pudo encontrar/decodificar una imagen válida en la última página")

# -------------------------------------------------------------
# Soporte de archivos y CLI
# -------------------------------------------------------------
def is_image_file(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext in {".png", ".jpg", ".jpeg", ".bmp"}

def is_pdf_file(path: str) -> bool:
    return os.path.splitext(path)[1].lower() == ".pdf"

def embed_dispatch(input_path: str, output_path: str, message: str, repeat: int = DEFAULT_REPEAT, password: str | None = None) -> None:
    # Si hay contraseña, ciframos el mensaje y embebemos el paquete JSON
    msg_to_embed = encrypt_with_password(password, message) if password else message
    if is_image_file(input_path):
        if not os.path.isfile(input_path):
            raise FileNotFoundError(f"No existe la imagen: {input_path}")
        img = Image.open(input_path)
        out_img = lsb_embed_in_image(img, msg_to_embed, repeat=repeat)
        out_ext = os.path.splitext(output_path)[1].lower()
        if out_ext != ".png":
            print("Aviso: la salida se guardará como PNG para preservar LSB.")
            output_path = os.path.splitext(output_path)[0] + ".png"
        out_img.save(output_path, format="PNG")
    elif is_pdf_file(input_path):
        embed_in_pdf(input_path, output_path, msg_to_embed, repeat=repeat)
    else:
        raise ValueError("Formato de entrada no soportado. Use imagen (PNG/JPG/BMP) o PDF.")

def extract_dispatch(input_path: str, repeat: int = DEFAULT_REPEAT, password: str | None = None) -> str:
    if is_image_file(input_path):
        img = Image.open(input_path)
        msg = lsb_extract_from_image(img, repeat=repeat)
    elif is_pdf_file(input_path):
        msg = extract_from_pdf(input_path, repeat=repeat)
    else:
        raise ValueError("Formato de entrada no soportado. Use imagen (PNG/JPG/BMP) o PDF.")
    # Si el mensaje es un paquete cifrado y hay contraseña, desciframos
    if password and is_encrypted_package(msg):
        return decrypt_with_password(password, msg)
    return msg

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Esteganografía LSB básica para imágenes y PDF (marca de agua invisible)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_embed = sub.add_parser("embed", help="Insertar marca de agua")
    p_embed.add_argument("--in", dest="input", required=True, help="Ruta del archivo de entrada (imagen JPG/PNG/BMP o PDF)")
    p_embed.add_argument("--out", dest="output", required=True, help="Ruta del archivo de salida (PNG para imagen, PDF para documento)")
    p_embed.add_argument("--msg", dest="message", required=True, help="Mensaje secreto a ocultar")
    p_embed.add_argument("--repeat", dest="repeat", type=int, default=DEFAULT_REPEAT, help="Repetición por bit para robustez (defecto: 3)")
    p_embed.add_argument("--password", dest="password", help="Contraseña para cifrado AES-256 (opcional)")

    p_extract = sub.add_parser("extract", help="Extraer marca de agua")
    p_extract.add_argument("--in", dest="input", required=True, help="Ruta del archivo marcado (imagen PNG/JPG/BMP o PDF)")
    p_extract.add_argument("--repeat", dest="repeat", type=int, default=DEFAULT_REPEAT, help="Repetición por bit usada en inserción")
    p_extract.add_argument("--password", dest="password", help="Contraseña para descifrado si el paquete está cifrado (opcional)")

    return parser

def main():
    parser = build_arg_parser()
    args = parser.parse_args()

    try:
        if args.command == "embed":
            embed_dispatch(args.input, args.output, args.message, repeat=args.repeat, password=args.password)
            print(f"Marca de agua insertada correctamente en: {args.output}")
        elif args.command == "extract":
            msg = extract_dispatch(args.input, repeat=args.repeat, password=args.password)
            print("Mensaje recuperado:")
            print(msg)
        else:
            parser.print_help()
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()


# -------------------------------------------------------------
# Parámetros de KDF
KDF_ITERATIONS = 200_000  # Iteraciones PBKDF2-HMAC-SHA256
SALT_BYTES = 16           # Tamaño del salt aleatorio

# -------------------------------------------------------------
# Capa de cifrado AES-256 opcional
# -------------------------------------------------------------

def derive_key(password: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> bytes:
    """Deriva una clave de 256 bits usando PBKDF2-HMAC-SHA256."""
    if not password:
        raise ValueError("Contraseña vacía para derivación de clave")
    return PBKDF2(password, salt, dkLen=32, count=iterations, hmac_hash_module=SHA256)


def encrypt_with_password(password: str, plaintext: str) -> str:
    """Cifra el mensaje usando AES-256-CBC.
    Devuelve un paquete JSON (ENCv1) con salt, iv y ct en Base64 y metadatos.
    """
    try:
        salt = get_random_bytes(SALT_BYTES)
        key = derive_key(password, salt, KDF_ITERATIONS)
        iv = get_random_bytes(16)
        data = plaintext.encode("utf-8")
        cipher = AES.new(key, AES.MODE_CBC, iv)
        ct = cipher.encrypt(pad(data, AES.block_size))
        package = {
            "type": "ENCv1",
            "kdf": "PBKDF2-HMAC-SHA256",
            "iter": KDF_ITERATIONS,
            "salt": base64.b64encode(salt).decode("ascii"),
            "iv": base64.b64encode(iv).decode("ascii"),
            "ct": base64.b64encode(ct).decode("ascii"),
        }
        return json.dumps(package, separators=(",", ":"))
    except Exception as e:
        raise ValueError(f"Error cifrando mensaje: {e}")


def is_encrypted_package(s: str) -> bool:
    """Detecta si la cadena es un paquete JSON ENCv1."""
    try:
        obj = json.loads(s)
        return isinstance(obj, dict) and obj.get("type") == "ENCv1"
    except Exception:
        return False


def decrypt_with_password(password: str, package: str) -> str:
    """Descifra un paquete JSON ENCv1 y devuelve el texto original.
    Proceso inverso: PBKDF2 -> AES-CBC -> unpad -> UTF-8.
    """
    try:
        obj = json.loads(package)
        if obj.get("type") != "ENCv1":
            raise ValueError("Paquete no reconocido")
        salt = base64.b64decode(obj["salt"]) 
        iv = base64.b64decode(obj["iv"]) 
        ct = base64.b64decode(obj["ct"]) 
        iterations = int(obj.get("iter", KDF_ITERATIONS))
        key = derive_key(password, salt, iterations)
        cipher = AES.new(key, AES.MODE_CBC, iv)
        pt_padded = cipher.decrypt(ct)
        pt = unpad(pt_padded, AES.block_size)
        return pt.decode("utf-8")
    except Exception as e:
        raise ValueError(f"Error descifrando paquete: {e}")