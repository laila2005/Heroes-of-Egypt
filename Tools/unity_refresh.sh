#!/bin/sh
# recompile in the open Unity editor through the CaptureBridge and wait until the game or editor scripts are rebuilt
# (a change that keeps the runtime's public API the same rebuilds only Assembly-CSharp.dll, so watch both)
R="G:/GTA Egypt/Captures/request.json"; S="G:/GTA Egypt/HeroesOfEgypt/Library/ScriptAssemblies"
[ -f "$R" ] && { echo "bridge busy"; exit 1; }
stamp() { stat -c %Y "$S/Assembly-CSharp.dll" "$S/Assembly-CSharp-Editor.dll" | tr '\n' ' '; }
b=$(stamp); echo "{\"id\":\"refresh$(date +%H%M%S)\",\"refresh\":true}" > "$R"
for i in $(seq 1 120); do sleep 3; n=$(stamp); [ "$n" != "$b" ] && { sleep 6; echo "recompiled after $((i*3))s"; exit 0; }; done
echo "NOT recompiled (compile error?)"; exit 2
