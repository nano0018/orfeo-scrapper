# orfeo-scrapper

Descarga los PDF de los radicados de salida de un mes desde una instancia de Orfeo.

## Requisitos

- Python 3.11 o superior.
- Acceso a Orfeo con usuario y clave.

## Instalación

Desde PowerShell, en la raíz del proyecto:

```
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m playwright install chromium
```

Si la descarga de Chromium va muy lenta, desactiva VPN/WARP temporalmente.

## Configuración

Copia `.env.example` a `.env` y completa:

- `ORFEO_BASE_URL`: URL base de la instancia de Orfeo (obligatoria).
- `ORFEO_USER` y `ORFEO_PASS`: credenciales (obligatorias).
- `OUTPUT_ROOT`: carpeta de salida (por defecto `C:\ORF_TMP`).

`.env` no se versiona.

## Uso

```
.venv\Scripts\python -m orfeo_scraper check-login
.venv\Scripts\python -m orfeo_scraper download --mes 10
.venv\Scripts\python -m orfeo_scraper download --mes 10 --anio 2025
.venv\Scripts\python -m orfeo_scraper download --mes 10 --dry-run
.venv\Scripts\python -m orfeo_scraper download --mes 10 --headed
.venv\Scripts\python -m orfeo_scraper download --mes 10 --delay 0.5
.venv\Scripts\python -m orfeo_scraper recon [--radicado N]
```

- `--anio` por defecto es el año actual.
- `--dry-run` solo lista los radicados del mes, sin descargar.
- `--headed` muestra el navegador.
- `--delay` son los segundos de espera entre radicados.
- `recon` guarda HTML de diagnóstico en `recon/`. Esa carpeta no se versiona y contiene datos reales.

## Uso desde Claude Desktop (MCP)

Instala el extra MCP:

```
.venv\Scripts\python -m pip install -e .[mcp]
```

Abre la configuración desde Claude Desktop en Settings → Developer → Edit Config (la ruta varía según la instalación) y agrega la entrada `orfeo` dentro de `mcpServers`, cambiando las rutas por las de tu equipo:

```json
{
  "mcpServers": {
    "orfeo": {
      "command": "C:\\ruta\\a\\orfeo-scrapper\\.venv\\Scripts\\python.exe",
      "args": ["-m", "orfeo_scraper.mcp_server"],
      "env": { "ORFEO_ENV_FILE": "C:\\ruta\\a\\orfeo-scrapper\\.env" }
    }
  }
}
```

Reinicia Claude Desktop. Verás tres herramientas:

- `verificar_login`: comprueba que las credenciales permiten entrar a Orfeo.
- `listar_radicados(mes, anio?)`: lista los radicados de salida del mes sin descargar.
- `descargar_mes(mes, anio?)`: descarga los PDF del mes y devuelve carpeta, conteo por estado y fallidos.

Ejemplo de pedido: "descarga los radicados de salida de octubre".

`anio` es opcional y por defecto es el año actual. Solo se ejecuta una tarea a la vez. Si `ORFEO_ENV_FILE` no está definida, se busca `.env` en el directorio actual y luego en la raíz del proyecto.

## Salida

Cada corrida escribe en `<OUTPUT_ROOT>\AAAA-MM-R\`:

- `<radicado>.pdf` por cada radicado descargado.
- `resumen.csv`, separado por `;`, con las columnas `radicado;fecha;estado;url;detalle`.

Los estados son `descargado`, `existente`, `no_encontrado` y `error`. Volver a ejecutar no descarga de nuevo los PDF ya existentes.

Código de salida: `0` si todo salió bien, `3` si hubo errores o radicados no encontrados.

## Cómo funciona

- Inicia sesión en Orfeo con Playwright.
- Consulta la bandeja de salida (`bandejas/index.php?carpeta=1`) a través de su API DataTables, paginando hasta pasar el mes.
- Para cada radicado prueba, en este orden: el `linkImagen` de la bandeja, los enlaces de la pestaña Anexos (`lista_anexos.php`), `radicacion/downloadAnexo.php?...&typeDocument=radicado` y la ruta `bodega//AAAA/DEP/RADICADO.pdf`.
- Solo acepta contenido que empiece por `%PDF`.
- Si expira la sesión, vuelve a iniciarla una vez automáticamente.

## Tests

```
.venv\Scripts\python -m pytest -q
```

Los tests no usan red. Los marcados con `-m live` usan credenciales reales de `.env`.

## Estructura

- `orfeo_scraper/config.py`: lee la configuración desde variables de entorno y `.env`.
- `orfeo_scraper/auth.py`: inicio de sesión y detección de sesión expirada.
- `orfeo_scraper/bandeja.py`: lista los radicados del mes desde la bandeja de salida.
- `orfeo_scraper/radicado.py`: genera las URL candidatas de descarga de cada radicado.
- `orfeo_scraper/download.py`: descarga cada PDF, valida el contenido y escribe `resumen.csv`.
- `orfeo_scraper/filters.py`: funciones puras de rutas, fechas, radicados y validación de PDF.
- `orfeo_scraper/service.py`: orquestación reutilizable (login, listado, descarga del mes).
- `orfeo_scraper/mcp_server.py`: servidor MCP (stdio) para Claude Desktop.
- `orfeo_scraper/cli.py`: comandos de la CLI (`check-login`, `download`, `recon`).
