// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest: ICU stub-data check, built by tools/fission180/android/deps/icu/build.sh
// for the build machine (host ICU) and for Android arm64 (the installed static archives, run
// under qemu-aarch64).
//
// What it shows: what FreeCAD asks ICU (src/Base/Tools.cpp, Base::Tools::getIdentifier:
// u_charType, icu::UnicodeString UTF-8 <-> UTF-16) works with ICU's stub data library, without
// the 30.7 MB data file. build.sh runs it with the stub and with FreeCAD desktop's full ICU data
// and compares the output line for line.
//
// Output (ASCII):
//   icu <ICU version> unicode <Unicode version of the compiled-in tables>
//   u_init <error>      U_FILE_ACCESS_ERROR: no ICU data reachable (stub); U_ZERO_ERROR: full data
//   data-library <path> (build machine only) the library that defines ICU's data entry point
//   expect ok <n>       a fixed table of characters and their general category
//   sweep <hash> ...    general category of all 1,114,112 code points: FNV-1a over the category
//                       bytes, and how many code points FreeCAD accepts first / later in a name
//   ident <in> -> <out> FreeCAD's own getIdentifier on fixed names (non-ASCII bytes as \xHH)
// Exit status 0 when every fixed expectation holds.

#include <unicode/uchar.h>
#include <unicode/uclean.h>
#include <unicode/unistr.h>
#include <unicode/utypes.h>
#include <unicode/uversion.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <sstream>
#include <string>
#if !defined(__ANDROID__)
#include <dlfcn.h>
#endif

namespace Base
{
struct Tools
{
    static std::string getIdentifier(const std::string& name);
};
}  // namespace Base
// FreeCAD's own code, cut out of src/Base/Tools.cpp by build.sh (the ICU version).
#include "freecad_identifier_icu.inc"

#define F180_STR2(x) #x
#define F180_STR(x) F180_STR2(x)

namespace
{
const char* gcName(int c)
{
    static const char* const names[] = {"Cn", "Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Me", "Mc", "Nd",
                                        "Nl", "No", "Zs", "Zl", "Zp", "Cc", "Cf", "Co", "Cs", "Pd",
                                        "Ps", "Pe", "Pc", "Po", "Sm", "Sc", "Sk", "So", "Pi", "Pf"};
    return (c >= 0 && c < 30) ? names[c] : "??";
}

std::string escape(const std::string& s)
{
    std::string r;
    char b[8];
    for (unsigned char ch : s) {
        if (ch >= 0x21 && ch < 0x7f && ch != '\\') {
            r += static_cast<char>(ch);
        }
        else {
            std::snprintf(b, sizeof(b), "\\x%02X", ch);
            r += b;
        }
    }
    return r.empty() ? std::string("\"\"") : r;
}

struct Category
{
    UChar32 c;
    const char* gc;
};
const Category kCategories[] = {
    {0x41, "Lu"},     {0x61, "Ll"},    {0x5F, "Pc"},    {0x30, "Nd"},    {0x20, "Zs"},
    {0x2D, "Pd"},     {0xDF, "Ll"},    {0xC9, "Lu"},    {0x1C5, "Lt"},   {0x2B0, "Lm"},
    {0x540D, "Lo"},   {0x2160, "Nl"},  {0x663, "Nd"},   {0x301, "Mn"},   {0x903, "Mc"},
    {0x20DD, "Me"},   {0xB2, "No"},    {0x2028, "Zl"},  {0x2029, "Zp"},  {0x07, "Cc"},
    {0x200B, "Cf"},   {0xE000, "Co"},  {0xD800, "Cs"},  {0x28, "Ps"},    {0x29, "Pe"},
    {0x21, "Po"},     {0x2B, "Sm"},    {0x20AC, "Sc"},  {0x5E, "Sk"},    {0x1F600, "So"},
    {0xAB, "Pi"},     {0xBB, "Pf"},    {0x378, "Cn"},   {0x10FFFF, "Cn"},
    {0x11F00, "Mn"},  // KAWI SIGN CANDRABINDU, new in Unicode 15.0
    {0x2EBF0, "Lo"},  // CJK UNIFIED IDEOGRAPH-2EBF0 (Extension I), new in Unicode 15.1
};

struct Ident
{
    const char* in;
    const char* out;
};
// Expected outputs: FreeCAD's rules (letters and "_" may start a name; digits, marks and connector
// punctuation may follow; anything else becomes "_"), checked against FreeCAD desktop's ICU 75.1
// with its full data by build.sh.
const Ident kIdents[] = {
    {"Box", "Box"},
    {"Box001", "Box001"},
    {"1Box", "_1Box"},
    {"my part", "my_part"},
    {"a-b.c", "a_b_c"},
    {"_x", "_x"},
    {"", "_"},
    {"L\xC3\xA4nge", "L\xC3\xA4nge"},                              // Laenge with a-umlaut
    {"\xE5\x90\x8D\xE5\x89\x8D", "\xE5\x90\x8D\xE5\x89\x8D"},      // two CJK ideographs (Lo)
    {"\xCE\xA9mega", "\xCE\xA9mega"},                              // Greek capital omega
    {"e\xCC\x81", "e\xCC\x81"},                                    // e + U+0301 (Mn)
    {"\xCC\x81x", "_\xCC\x81x"},                                   // U+0301 first
    {"\xD9\xA3" "abc", "_\xD9\xA3" "abc"},                         // U+0663 (Nd) first
    {"\xC7\x85" "emal", "\xC7\x85" "emal"},                        // U+01C5 (Lt)
    {"\xE2\x85\xA0\xE2\x85\xA1", "\xE2\x85\xA0\xE2\x85\xA1"},      // U+2160 U+2161 (Nl)
    {"x\xF0\x9F\x98\x80y", "x_y"},                                 // emoji (So), 1 code point
    {"x\xE2\x80\x8By", "x_y"},                                     // U+200B (Cf)
    {"\xF0\xAE\xAF\xB0", "\xF0\xAE\xAF\xB0"},                      // U+2EBF0 (Unicode 15.1, Lo)
    {"Body\xE2\x80\xBF" "x", "Body\xE2\x80\xBF" "x"},              // U+203F undertie (Pc)
    {"a\xFF\xFE" "b", "a__b"},                                     // two invalid bytes
    {"a\xE2\x82", "a_"},                                           // truncated sequence
    {"\xED\xA0\x80z", "___z"},                                     // encoded surrogate
};
}  // namespace

int main()
{
    int failures = 0;

    UVersionInfo v;
    char icuVersion[U_MAX_VERSION_STRING_LENGTH];
    char uniVersion[U_MAX_VERSION_STRING_LENGTH];
    u_getVersion(v);
    u_versionToString(v, icuVersion);
    u_getUnicodeVersion(v);
    u_versionToString(v, uniVersion);
    std::printf("icu %s unicode %s\n", icuVersion, uniVersion);

    UErrorCode status = U_ZERO_ERROR;
    u_init(&status);
    std::printf("u_init %s\n", u_errorName(status));
#if !defined(__ANDROID__)
    // Looked up at run time (a direct reference would copy the table into the program).
    const void* entry = dlsym(RTLD_DEFAULT, F180_STR(U_ICUDATA_ENTRY_POINT));
    Dl_info info;
    if (entry && dladdr(entry, &info) && info.dli_fname) {
        std::printf("data-library %s\n", info.dli_fname);
    }
#endif

    int ok = 0;
    for (const Category& e : kCategories) {
        const char* got = gcName(u_charType(e.c));
        if (std::strcmp(got, e.gc) == 0) {
            ++ok;
        }
        else {
            std::printf("FAIL category U+%04X: got %s, want %s\n", static_cast<unsigned>(e.c), got,
                        e.gc);
            ++failures;
        }
    }
    std::printf("expect ok %d\n", ok);

    // Every code point: FNV-1a 64 over the category bytes; FreeCAD's two character classes.
    std::uint64_t h = 0xcbf29ce484222325ULL;
    long first = 0, later = 0, assigned = 0;
    for (UChar32 c = 0; c <= 0x10FFFF; ++c) {
        const int t = u_charType(c);
        h = (h ^ static_cast<std::uint8_t>(t)) * 0x100000001b3ULL;
        const bool letter = t == U_UPPERCASE_LETTER || t == U_LOWERCASE_LETTER
            || t == U_TITLECASE_LETTER || t == U_MODIFIER_LETTER || t == U_OTHER_LETTER
            || t == U_LETTER_NUMBER;
        const bool follow = letter || t == U_DECIMAL_DIGIT_NUMBER || t == U_NON_SPACING_MARK
            || t == U_COMBINING_SPACING_MARK || t == U_CONNECTOR_PUNCTUATION;
        first += letter ? 1 : 0;
        later += follow ? 1 : 0;
        assigned += t != U_UNASSIGNED ? 1 : 0;
    }
    std::printf("sweep %016llx assigned %ld name-start %ld name-later %ld\n",
                static_cast<unsigned long long>(h), assigned, first, later);

    for (const Ident& e : kIdents) {
        const std::string got = Base::Tools::getIdentifier(e.in);
        std::printf("ident %s -> %s\n", escape(e.in).c_str(), escape(got).c_str());
        if (got != e.out) {
            std::printf("FAIL ident %s: want %s\n", escape(e.in).c_str(), escape(e.out).c_str());
            ++failures;
        }
    }
    return failures == 0 ? 0 : 1;
}
