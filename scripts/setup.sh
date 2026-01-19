#!/bin/bash
#
# PDF-to-Obsidian Environment Setup Script
# 
# This script sets up the complete WSL2/Ubuntu environment for the
# PDF-to-Obsidian agentic converter application.
#
# Usage: ./scripts/setup.sh
#
# Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
#

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Print banner
echo -e "${CYAN}"
echo "╔═══════════════════════════════════════════════════════════════════╗"
echo "║           PDF-to-Obsidian Environment Setup                       ║"
echo "║                  WSL2/Ubuntu Pro Edition                          ║"
echo "╚═══════════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

echo -e "${CYAN}[1/6]${NC} Checking prerequisites..."

# Check if running in WSL
if grep -qi microsoft /proc/version 2>/dev/null || grep -qi wsl /proc/version 2>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Running in WSL2 environment"
else
    echo -e "  ${YELLOW}⚠${NC} Not running in WSL2 (Windows path conversion may not work)"
fi

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d'.' -f1)
PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d'.' -f2)

if [ "$PYTHON_MAJOR" -ge 3 ] && [ "$PYTHON_MINOR" -ge 11 ]; then
    echo -e "  ${GREEN}✓${NC} Python $PYTHON_VERSION"
else
    echo -e "  ${RED}✗${NC} Python $PYTHON_VERSION (requires 3.11+)"
    echo -e "  ${YELLOW}Installing Python 3.11...${NC}"
    sudo apt update
    sudo apt install -y python3.11 python3.11-venv python3.11-dev
fi

echo -e "${CYAN}[2/6]${NC} Installing system dependencies..."

# Update package list
sudo apt update

# Install required system packages
sudo apt install -y \
    build-essential \
    libffi-dev \
    libssl-dev \
    libjpeg-dev \
    zlib1g-dev \
    libpng-dev \
    poppler-utils \
    tesseract-ocr \
    tesseract-ocr-eng

echo -e "  ${GREEN}✓${NC} System dependencies installed"

echo -e "${CYAN}[3/6]${NC} Creating Python virtual environment..."

cd "$PROJECT_DIR"

# Remove existing venv if it exists
if [ -d ".venv" ]; then
    echo -e "  ${YELLOW}→${NC} Removing existing virtual environment..."
    rm -rf .venv
fi

# Create new virtual environment
python3.11 -m venv .venv || python3 -m venv .venv

echo -e "  ${GREEN}✓${NC} Virtual environment created"

echo -e "${CYAN}[4/6]${NC} Installing Python dependencies..."

# Activate virtual environment
source .venv/bin/activate

# Upgrade pip
pip install --upgrade pip wheel setuptools

# Install the package
pip install -e .

echo -e "  ${GREEN}✓${NC} Python dependencies installed"

echo -e "${CYAN}[5/6]${NC} Verifying installation..."

# Run the check command
if python -c "import fitz; print(f'PyMuPDF {fitz.version[0]}')" 2>/dev/null; then
    echo -e "  ${GREEN}✓${NC} PyMuPDF installed"
else
    echo -e "  ${RED}✗${NC} PyMuPDF installation failed"
fi

if python -c "from PIL import Image; print(f'Pillow {Image.__version__}')" 2>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Pillow installed"
else
    echo -e "  ${RED}✗${NC} Pillow installation failed"
fi

if python -c "import pdfplumber; print(f'pdfplumber {pdfplumber.__version__}')" 2>/dev/null; then
    echo -e "  ${GREEN}✓${NC} pdfplumber installed"
else
    echo -e "  ${RED}✗${NC} pdfplumber installation failed"
fi

echo -e "${CYAN}[6/6]${NC} Creating activation script..."

# Create convenient activation script
cat > "$PROJECT_DIR/activate.sh" << 'EOF'
#!/bin/bash
# Activate PDF-to-Obsidian environment
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/.venv/bin/activate"
echo "PDF-to-Obsidian environment activated"
echo "Run 'pdf2obsidian' to start the converter"
EOF

chmod +x "$PROJECT_DIR/activate.sh"

echo -e "  ${GREEN}✓${NC} Activation script created"

# Print completion message
echo ""
echo -e "${GREEN}════════════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}                    Setup Complete!                                  ${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════════════════════${NC}"
echo ""
echo -e "To use the PDF-to-Obsidian converter:"
echo ""
echo -e "  ${CYAN}1.${NC} Activate the environment:"
echo -e "     ${YELLOW}source ~/pdf-to-obsidian/activate.sh${NC}"
echo ""
echo -e "  ${CYAN}2.${NC} Run the converter:"
echo -e "     ${YELLOW}pdf2obsidian${NC}"
echo ""
echo -e "  ${CYAN}3.${NC} Follow the prompts to specify your folders"
echo ""
echo -e "For help: ${YELLOW}pdf2obsidian --help${NC}"
echo ""
