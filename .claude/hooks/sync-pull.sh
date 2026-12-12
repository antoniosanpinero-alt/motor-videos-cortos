#!/usr/bin/env bash
# Al empezar una sesión de Claude Code: traer lo último de GitHub.
# Nunca falla: si no hay conexión o hay conflicto, avisa y sigue.

cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
export GIT_TERMINAL_PROMPT=0

avisar() {
  # $1 = mensaje para la persona, $2 = contexto para Claude
  printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$1" "$2"
  exit 0
}

if ! git rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1; then
  exit 0  # rama sin remoto: nada que sincronizar
fi

if ! salida=$(git pull --rebase --autostash --quiet 2>&1); then
  if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then
    git rebase --abort >/dev/null 2>&1
    avisar "Sync: hay un conflicto con GitHub. No se ha traído nada; tus archivos siguen como estaban." \
           "La sincronización automática (git pull --rebase) encontró un conflicto y se deshizo. Avisa a la persona y ofrece resolverlo antes de trabajar."
  fi
  avisar "Sync: no se pudo conectar con GitHub. Trabajas con la copia local; se sincronizará más tarde." \
         "git pull falló (probablemente sin conexión). Trabaja con la copia local."
fi

exit 0
