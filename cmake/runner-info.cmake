# Bind the toolchain description to this exact executable at link time.
file(READ "${BUILD_INFO}" metadata)
file(SHA256 "${RUNNER}" digest)
string(JSON metadata SET "${metadata}" runner_sha256 "\"${digest}\"")
string(JSON metadata SET "${metadata}" configuration "\"${CONFIG}\"")
file(WRITE "${RUNNER}.build-info.json" "${metadata}\n")
