# ExamMonitor

Herramienta de monitorización de red para aulas de examen. Registra en tiempo real los dominios visitados por cada equipo de la red, detecta automáticamente el uso de inteligencias artificiales y presenta todo en un dashboard web accesible desde el PC del profesor.

---

## Requisitos

### PC del profesor (servidor)
- Linux (cualquier distro) o Windows
- Python 3.8+
- Acceso a la red del aula

### PCs de alumnos (agentes)
- Linux Mint / Ubuntu (recomendado)
- Python 3.8+
- Acceso SSH o físico para la instalación inicial

---

## Arquitectura

```
[PC Alumno 1] ──┐
[PC Alumno 2] ──┤── Red del aula ──► [PC Profesor: servidor + dashboard]
[PC Alumno N] ──┘
```

Cada PC de alumno corre un agente en background que:
1. Captura consultas DNS en tiempo real mediante `dnsmasq`
2. Lee el historial del navegador como respaldo
3. Envía los datos al servidor del profesor cada 15 segundos

---

## Instalación

### 1. Servidor (PC del profesor)

```bash
pip3 install flask
cd server/
python3 server.py
```

El dashboard queda disponible en `http://localhost:5000`

---

### 2. Agentes en Linux (PCs de alumnos)

**Paso 1 — Copiar la carpeta `agent/` al PC del alumno:**

```bash
scp -r agent/ usuario@IP_ALUMNO:/tmp/agent/
```

**Paso 2 — Ejecutar el script de configuración (una sola vez):**

```bash
sudo bash /tmp/agent/setup_linux.sh
```

Esto hace:
- Desactiva DNS sobre HTTPS (DoH) en Chrome, Chromium y Firefox
- Instala y configura `dnsmasq` como DNS local con logging
- Redirige el DNS del sistema por `dnsmasq`

**Paso 3 — Instalar el agente como servicio:**

Edita primero la línea `SERVER_URL` en `agent/agent.py` con la IP del PC del profesor:

```python
SERVER_URL = "http://192.168.X.X:5000"
```

```bash
sudo bash /tmp/agent/install_linux.sh
```

El agente arranca automáticamente al encender el PC.

---

### 3. Agentes en Windows (PCs de alumnos)

**Paso 1 — Instalar Python** desde [python.org](https://python.org) marcando "Add Python to PATH".

**Paso 2 — Copiar la carpeta `agent/`** al PC por USB o red compartida.

**Paso 3 — Ejecutar como Administrador:**

```powershell
.\setup_windows.ps1
```

Esto desactiva DoH en Chrome, Edge y Firefox mediante políticas de registro.

**Paso 4 — Editar `agent.py`** con la IP del profesor e instalar:

```powershell
.\install_windows.bat
```

---

## Uso durante el examen

1. Abre el dashboard en `http://localhost:5000`
2. Pulsa **Borrar todo** para limpiar el historial previo
3. Los PCs aparecen en el panel lateral con punto verde (online) o gris (offline)
4. Las visitas a IAs aparecen marcadas en rojo con la etiqueta **IA**
5. Usa el filtro **Solo alertas IA** para ver únicamente los equipos sospechosos

### Interpretar el dashboard

| Indicador | Significado |
|---|---|
| Punto verde | Agente activo, PC encendido |
| Punto gris | Agente caído o PC apagado |
| Badge rojo **IA** | Visita a herramienta de IA detectada |
| Contador "Alertas IA" | Total de visitas sospechosas en la sesión |

---

## IAs detectadas automáticamente

El sistema detecta cualquier dominio `.ai` y además:

ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, Mistral, HuggingFace, Poe, DeepSeek, Character.ai, Phind, Blackbox, Codeium, Tabnine, You.com, Groq, Cohere, WolframAlpha, Writesonic, Jasper, y cualquier dominio nuevo con TLD `.ai`.

---

## Estructura del proyecto

```
exam-monitor/
├── agent/
│   ├── agent.py              # Agente de monitorización (Linux + Windows)
│   ├── setup_linux.sh        # Configuración inicial Linux
│   ├── setup_windows.ps1     # Configuración inicial Windows
│   ├── install_linux.sh      # Instala agente como servicio systemd
│   └── install_windows.bat   # Instala agente como tarea programada
└── server/
    ├── server.py             # Servidor Flask + API REST
    ├── requirements.txt      # Dependencias Python
    └── templates/
        └── dashboard.html    # Dashboard web
```

---

## Limitaciones conocidas

- **Móviles personales**: no cubiertos. Solución: retirar dispositivos antes del examen.
- **Contenido HTTPS**: solo se registra el dominio, no el contenido de las búsquedas (cifrado de extremo a extremo).
- **Windows + DoH**: Chrome puede resistir la desactivación de DoH en algunas versiones. Linux es más fiable.

---

## Compatibilidad

| Sistema | Agente | Monitorización DNS | Historial navegador |
|---|---|---|---|
| Linux Mint / Ubuntu | ✓ | ✓ dnsmasq | ✓ Chrome/Firefox |
| Windows 10/11 | ✓ | Parcial | ✓ (con retraso) |

---

## Licencia

MIT — libre para uso educativo e institucional.
