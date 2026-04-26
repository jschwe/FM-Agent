#!/usr/bin/env bash
# install-skill.sh — install the fm-agent Claude Code skill into the user's
# Claude config directory. Idempotent; prompts before overwriting an existing
# install.
#
# Usage:
#   ./install-skill.sh [--force] [--target <path>]
#
# Options:
#   --force         Overwrite an existing install without prompting.
#   --target PATH   Install to PATH/fm-agent instead of the default
#                   $HOME/.claude/skills/fm-agent (or $CLAUDE_HOME/skills/fm-agent
#                   if CLAUDE_HOME is set).
#
# Exit codes:
#   0  success (or user declined to overwrite)
#   1  setup error (missing source dir, write failure, etc.)
#   2  preflight failed (missing required external tools — install ran anyway,
#      but the skill won't work until those tools are installed)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE_DIR="${SCRIPT_DIR}/skill"

if [ ! -d "${SOURCE_DIR}" ]; then
    echo "[install-skill] ERROR: skill/ directory not found at ${SOURCE_DIR}." >&2
    echo "  Run this script from the root of the FM-Agent repository." >&2
    exit 1
fi

# Defaults
FORCE=0
DEFAULT_BASE="${CLAUDE_HOME:-$HOME/.claude}/skills"
TARGET_BASE=""

while [ $# -gt 0 ]; do
    case "$1" in
        --force)
            FORCE=1
            shift
            ;;
        --target)
            if [ -z "${2:-}" ]; then
                echo "[install-skill] ERROR: --target requires a path argument." >&2
                exit 1
            fi
            TARGET_BASE="$2"
            shift 2
            ;;
        -h|--help)
            sed -n '2,20p' "$0" | sed 's/^# \?//'
            exit 0
            ;;
        *)
            echo "[install-skill] ERROR: unknown argument: $1" >&2
            exit 1
            ;;
    esac
done

TARGET_BASE="${TARGET_BASE:-$DEFAULT_BASE}"
TARGET_DIR="${TARGET_BASE}/fm-agent"

echo "[install-skill] Source: ${SOURCE_DIR}"
echo "[install-skill] Target: ${TARGET_DIR}"

if [ -e "${TARGET_DIR}" ]; then
    if [ "${FORCE}" -eq 1 ]; then
        echo "[install-skill] Existing install found; --force given, replacing."
    else
        echo
        echo "[install-skill] An install already exists at ${TARGET_DIR}."
        printf "  Replace? [y/N] "
        read -r answer
        case "${answer}" in
            [yY]|[yY][eE][sS])
                ;;
            *)
                echo "[install-skill] Aborted; existing install untouched."
                exit 0
                ;;
        esac
    fi
fi

mkdir -p "${TARGET_BASE}"

# Copy. Use cp -a to preserve mode/timestamps; then strip __pycache__ that may
# have been created by ad-hoc invocations.
cp -a "${SOURCE_DIR}" "${TARGET_DIR}"
find "${TARGET_DIR}" -type d -name '__pycache__' -prune -exec rm -rf {} +

# Ensure CLI tools that are exec'd directly have +x.
for f in "${TARGET_DIR}"/tools/*.py; do
    chmod +x "${f}"
done

echo "[install-skill] Installed."
echo

# Run preflight to surface missing dependencies. Don't abort — install
# succeeds even if some optional tools are missing, but signal exit 2 so
# caller scripts can react.
echo "[install-skill] Running preflight..."
PREFLIGHT_RC=0
python3 "${TARGET_DIR}/tools/preflight.py" || PREFLIGHT_RC=$?

if [ "${PREFLIGHT_RC}" -ne 0 ]; then
    echo
    echo "[install-skill] WARNING: preflight reported missing dependencies (above)."
    echo "  The skill is installed but won't work end-to-end until they're installed."
    exit 2
fi

echo
echo "[install-skill] Done. Invoke the skill from a Claude Code session as:"
echo "    /fm-agent <path-to-project>"
