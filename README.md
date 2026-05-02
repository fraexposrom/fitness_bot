# Bot de Fitness Personal para Telegram

Bot que conoce tu rutina de gimnasio y plan nutricional, impulsado por Claude (Anthropic).

## Archivos del proyecto
- `bot.py` — código del bot
- `requirements.txt` — dependencias
- `railway.toml` — configuración de despliegue

## Guía de instalación (paso a paso)

### PASO 1 — Crear el bot en Telegram (5 min)
1. Abre Telegram y busca **@BotFather**
2. Escríbele `/newbot`
3. Elige un nombre (ej: "Mi Bot Fitness")
4. Elige un username que termine en `bot` (ej: `mifitness_bot`)
5. BotFather te dará un **token** tipo: `7123456789:AAFxxxxxxxxxxxxxxxxxxxxxxx`
6. Guárdalo, lo necesitarás en el Paso 3

### PASO 2 — Obtener API key de Anthropic (2 min)
1. Ve a https://console.anthropic.com
2. Regístrate o inicia sesión
3. Ve a **API Keys** → **Create Key**
4. Copia la key (empieza por `sk-ant-...`)
5. Guárdala también

### PASO 3 — Subir el bot a Railway (10 min)
1. Ve a https://github.com y crea una cuenta gratuita si no tienes
2. Crea un repositorio nuevo llamado `fitness-bot`
3. Sube los 3 archivos: `bot.py`, `requirements.txt`, `railway.toml`
4. Ve a https://railway.app y regístrate con tu cuenta de GitHub
5. Pulsa **New Project** → **Deploy from GitHub repo**
6. Selecciona tu repositorio `fitness-bot`
7. Ve a **Variables** y añade estas dos:
   - `TELEGRAM_TOKEN` = el token del Paso 1
   - `ANTHROPIC_API_KEY` = la key del Paso 2
8. Railway desplegará el bot automáticamente

### PASO 4 — ¡Probarlo!
1. Busca tu bot en Telegram por el username que elegiste
2. Escríbele `/start`
3. Verás el menú con botones

## Comandos disponibles
- `/start` — inicia el bot y muestra el menú
- `/reset` — borra el historial de conversación

## Botones del menú
- **Ideas para hoy** — recetas que encajan con tus macros
- **Revisar rutina** — qué toca hoy y consejos de ejecución
- **Mis macros** — resumen de calorías y macros
- **Lista de compra** — lista semanal organizada por secciones
- **Pregunta libre** — cualquier duda de entreno o nutrición
