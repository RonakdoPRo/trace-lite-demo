#!/bin/bash
# Build from the project root with an activated Python 3.13 environment.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build/mac/Trace.iconset
for width in 16 32 128 256 512; do
  for density in 1 2; do
    suffix=""
    if [ "$density" = 2 ]; then suffix="@2x"; fi
    px=$((width*density))
    sips -s format png -z "$px" "$px" trace_lite/ui/icon.svg --out "build/mac/Trace.iconset/icon_${width}x${width}${suffix}.png" >/dev/null
  done
done
iconutil -c icns build/mac/Trace.iconset --output build/mac/Trace.icns
python -m PyInstaller --noconfirm --windowed --onedir --noupx \
  --name 'TRACE Lite' --specpath build/mac --paths "$PWD" --workpath build/cache --distpath "$PWD/dist" \
  --icon "$PWD/build/mac/Trace.icns" --osx-bundle-identifier kz.trace.lite \
  --exclude-module streamlit --exclude-module sklearn --exclude-module torch \
  --collect-all plotly --collect-submodules networkx.algorithms.shortest_paths \
  --add-data "$PWD/trace_lite/ui:trace_lite/ui" --add-data "$PWD/data:data" \
  --add-data "$PWD/trace_lite/pilot.npz:trace_lite" --add-data "$PWD/trace_lite/temporal.npz:trace_lite" "$PWD/desktop/trace_mac.py"
codesign --verify --deep --strict "dist/TRACE Lite.app"
ditto -c -k --sequesterRsrc --keepParent "dist/TRACE Lite.app" TRACE-Lite-Mac.zip
