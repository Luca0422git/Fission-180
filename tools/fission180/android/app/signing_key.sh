# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (app shell): the APK signing key, kept. Sourced by build_apk.sh.
#
# Every Fission 180 APK is signed with ONE key, made on 2026-12-14 and kept in
# .fission180-cache/android/keys/ (fission180-debug.keystore + fission180-debug.pass; never
# committed). Android installs an APK over the one on the headset only when both carry the same
# key. With another key it refuses the update, and the only way past that is uninstalling
# Fission 180, which deletes the app's own data: settings, recovery copies, AI keys and any
# design kept in the app's folder. So a missing key is never replaced quietly by a new one: the
# build stops and says to restore it from Luca's copy (sent to him on 2026-12-14).
#
#   f180_signing_key KEYSTORE KEYPASS
#       0: both files are there (with F180_NEW_SIGNING_KEY=1 and both missing: a NEW key was just
#       made, on purpose). Otherwise it prints why and returns 3 (nothing is made).
#
# The kept key's certificate, as `apksigner verify --print-certs` (check_apk.sh) and
# `keytool -list -v` print it: F180_SIGNING_CERT_SHA256 below. A restored key with another
# certificate is the wrong file: the build stops too (F180_NEW_SIGNING_KEY=1 accepts it).

F180_SIGNING_CERT_SHA256="c8a9a1ef9e4ed2e4c9a036318223feaf745ef72cac41dfa02feca83bcdf3b1e8"

_f180_key_say() {
    printf '[Fission 180] build_apk: %s\n' "$@" >&2
}

# The SHA-256 of KEYSTORE's certificate (lower case, no colons), or "" when keytool cannot read it.
f180_signing_cert_sha256() {
    local keystore="$1" keypass="$2"
    keytool -list -v -keystore "${keystore}" -alias fission180 -storepass "$(cat "${keypass}")" 2> /dev/null \
        | sed -n 's/^[[:space:]]*SHA256:[[:space:]]*//p' | head -1 | tr -d ':[:space:]' | tr 'A-F' 'a-f'
}

f180_signing_key() {
    local keystore="$1" keypass="$2"
    local keys
    keys="$(dirname "${keystore}")"
    if [ -f "${keystore}" ] && [ -f "${keypass}" ]; then
        local sha
        sha="$(f180_signing_cert_sha256 "${keystore}" "${keypass}")"
        if [ "${sha}" = "${F180_SIGNING_CERT_SHA256}" ]; then
            return 0
        fi
        if [ "${F180_NEW_SIGNING_KEY:-0}" = "1" ]; then
            _f180_key_say "signing with a key that is NOT Fission 180's kept key (certificate ${sha:-unreadable}): F180_NEW_SIGNING_KEY=1 says this is on purpose"
            return 0
        fi
        _f180_key_say \
            "STOP: ${keystore} is not Fission 180's kept signing key." \
            "Its certificate is ${sha:-unreadable (wrong password in $(basename "${keypass}")?)}; the kept key's is" \
            "${F180_SIGNING_CERT_SHA256}." \
            "Restore both files from Luca's copy (sent to him on 2026-12-14) and build again." \
            "Only to sign with this other key on purpose: F180_NEW_SIGNING_KEY=1 (the headset then has to uninstall" \
            "Fission 180 first, which deletes its settings, recovery copies and the designs in its own folder)."
        return 3
    fi
    if [ "${F180_NEW_SIGNING_KEY:-0}" = "1" ]; then
        if [ -f "${keystore}" ] || [ -f "${keypass}" ]; then
            _f180_key_say "STOP: only one of ${keystore} and ${keypass} is there; F180_NEW_SIGNING_KEY=1 makes a new key only when both are gone (move the other one away first)."
            return 3
        fi
        _f180_key_say "making a NEW signing key ${keystore} (F180_NEW_SIGNING_KEY=1): APKs signed with it do not install over ones signed with the old key"
        mkdir -p "${keys}" && chmod 700 "${keys}"
        head -c 24 /dev/urandom | base64 | tr -d '/+=' > "${keypass}"
        chmod 600 "${keypass}"
        keytool -genkeypair -keystore "${keystore}" -storetype PKCS12 -alias fission180 -keyalg RSA \
            -keysize 3072 -validity 10000 -dname "CN=Fission 180 debug, O=Fission 180" \
            -storepass "$(cat "${keypass}")" > /dev/null 2>&1 || { _f180_key_say "keytool could not make the key"; return 3; }
        chmod 600 "${keystore}"
        _f180_key_say "new key's certificate SHA-256: $(f180_signing_cert_sha256 "${keystore}" "${keypass}") (write it into signing_key.sh, fission-apk.md section 6 and lessons.md, and keep a copy outside this machine)"
        return 0
    fi
    local missing=()
    [ -f "${keystore}" ] || missing+=("$(basename "${keystore}")")
    [ -f "${keypass}" ] || missing+=("$(basename "${keypass}")")
    _f180_key_say \
        "STOP: the app's signing key is missing (${missing[*]} not in ${keys})." \
        "Every Fission 180 APK must be signed with the same kept key: Android refuses an APK signed with another" \
        "key as an update, and the only way past that is uninstalling Fission 180, which deletes its settings," \
        "recovery copies and the designs in its own folder." \
        "Restore fission180-debug.keystore and fission180-debug.pass from Luca's copy (sent to him on 2026-12-14)" \
        "into ${keys} (chmod 600 both) and build again; its certificate SHA-256 is ${F180_SIGNING_CERT_SHA256}." \
        "Only to start over with a NEW key on purpose: F180_NEW_SIGNING_KEY=1."
    return 3
}
