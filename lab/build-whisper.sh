#!/bin/sh
# Run in the disposable Debian amd64 build VM. No model or microphone access.
set -eu
test "$(uname -s):$(uname -m)" = Linux:x86_64
archive=${1:?Usage: build-whisper.sh SOURCE_ARCHIVE OUTPUT_DIRECTORY}
output=${2:?Output directory required}
printf '%s  %s\n' 2b352da87690f96d7e8bc025350b3e7b170a2ac1891922d38ba09cacd56449b5 "$archive" | sha256sum -c -
mkdir -p "$output/source" "$output/bundle/bin" "$output/bundle/share"
tar -xzf "$archive" --strip-components=1 -C "$output/source"
# SSE4.2 is the minimum in the ANOS specification. Do not inherit the build VM's
# newer CPU instructions (the Acer has no AVX2, FMA, or F16C).
cmake -S "$output/source" -B "$output/build" \
    -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DWHISPER_BUILD_IS_DEV=OFF -DWHISPER_BUILD_TESTS=OFF \
    -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_BUILD_SERVER=ON \
    -DWHISPER_CURL=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF \
    -DGGML_SSE42=ON -DGGML_AVX=OFF -DGGML_AVX2=OFF \
    -DGGML_AVX512=OFF -DGGML_FMA=OFF -DGGML_F16C=OFF -DGGML_BMI2=OFF
cmake --build "$output/build" --target whisper-server whisper-cli -j 4
install -m 755 "$output/build/bin/whisper-server" "$output/build/bin/whisper-cli" "$output/bundle/bin/"
install -m 755 /usr/bin/arecord /usr/bin/amixer "$output/bundle/bin/"
install -m 644 "$output/source/LICENSE" "$output/bundle/share/whisper-LICENSE"
cp /usr/share/doc/alsa-utils/copyright "$output/bundle/share/alsa-utils-copyright"
ldd "$output/bundle/bin/whisper-server" "$output/bundle/bin/arecord" "$output/bundle/bin/amixer"
sha256sum "$output/bundle/bin/"* > "$output/bundle/share/binary-sha256.txt"
tar -czf "$output/voice-runtime.tar.gz" -C "$output/bundle" .
echo ANOS_VOICE_BUILD_OK
