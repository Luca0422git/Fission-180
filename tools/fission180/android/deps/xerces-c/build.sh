#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds Xerces-C++ 3.3.0 for Android arm64-v8a (shared libxerces-c.so,
# headers, CMake config, pkg-config file) into .fission180-cache/android/prefix/arm64-v8a.
# Why: FreeCAD reads and writes every XML file through it: user.cfg / system.cfg parameters
# (Base/Parameter.cpp, DOM), Document.xml and GuiDocument.xml inside every .FCStd (Base/Reader.cpp,
# SAX2), package.xml metadata (App/Metadata.cpp); also Mesh, Points, Spreadsheet and
# ReverseEngineering. FreeCAD's core does not start without it.
#
# Version: 3.3.0, what pixi.lock builds FreeCAD 1.1.4 / Fission with today (conda-forge
# xerces-c-3.3.0-h988505b_0); same Apache tarball, same sha256 as that package's recipe.
# Configuration, and why it is safe:
#   - no network accessor (-Dnetwork=OFF): no curl, no sockets. conda-forge builds the socket one,
#     but FreeCAD already switches external loading off (src/Base/Reader.cpp:78 no external DTD,
#     src/Base/Parameter.cpp:1909 and :2129 no default entity resolution); a document naming an
#     http:// DTD now gets "unsupported protocol in URL" instead of a download. Checked below:
#     the library imports no socket/DNS function.
#   - no ICU (conda-forge uses it): the FreeCAD 1.1.4 AppImage carries 30.7 MB of libicudata plus
#     2.6 MB of libicuuc for it. XML in UTF-8, UTF-16, UCS-4, ASCII, ISO-8859-1, Windows-1252 and
#     EBCDIC (IBM037/1047/1140) is read by Xerces' own built-in transcoders whatever the backend
#     (util/TransService.cpp:219-480); FreeCAD writes UTF-8.
#   - transcoder "iconv" (the C library's wide-character functions, mbsrtowcs/wcsrtombs), not
#     "gnuiconv" (iconv_open), chosen from the code (bionic = Android's C library):
#       * FreeCAD's StrX/XStr (element names, character data, parameter names, file paths) use the
#         local code page. gnuiconv takes it from setlocale(LC_CTYPE, NULL), else LC_ALL /
#         LC_CTYPE / LANG, else "iso-8859-1" (IconvGNUTransService.cpp:417-438). bionic's
#         setlocale ignores the category (bionic libc/bionic/locale.cpp:158-175, android10 and
#         main), so FreeCAD's setlocale(LC_NUMERIC, "C") (src/Main/MainGui.cpp:135,
#         src/Gui/Application.cpp:2567) turns the whole process to "C"; with no LANG the
#         fallback is ISO-8859-1, which bionic's iconv does not know (it has ASCII, UTF-8,
#         UTF-16/32 and wchar_t only: libc/bionic/iconv.cpp:93-109) -> every iconv_open fails ->
#         XMLPlatformUtils::panic(Panic_NoTransService) at start-up (IconvGNUTransService.cpp:490).
#       * bionic's multibyte functions always decode/encode UTF-8 whatever the locale
#         (libc/bionic/wchar.cpp, mbrtoc32.cpp, c32rtomb.cpp read no locale), so with "iconv" the
#         local code page is UTF-8 exactly as on the desktop (UTF-8 locale), with no lock and one
#         pass per string (gnuiconv takes a mutex and makes two iconv passes per StrX:
#         IconvGNUTransService.cpp:712, 775).
#       * the one gap of "iconv" is fixed by iconv-lcp-utf16.patch: XMLCh is UTF-16 but wchar_t
#         is UTF-32, and upstream copied one XMLCh into one wchar_t, so characters outside the
#         BMP (emoji, rarer CJK) became invalid UTF-8 (bionic's c32rtomb encodes each surrogate
#         on its own) or were cut to 16 bits. The patch joins/splits surrogate pairs, and stops
#         calcRequiredSize(const char*) from walking backwards when MB_CUR_MAX is 1 (bionic "C").
#   - message loader "inmemory": the English messages compiled in, no catalog files to ship.
#   - threads on, std::mutex manager (upstream's default): FreeCAD may parse on worker threads.
#   - library only (android-build.patch, xerces_extras=OFF): no 29 MB of HTML docs, no samples
#     (they would install into bin/), no tests.
#   - hidden visibility (android-build.patch, xerces_hidden_visibility=ON): the library exports
#     only what the headers mark for export, the same API a Windows DLL exports (FreeCAD on
#     Windows links only that). Every exception class carries the mark, so throws and
#     dynamic_casts across the library boundary keep one shared type_info. Checked below against
#     the 75 symbols FreeCAD 1.1.4 imports (freecad-xerces-symbols.txt). Side effect, as on
#     Windows: Xerces' headers define DLL_EXPORT in files that include them (nothing in FreeCAD
#     reads it; FreeType reads it only under _WIN32).
#   - -Wl,-Bsymbolic-functions: Xerces' calls and vtable slots to its own functions are bound
#     when it is linked instead of looked up by name each time the app starts. Safe here: every
#     user of the library in the APK is a shared library (no executable with copy relocations or
#     canonical PLT entries) and nothing replaces Xerces functions; data stays bound by name.
#     Measured on this build (llvm-readelf -r, stripped arm64 library, 2026-12-14):
#       default visibility                          3,652,512 bytes, 10,962 load-time symbol lookups
#       + hidden visibility                         3,471,360 bytes,  9,125
#       + hidden visibility + -Bsymbolic-functions  3,374,808 bytes,  2,944
#   - one plain libxerces-c.so, SONAME libxerces-c.so (android-build.patch): an APK holds no
#     symlinks and packages lib*.so only (upstream: libxerces-c-3.3.so plus a symlink).
#   - -O2 (the NDK's Release default is -O3), -ffunction-sections -fdata-sections and
#     -Wl,--gc-sections (the NDK passes them; checked in the compile and link commands);
#     installed library stripped; the unstripped one stays in build/xerces-c/cmake/src/.
#
# Usage: tools/fission180/android/deps/xerces-c/build.sh   (FORCE=1 rebuilds; JOBS=n, default 2)
#        .../build.sh --host-check   builds the same patched source for this Linux machine
#        (x86_64, glibc: wchar_t is UTF-32 there too) into build/xerces-c/host-check and runs
#        Xerces' own test suite and the FreeCAD-style check program (cannot run Android code here).
# On the headset (adb): push prefix/arm64-v8a/lib/libxerces-c.so, the NDK's libc++_shared.so and
# build/xerces-c/linktest/xercescheck to /data/local/tmp, then
#   adb shell 'cd /data/local/tmp && LD_LIBRARY_PATH=. ./xercescheck /data/local/tmp'
# should end with "Xerces-C checks: 243 passed, 0 failed".

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

XERCES_VERSION="3.3.0"
XERCES_URL="https://archive.apache.org/dist/xerces/c/3/sources/xerces-c-${XERCES_VERSION}.tar.gz"
XERCES_SHA256="9555f1d06f82987fbb4658862705515740414fd34b4db6ad2ed76a2dc08d3bde"
# sha256 of the untouched files the patches change.
PATCHED_FILES_SHA256="\
4da38868aa89a6ce4532451f2a03a8585dff711c5f3df84905d1a41c3976ecc8  CMakeLists.txt
ad81f2bb99ff8c2b604861fb9f4828874438847c5c8bc73ba85cdb861c0aedef  cmake/XercesDLL.cmake
78b5a39a3cbd217ee9376b6c57222fa804174eaef1c14c779965e09ca8b6c0a7  src/CMakeLists.txt
5b5071b3aeea0b5038a8d4dd26849977977cfb30c02ddb6f4f05cdfba44c5bf7  src/xercesc/util/Transcoders/Iconv/IconvTransService.cpp"

SRC_ROOT="${F180_SRC}/xerces-c"
TARBALL="${SRC_ROOT}/xerces-c-${XERCES_VERSION}.tar.gz"
SRC_DIR="${SRC_ROOT}/xerces-c-${XERCES_VERSION}"
BUILD_ROOT="${F180_BUILD}/xerces-c"
BUILD_DIR="${BUILD_ROOT}/cmake"
HOST_DIR="${BUILD_ROOT}/host-check"
STAMP="${BUILD_ROOT}/installed.stamp"
LIB="${F180_PREFIX}/lib/libxerces-c.so"
SYMBOLS="${HERE}/freecad-xerces-symbols.txt"

# The Xerces options, shared by the Quest build and the host check.
XERCES_OPTIONS=(
    -DBUILD_SHARED_LIBS=ON
    -Dnetwork=OFF
    -Dtranscoder=iconv
    -Dmessage-loader=inmemory
    -Dthreads=ON
    -Dmutex-manager=standard
    -Dfile-manager=POSIX
    -Dxerces_hidden_visibility=ON
    -DCMAKE_DISABLE_FIND_PACKAGE_ICU=ON
    -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
    # Xerces records __FILE__ in every exception it can throw: make those source paths relative
    # (no build-machine path in the shipped library, and shorter strings).
    -DCMAKE_C_FLAGS="-fmacro-prefix-map=${SRC_DIR}/=xerces-c-${XERCES_VERSION}/"
    -DCMAKE_CXX_FLAGS="-fmacro-prefix-map=${SRC_DIR}/=xerces-c-${XERCES_VERSION}/"
    -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG"
    -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"
    # Calls and vtable slots inside Xerces bind to Xerces at link time, not by name at load time.
    -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-Bsymbolic-functions"
)

stamp_text() {
    echo "xerces-c ${XERCES_VERSION}"
    sha256sum "${HERE}/build.sh" "${HERE}/android-build.patch" "${HERE}/iconv-lcp-utf16.patch" \
        "${SYMBOLS}" "${HERE}/../common.sh" | cut -d' ' -f1
}

is_installed() {
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] \
        && [ -f "${LIB}" ] \
        && [ -f "${F180_PREFIX}/include/xercesc/util/PlatformUtils.hpp" ] \
        && [ -f "${F180_PREFIX}/lib/cmake/XercesC/XercesCConfig.cmake" ] \
        && [ -f "${F180_PREFIX}/lib/pkgconfig/xerces-c.pc" ]
}

# ---------------------------------------------------------------------------------------------
# Sources: pinned tarball, extracted into its own new folder, checked, then patched.
prepare_sources() {
    f180_fetch "${XERCES_URL}" "${TARBALL}" "${XERCES_SHA256}"
    rm -rf "${SRC_DIR}" "${SRC_ROOT}/extract"
    mkdir "${SRC_ROOT}/extract"
    tar --no-same-owner -xzf "${TARBALL}" -C "${SRC_ROOT}/extract"
    [ -d "${SRC_ROOT}/extract/xerces-c-${XERCES_VERSION}" ] || { f180_log "xerces-c: unexpected tarball layout"; return 1; }
    mv "${SRC_ROOT}/extract/xerces-c-${XERCES_VERSION}" "${SRC_DIR}"
    rmdir "${SRC_ROOT}/extract"
    (cd "${SRC_DIR}" && sha256sum --quiet -c - <<<"${PATCHED_FILES_SHA256}") \
        || { f180_log "xerces-c: the files to patch are not the ones the patches expect"; return 1; }
    patch -d "${SRC_DIR}" -p1 --forward --quiet < "${HERE}/android-build.patch"
    patch -d "${SRC_DIR}" -p1 --forward --quiet < "${HERE}/iconv-lcp-utf16.patch"
    f180_log "xerces-c: sources ready in ${SRC_DIR} (android-build.patch, iconv-lcp-utf16.patch)"
}

# ---------------------------------------------------------------------------------------------
# Configure, compile, install: runs under the shared build lock (one big build at a time).
build_locked() {
    # pkg-config must never see the build machine's own .pc files.
    export PKG_CONFIG_LIBDIR="${F180_PREFIX}/lib/pkgconfig:${F180_PREFIX}/share/pkgconfig"
    export PKG_CONFIG_PATH=""
    unset PKG_CONFIG_SYSROOT_DIR

    rm -rf "${BUILD_DIR}"
    f180_log "xerces-c: configure"
    cmake -S "${SRC_DIR}" -B "${BUILD_DIR}" "${F180_CMAKE_ARGS[@]}" "${XERCES_OPTIONS[@]}" \
        -Dxerces_extras=OFF

    f180_log "xerces-c: compile (-j${F180_JOBS})"
    cmake --build "${BUILD_DIR}" -j "${F180_JOBS}"

    f180_log "xerces-c: install into ${F180_PREFIX}"
    cmake --install "${BUILD_DIR}"
}

# ---------------------------------------------------------------------------------------------
# After install: strip, make the .pc file relocatable.
post_install() {
    "${F180_LLVM}/bin/llvm-strip" --strip-unneeded "${LIB}"
    cp -f "${BUILD_DIR}/install_manifest.txt" "${BUILD_ROOT}/install_manifest.txt"
    # prefix= becomes relative to the .pc file so the prefix can move (no build-machine path);
    # upstream's configure_file() also expanded ${libdir} / ${includedir} in Libs and Cflags.
    local pc="${F180_PREFIX}/lib/pkgconfig/xerces-c.pc"
    sed -i \
        -e 's|^prefix=.*|prefix=${pcfiledir}/../..|' \
        -e 's|^exec_prefix=.*|exec_prefix=${prefix}|' \
        -e 's|^libdir=.*|libdir=${exec_prefix}/lib|' \
        -e 's|^includedir=.*|includedir=${prefix}/include|' \
        -e 's|^Libs:.*|Libs: -L${libdir} -lxerces-c|' \
        -e 's|^Cflags:.*|Cflags: -I${includedir}|' \
        "${pc}"
}

# ---------------------------------------------------------------------------------------------
# The check program: Xerces used the way FreeCAD uses it (Base/XMLTools.h StrX / XStr / StrXUTF8,
# Base/Reader.cpp SAX2, Base/Parameter.cpp DOM + LocalFileInputSource / LocalFileFormatTarget,
# exceptions caught across the library boundary), with text outside the BMP. Compiled and linked
# for the Quest; run by --host-check on this machine.
write_check_program() {
    cat > "$1" <<'EOF'
// Fission 180: Xerces-C checks, the way FreeCAD uses Xerces. Exit status 0 = all passed.
#include <xercesc/dom/DOM.hpp>
#include <xercesc/framework/LocalFileFormatTarget.hpp>
#include <xercesc/framework/LocalFileInputSource.hpp>
#include <xercesc/framework/MemBufFormatTarget.hpp>
#include <xercesc/framework/MemBufInputSource.hpp>
#include <xercesc/parsers/XercesDOMParser.hpp>
#include <xercesc/sax/SAXParseException.hpp>
#include <xercesc/sax2/Attributes.hpp>
#include <xercesc/sax2/DefaultHandler.hpp>
#include <xercesc/sax2/SAX2XMLReader.hpp>
#include <xercesc/sax2/XMLReaderFactory.hpp>
#include <xercesc/util/PlatformUtils.hpp>
#include <xercesc/util/TransService.hpp>
#include <xercesc/util/XMLString.hpp>
#include <xercesc/util/XercesVersion.hpp>

#include <atomic>
#include <clocale>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <type_traits>
#include <vector>

XERCES_CPP_NAMESPACE_USE
static_assert(std::is_same<XMLCh, char16_t>::value, "XMLCh is char16_t");
typedef std::basic_string<XMLCh> XStr16;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what, int line)
{
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("FAIL line %d: %s\n", line, what);
    }
}
#define CHECK(c) check((c), #c, __LINE__)

// Reference encoders written here (no Xerces, no C library): results are checked independently.
static std::string utf8(const std::u32string& s)
{
    std::string o;
    for (char32_t c : s) {
        if (c < 0x80) { o += char(c); }
        else if (c < 0x800) { o += char(0xC0 | (c >> 6)); o += char(0x80 | (c & 0x3F)); }
        else if (c < 0x10000) { o += char(0xE0 | (c >> 12)); o += char(0x80 | ((c >> 6) & 0x3F)); o += char(0x80 | (c & 0x3F)); }
        else { o += char(0xF0 | (c >> 18)); o += char(0x80 | ((c >> 12) & 0x3F)); o += char(0x80 | ((c >> 6) & 0x3F)); o += char(0x80 | (c & 0x3F)); }
    }
    return o;
}
static XStr16 utf16(const std::u32string& s)
{
    XStr16 o;
    for (char32_t c : s) {
        if (c < 0x10000) { o += XMLCh(c); }
        else { c -= 0x10000; o += XMLCh(0xD800 + (c >> 10)); o += XMLCh(0xDC00 + (c & 0x3FF)); }
    }
    return o;
}
static XStr16 xs(const XMLCh* p) { return p ? XStr16(p) : XStr16(); }

// FreeCAD's StrX / XStr: the local code page, both directions, allocating and fixed buffers.
static void checkLocalCodePage(const std::u32string& text, XMLLCPTranscoder* lcp)
{
    const std::string u8 = utf8(text);
    const XStr16 u16 = utf16(text);
    XMLCh* a = XMLString::transcode(u8.c_str());
    CHECK(a && xs(a) == u16);
    XMLString::release(&a);
    char* b = XMLString::transcode(u16.c_str());
    CHECK(b && std::string(b) == u8);
    XMLString::release(&b);
    std::vector<XMLCh> fa(u16.size() + 1, 0xFFFF);
    CHECK(XMLString::transcode(u8.c_str(), fa.data(), u16.size()) && xs(fa.data()) == u16);
    std::vector<char> fb(u8.size() + 1, 'Z');
    CHECK(XMLString::transcode(u16.c_str(), fb.data(), u8.size()) && std::string(fb.data()) == u8);
    CHECK(lcp->calcRequiredSize(u8.c_str()) == u16.size());
    CHECK(lcp->calcRequiredSize(u16.c_str()) == u8.size());
}

// FreeCAD's StrXUTF8 / XUTF8Str (Base/XMLTools.cpp): Xerces' own UTF-8 transcoder.
static std::string toUtf8(const XMLCh* s)
{
    XMLTransService::Codes res;
    std::unique_ptr<XMLTranscoder> t(XMLPlatformUtils::fgTransService->makeNewTranscoderFor(
        XMLRecognizer::UTF_8, res, 4096, XMLPlatformUtils::fgMemoryManager));
    std::string out;
    if (res != XMLTransService::Ok || !t) return "<no UTF-8 transcoder>";
    XMLByte buf[128];
    XMLSize_t left = XMLString::stringLen(s), off = 0, eaten = 0;
    while (left) {
        XMLSize_t n = t->transcodeTo(s + off, left, buf, 128, eaten, XMLTranscoder::UnRep_RepChar);
        out.append(reinterpret_cast<const char*>(buf), n);
        off += eaten; left -= eaten;
        if (!n) break;
    }
    return out;
}

// Base/Reader.cpp: names and character data through StrX, attribute values through StrXUTF8.
struct Handler : public DefaultHandler {
    std::vector<std::string> names;
    std::string value, chars;
    void startElement(const XMLCh* const, const XMLCh* const localname, const XMLCh* const,
                      const Attributes& attrs) override
    {
        char* n = XMLString::transcode(localname);
        names.push_back(n);
        XMLString::release(&n);
        for (XMLSize_t i = 0; i < attrs.getLength(); ++i) {
            char* q = XMLString::transcode(attrs.getQName(i));
            if (std::strcmp(q, "value") == 0) value = toUtf8(attrs.getValue(i));
            XMLString::release(&q);
        }
    }
    void characters(const XMLCh* const c, const XMLSize_t) override
    {
        char* s = XMLString::transcode(c);
        chars += s;
        XMLString::release(&s);
    }
};

static std::string message(const XMLCh* m)
{
    char* s = XMLString::transcode(m);
    std::string r = s ? s : "";
    XMLString::release(&s);
    return r;
}

int main(int argc, char** argv)
{
    // FreeCAD's order (src/Main/MainGui.cpp:134-135): native locale, then "C" for numbers.
    std::setlocale(LC_ALL, "");
    std::setlocale(LC_NUMERIC, "C");
    const std::string dir = argc > 1 ? argv[1] : ".";
    try {
        XMLPlatformUtils::Initialize();
    }
    catch (const XMLException& e) {
        std::printf("FAIL XMLPlatformUtils::Initialize\n");
        return 1;
    }
    {
        std::printf("Xerces-C %s, transcoder %s, XMLCh %zu bytes, wchar_t %zu bytes, LC_CTYPE now %s\n",
                    XERCES_FULLVERSIONDOT, message(XMLPlatformUtils::fgTransService->getId()).c_str(),
                    sizeof(XMLCh), sizeof(wchar_t), std::setlocale(LC_CTYPE, nullptr));

        // 1. Local code page: fixed texts, pairs around the 1023-character pieces, random texts.
        std::unique_ptr<XMLLCPTranscoder> lcp(
            XMLPlatformUtils::fgTransService->makeNewLCPTranscoder(XMLPlatformUtils::fgMemoryManager));
        std::vector<std::u32string> cases = {
            U"", U"plain ASCII 0123", U"Größe été ©",
            U"日本語 Русский → �",
            U"\U0001F600", U"a\U0001F600b\U0001D11Ec\U00010000d\U0010FFFF"};
        for (size_t n : {1021, 1022, 1023, 1024, 2045, 2046, 2047}) {
            std::u32string s(n, U'x');
            s += U"\U0001F600y";
            s += std::u32string(n, U'é');
            s += U"\U0001D11E";
            cases.push_back(s);
        }
        uint32_t seed = 0xF180;
        auto rnd = [&seed]() { seed = seed * 1664525u + 1013904223u; return seed >> 8; };
        for (int k = 0; k < 24; ++k) {
            std::u32string s;
            const uint32_t len = 1 + rnd() % 3000;
            for (uint32_t i = 0; i < len; ++i) {
                switch (rnd() % 5) {
                    case 0: s += char32_t(0x20 + rnd() % 0x5F); break;
                    case 1: s += char32_t(0xA0 + rnd() % 0x760); break;
                    case 2: s += char32_t(0x800 + rnd() % (0xD800 - 0x800)); break;
                    case 3: s += char32_t(0xE000 + rnd() % (0xFFFE - 0xE000)); break;
                    default: s += char32_t(0x10000 + rnd() % 0x100000); break;
                }
            }
            cases.push_back(s);
        }
        for (const auto& c : cases) checkLocalCodePage(c, lcp.get());
        // A fixed buffer too small for a pair keeps the pair whole; bad input is refused.
        const std::string ae = utf8(U"a\U0001F600");
        XMLCh small[4] = {0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF};
        CHECK(XMLString::transcode(ae.c_str(), small, 2) && small[0] == u'a' && small[1] == 0);
        CHECK(XMLString::transcode(ae.c_str(), small, 3) && xs(small) == utf16(U"a\U0001F600"));
        CHECK(lcp->calcRequiredSize("ab\xC3") == 0);
        XMLCh* bad = XMLString::transcode("ab\xC3");
        CHECK(bad && bad[0] == 0);
        XMLString::release(&bad);
        std::printf("    local code page: %zu texts\n", cases.size());

        // 2. SAX2 (Base/Reader.cpp), DOM (Base/Parameter.cpp), serializer, files with such names.
        const std::u32string label = U"Größe \U0001F600 日本";
        const std::u32string map = U"Edge1;\U0001D11E;:H12";
        const std::string doc = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<Document SchemaVersion=\"4\">"
            "<Property name=\"Label\"><String value=\"" + utf8(label) + "\"/></Property><Map>"
            + utf8(map) + "</Map></Document>";
        auto parseSax = [&doc](Handler& h) {
            std::unique_ptr<SAX2XMLReader> r(XMLReaderFactory::createXMLReader());
            r->setContentHandler(&h);
            r->setErrorHandler(&h);
            MemBufInputSource src(reinterpret_cast<const XMLByte*>(doc.data()), doc.size(), "mem");
            r->parse(src);
        };
        Handler h;
        parseSax(h);
        CHECK((h.names == std::vector<std::string>{"Document", "Property", "String", "Map"}));
        CHECK(h.value == utf8(label));
        CHECK(h.chars == utf8(map));

        XercesDOMParser parser;
        parser.setValidationScheme(XercesDOMParser::Val_Never);
        MemBufInputSource msrc(reinterpret_cast<const XMLByte*>(doc.data()), doc.size(), "mem");
        parser.parse(msrc);
        DOMDocument* d = parser.getDocument();
        CHECK(d != nullptr);
        DOMElement* e = d ? dynamic_cast<DOMElement*>(d->getElementsByTagName(u"String")->item(0)) : nullptr;
        CHECK(e != nullptr);
        if (e) CHECK(message(e->getAttribute(u"value")) == utf8(label));

        DOMImplementation* impl = DOMImplementationRegistry::getDOMImplementation(u"LS");
        DOMLSSerializer* ser = impl->createLSSerializer();
        DOMLSOutput* out = impl->createLSOutput();
        MemBufFormatTarget target;
        out->setByteStream(&target);
        out->setEncoding(u"UTF-8");
        CHECK(ser->write(d, out));
        const std::string written(reinterpret_cast<const char*>(target.getRawBuffer()), target.getLen());
        CHECK(written.find(utf8(label)) != std::string::npos);
        CHECK(written.find(utf8(map)) != std::string::npos);

        // Parameter.cpp: LocalFileFormatTarget(char*) writes, LocalFileInputSource(XStr(path)) reads.
        const std::string path = dir + "/" + utf8(U"Fission ü \U0001F600 check.FCParam");
        {
            LocalFileFormatTarget file(path.c_str());
            out->setByteStream(&file);
            CHECK(ser->write(d, out));
        }
        out->release();
        ser->release();
        XMLCh* xpath = XMLString::transcode(path.c_str());
        LocalFileInputSource fsrc(xpath);
        XMLString::release(&xpath);
        XercesDOMParser fparser;
        fparser.parse(fsrc);
        DOMDocument* fd = fparser.getDocument();
        DOMElement* fe = fd ? dynamic_cast<DOMElement*>(fd->getElementsByTagName(u"String")->item(0)) : nullptr;
        CHECK(fe != nullptr && message(fe->getAttribute(u"value")) == utf8(label));
        std::remove(path.c_str());

        // 3. Exceptions caught across the library boundary; messages from the in-memory loader.
        std::unique_ptr<SAX2XMLReader> r(XMLReaderFactory::createXMLReader());
        Handler h2;
        r->setContentHandler(&h2);
        r->setErrorHandler(&h2);
        bool caught = false;
        try {
            MemBufInputSource bsrc(reinterpret_cast<const XMLByte*>("<a><b></a>"), 10, "bad");
            r->parse(bsrc);
        }
        catch (const SAXParseException& x) {
            caught = true;
            std::printf("    malformed XML: line %llu: %s\n", (unsigned long long)x.getLineNumber(),
                        message(x.getMessage()).c_str());
            CHECK(message(x.getMessage()).size() > 10);
        }
        CHECK(caught);
        caught = false;
        try {
            d->createElement(u"1bad");
        }
        catch (const DOMException& x) {
            caught = (x.code == DOMException::INVALID_CHARACTER_ERR);
        }
        CHECK(caught);
        caught = false;
        try {
            XMLString::parseInt(u"12x");
        }
        catch (const XMLException& x) {
            caught = true;
            std::printf("    XMLException: %s\n", message(x.getMessage()).c_str());
        }
        CHECK(caught);

        // 4. No network: an http:// DTD is refused, nothing is downloaded.
        caught = false;
        const std::string ext = "<?xml version=\"1.0\"?><!DOCTYPE a SYSTEM \"http://xerces-check.invalid/a.dtd\"><a/>";
        try {
            MemBufInputSource esrc(reinterpret_cast<const XMLByte*>(ext.data()), ext.size(), "ext");
            r->parse(esrc);
        }
        catch (const SAXParseException& x) { caught = true; std::printf("    http:// DTD: %s\n", message(x.getMessage()).c_str()); }
        catch (const XMLException& x) { caught = true; std::printf("    http:// DTD: %s\n", message(x.getMessage()).c_str()); }
        CHECK(caught);

        // 5. Threads: four parsers at once, 25 documents each.
        std::atomic<int> wrong(0);
        std::vector<std::thread> threads;
        for (int t = 0; t < 4; ++t) {
            threads.emplace_back([&]() {
                for (int i = 0; i < 25; ++i) {
                    try {
                        Handler th;
                        parseSax(th);
                        if (th.value != utf8(label) || th.chars != utf8(map)) ++wrong;
                    }
                    catch (...) { ++wrong; }
                }
            });
        }
        for (auto& t : threads) t.join();
        CHECK(wrong == 0);
    }
    XMLPlatformUtils::Terminate();
    std::printf("Xerces-C checks: %d passed, %d failed\n", g_checks - g_failures, g_failures);
    return g_failures ? 1 : 0;
}
EOF
}

# ---------------------------------------------------------------------------------------------
# Checks: architecture, NEEDED, RUNPATH, SONAME, host paths, features, exports, flags, link tests.
check_install() {
    local readelf="${F180_LLVM}/bin/llvm-readelf" nm="${F180_LLVM}/bin/llvm-nm" bad=0 n dyn
    f180_log "xerces-c: checking ${LIB}"
    f180_check_elf "${LIB}"
    # Read the dynamic section once (no `cmd | grep -q` under pipefail: an early exit could hide a hit).
    dyn="$("${readelf}" -d "${LIB}")"

    local allowed=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libEGL.so libGLESv2.so libGLESv3.so libc++_shared.so "
    for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
        if [[ "${allowed}" != *" ${n} "* ]] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
            f180_log "xerces-c: NEEDED ${n} is neither an Android system library nor in the prefix"; bad=1
        fi
    done
    if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then
        f180_log "xerces-c: has RUNPATH/RPATH: $(grep -E 'RUNPATH|RPATH' <<<"${dyn}")"; bad=1
    fi
    grep -q 'SONAME.*\[libxerces-c\.so\]' <<<"${dyn}" \
        || { f180_log "xerces-c: SONAME is not libxerces-c.so"; bad=1; }
    # One plain file: no versioned name, no symlink left behind by an older install.
    if compgen -G "${F180_PREFIX}/lib/libxerces-c-*" >/dev/null || compgen -G "${F180_PREFIX}/lib/libxerces-c.so.*" >/dev/null; then
        f180_log "xerces-c: unexpected extra library files: $(ls "${F180_PREFIX}"/lib/libxerces-c?*)"; bad=1
    fi
    [ ! -L "${LIB}" ] || { f180_log "xerces-c: ${LIB} is a symlink"; bad=1; }
    # No build-machine paths in the library or in what consumers read (.pc, CMake config).
    if grep -a -q -e "${F180_REPO}" -e "/usr/lib" -e "/usr/include" "${LIB}"; then
        f180_log "xerces-c: host path inside ${LIB}"; bad=1
    fi
    if grep -l -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" \
        "${F180_PREFIX}/lib/pkgconfig/xerces-c.pc" "${F180_PREFIX}"/lib/cmake/XercesC/*.cmake; then
        f180_log "xerces-c: host path in the files above"; bad=1
    fi
    # Installed: the library, headers, CMake config and .pc only (no bin/, no docs, no samples).
    local stray
    stray="$(grep -v -e "^${F180_PREFIX}/lib/libxerces-c\.so$" -e "^${F180_PREFIX}/include/xercesc/" \
        -e "^${F180_PREFIX}/lib/cmake/XercesC/" -e "^${F180_PREFIX}/lib/pkgconfig/xerces-c\.pc$" \
        "${BUILD_ROOT}/install_manifest.txt" || true)"
    [ -z "${stray}" ] || { f180_log "xerces-c: unexpected installed files:"; echo "${stray}"; bad=1; }

    # What was compiled in (build tree config.h): transcoder, message loader, no net accessor,
    # the wide-char paths the transcoder patch changes; the export mark in the installed header.
    local cfg="${F180_PREFIX}/include/xercesc/util/Xerces_autoconf_config.hpp" h="${BUILD_DIR}/config.h" want
    for want in "#define XERCES_USE_TRANSCODER_ICONV 1" "#define XERCES_USE_MSGLOADER_INMEMORY 1" \
                "#define XERCES_USE_MUTEXMGR_STD 1" "#define XERCES_USE_FILEMGR_POSIX 1" \
                "#define HAVE_WCSRTOMBS 1" "#define HAVE_MBSRTOWCS 1" "#define HAVE_TOWUPPER 1" \
                "#define HAVE_TOWLOWER 1" "#define HAVE_WCTYPE_H 1"; do
        grep -qF "${want}" "${h}" || { f180_log "xerces-c: config.h lacks: ${want}"; bad=1; }
    done
    if grep -E '^#define XERCES_USE_(NETACCESSOR_[A-Z]+|TRANSCODER_(ICU|GNUICONV)|MSGLOADER_(ICU|ICONV)) 1' "${h}"; then
        f180_log "xerces-c: unwanted feature compiled in (above)"; bad=1
    fi
    for want in '#define XERCES_PLATFORM_EXPORT __attribute__((visibility("default")))' \
                '#define XERCES_DLL_EXPORT 1'; do
        grep -qF "${want}" "${cfg}" || { f180_log "xerces-c: ${cfg} lacks: ${want}"; bad=1; }
    done
    if grep -q 'NetAccessor\|ICUTransService\|IconvGNU' <<<"$(sed -n 's/.*"file": "\(.*\)".*/\1/p' "${BUILD_DIR}/compile_commands.json")"; then
        f180_log "xerces-c: a net accessor, ICU or GNU iconv source was compiled"; bad=1
    fi
    # The library imports no socket/DNS function (no network) and no iconv (not needed).
    local undef
    undef="$("${nm}" -D --undefined-only "${LIB}" | awk '{print $NF}' | sed 's/@.*//')"
    if grep -Ex 'socket|connect|getaddrinfo|gethostbyname|gethostbyname_r|send|recv|select|poll|iconv|iconv_open|iconv_close|curl_.*' <<<"${undef}"; then
        f180_log "xerces-c: imports the functions above"; bad=1
    fi
    # Every Xerces symbol FreeCAD 1.1.4 imports is exported (hidden visibility hides the rest).
    local defined missing
    defined="$("${nm}" -D --defined-only "${LIB}" | awk '{print $NF}' | sort -u)"
    missing="$(grep -v '^#' "${SYMBOLS}" | sort -u | comm -23 - <(echo "${defined}"))"
    if [ -n "${missing}" ]; then
        f180_log "xerces-c: not exported but FreeCAD imports them:"; echo "${missing}"; bad=1
    else
        f180_log "xerces-c: all $(grep -vc '^#' "${SYMBOLS}") symbols FreeCAD 1.1.4 imports are exported ($(wc -l <<<"${defined}") exported in all)"
    fi
    # The flags really used: last -O is -O2, sections and hidden visibility on every compile,
    # --gc-sections on the link.
    if ! python3 -I - "${BUILD_DIR}/compile_commands.json" <<'PY'
import json, sys
bad = 0
for e in json.load(open(sys.argv[1])):
    args = e.get("command", "").split()
    opts = [a for a in args if a.startswith("-O")]
    need = ("-ffunction-sections", "-fdata-sections", "-fvisibility=hidden")
    if not opts or opts[-1] != "-O2" or any(n not in args for n in need):
        bad += 1
        print("    flags wrong for", e.get("file"), opts)
sys.exit(1 if bad else 0)
PY
    then
        f180_log "xerces-c: compile flags are not the intended ones"; bad=1
    fi
    local linkcmd
    linkcmd="$(awk '/^build src\/libxerces-c\.so:/ {f = 1} f && /^$/ {exit} f' "${BUILD_DIR}/build.ninja")"
    for want in --gc-sections -Bsymbolic-functions; do
        grep -q -- "${want}" <<<"${linkcmd}" \
            || { f180_log "xerces-c: the link of libxerces-c.so has no ${want}"; bad=1; }
    done
    # -Bsymbolic-functions worked: no PLT slot is left for a function Xerces itself defines.
    local selfplt
    selfplt="$("${readelf}" -r --wide "${LIB}" | awk '$3 == "R_AARCH64_JUMP_SLOT" {print $5}' | sed 's/@.*//' \
        | sort -u | comm -12 - <(echo "${defined}") | wc -l)"
    [ "${selfplt}" = 0 ] || { f180_log "xerces-c: ${selfplt} PLT slots still point into Xerces itself"; bad=1; }
    [ "${bad}" = 0 ] || return 1

    # Link test 1: the check program, NDK clang++ (c++_shared), installed headers and library.
    local t="${BUILD_ROOT}/linktest"
    rm -rf "${t}"; mkdir -p "${t}"
    write_check_program "${t}/xercescheck.cpp"
    # (the NDK's clang++ links libc++_shared.so by default; checked below)
    "${CXX_ANDROID}" -std=c++17 -O2 -Wall -I"${F180_PREFIX}/include" "${t}/xercescheck.cpp" \
        -L"${F180_PREFIX}/lib" -lxerces-c -o "${t}/xercescheck"
    f180_log "xerces-c: link test program ${t}/xercescheck"
    f180_check_elf "${t}/xercescheck"
    local tdyn
    tdyn="$("${readelf}" -d "${t}/xercescheck")"
    grep -q 'NEEDED.*\[libxerces-c\.so\]' <<<"${tdyn}" \
        || { f180_log "xerces-c: link test does not need libxerces-c.so"; return 1; }
    grep -q 'NEEDED.*\[libc++_shared\.so\]' <<<"${tdyn}" \
        || { f180_log "xerces-c: link test does not use libc++_shared.so"; return 1; }

    # Link test 2: through CMake, the way FreeCAD finds Xerces (find_package(XercesC):
    # cMake/FreeCAD_Helpers/SetupXercesC.cmake, CMake's FindXercesC) and through the installed
    # config (find_package(XercesC CONFIG)).
    mkdir -p "${t}/cmake"
    cp "${t}/xercescheck.cpp" "${t}/cmake/xercescheck.cpp"
    cat > "${t}/cmake/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
project(f180_xerces_linktest CXX)
set(CMAKE_CXX_STANDARD 17)
if(MODE STREQUAL "config")
  find_package(XercesC 3.3.0 CONFIG REQUIRED)
  message(STATUS "F180 XercesC_DIR=${XercesC_DIR}")
  message(STATUS "F180 XercesC_VERSION=${XercesC_VERSION}")
else()
  find_package(XercesC 3.3.0 REQUIRED)
  message(STATUS "F180 XercesC_INCLUDE_DIR=${XercesC_INCLUDE_DIR}")
  message(STATUS "F180 XercesC_LIBRARY_RELEASE=${XercesC_LIBRARY_RELEASE}")
  message(STATUS "F180 XercesC_VERSION=${XercesC_VERSION}")
endif()
add_executable(xercescheck xercescheck.cpp)
target_link_libraries(xercescheck PRIVATE XercesC::XercesC)
EOF
    local mode out
    for mode in module config; do
        out="$(cmake -S "${t}/cmake" -B "${t}/cmake/build-${mode}" "${F180_CMAKE_ARGS[@]}" -DMODE="${mode}" 2>&1)" \
            || { echo "${out}"; f180_log "xerces-c: CMake ${mode} test failed to configure"; return 1; }
        sed -n 's/^-- F180 /    /p' <<<"${out}"
        # Every path CMake found (value starting with /) must be inside the prefix.
        if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ") == 1 {
                v = substr($0, index($0, "=") + 1)
                if (substr(v, 1, 1) == "/" && index(v, p) != 1) bad = 1 }
              END { exit bad }' <<<"${out}"; then
            f180_log "xerces-c: CMake ${mode} test found Xerces outside the prefix"; return 1
        fi
        cmake --build "${t}/cmake/build-${mode}" -j "${F180_JOBS}" >/dev/null
        grep -q 'NEEDED.*\[libxerces-c\.so\]' <<<"$("${readelf}" -d "${t}/cmake/build-${mode}/xercescheck")" \
            || { f180_log "xerces-c: CMake ${mode} test does not need libxerces-c.so"; return 1; }
    done
    f180_log "xerces-c: link tests passed (C++ with NDK clang, CMake FindXercesC and XercesC CONFIG)"
}

report_sizes() {
    local unstripped="${BUILD_DIR}/src/libxerces-c.so"
    f180_log "xerces-c: sizes"
    printf '    %-44s %9s bytes\n' "libxerces-c.so (installed, stripped)" "$(stat -c %s "${LIB}")"
    printf '    %-44s %9s bytes\n' "libxerces-c.so (unstripped, build tree)" "$(stat -c %s "${unstripped}")"
    printf '    %-44s %9s bytes\n' "headers (include/xercesc)" "$(du -sb "${F180_PREFIX}/include/xercesc" | cut -f1)"
    printf '    %-44s %9s\n' "exported symbols" "$("${F180_LLVM}/bin/llvm-nm" -D --defined-only "${LIB}" | wc -l)"
    "${F180_LLVM}/bin/llvm-size" -A "${LIB}" | awk '$1==".text"||$1==".rodata"||$1==".data.rel.ro"||$1==".data"||$1==".bss"||$1==".dynsym"||$1==".dynstr"||$1==".rela.dyn"||$1==".gnu.hash"||$1==".eh_frame" {printf "    %-44s %9s bytes\n", $1, $2}'
}

# ---------------------------------------------------------------------------------------------
# --host-check: the same patched source and options, built for this machine, with Xerces' own
# tests and samples, then the check program. Evidence for the patches; nothing goes to the prefix.
host_check_locked() {
    rm -rf "${HOST_DIR}"
    mkdir -p "${HOST_DIR}"
    f180_log "xerces-c host check: configure (clang, x86_64, same options, with tests and samples)"
    CC=clang CXX=clang++ cmake -S "${SRC_DIR}" -B "${HOST_DIR}/build" -G Ninja "${XERCES_OPTIONS[@]}" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="${HOST_DIR}/install" -Dxerces_extras=ON >"${HOST_DIR}/configure.log"
    grep -E 'Transcoder|NetAccessor|Message Loader|Mutex Manager|XMLCh type' "${HOST_DIR}/configure.log" | sed 's/^--/   /'
    f180_log "xerces-c host check: compile (-j${F180_JOBS})"
    cmake --build "${HOST_DIR}/build" -j "${F180_JOBS}" >"${HOST_DIR}/build.log"
    cmake --install "${HOST_DIR}/build" >/dev/null
    f180_log "xerces-c host check: Xerces' own tests and samples (ctest), LC_ALL=C.UTF-8"
    (cd "${HOST_DIR}/build" && LC_ALL=C.UTF-8 ctest -j "${F180_JOBS}" --output-on-failure >"${HOST_DIR}/ctest.log" 2>&1) \
        || { tail -n 40 "${HOST_DIR}/ctest.log"; f180_log "xerces-c host check: ctest failed"; return 1; }
    tail -n 3 "${HOST_DIR}/ctest.log" | sed 's/^/    /'
}

host_check() {
    prepare_sources
    f180_locked bash "${HERE}/build.sh" __host_locked
    write_check_program "${HOST_DIR}/xercescheck.cpp"
    clang++ -std=c++17 -O2 -Wall -I"${HOST_DIR}/install/include" "${HOST_DIR}/xercescheck.cpp" \
        -L"${HOST_DIR}/install/lib" -lxerces-c -Wl,-rpath,"${HOST_DIR}/install/lib" -pthread -o "${HOST_DIR}/xercescheck"
    f180_log "xerces-c host check: the check program (LC_ALL=C.UTF-8)"
    LC_ALL=C.UTF-8 "${HOST_DIR}/xercescheck" "${HOST_DIR}" | sed 's/^/    /'
    f180_log "xerces-c host check: passed"
}

# ---------------------------------------------------------------------------------------------
case "${1:-}" in
    __locked) build_locked; exit 0 ;;
    __host_locked) host_check_locked; exit 0 ;;
    --host-check) host_check; exit 0 ;;
    "") ;;
    *) f180_log "xerces-c: unknown argument ${1} (use --host-check or nothing)"; exit 2 ;;
esac

if [ "${FORCE:-0}" != "1" ] && is_installed; then
    f180_log "xerces-c ${XERCES_VERSION}: already installed in ${F180_PREFIX} (FORCE=1 rebuilds)"
    exit 0
fi

f180_log "xerces-c ${XERCES_VERSION}: building for ${F180_ABI}, API ${F180_API}"
rm -f "${STAMP}"
prepare_sources
f180_locked bash "${HERE}/build.sh" __locked
post_install
check_install
report_sizes
stamp_text > "${STAMP}"
f180_log "xerces-c ${XERCES_VERSION}: done"
