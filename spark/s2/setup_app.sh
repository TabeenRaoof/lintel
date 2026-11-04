#!/bin/bash
# Spark session 2, part B (RUNBOOK.md): get the app ready to run on the Spark for the Nov 12 demo.
# ONLY WITH THE ORGANIZER'S OK. It puts Python packages and Tesseract (the OCR program) inside
# this folder: no admin rights, nothing installed for the machine, delete the folder to undo.
# Takes a few minutes. Saves what happened to results/setup-app.txt.
set -uo pipefail
cd "$(dirname "$0")"
mkdir -p results
{
  echo "== Python packages (app/.venv)"
  if [ ! -x app/.venv/bin/python ]; then
    python3 -m venv app/.venv 2>/dev/null || {
      echo "(plain venv failed; using the system's pip inside the venv instead)"
      rm -rf app/.venv
      python3 -m venv --without-pip --system-site-packages app/.venv
    }
  fi
  app/.venv/bin/python -m pip install -q --disable-pip-version-check -r app/requirements.txt \
    && echo "packages: OK" || echo "packages: FAILED (copy the lines above to Claude)"

  echo "== Tesseract (Ubuntu's own packages, unpacked into tesseract/ instead of installed)"
  mkdir -p tesseract/debs
  (
    cd tesseract/debs
    for package in tesseract-ocr libtesseract5 liblept5 tesseract-ocr-eng tesseract-ocr-osd \
                   libarchive13t64 libcurl3t64-gnutls libgif7 libopenjp2-7 libwebpmux3; do
      ls "${package}"_*.deb > /dev/null 2>&1 && continue
      # The newest version from Ubuntu's regular archive. On the Spark, apt's first choice for
      # tesseract-ocr and libtesseract5 is Ubuntu Pro's security build (esm.ubuntu.com), which
      # needs credentials only the administrator can read (401 Unauthorized on Nov 4).
      version=$(apt-cache madison "$package" | grep -v esm.ubuntu.com | head -1 \
        | awk -F'|' '{gsub(/ /, "", $2); print $2}')
      apt-get download "$package${version:+=$version}" 2>&1 | tail -1 \
        || echo "could not download $package"
    done
    for deb in *.deb; do dpkg -x "$deb" ..; done
  )
  source ./paths.sh
  if [ -x tesseract/usr/bin/tesseract ]; then
    echo "missing libraries (should be none):"
    ldd tesseract/usr/bin/tesseract | grep "not found" || echo "  none"
    tesseract --version 2>&1 | head -1
    tesseract --list-langs 2>&1 | tail -n +2
  else
    echo "TESSERACT: FAILED, it didn't unpack (copy the lines above to Claude)"
  fi

  echo "== The app's own check"
  cd app && PYTHONPATH=src .venv/bin/python -c "
import pytesseract, pymupdf, cv2
from lintel.app.main import create_app
print('tesseract seen by the app:', pytesseract.get_tesseract_version())
print('app imports: OK')
" || echo "APP CHECK: FAILED (copy the lines above to Claude)"
} 2>&1 | tee results/setup-app.txt
