// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #53)

#include <algorithm>
#include <array>
#include <cctype>
#include <cstring>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <string>

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/ElementMap.h>
#include <App/ElementNamingUtils.h>
#include <App/MappedElement.h>
#include <App/PropertyLinks.h>
#include <App/StringHasher.h>
#include <Base/Exception.h>

#include "CopyNames.h"
#include "PropertyTopoShape.h"
#include "TopoShape.h"

namespace
{

/// A name that cannot be written anew
struct NotKnown
{
};

/** Writes element names anew with other object numbers.
 *
 * A name is text with three kinds of numbers in it, all hexadecimal: "#1b:3" stands for text that is kept in
 * the document's string table under the number 1b (and there again may hold such numbers), ";:H5c2:7,F" says
 * that the object with the number 5c2 made it, and that the 7 characters before belong to that.
 */
class Rewriter
{
public:
    Rewriter(const std::map<long, long>& numbers, App::StringHasherRef from, App::StringHasherRef to)
        : numbers(numbers)
        , from(std::move(from))
        , to(std::move(to))
    {}

    /// Notes the table entries a name needs, for makeAll()
    void need(const Data::MappedName& name, const Data::ElementIDRefs& ids)
    {
        need(name.dataBytes());
        need(name.postfixBytes());
        for (const auto& one : ids) {
            need(one);
        }
    }

    /** Makes all entries that were asked for, in the order the old ones were made in.
     *
     * Where an element could have several names, FreeCAD takes the one with the lowest number in it. So the
     * new numbers must be in the order of the old ones, or computing the copy would choose otherwise.
     */
    void makeAll()
    {
        for (const auto& [key, old] : needed) {
            try {
                rewrite(old);
            }
            catch (const NotKnown&) {
                continue;  // (met again by the shape that needs it, which stays without names)
            }
        }
    }

    /** Writes the names again, now with the numbers that mean nothing where they tell two names apart.
     *
     * "#94:7" may stand for the same text as "#94", when that is no text with a number at its end (names from
     * before #54). Computing the copy gives both the same name then, and FreeCAD makes one of them another.
     */
    void keepApart()
    {
        apart = true;
        known.clear();
        makeAll();
    }

    Data::MappedName rewrite(const Data::MappedName& name)
    {
        QByteArray data = name.dataBytes();
        QByteArray postfix = name.postfixBytes();
        rewrite(data, postfix);
        return make(data, postfix);
    }

    App::StringIDRef rewrite(const App::StringIDRef& old)
    {
        const auto key = std::make_pair(old.value(), old.getIndex());
        auto it = known.find(key);
        if (it != known.end()) {
            return it->second;
        }
        App::StringIDRef made = remake(old);
        known.emplace(key, made);
        return made;
    }

private:
    void need(const App::StringIDRef& old)
    {
        if (!old || !needed.emplace(std::make_pair(old.value(), old.getIndex()), old).second) {
            return;
        }
        need(old.deref().data());
        need(old.deref().postfix());
        for (const auto& one : old.relatedIDs()) {
            need(one);
        }
    }

    /// The entries a text names
    void need(const QByteArray& text)
    {
        if (!from) {
            return;
        }
        for (int i = 0; i < static_cast<int>(text.size()); ++i) {
            if (text[i] == '#') {
                ++i;
                need(entryAt(text, i));
                --i;
            }
        }
    }

    static bool isDigit(char one)
    {
        return std::isxdigit(static_cast<unsigned char>(one)) != 0;
    }

    /// The old table's entry for the number at i ("1b" or "1b:3"), nothing if there is none; i is behind it then
    App::StringIDRef entryAt(const QByteArray& text, int& i) const
    {
        const int size = static_cast<int>(text.size());
        const auto number = [&]() {
            const int begin = i;
            while (i < size && isDigit(text[i])) {
                ++i;
            }
            return text.mid(begin, i - begin).toLong(nullptr, 16);  // (0 for no number)
        };
        const long id = number();
        int index = 0;
        if (i + 1 < size && text[i] == ':' && isDigit(text[i + 1])) {
            ++i;
            index = static_cast<int>(number());
        }
        return from ? from->getID(id, index) : App::StringIDRef();
    }

    static Data::MappedName make(const QByteArray& data, const QByteArray& postfix)
    {
        Data::MappedName res(data);
        if (!postfix.isEmpty()) {
            res += postfix;
        }
        return res;
    }

    /// "#94:": a number belongs behind it, which only the reference has (isPrefixIDIndex() does not know all)
    static bool endsInIndex(const App::StringID& entry)
    {
        return entry.data().startsWith('#') && entry.data().endsWith(':');
    }

    /// The new table's entry for one of the old table, made from the parts the old one was made from
    /// (StringHasher::getID(const MappedName&, ...) takes them apart)
    App::StringIDRef remake(const App::StringIDRef& old)
    {
        const App::StringID& entry = old.deref();
        if (!entry.isFromSameHasher(from) || entry.isHashed() || entry.isBinary()) {
            throw NotKnown();
        }
        QVector<App::StringIDRef> related = entry.relatedIDs();
        QByteArray data = entry.data();
        QByteArray postfix = entry.postfix();
        if (entry.isPostfixEncoded()) {
            if (related.isEmpty() || related[0].deref().isHashed()) {
                throw NotKnown();
            }
            postfix = related[0].deref().data();
            related.removeFirst();
        }
        // (a reference without an index means the entry itself: any index finds it, and is left out below)
        const int index = old.getIndex() != 0 ? old.getIndex() : 1;
        if (entry.isIndexed()) {
            if (related.isEmpty()) {
                throw NotKnown();
            }
            related.removeFirst();
            data += QByteArray::number(index);
        }
        else if (endsInIndex(entry)) {
            data += QByteArray::number(index, 16);
        }
        rewrite(data, postfix);
        QVector<App::StringIDRef> others;
        others.reserve(related.size());
        for (const auto& one : related) {
            others.push_back(rewrite(one));
        }
        if (postfix.isEmpty() && others.isEmpty()) {
            return kept(old, to->getID(data, App::StringHasher::Option::None));
        }
        const App::StringIDRef made = to->getID(make(data, postfix), others);
        if (old.getIndex() != 0 && (made.deref().isIndexed() || endsInIndex(made.deref()))) {
            return made;
        }
        // for a new entry "g1v2" or "#d2" getID also returned the number at its end (before #54), which means
        // nothing, and computing the copy will not have it: so without it here
        return kept(old, to->getID(made.value()));
    }

    /// The new entry, with the number of the old reference if keepApart() was asked for and it is needed
    App::StringIDRef kept(const App::StringIDRef& old, const App::StringIDRef& made) const
    {
        if (!apart || old.getIndex() == 0) {
            return made;
        }
        const auto first = needed.lower_bound(std::make_pair(old.value(), 0));
        const auto last = needed.upper_bound(std::make_pair(old.value(), std::numeric_limits<int>::max()));
        return std::distance(first, last) > 1 ? App::StringIDRef(made, old.getIndex()) : made;
    }

    /// Rewrites the two parts of a name in place
    void rewrite(QByteArray& data, QByteArray& postfix)
    {
        const QByteArray text = data + postfix;
        const int size = static_cast<int>(text.size());
        const int split = static_cast<int>(data.size());
        std::vector<int> moved(size + 1);  // where a character of the old text is in the new one
        QByteArray res;
        res.reserve(size + 16);
        int newSplit = -1;
        const auto digits = [&](int& i) {
            const int begin = i;
            while (i < size && isDigit(text[i])) {
                moved[i] = static_cast<int>(res.size());
                ++i;
            }
            return text.mid(begin, i - begin);
        };
        const auto number = [](const QByteArray& hex) {
            bool ok = false;
            const long value = hex.toLong(&ok, 16);
            if (!ok) {
                throw NotKnown();
            }
            return value;
        };
        const int tagSize = static_cast<int>(Data::POSTFIX_TAG_SIZE);
        int i = 0;
        while (i < size) {
            const int start = i;
            moved[i] = static_cast<int>(res.size());
            if (text[i] == '#') {
                ++i;
                const App::StringIDRef old = entryAt(text, i);
                if (!old) {
                    throw NotKnown();
                }
                std::fill(moved.begin() + start, moved.begin() + i, static_cast<int>(res.size()));
                res += rewrite(old).toString().c_str();
            }
            else if (std::strncmp(text.constData() + i, Data::POSTFIX_TAG, tagSize) == 0) {
                for (int k = 0; k < tagSize; ++k) {
                    moved[i++] = static_cast<int>(res.size());
                }
                bool negative = false;
                if (i < size && text[i] == '-') {
                    negative = true;
                    moved[i++] = static_cast<int>(res.size());
                }
                const QByteArray tag = digits(i);
                const int length = static_cast<int>(res.size());  // where this mark begins
                res += Data::POSTFIX_TAG;
                if (negative) {
                    res += '-';
                }
                if (!tag.isEmpty()) {
                    auto it = numbers.find(number(tag));
                    res += it == numbers.end() ? tag : QByteArray::number(static_cast<qlonglong>(it->second), 16);
                }
                if (i < size && text[i] == ':') {
                    moved[i++] = static_cast<int>(res.size());
                    const long before = number(digits(i));
                    if (before > start) {
                        throw NotKnown();
                    }
                    res += ':';
                    res += QByteArray::number(length - moved[start - before], 16);
                }
                if (i >= size || text[i] != ',') {
                    throw NotKnown();
                }
            }
            else if (std::strncmp(text.constData() + i, Data::POSTFIX_DECIMAL_TAG, 3) == 0
                     || std::strncmp(text.constData() + i, Data::POSTFIX_EXTERNAL_TAG, 3) == 0) {
                throw NotKnown();  // names of an older FreeCAD, or of another document's objects
            }
            else {
                res += text[i++];
            }
            if (newSplit < 0 && i >= split) {
                if (i > split && start < split) {
                    throw NotKnown();  // the two parts meet in the middle of a number
                }
                newSplit = i == split ? static_cast<int>(res.size()) : moved[split];
            }
        }
        if (newSplit < 0) {
            newSplit = static_cast<int>(res.size());
        }
        data = res.left(newSplit);
        postfix = res.mid(newSplit);
    }

    const std::map<long, long>& numbers;
    App::StringHasherRef from;
    App::StringHasherRef to;
    bool apart = false;
    std::map<std::pair<long, int>, App::StringIDRef> known;   // old number -> new entry
    std::map<std::pair<long, int>, App::StringIDRef> needed;  // by the old number, lowest first
};

/// Calls what(element, name, ids) for all names of a shape, until it returns false
template<class What>
bool eachName(const Part::TopoShape& shape, What what)
{
    for (const auto type : {TopAbs_VERTEX, TopAbs_EDGE, TopAbs_FACE}) {
        const std::string& kind = Part::TopoShape::shapeName(type);  // (IndexedName keeps the pointer)
        const int count = static_cast<int>(shape.countSubShapes(type));
        for (int i = 1; i <= count; ++i) {
            const auto element = Data::IndexedName::fromConst(kind.c_str(), i);
            for (const auto& [name, ids] : shape.getElementMappedNames(element)) {
                if (!what(element, name, ids)) {
                    return false;
                }
            }
        }
    }
    return true;
}

/// One shape of a copy
struct Work
{
    const Part::PropertyPartShape* original;
    Part::PropertyPartShape* target;
    Part::TopoShape named;  // the target's shape, to be named
    Rewriter* rewriter;
};

/// The shapes of a copy that need names. False if one of them can have none
bool collect(const App::DocumentObject* source, App::DocumentObject* copy, std::vector<Work>& work)
{
    std::vector<App::Property*> properties;
    source->getPropertyList(properties);
    for (const auto property : properties) {
        const auto original = freecad_cast<Part::PropertyPartShape*>(property);
        if (!original || original->getValue().IsNull()) {
            continue;
        }
        const Part::TopoShape& shape = original->getShape();
        if (shape.getElementMapSize() == 0) {  // (a datum plane, a shape without a history: as good without)
            continue;
        }
        const auto target = freecad_cast<Part::PropertyPartShape*>(copy->getPropertyByName(property->getName()));
        const std::string version = original->getElementMapVersion(true);  // (empty: named by this program)
        if (!target || target->getValue().IsNull()
            || (!version.empty() && version != source->getElementMapVersion(original, false))) {
            return false;
        }
        const Part::TopoShape other = target->getShape();
        for (const auto type : {TopAbs_VERTEX, TopAbs_EDGE, TopAbs_FACE}) {
            if (shape.countSubShapes(type) != other.countSubShapes(type)) {
                return false;
            }
        }
        App::StringHasherRef to;
        if (shape.Hasher) {  // (none: a simple sketch, whose names need no table)
            to = copy->getDocument()->getStringHasher();
        }
        work.push_back({original, target, Part::TopoShape(copy->getID(), to, target->getValue()), nullptr});
    }
    return true;
}

/// Gives a shape the names of its original. False if one cannot be written anew. `twins` is set if two of them
/// came out as the same one
bool nameLike(const Part::TopoShape& original, Part::TopoShape& shape, Rewriter& rewriter, bool& twins)
{
    shape.resetElementMap(std::make_shared<Data::ElementMap>());
    try {
        return eachName(original, [&](const auto& element, const auto& name, const auto& ids) {
            const Data::MappedName newName = rewriter.rewrite(name);
            Data::ElementIDRefs newIDs;
            newIDs.reserve(ids.size());
            for (const auto& one : ids) {
                newIDs.push_back(rewriter.rewrite(one));
            }
            // (another name comes back when two elements would have the same one)
            if (shape.setElementName(element, newName, shape.Tag, &newIDs) != newName) {
                twins = true;
                return false;
            }
            return true;
        });
    }
    catch (const NotKnown&) {
        return false;
    }
    catch (const Base::Exception& e) {
        e.reportException();
        return false;
    }
}

}  // namespace

std::vector<bool> Part::copyElementNames(
    const std::vector<std::pair<App::DocumentObject*, App::DocumentObject*>>& pairs
)
{
    std::map<long, long> numbers;
    for (const auto& [source, copy] : pairs) {
        numbers[source->getID()] = copy->getID();
    }
    std::map<std::pair<App::StringHasher*, App::StringHasher*>, std::unique_ptr<Rewriter>> rewriters;
    std::vector<bool> done;
    std::vector<std::vector<Work>> work(pairs.size());
    done.reserve(pairs.size());
    for (std::size_t i = 0; i < pairs.size(); ++i) {
        const auto& [source, copy] = pairs[i];
        // (an object paired with itself: nothing to do, and it must not be named from itself)
        done.push_back(source != copy && collect(source, copy, work[i]));
        if (!done[i]) {
            continue;
        }
        for (Work& one : work[i]) {
            const App::StringHasherRef& from = one.original->getShape().Hasher;
            auto& rewriter = rewriters[{from ? &*from : nullptr, one.named.Hasher ? &*one.named.Hasher : nullptr}];
            if (!rewriter) {
                rewriter = std::make_unique<Rewriter>(numbers, from, one.named.Hasher);
            }
            one.rewriter = rewriter.get();
            eachName(one.original->getShape(), [&](const auto&, const auto& name, const auto& ids) {
                one.rewriter->need(name, ids);
                return true;
            });
        }
    }
    for (auto& [tables, rewriter] : rewriters) {
        rewriter->makeAll();
    }
    const std::vector<bool> collected = done;
    bool twins = false;
    const auto nameAll = [&]() {
        done = collected;
        for (std::size_t i = 0; i < pairs.size(); ++i) {
            for (Work& one : work[i]) {
                done[i] = done[i] && nameLike(one.original->getShape(), one.named, *one.rewriter, twins);
            }
        }
    };
    nameAll();
    if (twins) {  // (all of them again: a step's names are made of those of the steps before)
        for (auto& [tables, rewriter] : rewriters) {
            rewriter->keepApart();
        }
        nameAll();
    }
    for (std::size_t i = 0; i < pairs.size(); ++i) {
        if (done[i]) {
            for (Work& one : work[i]) {
                one.target->takeNames(one.named);
            }
        }
    }
    // what refers to a face or edge of a copy keeps its name with it, as after computing the copy
    for (std::size_t i = 0; i < pairs.size(); ++i) {
        if (done[i]) {
            App::PropertyLinkBase::updateElementReferences(pairs[i].second);
        }
    }
    return done;
}
