// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest: ICU 75.1 (what FreeCAD desktop uses) against Qt 6.8.3's QChar (what
// core patch #23 uses on Android) for FreeCAD's object names. Built by
// tools/fission180/android/deps/icu/build.sh --compare-qchar, on the build machine, three times:
//   -DF180_PART_ICU   FreeCAD's getIdentifier, ICU version   (Base::Tools)
//   -DF180_PART_QT    FreeCAD's getIdentifier, QChar version (renamed F180QtBase::Tools)
//   -DF180_PART_MAIN  the comparison
// Output: the Unicode version each one implements; how many code points get a different general
// category, and how many a different FreeCAD answer (one-character name, and "a" + character);
// examples; the fixed names with malformed UTF-8.

#include <string>

namespace Base
{
struct Tools
{
    static std::string getIdentifier(const std::string& name);
};
}  // namespace Base
namespace F180QtBase
{
struct Tools
{
    static std::string getIdentifier(const std::string& name);
};
}  // namespace F180QtBase

#if defined(F180_PART_ICU)
#include <unicode/uchar.h>
#include <unicode/unistr.h>
#include <sstream>
#include "freecad_identifier_icu.inc"

#elif defined(F180_PART_QT)
#include <QChar>
#include <QList>
#include <QString>
#include <sstream>
#define Base F180QtBase
#include "freecad_identifier_qchar.inc"
#undef Base

#elif defined(F180_PART_MAIN)
#include <QChar>
#include <unicode/uchar.h>
#include <unicode/uversion.h>
#include <cstdio>
#include <cstring>

namespace
{
const char* icuName(int c)
{
    static const char* const names[] = {"Cn", "Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Me", "Mc", "Nd",
                                        "Nl", "No", "Zs", "Zl", "Zp", "Cc", "Cf", "Co", "Cs", "Pd",
                                        "Ps", "Pe", "Pc", "Po", "Sm", "Sc", "Sk", "So", "Pi", "Pf"};
    return (c >= 0 && c < 30) ? names[c] : "??";
}

const char* qtName(QChar::Category c)
{
    switch (c) {
        case QChar::Mark_NonSpacing: return "Mn";
        case QChar::Mark_SpacingCombining: return "Mc";
        case QChar::Mark_Enclosing: return "Me";
        case QChar::Number_DecimalDigit: return "Nd";
        case QChar::Number_Letter: return "Nl";
        case QChar::Number_Other: return "No";
        case QChar::Separator_Space: return "Zs";
        case QChar::Separator_Line: return "Zl";
        case QChar::Separator_Paragraph: return "Zp";
        case QChar::Other_Control: return "Cc";
        case QChar::Other_Format: return "Cf";
        case QChar::Other_Surrogate: return "Cs";
        case QChar::Other_PrivateUse: return "Co";
        case QChar::Other_NotAssigned: return "Cn";
        case QChar::Letter_Uppercase: return "Lu";
        case QChar::Letter_Lowercase: return "Ll";
        case QChar::Letter_Titlecase: return "Lt";
        case QChar::Letter_Modifier: return "Lm";
        case QChar::Letter_Other: return "Lo";
        case QChar::Punctuation_Connector: return "Pc";
        case QChar::Punctuation_Dash: return "Pd";
        case QChar::Punctuation_Open: return "Ps";
        case QChar::Punctuation_Close: return "Pe";
        case QChar::Punctuation_InitialQuote: return "Pi";
        case QChar::Punctuation_FinalQuote: return "Pf";
        case QChar::Punctuation_Other: return "Po";
        case QChar::Symbol_Math: return "Sm";
        case QChar::Symbol_Currency: return "Sc";
        case QChar::Symbol_Modifier: return "Sk";
        case QChar::Symbol_Other: return "So";
    }
    return "??";
}

std::string utf8(char32_t c)
{
    std::string s;
    if (c < 0x80) {
        s += static_cast<char>(c);
    }
    else if (c < 0x800) {
        s += static_cast<char>(0xC0 | (c >> 6));
        s += static_cast<char>(0x80 | (c & 0x3F));
    }
    else if (c < 0x10000) {
        s += static_cast<char>(0xE0 | (c >> 12));
        s += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
        s += static_cast<char>(0x80 | (c & 0x3F));
    }
    else {
        s += static_cast<char>(0xF0 | (c >> 18));
        s += static_cast<char>(0x80 | ((c >> 12) & 0x3F));
        s += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
        s += static_cast<char>(0x80 | (c & 0x3F));
    }
    return s;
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

const char* qtUnicodeVersion()
{
    switch (QChar::currentUnicodeVersion()) {
        case QChar::Unicode_15_0: return "15.0";
        case QChar::Unicode_15_1: return "15.1";
        case QChar::Unicode_16_0: return "16.0";
        default: return "other";
    }
}
}  // namespace

int main()
{
    UVersionInfo v;
    char uni[U_MAX_VERSION_STRING_LENGTH];
    u_getUnicodeVersion(v);
    u_versionToString(v, uni);
    std::printf("ICU %s: Unicode %s; Qt %s: Unicode %s\n", U_ICU_VERSION, uni, qVersion(),
                qtUnicodeVersion());

    long catDiff = 0, catDiffIcuUnassigned = 0, idDiff1 = 0, idDiff2 = 0, shown = 0;
    // Category differences, by pair of categories (ICU -> Qt).
    long pairs[30][30] = {};
    for (char32_t c = 0; c <= 0x10FFFF; ++c) {
        const int ic = u_charType(static_cast<UChar32>(c));
        const char* in = icuName(ic);
        const char* qn = qtName(QChar::category(c));
        if (std::strcmp(in, qn) != 0) {
            ++catDiff;
            catDiffIcuUnassigned += ic == U_UNASSIGNED ? 1 : 0;
            if (ic != U_UNASSIGNED) {
                std::printf("  changed U+%04X: ICU %s, Qt %s\n", static_cast<unsigned>(c), in, qn);
            }
            for (int q = 0; q < 30; ++q) {
                if (std::strcmp(icuName(q), qn) == 0) {
                    ++pairs[ic][q];
                }
            }
        }
        if (c >= 0xD800 && c <= 0xDFFF) {
            continue;  // surrogates cannot be in UTF-8
        }
        const std::string one = utf8(c);
        const std::string two = "a" + one;
        const std::string i1 = Base::Tools::getIdentifier(one);
        const std::string q1 = F180QtBase::Tools::getIdentifier(one);
        const std::string i2 = Base::Tools::getIdentifier(two);
        const std::string q2 = F180QtBase::Tools::getIdentifier(two);
        idDiff1 += i1 != q1 ? 1 : 0;
        idDiff2 += i2 != q2 ? 1 : 0;
        if ((i1 != q1 || i2 != q2) && shown < 12) {
            ++shown;
            std::printf("  example U+%04X (%s in ICU, %s in Qt): name \"%s\" -> ICU %s, QChar %s\n",
                        static_cast<unsigned>(c), in, qn, escape(one).c_str(), escape(i1).c_str(),
                        escape(q1).c_str());
        }
    }
    std::printf("code points with a different general category: %ld (%ld of them unassigned in ICU)\n",
                catDiff, catDiffIcuUnassigned);
    for (int a = 0; a < 30; ++a) {
        for (int b = 0; b < 30; ++b) {
            if (pairs[a][b]) {
                std::printf("    ICU %s -> Qt %s: %ld\n", icuName(a), icuName(b), pairs[a][b]);
            }
        }
    }
    std::printf("code points where FreeCAD's name differs: one-character name %ld, \"a\"+character %ld\n",
                idDiff1, idDiff2);

    const char* const malformed[] = {"a\xFF\xFE" "b", "a\xE2\x82", "\xED\xA0\x80z", "\xC0\xAFx",
                                     "x\xF4\x90\x80\x80y"};
    for (const char* s : malformed) {
        std::printf("  malformed %s -> ICU %s, QChar %s\n", escape(s).c_str(),
                    escape(Base::Tools::getIdentifier(s)).c_str(),
                    escape(F180QtBase::Tools::getIdentifier(s)).c_str());
    }
    return 0;
}
#endif
