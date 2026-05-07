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

---

## 2. Arquitectura

```
┌─────────────────────────────────────────────────────────┐
│                    RED DEL AULA                          │
│                                                         │
│  ┌──────────────┐    heartbeat + URLs    ┌───────────┐  │
│  │  PC Alumno   │ ──────────────────────► │ Servidor  │  │
│  │  (agente)    │        HTTP POST        │ (Flask)   │  │
│  └──────────────┘                        └─────┬─────┘  │
│         │                                      │        │
│  ┌──────▼──────┐                         ┌─────▼─────┐  │
│  │  dnsmasq    │                         │  SQLite   │  │
│  │  (DNS log)  │                         │  monitor  │  │
│  └─────────────┘                         └─────┬─────┘  │
│                                                │        │
│                                          ┌─────▼─────┐  │
│                                          │ Dashboard │  │
│                                          │   Web     │  │
│                                          └───────────┘  │
└─────────────────────────────────────────────────────────┘
```

---

## 3. Componentes

### 3.1 Agente (`agent/agent.py`)

Proceso Python que corre en background en cada PC de alumno.

**Responsabilidades:**
- Leer el log de dnsmasq en tiempo real (Linux)
- Leer el historial de Chrome/Firefox como respaldo
- Enviar datos al servidor cada 15 segundos
- Enviar heartbeat aunque no haya URLs nuevas
- Exponer un servidor HTTP local en puerto 8765 (para extensiones futuras)

**Variables configurables:**
```python
SERVER_URL = "http://IP_PROFESOR:5000"   # IP del servidor
INTERVAL = 15                             # Segundos entre envíos
DNS_LOG_LINUX = Path("/var/log/exam-dns.log")  # Log de dnsmasq
```

**Estado persistente:**
El agente guarda en `/tmp/.exam_last_seen.json` la posición del log DNS y los timestamps del historial del navegador para evitar reenvíos duplicados.

---

### 3.2 Servidor (`server/server.py`)

Aplicación Flask que recibe datos de los agentes y sirve el dashboard.

**Endpoints:**

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/report` | Recibe URLs + heartbeat del agente |
| GET | `/api/data` | Devuelve las últimas 500 visitas |
| GET | `/api/pcs` | Devuelve estado de todos los PCs |
| POST | `/api/clear` | Borra todo el historial |
| GET | `/` | Sirve el dashboard HTML |

---

### 3.3 Dashboard (`server/templates/dashboard.html`)

Interfaz web SPA (Single Page Application) sin dependencias externas.

**Funcionalidades:**
- Panel lateral con estado online/offline de cada PC
- Tabla de visitas con usuario, IP, URL y hora
- Filtro por PC y búsqueda por texto
- Filtro "Solo alertas IA"
- Contador de alertas en tiempo real
- Auto-refresco cada 8 segundos
- Botón para borrar historial (inicio de sesión de examen)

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

Script de configuración inicial para PCs con Linux Mint/Ubuntu.

**Acciones:**
1. Crea política Chrome en `/etc/opt/chrome/policies/managed/exam-monitor.json`
2. Crea política Chromium en `/etc/chromium/policies/managed/`
3. Crea política Firefox en `/usr/lib/firefox/distribution/policies.json`
4. Instala `dnsmasq` con logging en `/var/log/exam-dns.log`
5. Desactiva `systemd-resolved` y redirige DNS por dnsmasq
6. Configura DNS upstream: `8.8.8.8` y `8.8.4.4`

**Política de navegadores (DoH desactivado):**
```json
{
  "DnsOverHttpsMode": "off",
  "BuiltInDnsClientEnabled": false
}
```

---

## 4. Flujo de datos

### 4.1 Captura DNS (Linux)

```
Alumno abre youtube.com
        │
        ▼
Firefox/Chrome consulta DNS
        │
        ▼
dnsmasq (127.0.0.1) resuelve y registra en /var/log/exam-dns.log
        │
        ▼
agente lee nuevas líneas del log (seek a última posición)
        │
        ▼ filtra ruido (CDNs, telemetría, etc.)
        │
        ▼
POST /api/report → servidor → SQLite
```

### 4.2 Formato del log dnsmasq

```
May  7 10:23:01 dnsmasq[1234]: query[A] youtube.com from 127.0.0.1
May  7 10:23:01 dnsmasq[1234]: reply youtube.com is 142.250.184.46
```

El agente extrae el dominio de las líneas `query[A]` y `query[AAAA]`, deduplica por dominio dentro de cada ciclo y filtra dominios de infraestructura.

### 4.3 Filtro de ruido

Se filtran dominios de:
- Microsoft/Windows (telemetría, actualizaciones)
- Google CDN (googleapis, gstatic, googlevideo)
- CDNs de redes sociales (fbcdn.net, ytimg.com, twimg.com)
- Infraestructura de certificados (digicert, ocsp)
- Apple, Amazon AWS, Cloudflare CDN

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
      "visited_at": "2026-05-07T10:23:01.123456"
    }
  ]
}
```

**Response:**
```json
{"ok": true}
```

**Deduplicación:** el servidor comprueba `(pc, url)` antes de insertar. Si ya existe la combinación en la sesión actual, la descarta.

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
| user | TEXT | Usuario del SO |
| url | TEXT | URL visitada |
| title | TEXT | Título/dominio |
| visited_at | TEXT | Timestamp de la visita |
| received_at | TEXT | Timestamp de recepción |

### Tabla `heartbeats`

| Campo | Tipo | Descripción |
|---|---|---|
| pc | TEXT PK | Hostname del equipo |
| ip | TEXT | IP actual |
| user | TEXT | Usuario actual |
| last_seen | TEXT | Último heartbeat recibido |

**Un PC se considera online** si `last_seen` es de hace menos de 40 segundos.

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

---

## 8. Limitaciones técnicas

### HTTPS y cifrado

El tráfico HTTPS está cifrado. El sistema solo puede ver el **dominio** al que se conecta el equipo, no el contenido (búsquedas, mensajes, respuestas).

### DNS sobre HTTPS (DoH)

Los navegadores modernos usan DoH por defecto, resolviendo DNS directamente sin pasar por el sistema operativo. El script `setup_linux.sh` desactiva DoH mediante políticas del sistema. En Windows la desactivación es menos fiable según la versión del navegador.

### Retraso en historial del navegador

Chrome y Firefox escriben al historial SQLite de forma asíncrona, con un retraso de 1-5 minutos. La monitorización DNS es en tiempo real; el historial del navegador actúa como respaldo.

### Cobertura por SO

| Funcionalidad | Linux | Windows |
|---|---|---|
| DNS tiempo real | ✓ dnsmasq | Limitado (DoH) |
| Historial navegador | ✓ | ✓ (con retraso) |
| Política DoH fiable | ✓ | Parcial |

---

## 9. Resolución de problemas

### El PC no aparece en el dashboard

```bash
# Verificar que el agente corre
sudo systemctl status exam-monitor

# Ver logs del agente
sudo journalctl -u exam-monitor -f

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
sudo sh -c 'echo no-resolv > /etc/dnsmasq.d/exam-monitor.conf'
sudo sh -c 'echo server=8.8.8.8 >> /etc/dnsmasq.d/exam-monitor.conf'
sudo sh -c 'echo server=8.8.4.4 >> /etc/dnsmasq.d/exam-monitor.conf'
sudo sh -c 'echo log-queries >> /etc/dnsmasq.d/exam-monitor.conf'
sudo sh -c 'echo log-facility=/var/log/exam-dns.log >> /etc/dnsmasq.d/exam-monitor.conf'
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
sudo systemctl restart exam-monitor
```
