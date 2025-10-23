# Estegano: Esteganografía con marcas de agua invisibles (Imagen y PDF)

[![Licencia](https://img.shields.io/badge/license-CC%20BY--NC%204.0-blue.svg)](https://creativecommons.org/licenses/by-nc/4.0/) [![Python](https://img.shields.io/badge/python-3.8%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/) ![Estado](https://img.shields.io/badge/status-local%20dev-green.svg) [![Flask](https://img.shields.io/badge/flask-2.x-000000.svg?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)

Idioma: Español | English: [README.en.md](README.en.md)

Estegano es un software en Python 3.x para insertar y extraer mensajes ocultos como marcas de agua invisibles. Implementa una técnica de LSB (Least Significant Bit) con redundancia y verificación CRC para lograr robustez básica frente a pequeñas modificaciones. Funciona tanto con imágenes (JPG/PNG/BMP; salida en PNG para preservar LSB) como con documentos PDF (inserta una imagen invisible en una página adicional al final).

## Características
- Inserción y extracción de mensajes de texto ocultos en imágenes y PDFs.
- LSB con redundancia (repetición configurable) y CRC32 para detección de integridad.
- Conversión de JPG a PNG al guardar el resultado para preservar los bits menos significativos.
- CLI auto-contenida con instalación de dependencias si faltan: `Pillow`, `PyPDF2`, `reportlab`.
- Interfaz web (Flask) con endpoints seguros y UI responsiva (drag-and-drop, nombre de archivo de salida opcional).
- Validaciones y manejo de errores: tamaño de mensaje, tipo de archivo, parámetros.

## Requisitos
- Python 3.8 o superior.
- En Windows: PowerShell y permisos para instalar paquetes si faltan.

Dependencias (se instalan automáticamente al ejecutar):
- `Pillow`
- `PyPDF2`
- `reportlab`
- `Flask` (solo para la interfaz web)

## Instalación
No requiere instalación previa más allá de Python. Al ejecutar los scripts, las dependencias se instalan automáticamente si no están presentes.

## Uso por CLI
Archivo principal: `estegano.py`

- Insertar en imagen:
  - `python estegano.py embed -i base.png -o base_marked.png -m "Mensaje oculto" --repeat 5`
  - Si el original es JPG: `-i foto.jpg` y la salida se guardará en PNG.

- Extraer de imagen:
  - `python estegano.py extract -i base_marked.png --repeat 5`

- Insertar en PDF:
  - `python estegano.py embed -i base.pdf -o base_marked.pdf -m "Mensaje oculto" --repeat 5`

- Extraer de PDF:
  - `python estegano.py extract -i base_marked.pdf --repeat 5`

Notas:
- `--repeat` define cuántas veces se repite cada bit para mayor robustez (1–16). Valores mayores incrementan tolerancia a pequeñas modificaciones, pero también el tamaño necesario.
- Para JPG, el algoritmo escribe la salida en PNG para evitar pérdidas que eliminarían los LSB.

## Guía Rápida
- CLI (imagen): `python estegano.py embed -i base.png -o base_marked.png -m "Mensaje" --repeat 5` y `python estegano.py extract -i base_marked.png --repeat 5`
- CLI (PDF): `python estegano.py embed -i base.pdf -o base_marked.pdf -m "Mensaje" --repeat 5` y `python estegano.py extract -i base_marked.pdf --repeat 5`
- Web: `python server.py` y abre `http://127.0.0.1:5000/`. Arrastra tu archivo, escribe el mensaje, opcionalmente el “Nombre base” y pulsa Insertar. Para extraer, sube el archivo marcado y pulsa Extraer.
- Consejos: usa `--repeat` alto (p. ej., 5–9) para mayor tolerancia; recuerda que la salida de imágenes se guarda en PNG.

## Interfaz Web
Servidor: `server.py`

- Arrancar el servidor:
  - `python server.py`
  - Abre `http://127.0.0.1:5000/`

- Funciones del frontend:
  - Formularios de inserción y extracción.
  - Drag-and-drop y selector de archivos.
  - Campo opcional “Nombre base” para personalizar el nombre de la descarga (`<nombre>_marked.png` / `<nombre>_marked.pdf`).
  - Protección CSRF básica y validación de tipos de archivo.

- Endpoints:
  - `POST /api/embed` (archivo + `msg` + `repeat` + `name` opcional)
  - `POST /api/extract` (archivo + `repeat`)

## Robustez y Limitaciones
- LSB con redundancia mejora resistencia a leves cambios (recompresión PNG con ajustes, pequeñas ediciones). Sin embargo, no garantiza supervivencia ante transformaciones agresivas, recortes o recompression con pérdida (JPEG). 
- CRC32 detecta corrupción del mensaje oculto. Si la verificación falla, la extracción reportará error.
- En PDF, la marca se inserta como una imagen invisible en una página adicional; si se elimina esa página o se modifica su contenido, el mensaje se pierde.

## Seguridad y Privacidad
- Por defecto, el mensaje solo se oculta (LSB) sin cifrado.
- Opcionalmente, puedes activar cifrado AES-256 antes de la inserción usando `--password`.
- El servidor utiliza un token CSRF simple y cabeceras de seguridad. No es un entorno de producción.

## Capa de Cifrado AES (opcional)
Este proyecto soporta una capa de cifrado simétrica antes de insertar el mensaje. Características:
- Derivación de clave segura con `PBKDF2-HMAC-SHA256` y `salt` aleatorio (16 bytes).
- Iteraciones por defecto: `200000`.
- Cifrado `AES-256-CBC` con `IV` único (16 bytes) por mensaje.
- Codificación en Base64 de `salt`, `iv` y `ct` (ciphertext).
- El paquete cifrado se serializa como JSON con formato `ENCv1`.

Uso por CLI:
- Insertar cifrado: `python estegano.py embed -i base.png -o base_marked.png -m "Mensaje" --repeat 5 --password MiSecreta123`
- Extraer y descifrar: `python estegano.py extract -i base_marked.png --repeat 5 --password MiSecreta123`

Uso en Web:
- Inserción: añade el campo `password` en el formulario; si está presente, el mensaje se cifra antes de insertarse.
- Extracción: añade `password` para intentar descifrar si el contenido extraído es un paquete `ENCv1`.

Notas de seguridad:
- Usa contraseñas largas y únicas; considera un gestor de contraseñas.
- Cambiar `--repeat` no afecta al cifrado, solo a la robustez LSB.
- Si no se proporciona contraseña en extracción, se devolverá el paquete JSON sin descifrar.
- PyCryptodome se usa como backend criptográfico confiable (alternativa: OpenSSL vía `cryptography`).

Proceso de descifrado (referencia):
1) Leer el paquete JSON `ENCv1`.
2) Decodificar Base64 de `salt`, `iv` y `ct`.
3) Derivar la clave con PBKDF2-HMAC-SHA256 usando la misma contraseña y el `salt` y `iter` indicados.
4) Descifrar con AES-256 en modo CBC y realizar `unpad` (PKCS7).
5) Decodificar UTF-8 para obtener el mensaje original.

## Estructura del Proyecto
```
├── estegano.py      # Script CLI de esteganografía (imagen y PDF)
├── server.py        # Servidor Flask + endpoints + UI
├── index.html       # Interfaz web
└── static/
    ├── css/style.css
    └── js/app.js
```

## Licencia
Este software se distribuye bajo la licencia **Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)**. Puedes usar, compartir y adaptar el material **solo para fines no comerciales**, con **atribución**.

- Resumen: https://creativecommons.org/licenses/by-nc/4.0/
- Texto legal completo: https://creativecommons.org/licenses/by-nc/4.0/legalcode

Para usos comerciales, por favor contacta al autor para obtener un permiso diferente.

## Roadmap
- Cifrado opcional (AES) antes de la inserción.
- Código de corrección de errores (Hamming / Reed–Solomon) configurable.
- Mayor robustez en JPEG (técnicas basadas en DCT) como alternativa.
- Soporte de audio WAV con LSB.
- UI: indicador de progreso, estados de carga/éxito/error, modo oscuro e i18n.
- Procesamiento por lotes (múltiples archivos).
- Pruebas unitarias y CI; cobertura y linting.
- Dockerfile y guía de despliegue.
- PDF: inserción en metadatos/XMP o fondo invisible (sin página extra).
- Seguridad: límites de tasa y validaciones adicionales.
- Rendimiento: streaming para PDFs grandes y menor uso de memoria.

## Créditos
- Implementación en Python con `Pillow`, `PyPDF2` y `reportlab`.
- Interfaz web con `Flask` y frontend responsivo.