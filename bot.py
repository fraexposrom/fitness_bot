import os
import json
import logging
from datetime import datetime
from pathlib import Path

import pytz
from groq import Groq
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    filters, ContextTypes,
)

logging.basicConfig(level=logging.INFO)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
GROQ_API_KEY   = os.environ["GROQ_API_KEY"]
TIMEZONE       = os.environ.get("TIMEZONE", "Europe/Madrid")
DATA_DIR       = Path(os.environ.get("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

TZ     = pytz.timezone(TIMEZONE)
client = Groq(api_key=GROQ_API_KEY)

GROQ_MODEL   = "llama-3.3-70b-versatile"   # mejor modelo gratuito de Groq
NOTIFY_START = 7
NOTIFY_END   = 22

# ──────────────────────────────────────────────
# RUTINA Y NUTRICIÓN
# ──────────────────────────────────────────────
WEEK_PLAN = {
    0: {
        "title": "Tren superior + cardio",
        "exercises": [
            {"name": "Cinta inclinada (calentamiento)", "sets": "1×10 min", "cardio": True},
            {"name": "Press banca mancuernas",          "sets": "4×12"},
            {"name": "Remo con mancuerna",              "sets": "4×12 c/lado"},
            {"name": "Press militar",                   "sets": "3×10"},
            {"name": "Curl bíceps alterno",             "sets": "3×12"},
            {"name": "Extensión tríceps polea",         "sets": "3×12"},
            {"name": "Elíptica (finisher)",             "sets": "1×10 min", "cardio": True},
        ],
    },
    1: {
        "title": "Tren inferior + HIIT",
        "exercises": [
            {"name": "Sentadilla calentamiento",  "sets": "2×15", "cardio": True},
            {"name": "Sentadilla Smith/barra",    "sets": "4×10"},
            {"name": "Peso muerto rumano",        "sets": "4×10"},
            {"name": "Prensa de pierna",          "sets": "3×15"},
            {"name": "Hip thrust",                "sets": "3×12"},
            {"name": "Gemelos de pie",            "sets": "3×20"},
            {"name": "HIIT cinta 20/40",          "sets": "8 rondas", "cardio": True},
        ],
    },
    2: {"title": "Descanso activo",    "rest": True},
    3: {"title": "Día libre",          "rest": True},
    4: {
        "title": "Cuerpo completo funcional",
        "exercises": [
            {"name": "Remo en máquina (calentamiento)",   "sets": "1×8 min", "cardio": True},
            {"name": "Jalón al pecho / dominadas asist.", "sets": "4×10"},
            {"name": "Sentadilla goblet kettlebell",      "sets": "4×15"},
            {"name": "Fondos en paralelas asistidos",     "sets": "3×12"},
            {"name": "Zancadas caminando",                "sets": "3×12 c/pierna"},
            {"name": "Plancha lateral",                   "sets": "3×30 seg", "cardio": True},
        ],
    },
    5: {
        "title": "Cardio + abdominales",
        "exercises": [
            {"name": "Bicicleta zona 2",             "sets": "1×35 min", "cardio": True},
            {"name": "Crunch polea alta",            "sets": "4×15"},
            {"name": "Elevación de piernas colgado", "sets": "3×12"},
            {"name": "Dead bug",                     "sets": "3×10 c/lado"},
            {"name": "Plancha frontal",              "sets": "3×40 seg", "cardio": True},
        ],
    },
    6: {"title": "Descanso completo", "rest": True},
}

RUTINA_TXT = "\n".join(
    f"{['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'][d]} – {v['title']}" +
    ("" if v.get("rest") else "\n" + "\n".join(
        f"  • {e['name']} {e['sets']}" for e in v["exercises"]))
    for d, v in WEEK_PLAN.items()
)

SYSTEM_PROMPT = f"""Eres un asistente personal de fitness y nutrición con memoria conversacional.
Conoces la rutina y el plan nutricional del usuario y puedes modificarlos si te lo piden.

RUTINA SEMANAL:
{RUTINA_TXT}

PLAN NUTRICIONAL (déficit calórico para quemar grasa):
TDEE: ~2900 kcal | Objetivo: 2400 kcal/día | Déficit: 500 kcal
Macros: Proteína 164g · Carbohidratos 221g · Grasas 67g
Desayuno (~500 kcal): 3 huevos + 2 claras, 1 tostada integral, 1 plátano, café sin azúcar
Almuerzo (~650 kcal): 170g pollo, 200g arroz cocido, 200g brócoli, 1 cda aceite oliva
Merienda (~300 kcal): 250g yogur griego 0%, 1 fruta, 30g avena opcional
Cena (~550 kcal): 160g salmón/merluza, 300g patata/boniato, ensalada, 1 cda aceite
Post-entreno (días gym): 1 scoop whey + 1 fruta

REGLAS:
- Responde siempre en español, de forma breve y práctica (máx. 3-4 párrafos).
- Si piden cambiar un ejercicio o comida, acéptalo, confírmalo y recuérdalo en la conversación.
- Si cambias nutrición, mantén ~2400 kcal totales.
- Si cambias rutina, mantén el equilibrio muscular semanal.
- Tono cercano y motivador."""

# ──────────────────────────────────────────────
# PERSISTENCIA
# ──────────────────────────────────────────────
def user_file(uid): return DATA_DIR / f"{uid}.json"

def load_user(uid):
    f = user_file(uid)
    if f.exists():
        return json.loads(f.read_text())
    return {"history": [], "reminders": {"agua": False, "movimiento": False},
            "water": {}, "workouts": {}, "active_workout": None}

def save_user(uid, data):
    user_file(uid).write_text(json.dumps(data, ensure_ascii=False, indent=2))

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────
def now_tz():    return datetime.now(TZ)
def today_str(): return now_tz().strftime("%Y-%m-%d")
def is_notify_hour(): return NOTIFY_START <= now_tz().hour < NOTIFY_END

WATER_GOAL = 10

# ──────────────────────────────────────────────
# TECLADOS
# ──────────────────────────────────────────────
KEYBOARD = ReplyKeyboardMarkup(
    [
        ["🏋️ Iniciar entreno",  "📈 Mi progreso"],
        ["🍽️ Ideas para hoy",  "💪 Revisar rutina"],
        ["📊 Mis macros",       "🛒 Lista de compra"],
        ["💧 Agua",             "⏰ Recordatorios"],
        ["❓ Pregunta libre"],
    ],
    resize_keyboard=True,
)

def reminders_kb(data):
    r = data["reminders"]
    a = "✅" if r["agua"] else "❌"
    m = "✅" if r["movimiento"] else "❌"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"{a} Agua cada 45 min (7h–22h)",       callback_data="toggle_agua")],
        [InlineKeyboardButton(f"{m} Levantarme cada 50 min (7h–22h)", callback_data="toggle_mov")],
        [InlineKeyboardButton("🔙 Cerrar", callback_data="close")],
    ])

def water_panel(data):
    today = today_str()
    w = data["water"]
    if w.get("date") != today:
        w = {"date": today, "count": 0}
        data["water"] = w
    c   = w["count"]
    bar = "🟦" * min(c, WATER_GOAL) + "⬜" * max(0, WATER_GOAL - c)
    msg = f"💧 *Hidratación hoy*\n{bar}\n{c}/{WATER_GOAL} vasos · {c*250} ml"
    if c >= WATER_GOAL: msg += "\n\n🎉 ¡Meta alcanzada!"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("+ 1 vaso (250 ml)", callback_data="water_add")],
        [InlineKeyboardButton("Reiniciar",          callback_data="water_reset")],
        [InlineKeyboardButton("🔙 Cerrar",          callback_data="close")],
    ])
    return msg, kb

def workout_kb(active):
    ex = active["exercises"][active["current"]]
    rows = []
    if ex.get("cardio"):
        rows.append([InlineKeyboardButton("✅ Completado", callback_data="wo_done_cardio")])
    else:
        rows.append([
            InlineKeyboardButton("✅ Hecho (sin peso)", callback_data="wo_done_nw"),
            InlineKeyboardButton("🏋️ Indicar peso",    callback_data="wo_weight"),
        ])
    rows.append([InlineKeyboardButton("⏭️ Saltar",         callback_data="wo_skip")])
    rows.append([InlineKeyboardButton("🛑 Terminar entreno", callback_data="wo_finish")])
    return InlineKeyboardMarkup(rows)

def progress_ex_kb(data):
    exercises = {ex for s in data["workouts"].values() for ex in s.get("log", {})}
    if not exercises:
        return None, None
    buttons = [[InlineKeyboardButton(e, callback_data=f"prog_{e[:40]}")] for e in sorted(exercises)]
    buttons.append([InlineKeyboardButton("🔙 Cerrar", callback_data="close")])
    return "Elige un ejercicio para ver tu progreso:", InlineKeyboardMarkup(buttons)

# ──────────────────────────────────────────────
# LÓGICA DE ENTRENO
# ──────────────────────────────────────────────
def start_workout(uid, data):
    plan = WEEK_PLAN.get(now_tz().weekday(), {"title": "Descanso", "rest": True})
    if plan.get("rest"):
        return f"Hoy es *{plan['title']}* 😴\nNo hay entreno programado. ¡Descansa!"
    data["active_workout"] = {
        "date": today_str(), "title": plan["title"],
        "exercises": [dict(e) for e in plan["exercises"]],
        "current": 0, "log": {},
    }
    return None

def current_exercise_msg(active):
    ex_list = active["exercises"]
    idx     = active["current"]
    ex      = ex_list[idx]
    done    = idx
    total   = len(ex_list)
    bar     = "🟩" * done + "⬜" * (total - done)
    msg = (f"*{active['title']}* — {idx+1}/{total}\n{bar}\n\n"
           f"*{ex['name']}*\n`{ex['sets']}`")
    prev = active["log"].get(ex["name"])
    if prev and prev[-1].get("weight"):
        msg += f"\n_Último: {prev[-1]['weight']} kg_"
    return msg, workout_kb(active)

def advance_or_finish(uid, data):
    active = data["active_workout"]
    active["current"] += 1
    if active["current"] >= len(active["exercises"]):
        return finish_workout(uid, data)
    return current_exercise_msg(active)

def finish_workout(uid, data):
    active = data["active_workout"]
    date   = active["date"]
    if date not in data["workouts"]:
        data["workouts"][date] = {"title": active["title"], "date": date, "log": {}}
    log = data["workouts"][date]["log"]
    for name, entries in active["log"].items():
        log.setdefault(name, []).extend(entries)
    data["active_workout"] = None
    lines = [f"🏁 *Entreno completado: {active['title']}*\n"]
    for name, entries in active["log"].items():
        for e in entries:
            w = f" — {e['weight']} kg" if e.get("weight") else ""
            lines.append(f"✅ {name} ({e.get('sets','—')}){w}")
    if len(lines) == 1:
        lines.append("Sin registros de peso esta vez.")
    lines.append("\n💪 ¡Buen trabajo! Descansa bien.")
    return "\n".join(lines), None

def progress_for_exercise(data, ex_name):
    rows = []
    for date_str in sorted(data["workouts"]):
        for entry in data["workouts"][date_str].get("log", {}).get(ex_name, []):
            w = f"{entry['weight']} kg" if entry.get("weight") else "sin peso"
            rows.append(f"  {date_str}  ·  {entry.get('sets','—')}  ·  {w}")
    if not rows:
        return f"Sin registros para *{ex_name}* todavía."
    weights = [e.get("weight") for s in data["workouts"].values()
               for e in s.get("log", {}).get(ex_name, []) if e.get("weight")]
    txt = f"📈 *Progreso: {ex_name}*\n\n" + "\n".join(rows)
    if len(weights) >= 2 and weights[-1] > weights[0]:
        txt += f"\n\n🔥 Has subido de {weights[0]} a {weights[-1]} kg. ¡Progresando!"
    return txt

# ──────────────────────────────────────────────
# MENSAJES RECORDATORIOS
# ──────────────────────────────────────────────
WATER_MSGS = [
    "💧 ¡Hora de hidratarse! Un vaso de agua ahora (250 ml).",
    "💧 Recuerda: 2,5 L al día para rendir en el gym. ¡Un vaso ya!",
    "💧 La deshidratación frena el metabolismo. Bebe un vaso ahora.",
    "💧 ¡Agua! Clave para la recuperación muscular 💪",
]
MOVE_MSGS = [
    "🪑 ¡50 min sentado! Levántate 2-3 min:\n• 10 sentadillas\n• Estira cuello y hombros\n• Camina un momento",
    "🚶 Hora de moverte. ¡30 seg de marcha en el sitio activa la circulación!",
    "💺 Micro-pausa:\n• 10 sentadillas · 10 elevaciones de talones · Rotación de tobillos\n⚡ ¡Vuelve con más energía!",
    "🦵 Estira isquiotibiales 30 seg por pierna. Previene el dolor lumbar.",
]
_widx: dict = {}
_midx: dict = {}

# ──────────────────────────────────────────────
# CLAUDE / GROQ
# ──────────────────────────────────────────────
def ask_groq(history: list) -> str:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    resp = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=messages,
        max_tokens=600,
        temperature=0.7,
    )
    return resp.choices[0].message.content

# ──────────────────────────────────────────────
# HANDLERS
# ──────────────────────────────────────────────
_waiting: dict = {}

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    data = load_user(uid)
    data["history"] = []
    save_user(uid, data)
    await update.message.reply_text(
        "¡Hola! Soy tu asistente de fitness personal 💪\n\n"
        "• *🏋️ Iniciar entreno* — guía paso a paso con registro de pesos\n"
        "• *📈 Mi progreso* — historial de pesos por ejercicio\n"
        "• *⏰ Recordatorios* — agua y movimiento (solo 7h–22h)\n"
        "• Pregúntame cambios en rutina o nutrición cuando quieras\n\n"
        "¿Por dónde empezamos?",
        parse_mode="Markdown", reply_markup=KEYBOARD,
    )

async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    data = load_user(uid)
    data["history"] = []
    data["active_workout"] = None
    save_user(uid, data)
    await update.message.reply_text("Conversación reiniciada.", reply_markup=KEYBOARD)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    text = update.message.text.strip()
    data = load_user(uid)

    # ── espera de peso ──
    waiting = _waiting.get(uid)
    if waiting:
        active = data.get("active_workout")
        if active:
            ex_name = waiting["ex_name"]
            ex      = active["exercises"][active["current"]]
            try:
                weight = float(text.replace(",", "."))
            except ValueError:
                await update.message.reply_text("Escribe solo el número de kg (ej: `80` o `22.5`)", parse_mode="Markdown")
                return
            active["log"].setdefault(ex_name, []).append({"sets": ex["sets"], "weight": weight})
            del _waiting[uid]
            msg, kb = advance_or_finish(uid, data)
            save_user(uid, data)
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=kb or KEYBOARD)
        return

    # ── menú ──
    if text == "🏋️ Iniciar entreno":
        result = start_workout(uid, data)
        if result:
            save_user(uid, data)
            await update.message.reply_text(result, parse_mode="Markdown", reply_markup=KEYBOARD)
        else:
            msg, kb = current_exercise_msg(data["active_workout"])
            save_user(uid, data)
            await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=kb)
        return

    if text == "📈 Mi progreso":
        msg, kb = progress_ex_kb(data)
        if kb is None:
            await update.message.reply_text("Aún no tienes registros. ¡Completa tu primera sesión!", reply_markup=KEYBOARD)
        else:
            await update.message.reply_text(msg, reply_markup=kb)
        return

    if text == "⏰ Recordatorios":
        await update.message.reply_text("Activa o desactiva tus recordatorios:", reply_markup=reminders_kb(data))
        return

    if text == "💧 Agua":
        msg, kb = water_panel(data)
        save_user(uid, data)
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=kb)
        return

    if text == "❓ Pregunta libre":
        await update.message.reply_text("Escríbeme tu pregunta 👇", reply_markup=KEYBOARD)
        return

    quick = {
        "🍽️ Ideas para hoy": "Dame ideas creativas para las 4 comidas de hoy que encajen con mis macros. Varía respecto al plan base.",
        "💪 Revisar rutina":  "Dime qué día toca hoy, los ejercicios y un consejo clave de ejecución.",
        "📊 Mis macros":      "Recuérdame mis calorías objetivo, macros y cómo distribuirlos durante el día.",
        "🛒 Lista de compra": "Lista de compra semanal para mi plan nutricional, organizada por secciones del supermercado.",
    }
    user_msg = quick.get(text, text)
    history  = data.get("history", [])
    history.append({"role": "user", "content": user_msg})
    if len(history) > 20:
        history = history[-20:]

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        reply = ask_groq(history)
    except Exception as e:
        if "429" in str(e):
            reply = "He alcanzado el límite de peticiones por minuto. Espera unos segundos e inténtalo de nuevo 🙏"
        else:
            reply = f"Error al conectar con la IA: {e}"

    history.append({"role": "assistant", "content": reply})
    data["history"] = history
    save_user(uid, data)
    await update.message.reply_text(reply, reply_markup=KEYBOARD)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q    = update.callback_query
    await q.answer()
    uid  = q.from_user.id
    data = load_user(uid)
    d    = q.data

    if d in ("toggle_agua", "toggle_mov"):
        key = "agua" if d == "toggle_agua" else "movimiento"
        data["reminders"][key] = not data["reminders"][key]
        on = data["reminders"][key]
        for j in context.job_queue.get_jobs_by_name(f"{key}_{uid}"):
            j.schedule_removal()
        if on:
            context.job_queue.run_repeating(
                water_job if key == "agua" else move_job,
                interval=2700 if key == "agua" else 3000,
                first=2700 if key == "agua" else 3000,
                chat_id=q.message.chat_id, name=f"{key}_{uid}", data=uid,
            )
            note = f"✅ {'Agua' if key=='agua' else 'Movimiento'} activado (7h–22h)."
        else:
            note = f"❌ {'Agua' if key=='agua' else 'Movimiento'} desactivado."
        save_user(uid, data)
        await q.edit_message_text(note + "\n\nActiva o desactiva:", reply_markup=reminders_kb(data))
        return

    if d == "water_add":
        if data["water"].get("date") != today_str():
            data["water"] = {"date": today_str(), "count": 0}
        data["water"]["count"] = min(data["water"]["count"] + 1, WATER_GOAL + 5)
        save_user(uid, data)
        msg, kb = water_panel(data)
        await q.edit_message_text(msg, parse_mode="Markdown", reply_markup=kb)
        return

    if d == "water_reset":
        data["water"] = {"date": today_str(), "count": 0}
        save_user(uid, data)
        msg, kb = water_panel(data)
        await q.edit_message_text(msg, parse_mode="Markdown", reply_markup=kb)
        return

    if d.startswith("prog_"):
        ex_short = d[5:]
        all_names = {n for s in data["workouts"].values() for n in s.get("log", {})}
        ex_name = next((n for n in all_names if n[:40] == ex_short), ex_short)
        txt = progress_for_exercise(data, ex_name)
        await q.edit_message_text(txt, parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Volver", callback_data="prog_back")]]))
        return

    if d == "prog_back":
        msg, kb = progress_ex_kb(data)
        await q.edit_message_text(msg, reply_markup=kb)
        return

    if d == "close":
        await q.delete_message()
        return

    # ── workout ──
    active = data.get("active_workout")
    if not active:
        await q.edit_message_text("No hay entreno activo. Usa 🏋️ Iniciar entreno.")
        return

    ex      = active["exercises"][active["current"]]
    ex_name = ex["name"]

    if d == "wo_done_cardio":
        active["log"].setdefault(ex_name, []).append({"sets": ex["sets"], "note": "completado"})
        msg, kb = advance_or_finish(uid, data)
        save_user(uid, data)
        await q.edit_message_text(msg, parse_mode="Markdown", reply_markup=kb)

    elif d == "wo_done_nw":
        active["log"].setdefault(ex_name, []).append({"sets": ex["sets"]})
        msg, kb = advance_or_finish(uid, data)
        save_user(uid, data)
        await q.edit_message_text(msg, parse_mode="Markdown", reply_markup=kb)

    elif d == "wo_weight":
        _waiting[uid] = {"type": "weight", "ex_name": ex_name}
        save_user(uid, data)
        await q.edit_message_text(
            f"¿Cuántos kg usaste en *{ex_name}*?\nEscribe el número (ej: `80` o `22.5`)",
            parse_mode="Markdown")

    elif d == "wo_skip":
        msg, kb = advance_or_finish(uid, data)
        save_user(uid, data)
        await q.edit_message_text(msg, parse_mode="Markdown", reply_markup=kb)

    elif d == "wo_finish":
        msg, _ = finish_workout(uid, data)
        save_user(uid, data)
        await q.edit_message_text(msg, parse_mode="Markdown")
        await context.bot.send_message(chat_id=q.message.chat_id, text="¿Qué más necesitas?", reply_markup=KEYBOARD)

# ──────────────────────────────────────────────
# JOBS
# ──────────────────────────────────────────────
async def water_job(context: ContextTypes.DEFAULT_TYPE):
    if not is_notify_hour(): return
    uid = context.job.data
    idx = _widx.get(uid, 0); _widx[uid] = idx + 1
    data = load_user(uid)
    _, kb = water_panel(data)
    save_user(uid, data)
    await context.bot.send_message(context.job.chat_id, WATER_MSGS[idx % len(WATER_MSGS)], reply_markup=kb)

async def move_job(context: ContextTypes.DEFAULT_TYPE):
    if not is_notify_hour(): return
    uid = context.job.data
    idx = _midx.get(uid, 0); _midx[uid] = idx + 1
    await context.bot.send_message(context.job.chat_id, MOVE_MSGS[idx % len(MOVE_MSGS)], reply_markup=KEYBOARD)

# ──────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Bot iniciado con Groq (llama-3.3-70b-versatile) ✓")
    app.run_polling()

if __name__ == "__main__":
    main()
