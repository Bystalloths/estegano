// Frontend: maneja formularios, CSRF y comunicación con backend
let CSRF_TOKEN = '';
let embedDroppedFile = null;
let extractDroppedFile = null;

async function fetchCSRF() {
  const res = await fetch('/csrf');
  const data = await res.json();
  CSRF_TOKEN = data.token;
}

function setStatus(el, msg, isError = false) {
  el.textContent = msg;
  el.style.color = isError ? '#f87171' : '#94a3b8';
}

function setupDropzone(inputEl, dropEl, setFileCb) {
  const highlight = () => dropEl.classList.add('highlight');
  const unhighlight = () => dropEl.classList.remove('highlight');

  ['dragenter', 'dragover'].forEach(ev => dropEl.addEventListener(ev, e => { e.preventDefault(); e.stopPropagation(); highlight(); }));
  ['dragleave', 'drop'].forEach(ev => dropEl.addEventListener(ev, e => { e.preventDefault(); e.stopPropagation(); unhighlight(); }));
  dropEl.addEventListener('drop', e => {
    const files = e.dataTransfer?.files;
    if (!files || !files.length) return;
    const file = files[0];
    setFileCb(file);
    dropEl.textContent = `Seleccionado: ${file.name}`;
  });
  // Clic en dropzone abre el input
  dropEl.addEventListener('click', () => inputEl.click());
}

async function handleEmbed(e) {
  e.preventDefault();
  const form = e.target;
  const fileInput = document.getElementById('embedFile');
  const msgInput = document.getElementById('embedMsg');
  const repeatInput = document.getElementById('embedRepeat');
  const nameInput = document.getElementById('embedName');
  const statusEl = document.getElementById('embedStatus');
  const downloadLink = document.getElementById('downloadLink');

  const file = embedDroppedFile || fileInput.files[0];
  if (!file) {
    setStatus(statusEl, 'Selecciona un archivo a insertar', true);
    return;
  }

  setStatus(statusEl, 'Procesando…');
  downloadLink.classList.add('hidden');

  const fd = new FormData();
  fd.append('file', file);
  fd.append('msg', msgInput.value.trim());
  fd.append('repeat', repeatInput.value);
  if (nameInput.value.trim()) {
    fd.append('name', nameInput.value.trim());
  }

  try {
    const res = await fetch('/api/embed', {
      method: 'POST',
      headers: { 'X-CSRF-Token': CSRF_TOKEN },
      body: fd,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || `Error ${res.status}`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);

    const original = (nameInput.value.trim() || file.name).toLowerCase();
    const base = original.replace(/\.[^.]+$/, '');
    const ext = file.name.toLowerCase().endsWith('.pdf') ? '.pdf' : '.png';

    downloadLink.href = url;
    downloadLink.download = `${base}_marked${ext}`;
    downloadLink.textContent = `Descargar ${base}_marked${ext}`;
    downloadLink.classList.remove('hidden');
    setStatus(statusEl, 'Listo. Archivo generado.');
  } catch (err) {
    setStatus(statusEl, err.message || 'Error inesperado', true);
  }
}

async function handleExtract(e) {
  e.preventDefault();
  const fileInput = document.getElementById('extractFile');
  const repeatInput = document.getElementById('extractRepeat');
  const statusEl = document.getElementById('extractStatus');
  const resultEl = document.getElementById('extractResult');

  const file = extractDroppedFile || fileInput.files[0];
  if (!file) {
    setStatus(statusEl, 'Selecciona un archivo marcado', true);
    return;
  }

  setStatus(statusEl, 'Procesando…');
  resultEl.textContent = '';

  const fd = new FormData();
  fd.append('file', file);
  fd.append('repeat', repeatInput.value);

  try {
    const res = await fetch('/api/extract', {
      method: 'POST',
      headers: { 'X-CSRF-Token': CSRF_TOKEN },
      body: fd,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.message || `Error ${res.status}`);
    }
    resultEl.textContent = data.message || '(Mensaje vacío)';
    setStatus(statusEl, 'Listo. Mensaje recuperado.');
  } catch (err) {
    setStatus(statusEl, err.message || 'Error inesperado', true);
  }
}

async function main() {
  await fetchCSRF();
  document.getElementById('embedForm').addEventListener('submit', handleEmbed);
  document.getElementById('extractForm').addEventListener('submit', handleExtract);
  setupDropzone(
    document.getElementById('embedFile'),
    document.getElementById('embedDrop'),
    (file) => { embedDroppedFile = file; }
  );
  setupDropzone(
    document.getElementById('extractFile'),
    document.getElementById('extractDrop'),
    (file) => { extractDroppedFile = file; }
  );
}

window.addEventListener('DOMContentLoaded', main);