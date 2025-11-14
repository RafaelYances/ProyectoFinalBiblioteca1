
//  FUNCIONES PRINCIPALES

// Obtener libros del backend
async function fetchLibros() {
  try {
    const resp = await fetch('/libros');
    const data = await resp.json();
    return data.libros || [];
  } catch (err) {
    console.error('Error al obtener libros:', err);
    return [];
  }
}

// Manejo de peticiones seguras
async function safeFetch(url, options = {}) {
  const resp = await fetch(url, options);
  if (resp.status === 401) {
    Swal.fire('No autenticado', 'Debes iniciar sesión', 'warning').then(() => window.location = '/login');
    throw new Error('No autenticado');
  }
  if (resp.status === 403) {
    Swal.fire('No autorizado', 'No tienes permisos para esta acción', 'error');
    throw new Error('No autorizado');
  }
  return resp;
}

// Renderizar tabla de libros
function renderLibrosTabla(libros, tableSelector, opciones = { showActions: true }) {
  const table = document.querySelector(tableSelector);
  if (!table) return;

  const auth = window.CURRENT_USER && String(window.CURRENT_USER.authenticated) === "true";
  const isAdmin = window.CURRENT_USER && String(window.CURRENT_USER.is_admin) === "true";


  const thead = table.querySelector("thead");
  thead.innerHTML = ""; 

  const trHead = document.createElement("tr");

  const columnasBase = ["Título", "Autor", "ISBN", "Editorial", "Ejemplares", "Género"];

  columnasBase.forEach(col => {
    const th = document.createElement("th");
    th.textContent = col;
    trHead.appendChild(th);
  });

  // columna sinopsis solo admin
  if (isAdmin && opciones.showActions) {
    const thSin = document.createElement("th");
    thSin.textContent = "Sinopsis";
    trHead.appendChild(thSin);
  }

  // columna acciones (admin o usuario prestamo)
  if (opciones.showActions && auth) {
    const thAcc = document.createElement("th");
    thAcc.textContent = isAdmin ? "Acciones" : "Préstamo";
    trHead.appendChild(thAcc);
  }

  thead.appendChild(trHead);

  const tbody = table.querySelector("tbody");
  tbody.innerHTML = "";

  for (const libro of libros) {
    const tr = document.createElement("tr");

    tr.innerHTML = `
      <td>${libro.titulo}</td>
      <td>${libro.autor}</td>
      <td>${libro.isbn}</td>
      <td>${libro.editorial}</td>
      <td>${libro.ejemplares}</td>
      <td>${libro.genero}</td>
    `;

    // sinopsis — solo admin
    if (isAdmin && opciones.showActions) {
      const td = document.createElement("td");
      td.textContent = libro.sinopsis || "";
      tr.appendChild(td);
    }

    // acciones
    if (opciones.showActions && auth) {
      const td = document.createElement("td");
      td.className = "text-center";

      if (isAdmin) {
        // editar
        const btnEditar = document.createElement("button");
        btnEditar.className = "btn btn-edit";
        btnEditar.textContent = "Editar";
        btnEditar.onclick = () => abrirModalEditar(libro);

        // eliminar
        const btnEliminar = document.createElement("button");
        btnEliminar.className = "btn btn-delete";
        btnEliminar.textContent = "Eliminar";
        btnEliminar.onclick = () => confirmarEliminar(libro);

        td.appendChild(btnEditar);
        td.appendChild(btnEliminar);
      } else {
        // préstamo
        const btnPrestamo = document.createElement("button");
        btnPrestamo.className = "btn btn-primary";
        btnPrestamo.textContent = "Pedir préstamo";
        btnPrestamo.onclick = () => pedirPrestamo(libro.isbn);

        td.appendChild(btnPrestamo);
      }

      tr.appendChild(td);
    }

    tbody.appendChild(tr);
  }
}

//  FUNCIONES DE ACCIÓN

// Abrir modal de edición
function abrirModalEditar(libro) {
  const modal = document.getElementById('editarLibroModal');
  if (!modal) {
    Swal.fire('Error', 'No se encontró el modal de edición en el HTML', 'error');
    return;
  }

  modal.querySelector('input[name="titulo"]').value = libro.titulo || '';
  modal.querySelector('input[name="autor"]').value = libro.autor || '';
  modal.querySelector('input[name="isbn"]').value = libro.isbn || '';
  modal.querySelector('input[name="editorial"]').value = libro.editorial || '';
  modal.querySelector('input[name="ejemplares"]').value = libro.ejemplares || '';
  modal.querySelector('input[name="genero"]').value = libro.genero || '';
  modal.querySelector('textarea[name="sinopsis"]').value = libro.sinopsis || '';
  modal.dataset.isbn = libro.isbn;

  // Guardar los valores originales en el dataset del modal
  modal.dataset.original = JSON.stringify(libro);

  const modalInstance = new bootstrap.Modal(modal);
  modalInstance.show();
}

// Confirmar y eliminar libro
async function confirmarEliminar(libro) {
  const result = await Swal.fire({
    title: `¿Eliminar "${libro.titulo}"?`,
    text: "Esta acción no se puede deshacer.",
    icon: 'warning',
    showCancelButton: true,
    confirmButtonText: 'Sí, eliminar',
    cancelButtonText: 'Cancelar'
  });

  if (result.isConfirmed) {
    try {
      const resp = await fetch('/eliminar_libro', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ isbn: libro.isbn })
      });
      const data = await resp.json();
      if (data.ok) {
        Swal.fire('Eliminado', data.msg, 'success');
        await recargarTablas();
      } else {
        Swal.fire('Error', data.msg || 'No se pudo eliminar', 'error');
      }
    } catch (err) {
      Swal.fire('Error', 'Error al eliminar el libro', 'error');
      console.error(err);
    }
  }
}

// Pedir préstamo
async function pedirPrestamo(isbn) {
  const result = await Swal.fire({
    title: 'Confirmar préstamo',
    text: '¿Deseas solicitar este libro?',
    icon: 'question',
    showCancelButton: true,
    confirmButtonText: 'Sí, pedir'
  });

  if (!result.isConfirmed) return;

  try {
    const resp = await safeFetch('/prestar_libro', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ isbn })
    });
    const data = await resp.json();
    if (data.ok) {
      Swal.fire('Hecho', data.msg, 'success');
    } else {
      Swal.fire('Error', data.msg || 'No se pudo solicitar el préstamo', 'error');
    }
  } catch (err) {
    console.error('Error en pedirPrestamo:', err);
  }
}

//  FORMULARIOS

document.addEventListener('DOMContentLoaded', () => {
  recargarTablas();

      // Guardar cambios en libro (editar)
      const editarForm = document.getElementById('editar-form');
      if (editarForm) {
        editarForm.addEventListener('submit', async function (e) {
      e.preventDefault();

      const modal = document.getElementById('editarLibroModal');
      const formData = new FormData(editarForm);
      const payload = Object.fromEntries(formData.entries());

      // Recuperar datos originales
      const originalData = modal.dataset.original ? JSON.parse(modal.dataset.original) : {};

      // Mezclar originales con los nuevos valores (mantiene los viejos si el campo está vacío)
      for (const key in originalData) {
        if (!payload[key] || payload[key].trim() === '') {
          payload[key] = originalData[key];
        }
      }

      payload.isbn_original = modal.dataset.isbn;

      const result = await Swal.fire({
        title: 'Confirmar cambios',
        text: `¿Guardar cambios en "${payload.titulo}"?`,
        icon: 'question',
        showCancelButton: true,
        confirmButtonText: 'Sí, guardar'
      });

      if (!result.isConfirmed) return;

      try {
        const resp = await fetch('/editar_libro', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        const data = await resp.json();
        if (data.ok) {
          Swal.fire('Guardado', data.msg, 'success');
          const bsModal = bootstrap.Modal.getOrCreateInstance(modal);
          bsModal.hide();
          await recargarTablas();
        } else {
          Swal.fire('Error', data.msg || 'No se pudo editar', 'error');
        }
      } catch (err) {
        console.error('Error en edición:', err);
        Swal.fire('Error', 'Error en la petición', 'error');
      }
    });
  }

//  RECARGAR TABLAS
async function recargarTablas() {
  const libros = await fetchLibros();

  const auth = window.CURRENT_USER && window.CURRENT_USER.authenticated === "true";
  const isAdmin = window.CURRENT_USER && window.CURRENT_USER.is_admin === "true";

  // Home
  if (document.querySelector('#tabla-libros-home')) {
    renderLibrosTabla(libros, '#tabla-libros-home', { showActions: false });
  }

  // Libros
  if (document.querySelector('#tabla-libros')) {
    renderLibrosTabla(libros, '#tabla-libros', { showActions: true });
  }
}
});

