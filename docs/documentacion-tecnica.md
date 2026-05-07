# Documentación Técnica — ExamMonitor

## Índice

1. [Descripción del sistema](#1-descripción-del-sistema)
2. [Arquitectura](#2-arquitectura)
3. [Componentes](#3-componentes)
4. [Flujo de datos](#4-flujo-de-datos)
5. [API REST](#5-api-rest)
6. [Base de datos](#6-base-de-datos)
7. [Seguridad y privacidad](#7-seguridad-y-privacidad)
8. [Limitaciones técnicas](#8-limitaciones-técnicas)
9. [Resolución de problemas](#9-resolución-de-problemas)

---

## 1. Descripción del sistema

ExamMonitor es una herramienta de monitorización de red diseñada para entornos de examen en aulas de informática. Captura los dominios visitados por cada equipo en tiempo real, detecta el uso de inteligencias artificiales y los presenta en un dashboard centralizado en el PC del profesor.

**Requisito fundamental:** los PCs del aula deben ser propiedad del centro educativo, no dispositivos personales de los alumnos.

**Cobertura multi-usuario:** el agente corre como `root` y monitoriza **todos los usuarios del sistema** simultáneamente. Si un alumno cambia de cuenta durante el examen, el agente lo detecta igualmente.

---

## 2. Arquitectura

```
┌─────────────────────────────────────────────────────────┐
│                    RED DEL AULA                          │
│                                                         │
│  ┌──────────────┐    heartbeat + URLs    ┌───────────┐  │
│  │  PC Alumno   │ ──────────────────────► │ Servidor  │  │
│  │  (agente)    │        HTTP POST        │ (Flask)   │  │
│  └──────┬───────┘                        └─────┬─────┘  │
│         │                                      │        │
│  ┌──────▼──────┐    ┌─────────────┐      ┌─────▼─────┐  │
│  │  dnsmasq    │    │ /home/user1 │      │  SQLite   │  │
│  │  (DNS log)  │    │ /home/user2 │      │  monitor  │  │
│  └─────────────┘    │ /home/userN │      └─────┬─────┘  │
│                     │ (historial) │            │        │
│                     └─────────────┘      ┌─────▼─────┐  │
│                                          │ Dashboard │  │
│                                          │   Web     │  │
│                                          └───────────┘  │
└─────────────────────────────────────────────────────────┘
```

---

## 3. Componentes

### 3.1 Agente (`agent/agent.py`)

Proceso Python que corre en background como **root** en cada PC de alumno.

**Responsabilidades:**
- Leer el log de dnsmasq en tiempo real (todos los usuarios del sistema)
- Leer el historial de Chrome/Firefox de **todos los usuarios** del sistema como respaldo
- Enviar datos al servidor cada **5 segundos**
- Enviar heartbeat aunque no haya URLs nuevas (para detectar PCs offline)
- Auto-actualizarse al arrancar y cada 10 minutos si el servidor tiene una versión más nueva
- Exponer un servidor HTTP local en puerto 8765 (para extensiones futuras)

**Variables configurables:**
```python
AGENT_VERSION = "1.2.0"                   # Versión del agente (para auto-update)
SERVER_URL = "http://IP_PROFESOR:5000"    # IP del servidor
INTERVAL = 5                              # Segundos entre envíos
DNS_LOG_LINUX = Path("/var/log/exam-dns.log")  # Log de dnsmasq
STATE_FILE = Path("/tmp/.exam_last_seen.json") # Estado persistente
```

**Estado persistente:**
El agente guarda en `/tmp/.exam_last_seen.json` la posición del log DNS y los timestamps del historial del navegador para evitar reenvíos duplicados.

**Funciones principales:**

| Función | Descripción |
|---|---|
| `get_all_users()` | Itera `pwd.getpwall()` y devuelve todos los usuarios con home en `/home/` |
| `get_browser_paths_for_user(username, home)` | Devuelve rutas a historiales Chrome/Chromium/Firefox de un usuario |
| `read_dnsmasq_log(last_pos)` | Lee nuevas líneas del log DNS desde la última posición |
| `read_chrome_history(db_path, since_ts)` | Copia y consulta SQLite de Chrome/Chromium |
| `read_firefox_history(db_path, since_ts)` | Copia y consulta SQLite de Firefox |
| `collect_urls(last_seen)` | Orquesta la captura DNS + historial de todos los usuarios |
| `send_report(urls)` | POST al servidor (siempre, incluso con 0 URLs para heartbeat) |
| `check_for_update()` | Compara versión con el servidor y se auto-actualiza si hay una más nueva |
| `get_pc_ip()` / `get_pc_user()` | Detectan IP y usuario con caché — robustos ante arranques sin red |

---

### 3.2 Servidor (`server/server.py`)

Aplicación Flask que recibe datos de los agentes y sirve el dashboard.

**Endpoints:**

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| POST | `/api/report` | No | Recibe URLs + heartbeat del agente |
| GET | `/api/version` | No | Devuelve la versión actual del agente |
| GET | `/api/agent` | No | Sirve `agent.py` para auto-update |
| GET | `/api/data` | Sí | Devuelve las últimas 500 visitas |
| GET | `/api/pcs` | Sí | Devuelve estado de todos los PCs |
| GET | `/api/export` | Sí | Descarga todo el historial como CSV |
| POST | `/api/clear` | Sí | Borra todo el historial |
| GET | `/login` | No | Página de acceso |
| GET | `/logout` | No | Cierra sesión |
| GET | `/` | Sí | Sirve el dashboard HTML |

> Los endpoints sin auth son accesibles por los agentes desde los PCs de alumnos. Los endpoints con auth requieren sesión activa (login con contraseña).

---

### 3.3 Dashboard (`server/templates/dashboard.html`)

Interfaz web SPA (Single Page Application) sin dependencias externas.

**Funcionalidades:**
- Barra de estadísticas: PCs online, URLs registradas, alertas IA, total PCs
- Panel lateral con estado online/offline de cada PC (verde < 40 s, gris = offline)
- Tabla de visitas con usuario, IP, URL y hora
- Badge **IA** en rojo para dominios de inteligencia artificial
- **Notificaciones emergentes (toasts)** cuando se detecta una nueva IA en tiempo real
- Filtro por PC y búsqueda por texto
- Filtro "Solo alertas IA"
- Contador de alertas en tiempo real con parpadeo al recibir nueva alerta
- Auto-refresco cada **3 segundos**
- Botón **Borrar todo** para iniciar sesión limpia de examen
- Botón **Exportar CSV** para descargar el historial completo como evidencia
- Botón **Salir** para cerrar sesión

**Detección de IA:**
```javascript
// Detecta cualquier dominio .ai
if (host.endsWith(".ai")) return true

// Lista de keywords específicos
const SUSPICIOUS_KEYWORDS = ["chatgpt", "openai", "claude", "anthropic",
  "gemini", "copilot", "grok", "perplexity", "mistral", "huggingface",
  "deepseek", "poe.com", "you.com", ...]
```

---

### 3.4 Setup Linux (`agent/setup_linux.sh`)

Script de configuración inicial para PCs con Linux Mint/Ubuntu. Se ejecuta **una sola vez** por PC.

**Acciones:**
1. Crea política Chrome en `/etc/opt/chrome/policies/managed/network-policy.json`
2. Crea política Chromium en `/etc/chromium/policies/managed/`
3. Crea política Firefox en `/usr/lib/firefox/distribution/policies.json`
4. Instala `dnsmasq` con logging en `/var/log/exam-dns.log`
5. Desactiva `systemd-resolved` y redirige DNS por dnsmasq
6. Configura DNS upstream: `8.8.8.8` y `8.8.4.4`
7. Configura logrotate para mantener permisos `644` tras reinicio de dnsmasq

**Política de navegadores (DoH desactivado):**
```json
{
  "DnsOverHttpsMode": "off",
  "BuiltInDnsClientEnabled": false
}
```

> `BuiltInDnsClientEnabled: false` es necesario para que Chrome no use su propio resolvedor DNS interno y pase las consultas por el sistema operativo (dnsmasq).

---

## 4. Flujo de datos

### 4.1 Captura DNS (Linux) — todos los usuarios

```
Alumno (cualquier cuenta) abre chatgpt.com
        │
        ▼
Firefox/Chrome consulta DNS del sistema
        │
        ▼
dnsmasq (127.0.0.1) resuelve y registra en /var/log/exam-dns.log
        │
        ▼
agente (root) lee nuevas líneas del log (seek a última posición)
        │
        ▼ filtra ruido (CDNs, telemetría, etc.)
        │
        ▼
POST /api/report → servidor → SQLite
```

### 4.2 Captura historial navegador — multi-usuario

```
Cada ciclo (5 s):
  para cada usuario en /home/*:
    para cada navegador (Chrome, Chromium, Firefox):
      copia temporal del SQLite de historial
      consulta visitas nuevas desde último timestamp
      añade browser_user=username a cada URL
  envía batch al servidor
```

### 4.3 Formato del log dnsmasq

```
May  7 10:23:01 dnsmasq[1234]: query[A] youtube.com from 127.0.0.1
May  7 10:23:01 dnsmasq[1234]: reply youtube.com is 142.250.184.46
```

El agente extrae el dominio de las líneas `query[A]` y `query[AAAA]`, deduplica por dominio dentro de cada ciclo y filtra dominios de infraestructura.

### 4.4 Filtro de ruido

Se filtran dominios de:
- Microsoft/Windows (telemetría, actualizaciones, Office)
- Google CDN (googleapis, gstatic, googlevideo)
- CDNs de redes sociales (fbcdn.net, ytimg.com, twimg.com)
- Infraestructura de certificados (digicert, ocsp, crl)
- Apple, Amazon AWS, Cloudflare CDN
- Ubuntu snaps y conectividad

---

## 5. API REST

### POST `/api/report`

Recibe el heartbeat y URLs del agente.

**Request:**
```json
{
  "pc": "RSE0431",
  "ip": "192.168.14.15",
  "user": "alumno01",
  "urls": [
    {
      "url": "https://chatgpt.com",
      "title": "ChatGPT",
      "visited_at": "2026-05-07T10:23:01.123456",
      "browser_user": "alumno02"
    }
  ]
}
```

**Response:**
```json
{"ok": true}
```

**Deduplicación:** el servidor comprueba `(pc, url)` antes de insertar. Si ya existe la combinación en la sesión actual, la descarta. El campo `browser_user` permite identificar qué cuenta del sistema generó la visita cuando difiere del usuario principal.

---

### GET `/api/pcs`

**Response:**
```json
[
  {
    "pc": "RSE0431",
    "ip": "192.168.14.15",
    "user": "alumno01",
    "last_seen": "2026-05-07T10:25:01.000000",
    "total_visits": 12
  }
]
```

---

### GET `/api/data`

**Response:**
```json
[
  {
    "pc": "RSE0431",
    "ip": "192.168.14.15",
    "user": "alumno01",
    "url": "https://chatgpt.com",
    "title": "chatgpt.com",
    "visited_at": "2026-05-07T10:23:01.000000",
    "received_at": "2026-05-07T10:23:15.000000"
  }
]
```

---

## 6. Base de datos

SQLite en `server/monitor.db`.

### Tabla `visits`

| Campo | Tipo | Descripción |
|---|---|---|
| id | INTEGER PK | Identificador único |
| pc | TEXT | Hostname del equipo |
| ip | TEXT | IP del equipo |
| user | TEXT | Usuario del SO (cuenta principal) |
| url | TEXT | URL visitada |
| title | TEXT | Título/dominio |
| visited_at | TEXT | Timestamp de la visita |
| received_at | TEXT | Timestamp de recepción en el servidor |

### Tabla `heartbeats`

| Campo | Tipo | Descripción |
|---|---|---|
| pc | TEXT PK | Hostname del equipo |
| ip | TEXT | IP actual |
| user | TEXT | Usuario activo actual |
| last_seen | TEXT | Último heartbeat recibido |

**Un PC se considera online** si `last_seen` es de hace menos de 40 segundos (el agente envía cada 5 s, margen amplio para absorber picos de carga).

---

## 7. Seguridad y privacidad

### Consideraciones legales

- Esta herramienta solo debe instalarse en equipos **propiedad del centro educativo**.
- No está diseñada para monitorizar dispositivos personales.
- El uso en equipos propios del centro con fines educativos está dentro del marco legal habitual de gestión de infraestructura TI escolar.

### Qué registra

- Dominios visitados (no el contenido, que va cifrado por HTTPS)
- Hostname, IP y usuario del equipo
- Timestamps de cada visita

### Qué NO registra

- Contenido de páginas web
- Credenciales o contraseñas
- Capturas de pantalla
- Pulsaciones de teclado

### Autenticación del dashboard

El dashboard requiere contraseña para acceder. Por defecto es `exammonitor`. Se puede cambiar creando el fichero `server/.passwd` con la nueva contraseña.

Los endpoints `/api/report`, `/api/version` y `/api/agent` no requieren autenticación para que los agentes puedan operar sin sesión.

### Auto-actualización del agente

El agente comprueba `GET /api/version` al arrancar y cada 10 minutos. Si la versión del servidor es distinta a `AGENT_VERSION`, descarga `GET /api/agent`, valida la sintaxis con `compile()` y se reemplaza con `os.execv()` (mismo PID, systemd no detecta el reinicio). Si la descarga falla o el código tiene errores, el agente sigue con la versión anterior.

### Visibilidad para el alumno

El agente corre como servicio `root` (`network-sync`) sin interfaz gráfica. El nombre del servicio y los ficheros de configuración usan nombres genéricos de infraestructura de red:

| Artefacto | Nombre visible |
|---|---|
| Servicio systemd | `network-sync` |
| Descripción | `Network Synchronization Service` |
| Config dnsmasq | `/etc/dnsmasq.d/dns-cache.conf` |
| Política Chrome | `/etc/opt/chrome/policies/managed/network-policy.json` |

---

## 8. Limitaciones técnicas

### HTTPS y cifrado

El tráfico HTTPS está cifrado. El sistema solo puede ver el **dominio** al que se conecta el equipo, no el contenido (búsquedas, mensajes, respuestas).

### DNS sobre HTTPS (DoH)

Los navegadores modernos usan DoH por defecto, resolviendo DNS directamente sin pasar por el sistema operativo. El script `setup_linux.sh` desactiva DoH mediante políticas del sistema con dos claves:
- `DnsOverHttpsMode: "off"` — desactiva DoH
- `BuiltInDnsClientEnabled: false` — fuerza al navegador a usar el DNS del sistema

En Windows la desactivación es menos fiable según la versión del navegador. Por eso Windows se considera **en desarrollo**.

### Retraso en historial del navegador

Chrome y Firefox escriben al historial SQLite de forma asíncrona, con un retraso de 1-5 minutos. La monitorización DNS es en tiempo real; el historial del navegador actúa como respaldo y confirmación.

### Cobertura por SO

| Funcionalidad | Linux | Windows |
|---|---|---|
| DNS tiempo real | ✓ dnsmasq | Limitado (DoH) |
| Historial navegador | ✓ | ✓ (con retraso) |
| Política DoH fiable | ✓ | Parcial |
| Soporte multi-usuario | ✓ Todos los usuarios | ✗ Solo usuario activo |
| Estado general | **Estable** | **En desarrollo** |

### Móviles y tablets

No cubiertos. Solución: retirar dispositivos al inicio del examen.

---

## 9. Resolución de problemas

### El PC no aparece en el dashboard

```bash
# Verificar que el agente corre
sudo systemctl status network-sync

# Ver logs del agente
sudo journalctl -u network-sync -f

# Comprobar conectividad con el servidor
curl http://IP_PROFESOR:5000/api/data
```

### El log DNS no captura dominios

```bash
# Verificar que dnsmasq corre
sudo systemctl status dnsmasq

# Verificar que el DNS apunta a localhost
cat /etc/resolv.conf   # debe decir: nameserver 127.0.0.1

# Verificar permisos del log
ls -la /var/log/exam-dns.log   # debe ser 644

# Forzar permisos
sudo chmod 644 /var/log/exam-dns.log
```

### DNS roto (sin internet)

```bash
# Reconfigurar dnsmasq con upstream
sudo sh -c 'echo no-resolv > /etc/dnsmasq.d/dns-cache.conf'
sudo sh -c 'echo server=8.8.8.8 >> /etc/dnsmasq.d/dns-cache.conf'
sudo sh -c 'echo server=8.8.4.4 >> /etc/dnsmasq.d/dns-cache.conf'
sudo sh -c 'echo log-queries >> /etc/dnsmasq.d/dns-cache.conf'
sudo sh -c 'echo log-facility=/var/log/exam-dns.log >> /etc/dnsmasq.d/dns-cache.conf'
sudo systemctl restart dnsmasq
```

### Puerto 5000 ocupado

```bash
lsof -i :5000
kill -9 PID
```

### El agente falla al guardar estado (PermissionError)

```bash
rm -f /tmp/.exam_last_seen.json
sudo systemctl restart network-sync
```

### Un PC aparece offline pero está encendido

El agente puede haberse caído. El servicio tiene `Restart=always` con un retraso de 10 s.

```bash
sudo systemctl status network-sync
sudo journalctl -u network-sync --since "5 minutes ago"
```

### Chrome sigue usando DoH (no aparecen dominios en DNS)

Verificar que la política se ha aplicado correctamente:

```bash
# Comprobar que existe el archivo de política
cat /etc/opt/chrome/policies/managed/network-policy.json

# En Chrome, abrir chrome://policy y buscar DnsOverHttpsMode
```

Si Chrome se instaló después del `setup_linux.sh`, volver a ejecutarlo:

```bash
sudo bash /opt/exammonitor/agent/setup_linux.sh
```
