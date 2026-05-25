#!/bin/bash
# Neon K-0 — Ishga tushirish (NASM/LD SHART EMAS)
set -e
BOLD="\033[1m"; GREEN="\033[92m"; CYAN="\033[96m"; RED="\033[91m"; RESET="\033[0m"
cd "$(dirname "$0")"

echo ""
echo -e "${BOLD}${CYAN}  ╔══════════════════════════════════════╗${RESET}"
echo -e "${BOLD}${CYAN}  ║  Neon K-0 (Kernel Zero) — Runner    ║${RESET}"
echo -e "${BOLD}${CYAN}  ╚══════════════════════════════════════╝${RESET}"
echo ""

PYTHON=$(command -v python3 2>/dev/null || command -v python 2>/dev/null)
[ -z "$PYTHON" ] && echo -e "${RED}✗ Python topilmadi!${RESET}" && exit 1
echo -e "  ${GREEN}✓ $($PYTHON --version)${RESET}"
echo ""

echo -e "${BOLD}[1/3] Testlar...${RESET}"
$PYTHON run_tests.py
$PYTHON test_native.py
echo ""

echo -e "${BOLD}[2/3] hello.nk0 → ELF64 binary (native)...${RESET}"
$PYTHON compiler.py examples/hello.nk0 -o examples/hello --native --no-banner -v
echo ""

echo -e "${BOLD}[3/3] Natija:${RESET}"
echo -e "${CYAN}────────────────────────────────────────${RESET}"
if [ -f examples/hello ] && [ "$(uname -m 2>/dev/null)" = "x86_64" ] && [ "$(uname -s 2>/dev/null)" = "Linux" ]; then
    ./examples/hello
else
    echo -e "  (Linux x86_64: ./examples/hello)"
fi
echo -e "${CYAN}────────────────────────────────────────${RESET}"
echo -e "  ${GREEN}✓ NASM/LD ishlatilmadi — to'liq Python!${RESET}"
echo ""
echo -e "  Ishlatish: ${CYAN}python compiler.py kod.nk0 -o chiqish --native${RESET}"
echo ""
