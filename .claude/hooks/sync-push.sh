#!/usr/bin/env bash
# Al terminar cada respuesta de Claude Code: guardar y subir los cambios a GitHub.
# Nunca falla ni bloquea: si no hay cambios no hace nada; si no hay conexión
# o hay conflicto, deja el commit en local y avisa.

cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
export GIT_TERMINAL_PROMPT=0

avisar() {
  printf '{"systemMessage":"%s"}\n' "$1"
  exit 0
}

# A medias de un rebase o merge: no tocar nada.
if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ] || [ -f .git/MERGE_HEAD ]; then
  avisar "Sync: hay un conflicto sin resolver. No se ha subido nada."
fi

# 1. Guardar los cambios en un commit, si los hay.
if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
  equipo="${COMPUTERNAME:-$(hostname 2>/dev/null)}"
  git add -A >/dev/null 2>&1
  git commit --quiet -m "Sync automático desde ${equipo:-equipo} ($(date '+%Y-%m-%d %H:%M'))" >/dev/null 2>&1
fi

# 2. Subirlo, si hay remoto y commits pendientes.
git rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1 || exit 0
git fetch --quiet >/dev/null 2>&1 || avisar "Sync: sin conexión con GitHub. Los cambios están guardados aquí y se subirán la próxima vez."
pendientes=$(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo 0)
[ "$pendientes" = "0" ] && exit 0

if ! git pull --rebase --autostash --quiet >/dev/null 2>&1; then
  git rebase --abort >/dev/null 2>&1
  avisar "Sync: conflicto con GitHub (alguien cambió lo mismo en el otro ordenador). Tus cambios están guardados aquí pero NO se han subido. Pide a Claude que resuelva el conflicto."
fi

git push --quiet >/dev/null 2>&1 || avisar "Sync: no se pudo subir a GitHub. Los cambios están guardados aquí y se subirán la próxima vez."

exit 0
