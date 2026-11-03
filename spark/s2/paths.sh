# Where setup_app.sh unpacked Tesseract (sourced by setup_app.sh and run_app.sh).
HERE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HERE_DIR/tesseract/usr/bin:$PATH"
export LD_LIBRARY_PATH="$HERE_DIR/tesseract/usr/lib/aarch64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export TESSDATA_PREFIX="$HERE_DIR/tesseract/usr/share/tesseract-ocr/5/tessdata"
