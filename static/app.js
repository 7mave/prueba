// Nexo — interacciones del cliente

// ---------- Paleta de comandos (Ctrl+K) ----------
(function () {
  const bg = document.getElementById("palette");
  if (!bg) return;
  const input = bg.querySelector("input");
  const list = bg.querySelector(".results");
  let sel = 0, items = [];
  const nav = [
    { icon: "🏠", title: "Ir al inicio", href: "/dashboard" },
    { icon: "📄", title: "Nueva página", href: "/pages/new" },
    { icon: "🗂️", title: "Bases de datos", href: "/databases" },
    { icon: "📋", title: "Proyectos", href: "/projects" },
    { icon: "📎", title: "Archivos", href: "/files" },
    { icon: "🗑️", title: "Papelera", href: "/trash" },
    { icon: "⚙️", title: "Perfil y ajustes", href: "/profile" },
  ];

  function open() { bg.classList.add("open"); input.value = ""; input.focus(); render(nav); }
  function close() { bg.classList.remove("open"); }

  function render(arr) {
    items = arr; sel = 0;
    list.innerHTML = "";
    arr.forEach((it, i) => {
      const d = document.createElement("div");
      d.className = "res" + (i === 0 ? " sel" : "");
      d.innerHTML = `<span>${it.icon || "📄"}</span><span>${it.title}</span>`; // VULN: títulos sin escapar (DOM XSS)
      d.onclick = () => (location.href = it.href);
      list.appendChild(d);
    });
    if (!arr.length) list.innerHTML = `<div class="res subtle">Sin resultados — pulsa Enter para búsqueda completa</div>`;
  }

  let t;
  input.addEventListener("input", () => {
    clearTimeout(t);
    const q = input.value.trim();
    if (!q) return render(nav);
    t = setTimeout(async () => {
      const r = await fetch("/api/quick-search?q=" + encodeURIComponent(q));
      const pages = (await r.json()).map(p => ({ icon: p.icon, title: p.title, href: "/pages/" + p.id }));
      const cmds = nav.filter(n => n.title.toLowerCase().includes(q.toLowerCase()));
      render([...pages, ...cmds]);
    }, 120);
  });

  input.addEventListener("keydown", e => {
    const els = list.querySelectorAll(".res");
    if (e.key === "ArrowDown") { sel = Math.min(sel + 1, els.length - 1); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(sel - 1, 0); e.preventDefault(); }
    else if (e.key === "Enter") {
      if (items[sel]) location.href = items[sel].href;
      else location.href = "/search?q=" + encodeURIComponent(input.value);
      return;
    } else if (e.key === "Escape") return close();
    els.forEach((el, i) => el.classList.toggle("sel", i === sel));
  });

  document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open(); }
    if (e.key === "Escape") close();
  });
  bg.addEventListener("click", e => { if (e.target === bg) close(); });
  document.querySelectorAll("[data-open-palette]").forEach(b => b.addEventListener("click", open));
})();

// ---------- Desplegables y modales ----------
document.addEventListener("click", e => {
  const tog = e.target.closest("[data-dropdown]");
  document.querySelectorAll(".dropdown.open").forEach(d => { if (!tog || d !== tog.parentElement) d.classList.remove("open"); });
  if (tog) tog.parentElement.classList.toggle("open");

  const mo = e.target.closest("[data-modal]");
  if (mo) document.getElementById(mo.dataset.modal).classList.add("open");
  if (e.target.matches("[data-close]") || e.target.classList.contains("modal-bg") && e.target.id !== "palette")
    e.target.closest(".modal-bg")?.classList.remove("open");
});

// ---------- Editor Markdown ----------
(function () {
  const ta = document.getElementById("md");
  if (!ta) return;
  const preview = document.getElementById("preview");
  const form = document.getElementById("editor-form");
  const state = document.getElementById("save-state");
  const counter = document.getElementById("counter");

  // Renderizador cliente (igual de permisivo que el del servidor)
  function md(src) {
    const inl = s => s
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\*([^*]+)\*/g, "<em>$1</em>")
      .replace(/~~([^~]+)~~/g, "<del>$1</del>")
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>');
    let out = [], code = false, list = null;
    for (const line of src.split("\n")) {
      if (line.trim().startsWith("```")) {
        if (list) { out.push(`</${list}>`); list = null; }
        out.push(code ? "</code></pre>" : "<pre><code>"); code = !code; continue;
      }
      if (code) { out.push(line.replace(/</g, "&lt;")); continue; }
      const ul = line.match(/^\s*[-*]\s+(.*)/), ol = line.match(/^\s*\d+\.\s+(.*)/);
      const kind = ul ? "ul" : ol ? "ol" : null;
      if (list && kind !== list) { out.push(`</${list}>`); list = null; }
      if (kind && !list) { out.push(`<${kind}>`); list = kind; }
      if (kind) {
        const item = (ul || ol)[1], cb = item.match(/^\[( |x|X)\]\s+(.*)/);
        out.push(cb ? `<li class="todo"><input type="checkbox" disabled ${cb[1].trim() ? "checked" : ""}> ${inl(cb[2])}</li>` : `<li>${inl(item)}</li>`);
        continue;
      }
      if (line.startsWith("### ")) out.push(`<h3>${inl(line.slice(4))}</h3>`);
      else if (line.startsWith("## ")) out.push(`<h2>${inl(line.slice(3))}</h2>`);
      else if (line.startsWith("# ")) out.push(`<h1>${inl(line.slice(2))}</h1>`);
      else if (line.startsWith("> ")) out.push(`<blockquote>${inl(line.slice(2))}</blockquote>`);
      else if (line.trim() === "---") out.push("<hr>");
      else if (line.trim()) out.push(`<p>${inl(line)}</p>`);
    }
    if (list) out.push(`</${list}>`);
    if (code) out.push("</code></pre>");
    return out.join("\n");
  }

  function update() {
    preview.innerHTML = md(ta.value);
    const words = ta.value.trim() ? ta.value.trim().split(/\s+/).length : 0;
    counter.textContent = `${words} palabras · ${ta.value.length} caracteres`;
  }

  let timer, dirty = false;
  async function save() {
    state.textContent = "Guardando…";
    const r = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { "X-Requested-With": "fetch" } });
    const j = await r.json();
    state.textContent = "Guardado a las " + j.saved_at;
    dirty = false;
  }
  function changed() {
    dirty = true; state.textContent = "Cambios sin guardar"; update();
    clearTimeout(timer); timer = setTimeout(save, 1500);
  }
  ta.addEventListener("input", changed);
  form.querySelectorAll("input[name]").forEach(i => i.addEventListener("input", changed));

  ta.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save(); }
    if (e.key === "Tab") { e.preventDefault(); insert("  ", ""); }
  });

  function insert(before, after = "", placeholder = "") {
    const s = ta.selectionStart, en = ta.selectionEnd;
    const sel = ta.value.slice(s, en) || placeholder;
    ta.setRangeText(before + sel + after, s, en, "end");
    ta.focus(); changed();
  }
  function linePrefix(prefix) {
    const s = ta.selectionStart;
    const ls = ta.value.lastIndexOf("\n", s - 1) + 1;
    ta.setRangeText(prefix, ls, ls, "end");
    ta.focus(); changed();
  }
  document.querySelectorAll("[data-md]").forEach(b => b.addEventListener("click", () => {
    const a = b.dataset.md;
    ({
      h1: () => linePrefix("# "), h2: () => linePrefix("## "), h3: () => linePrefix("### "),
      b: () => insert("**", "**", "negrita"), i: () => insert("*", "*", "cursiva"), s: () => insert("~~", "~~", "tachado"),
      code: () => insert("`", "`", "código"), ul: () => linePrefix("- "), ol: () => linePrefix("1. "),
      todo: () => linePrefix("- [ ] "), quote: () => linePrefix("> "), hr: () => insert("\n---\n"),
      link: () => insert("[", "](https://)", "texto"), block: () => insert("\n```\n", "\n```\n", "código"),
      table: () => insert("\n| Columna | Columna |\n|---|---|\n| | |\n"),
    })[a]?.();
  }));
  document.getElementById("toggle-preview")?.addEventListener("click", () =>
    document.querySelector(".editor-wrap").classList.toggle("single"));

  window.addEventListener("beforeunload", e => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  form.addEventListener("submit", () => (dirty = false));
  update();
})();

// ---------- Kanban: arrastrar y soltar ----------
(function () {
  const tasks = document.querySelectorAll(".task[draggable]");
  if (!tasks.length && !document.querySelector(".col")) return;
  let dragged;
  document.querySelectorAll(".task[draggable]").forEach(t => {
    t.addEventListener("dragstart", () => { dragged = t; t.classList.add("dragging"); });
    t.addEventListener("dragend", () => t.classList.remove("dragging"));
  });
  document.querySelectorAll(".col").forEach(col => {
    col.addEventListener("dragover", e => { e.preventDefault(); col.classList.add("over"); });
    col.addEventListener("dragleave", () => col.classList.remove("over"));
    col.addEventListener("drop", async e => {
      e.preventDefault(); col.classList.remove("over");
      if (!dragged) return;
      col.querySelector(".col-body").appendChild(dragged);
      dragged.classList.toggle("done", col.dataset.status === "done");
      await fetch("/api/tasks/" + dragged.dataset.id, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: col.dataset.status }),
      });
      document.querySelectorAll(".col").forEach(c => c.querySelector(".count").textContent = c.querySelectorAll(".task").length);
    });
  });
})();

async function deleteTask(id, el) {
  if (!confirm("¿Eliminar la tarea?")) return;
  await fetch("/api/tasks/" + id, { method: "DELETE" });
  el.closest(".task, tr").remove();
}

// ---------- Base de datos: edición en línea ----------
async function saveCell(rowId, col, value) {
  await fetch("/api/rows/" + rowId, {
    method: "PATCH", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ [col]: value }),
  });
}
document.querySelectorAll("[data-row]").forEach(el => {
  const row = el.dataset.row, col = el.dataset.col, type = el.dataset.type;
  if (el.isContentEditable) {
    el.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); el.blur(); } });
    el.addEventListener("blur", () => {
      let v = el.innerText.trim();
      if (type === "number") v = Number(v) || 0;
      saveCell(row, col, v);
    });
  } else {
    el.addEventListener("change", () => saveCell(row, col, el.type === "checkbox" ? el.checked : el.value));
  }
});
async function deleteRow(id, el) {
  if (!confirm("¿Eliminar la fila?")) return;
  await fetch("/api/rows/" + id, { method: "DELETE" });
  el.closest("tr").remove();
}
