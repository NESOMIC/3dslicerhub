"""User-facing texts per diagnosis code, Spanish and English.

Plain, factual sentences. Straight quotes only. Placeholders use str.format names that the
classifier passes (missing ones render as an empty string).
"""
from __future__ import annotations

import string

MESSAGES = {
    "reachable": {
        "es": ("Reconectando",
               "Tu sesión sigue en marcha. Se ha perdido la conexión con la plataforma por un momento; "
               "se recupera sola."),
        "en": ("Reconnecting",
               "Your session is still running. The connection to the platform dropped for a moment; "
               "it will recover on its own."),
    },
    "hub_unreachable": {
        "es": ("La plataforma se está reiniciando",
               "La plataforma no responde ahora mismo, normalmente por un reinicio. Tu sesión y tus "
               "ficheros no se pierden. Se reintenta automáticamente."),
        "en": ("The platform is restarting",
               "The platform is not responding right now, usually because of a restart. Your session "
               "and your files are kept. Retrying automatically."),
    },
    "starting": {
        "es": ("Iniciando la sesión", "Tu sesión se está iniciando. Espera unos segundos."),
        "en": ("Starting the session", "Your session is starting. Please wait a few seconds."),
    },
    "stopping": {
        "es": ("Sesión detenida", "Tu sesión se está deteniendo. Cuando termine, puedes iniciarla de nuevo."),
        "en": ("Session stopped", "Your session is stopping. Once it has stopped you can start it again."),
    },
    "stopped": {
        "es": ("Sesión detenida",
               "Tu sesión ya no está en marcha: se detuvo por inactividad o desde el panel de control. "
               "Los ficheros de tu carpeta se conservan. Puedes iniciarla de nuevo."),
        "en": ("Session stopped",
               "Your session is no longer running: it was stopped for inactivity or from the control "
               "panel. The files in your folder are kept. You can start it again."),
    },
    "oom_limit": {
        "es": ("Memoria agotada",
               "Tu sesión ha usado más memoria de la permitida ({limit}) y se ha detenido. Las variables "
               "en memoria se han perdido; los ficheros guardados se conservan. Si vuelve a pasar, "
               "procesa los datos por partes o pide más memoria."),
        "en": ("Out of memory",
               "Your session used more memory than allowed ({limit}) and was stopped. Variables in "
               "memory are lost; saved files are kept. If it happens again, process the data in "
               "smaller parts or ask for more memory."),
    },
    "oom_node": {
        "es": ("La máquina se quedó sin memoria",
               "La máquina donde corre tu sesión se quedó sin memoria y el sistema detuvo procesos, "
               "entre ellos el tuyo. Las variables en memoria se han perdido; los ficheros guardados "
               "se conservan. Si estabas cargando datos grandes, es probable que sea la causa: "
               "procésalos por partes."),
        "en": ("The machine ran out of memory",
               "The machine running your session ran out of memory and the system stopped processes, "
               "yours among them. Variables in memory are lost; saved files are kept. If you were "
               "loading large data, that is the likely cause: process it in smaller parts."),
    },
    "evicted": {
        "es": ("Sesión desalojada",
               "La máquina donde corría tu sesión se quedó sin recursos y la detuvo. Los ficheros de "
               "tu carpeta se conservan. Puedes iniciarla de nuevo."),
        "en": ("Session evicted",
               "The machine running your session ran short of resources and stopped it. The files in "
               "your folder are kept. You can start it again."),
    },
    "node_not_ready": {
        "es": ("La máquina no responde",
               "La máquina donde corre tu sesión no responde. Si se recupera, la sesión vuelve sola; "
               "si no, se podrá iniciar en otra."),
        "en": ("The machine is not responding",
               "The machine running your session is not responding. If it recovers, the session comes "
               "back on its own; otherwise it can be started on another one."),
    },
    "node_recovered": {
        "es": ("Recuperando la sesión",
               "La máquina donde corre tu sesión dejó de responder hace un momento y ya se ha "
               "recuperado. Reconectando."),
        "en": ("Recovering the session",
               "The machine running your session stopped responding a moment ago and has recovered. "
               "Reconnecting."),
    },
    "node_pressure": {
        "es": ("La máquina va justa de recursos",
               "La máquina donde corre tu sesión está escasa de recursos ({pressure}). La conexión "
               "puede ir lenta o cortarse."),
        "en": ("The machine is short of resources",
               "The machine running your session is short of resources ({pressure}). The connection "
               "may be slow or drop."),
    },
    "node_lost": {
        "es": ("La máquina falló",
               "La máquina donde corría tu sesión falló o se retiró. Los ficheros de tu carpeta se "
               "conservan. Puedes iniciar la sesión de nuevo."),
        "en": ("The machine failed",
               "The machine running your session failed or was removed. The files in your folder are "
               "kept. You can start the session again."),
    },
    "crashing": {
        "es": ("La sesión no arranca",
               "Tu sesión se está reiniciando tras un fallo ({reason}). Si no se recupera en un par de "
               "minutos, avisa al equipo de la plataforma."),
        "en": ("The session does not start",
               "Your session is restarting after a failure ({reason}). If it does not recover within a "
               "couple of minutes, tell the platform team."),
    },
    "scaling_up": {
        "es": ("Añadiendo capacidad",
               "No hay hueco libre ahora mismo y se está añadiendo una máquina. Suele tardar entre 2 y "
               "4 minutos."),
        "en": ("Adding capacity",
               "There is no free room right now and a machine is being added. This usually takes 2 to "
               "4 minutes."),
    },
    "cluster_full": {
        "es": ("Capacidad máxima alcanzada",
               "La plataforma está al máximo de máquinas. Tu sesión arrancará en cuanto se libere "
               "hueco."),
        "en": ("Maximum capacity reached",
               "The platform is at its maximum number of machines. Your session will start as soon as "
               "room frees up."),
    },
    "no_capacity": {
        "es": ("Sin hueco libre",
               "No hay recursos libres para tu sesión ahora mismo. Arrancará en cuanto se libere hueco."),
        "en": ("No free room",
               "There are no free resources for your session right now. It will start as soon as room "
               "frees up."),
    },
    "no_gpu": {
        "es": ("Sin GPU disponible",
               "No hay ninguna máquina con GPU libre ahora mismo. La sesión arrancará cuando haya una."),
        "en": ("No GPU available",
               "No machine with a free GPU right now. The session will start when one is available."),
    },
    "unschedulable": {
        "es": ("Sesión en espera",
               "Tu sesión no puede colocarse en ninguna máquina todavía. Se reintenta automáticamente."),
        "en": ("Session waiting",
               "Your session cannot be placed on any machine yet. Retrying automatically."),
    },
    "image_pulling": {
        "es": ("Preparando el entorno",
               "Se está descargando el entorno de trabajo en la máquina (solo la primera vez en cada "
               "máquina). Puede tardar unos minutos."),
        "en": ("Preparing the environment",
               "The work environment is being downloaded to the machine (only the first time on each "
               "machine). It may take a few minutes."),
    },
    "image_error": {
        "es": ("Entorno no disponible",
               "No se puede descargar el entorno de trabajo. Avisa al equipo de la plataforma."),
        "en": ("Environment not available",
               "The work environment cannot be downloaded. Tell the platform team."),
    },
}


class _Blank(dict):
    def __missing__(self, key):
        return ""


def render(code: str, params: dict) -> tuple:
    """-> ({"es": title, "en": title}, {"es": message, "en": message})"""
    texts = MESSAGES.get(code) or MESSAGES["unschedulable"]
    p = _Blank({k: ("" if v is None else v) for k, v in params.items()})
    fmt = string.Formatter()
    titles, bodies = {}, {}
    for lang, (title, body) in texts.items():
        titles[lang] = fmt.vformat(title, (), p)
        bodies[lang] = fmt.vformat(body, (), p).replace(" ()", "")
    return titles, bodies
