# Nexo — espacio de trabajo todo en uno (laboratorio vulnerable)

> ⚠️ **Aplicación deliberadamente insegura.** Sirve para practicar pentesting web
> en local. No la despliegues en un servidor público ni guardes datos reales en ella.
> Por defecto solo escucha en `127.0.0.1`.

Nexo reúne en un solo lugar:

| Módulo | Qué hace |
|---|---|
| **Páginas** | Notas y documentos en Markdown, editor con barra de herramientas, vista previa en vivo, autoguardado, `Ctrl+S`, subpáginas, favoritos, comentarios, papelera |
| **Compartir / exportar** | Enlace público de solo lectura, exportación a HTML y a Markdown |
| **Bases de datos** | Tablas con columnas de texto, número, selección, fecha, casilla, URL y **fórmulas**; edición en línea, ordenar, filtrar, vista de tabla y galería, exportar CSV |
| **Proyectos** | Tableros Kanban con arrastrar y soltar, vista de lista, prioridades, responsables, fechas y progreso |
| **Archivos** | Subida y descarga de adjuntos |
| **Búsqueda** | Paleta de comandos `Ctrl+K` y búsqueda completa en páginas y tareas |
| **Inicio** | Estadísticas, páginas recientes, próximas entregas y actividad |
| **Perfil** | Datos, avatar, cambio de contraseña, copia de seguridad (exportar e importar) |
| **Administración** | Usuarios, métricas, registro de actividad y diagnóstico de red |

Paleta: negro, blanco y escala de grises.

## Puesta en marcha (Windows)

1. Instala Python 3.10 o superior desde https://www.python.org/downloads/ (marca *Add Python to PATH*).
2. En una terminal, dentro de esta carpeta:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

3. Abre http://127.0.0.1:5000

La base de datos `nexo.db` (SQLite) se crea sola con datos de ejemplo. Para reiniciar el laboratorio, borra `nexo.db` y la carpeta `uploads/`.

### Cuentas de prueba

| Usuario | Contraseña | Rol |
|---|---|---|
| `alicia` | `password1` | user |
| `bruno` | `qwerty` | user |
| `admin` | `admin123` | admin |

## Vulnerabilidades

Los puntos vulnerables están marcados en el código con comentarios `# VULN:`.
"# prueba" 
"# prueba" 
"# prueba" 
