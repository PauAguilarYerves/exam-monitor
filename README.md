# ExamMonitor

Herramienta de monitorización de red para aulas de examen. Registra en tiempo real los dominios visitados por cada equipo, detecta automáticamente el uso de inteligencias artificiales y lo presenta en un dashboard web centralizado en el PC del profesor.

Monitoriza **todos los usuarios del sistema** — si un alumno cambia de cuenta durante el examen, el agente lo detecta igualmente.

---

## Instalación rápida (one-liner)

**En el PC del profesor:**
```bash
curl -fsSL https://raw.githubusercontent.com/PauAguilarYerves/ExamMonitor/main/install.sh | sudo bash
```
Elige opción **1 (Servidor)**.

**En cada PC de alumno:**
```bash
curl -fsSL https://raw.githubusercontent.com/PauAguilarYerves/ExamMonitor/main/install.sh | sudo bash
```
Elige opción **2 (Agente)** e introduce la IP del PC del profesor.

---

## Actualización del agente

Cuando publicas una nueva versión del agente, los PCs de alumnos se actualizan solos sin tocar ningún equipo manualmente.

**En el PC del profesor:**
```bash
cd /opt/exammonitor && git pull
sudo systemctl restart exammonitor-server
```

**Desde Epoptes — forzar actualización inmediata en todos los PCs:**
```bash
sudo systemctl restart network-sync
```

Al reiniciar, cada agente compara su versión con la del servidor. Si hay una versión más nueva, la descarga, valida que el código es correcto y se reinicia solo. Si la descarga falla, el agente sigue funcionando con la versión anterior.

Los agentes también comprueban actualizaciones **cada 10 minutos** en segundo plano, por lo que en muchos casos ni siquiera hace falta reiniciarlos.

---

## Instalación masiva con Epoptes

Si el aula ya usa **Epoptes**, puedes instalar el agente en todos los PCs a la vez sin tocar ninguno manualmente.

**Desde el PC del profesor — Epoptes → "Execute command":**

```bash
SERVER_IP=192.168.X.X curl -fsSL https://raw.githubusercontent.com/PauAguilarYerves/ExamMonitor/main/install.sh | sudo bash -s -- --agent
```

Sustituye `192.168.X.X` por la IP del PC del profesor (donde corre el servidor).

Epoptes ejecuta el comando en todos los equipos del aula simultáneamente. En 1-2 minutos todos los agentes estarán instalados y aparecerán en el dashboard.

> Si prefieres SSH manual en bucle:
> ```bash
> for ip in 192.168.X.{1..30}; do
>     ssh admin@$ip "SERVER_IP=192.168.X.X curl -fsSL https://raw.githubusercontent.com/PauAguilarYerves/ExamMonitor/main/install.sh | sudo bash -s -- --agent" &
> done
> wait
> ```

---

## Requisitos

### PC del profesor (servidor)
- Linux (cualquier distro)
- Python 3.8+
- Puerto 5000 accesible en la red del aula

### PCs de alumnos (agentes)
- Linux Mint / Ubuntu
- Python 3.8+
- Acceso SSH o físico para la instalación inicial (una sola vez)

---

## Arquitectura

```
[PC Alumno 1] ──┐
[PC Alumno 2] ──┤── Red del aula ──► [PC Profesor: servidor + dashboard]
[PC Alumno N] ──┘
```

Cada agente corre como servicio del sistema (`root`) y:
1. Captura consultas DNS en tiempo real mediante `dnsmasq` (todos los usuarios)
2. Lee el historial de Chrome y Firefox de **todos los usuarios** del sistema
3. Envía los datos al servidor cada **5 segundos**
4. Se **auto-actualiza** al arrancar y cada 10 minutos si el servidor tiene una versión más nueva

---

## Instalación manual

### 1. Servidor (PC del profesor)

```bash
pip3 install flask
cd server/
python3 server.py
```

Dashboard disponible en `http://localhost:5000`

---

### 2. Agentes en Linux (PCs de alumnos)

**Paso 1 — Copiar la carpeta `agent/` al PC del alumno:**

```bash
scp -r agent/ usuario@IP_ALUMNO:/tmp/agent/
```

**Paso 2 — Configuración inicial (una sola vez por PC):**

```bash
sudo bash /tmp/agent/setup_linux.sh
```

Esto:
- Desactiva DoH en Chrome, Chromium y Firefox mediante políticas del sistema
- Instala `dnsmasq` con logging en `/var/log/exam-dns.log`
- Redirige el DNS del sistema por `dnsmasq` (upstream: 8.8.8.8)

**Paso 3 — Editar IP del servidor en `agent.py`:**

```python
SERVER_URL = "http://192.168.X.X:5000"
```

**Paso 4 — Instalar como servicio:**

```bash
sudo bash /tmp/agent/install_linux.sh
```

El agente arranca automáticamente al encender el PC y se reinicia si cae.

---

### 3. Agentes en Windows

> ⚠️ **En desarrollo** — el soporte para Windows está en progreso. La captura DNS vía `ipconfig /displaydns` es parcialmente funcional pero Chrome y Edge pueden ignorar las políticas de DoH según la versión. Se recomienda usar Linux Mint en los PCs de alumnos.

---

## Acceso al dashboard

El dashboard está protegido con contraseña.

- **Contraseña por defecto:** `exammonitor`
- **Cambiar contraseña:** crea el fichero `server/.passwd` con la nueva contraseña (una línea, sin espacios)

```bash
echo "mi_nueva_contraseña" > /opt/exammonitor/server/.passwd
sudo systemctl restart exammonitor-server
```

---

## Uso durante el examen

1. Abre el dashboard en `http://localhost:5000` e introduce la contraseña
2. Pulsa **Borrar todo** para iniciar la sesión limpia
3. Los PCs aparecen en el panel lateral con **punto verde** (online) o **gris** (offline)
4. Las visitas a IAs se marcan en rojo con el badge **IA**
5. Cuando se detecta una IA nueva, aparece una **notificación emergente** en la esquina superior derecha con el nombre del PC y el dominio
6. Usa **Solo alertas IA** para filtrar solo los equipos sospechosos
7. Al terminar el examen, pulsa **Exportar CSV** para guardar el historial completo como evidencia

### Interpretar el dashboard

| Indicador | Significado |
|---|---|
| Punto verde | Agente activo, PC encendido |
| Punto gris | Sin heartbeat — PC apagado o agente caído (sospechoso) |
| Badge rojo **IA** | Dominio de IA detectado |
| Notificación emergente | Nueva IA detectada en tiempo real — muestra PC y dominio |
| Usuario / IP | Cuenta del SO que generó la visita + IP del equipo |
| Contador "Alertas IA" | Total de accesos a IA en la sesión actual |
| Botón **Exportar CSV** | Descarga todo el historial de la sesión como fichero CSV |

---

## IAs detectadas automáticamente

Cualquier dominio con TLD **`.ai`** más:

ChatGPT · Claude · Gemini · Copilot · Grok · Perplexity · Mistral · HuggingFace · Poe · DeepSeek · Character.ai · Phind · Blackbox · Codeium · Tabnine · You.com · Groq · Cohere · WolframAlpha · Writesonic · Jasper · Meta AI · Llama

---

## Estructura del proyecto

```
exam-monitor/
├── install.sh                    # Instalador one-liner
├── agent/
│   ├── agent.py                  # Agente (Linux + Windows parcial)
│   ├── setup_linux.sh            # Configuración DNS + políticas Linux
│   ├── setup_windows.ps1         # Configuración políticas Windows (en desarrollo)
│   ├── install_linux.sh          # Instala servicio systemd
│   └── install_windows.bat       # Instala tarea programada Windows (en desarrollo)
└── server/
    ├── server.py                 # Servidor Flask + API REST
    ├── requirements.txt
    ├── .passwd                   # Contraseña del dashboard (opcional, se crea manualmente)
    └── templates/
        ├── dashboard.html        # Dashboard web
        └── login.html            # Página de acceso
```

---

## Compatibilidad

| Sistema | Estado | DNS tiempo real | Historial navegador | Multi-usuario |
|---|---|---|---|---|
| Linux Mint / Ubuntu | ✅ Estable | ✅ dnsmasq | ✅ Chrome / Firefox | ✅ Todos los usuarios |
| Windows 10/11 | 🚧 En desarrollo | ⚠️ Parcial (DoH) | ⚠️ Con retraso | ❌ Solo usuario activo |

---

## Limitaciones conocidas

- **Móviles y tablets**: no cubiertos por esta herramienta. Solución: retirar dispositivos al inicio del examen.
- **Contenido HTTPS**: se registra el dominio visitado, no el contenido (cifrado extremo a extremo).
- **Windows**: la desactivación de DoH no es fiable en todas las versiones de Chrome/Edge.

---

## Licencia

MIT — libre para uso educativo e institucional.
