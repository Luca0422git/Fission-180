// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#include <algorithm>
#include <condition_variable>
#include <cstdint>
#include <istream>
#include <locale>
#include <map>
#include <mutex>
#include <streambuf>
#include <thread>
#include <unordered_map>
#include <zlib.h>

#if defined(__ANDROID__)
# include <sys/resource.h>
# include <unistd.h>
#endif

#include "FileInfo.h"
#include "ReadAhead.h"
#include "Reader.h"
#include "Stream.h"

// FISSION180: docs/fission180/core-patches.md #69

using namespace Base;

namespace
{

#if defined(__ANDROID__)
/// (On a headset one more thread draws the picture that follows the head, and it must not miss a frame
/// while a design is opened: few threads, and it goes before them)
constexpr unsigned MostThreads = 2;
constexpr std::uint64_t MostAhead = std::uint64_t(16) << 20U;

void stepBack()
{
    setpriority(PRIO_PROCESS, static_cast<id_t>(gettid()), 10);  // ("background"; no harm if refused)
}
#else
/// More threads than this gain nothing: the main thread has its own work with each file
constexpr unsigned MostThreads = 6;
/// So many bytes, unpacked, may be read and not taken yet: how far the threads get ahead of the main one
constexpr std::uint64_t MostAhead = std::uint64_t(64) << 20U;

void stepBack()
{}
#endif

std::map<std::string, ReadAhead::Function>& functions()
{
    static std::map<std::string, ReadAhead::Function> all;
    return all;
}

/// The one that take() asks. (One for each thread that opens designs.)
thread_local ReadAhead* current = nullptr;

/// A file of the archive, as its table of contents describes it
struct Entry
{
    std::string name;
    unsigned method {};
    std::uint32_t checksum {};
    std::uint32_t packed {};
    std::uint32_t size {};
    std::uint32_t offset {};
};

std::uint32_t number(const char* from, int bytes)
{
    std::uint32_t res = 0;
    for (int i = bytes - 1; i >= 0; --i) {
        res = (res << 8U) | static_cast<unsigned char>(from[i]);
    }
    return res;
}

bool readAt(std::istream& archive, std::uint64_t place, std::string& into)
{
    archive.clear();
    archive.seekg(static_cast<std::streamoff>(place));
    return archive.read(into.data(), static_cast<std::streamsize>(into.size())).good();
}

/// Puts a stream back to where it stood
class Bookmark
{
public:
    explicit Bookmark(std::istream& stream)
        : stream(stream)
        , state(stream.rdstate())
        , place(stream.rdbuf()->pubseekoff(0, std::ios::cur, std::ios::in))
    {}
    ~Bookmark()
    {
        stream.rdbuf()->pubseekpos(place, std::ios::in);
        stream.clear(state);
    }

    Bookmark(const Bookmark&) = delete;
    Bookmark(Bookmark&&) = delete;
    Bookmark& operator=(const Bookmark&) = delete;
    Bookmark& operator=(Bookmark&&) = delete;

private:
    std::istream& stream;
    std::ios::iostate state;
    std::streampos place;
};

/// The table of contents at the end of a zip file. Empty when it is not plain and whole.
std::vector<Entry> contents(std::istream& archive)
{
    constexpr std::uint32_t TooBig = 0xffffffff;  // (the numbers stand elsewhere, as zip64)
    const Bookmark here(archive);
    archive.clear();
    archive.seekg(0, std::ios::end);
    const auto length = static_cast<std::uint64_t>(std::max<std::streamoff>(archive.tellg(), 0));
    std::string end(static_cast<std::size_t>(std::min<std::uint64_t>(length, 22 + 65535)), '\0');
    if (end.size() < 22 || !readAt(archive, length - end.size(), end)) {
        return {};
    }
    const std::size_t at = end.rfind("PK\x05\x06", end.size() - 22);
    if (at == std::string::npos) {
        return {};
    }
    const std::uint32_t count = number(&end[at + 10], 2);
    std::string table(number(&end[at + 12], 4), '\0');
    const std::uint32_t start = number(&end[at + 16], 4);
    if (count == 0xffff || start == TooBig || std::uint64_t(start) + table.size() > length
        || !readAt(archive, start, table)) {
        return {};
    }
    std::vector<Entry> res;
    std::size_t pos = 0;
    while (res.size() < count) {
        if (pos + 46 > table.size() || table.compare(pos, 4, "PK\x01\x02") != 0) {
            return {};
        }
        const char* head = &table[pos];
        const std::size_t name = number(head + 28, 2);
        const std::size_t rest = number(head + 30, 2) + number(head + 32, 2);
        if (pos + 46 + name + rest > table.size()) {
            return {};
        }
        res.push_back({
            table.substr(pos + 46, name),
            number(head + 10, 2),
            number(head + 16, 4),
            number(head + 20, 4),
            number(head + 24, 4),
            number(head + 42, 4),
        });
        if (res.back().packed == TooBig || res.back().size == TooBig || res.back().offset == TooBig) {
            return {};
        }
        pos += 46 + name + rest;
    }
    return res;
}

bool unpack(std::istream& archive, const Entry& entry, std::string& into)
{
    constexpr unsigned Stored = 0;
    std::string head(30, '\0');
    if (!readAt(archive, entry.offset, head) || head.compare(0, 4, "PK\x03\x04") != 0) {
        return false;
    }
    const std::uint64_t place = std::uint64_t(entry.offset) + head.size() + number(&head[26], 2)
        + number(&head[28], 2);
    std::string packed(entry.packed, '\0');
    if (!readAt(archive, place, packed)) {
        return false;
    }
    if (entry.method == Stored) {
        into = std::move(packed);
    }
    else {
        into.assign(entry.size, '\0');
        z_stream zip {};
        if (inflateInit2(&zip, -MAX_WBITS) != Z_OK) {
            return false;
        }
        zip.next_in = reinterpret_cast<Bytef*>(packed.data());  // NOLINT
        zip.avail_in = static_cast<uInt>(packed.size());
        zip.next_out = reinterpret_cast<Bytef*>(into.data());  // NOLINT
        zip.avail_out = static_cast<uInt>(into.size());
        const int state = inflate(&zip, Z_FINISH);
        const bool whole = state == Z_STREAM_END && zip.total_out == entry.size;
        inflateEnd(&zip);
        if (!whole) {
            return false;
        }
    }
    const auto* bytes = reinterpret_cast<const Bytef*>(into.data());  // NOLINT
    return into.size() == entry.size
        && crc32(crc32(0, nullptr, 0), bytes, static_cast<uInt>(into.size())) == entry.checksum;
}

/// A text in memory to read from, without the copy that std::istringstream makes of it
class Memory: public std::streambuf
{
public:
    explicit Memory(std::string& text)
    {
        setg(text.data(), text.data(), text.data() + text.size());
    }

protected:
    pos_type seekoff(off_type by, std::ios_base::seekdir from, std::ios_base::openmode) override
    {
        const off_type start = from == std::ios_base::beg ? 0
            : from == std::ios_base::cur                  ? gptr() - eback()
                                                          : egptr() - eback();
        const off_type to = start + by;
        if (to < 0 || to > egptr() - eback()) {
            return pos_type(off_type(-1));
        }
        setg(eback(), eback() + to, egptr());
        return pos_type(to);
    }

    pos_type seekpos(pos_type to, std::ios_base::openmode which) override
    {
        return seekoff(off_type(to), std::ios_base::beg, which);
    }
};

}  // namespace

class ReadAhead::Private
{
public:
    enum class State
    {
        Waiting,
        AtIt,
        Done
    };

    struct Task
    {
        Entry entry;
        Function function;
        State state {State::Waiting};
        bool left {false};  // (nobody will take it any more)
        std::shared_ptr<void> result;
    };

    std::string path;
    const std::istream* stream {nullptr};
    std::vector<Task> tasks;  // (in the order in which they are taken)
    std::unordered_map<std::string, std::size_t> byName;
    std::size_t next {0};       // the first one that no thread has looked at
    std::size_t open {0};       // the first one that may still be taken
    std::uint64_t ahead {0};    // the bytes that are read, or being read, and not taken
    std::mutex mutex;           // for all of these
    std::condition_variable done;
    std::condition_variable room;
    std::vector<std::thread> threads;

    /// The next one to read, if there is one and if it may be read already
    bool mayGoOn()
    {
        while (next < tasks.size() && tasks[next].state != State::Waiting) {
            ++next;
        }
        return next >= tasks.size() || ahead == 0 || ahead + tasks[next].entry.size <= MostAhead;
    }

    void work()
    {
        stepBack();
        Base::ifstream file(FileInfo(path), std::ios::in | std::ios::binary);
        std::unique_lock<std::mutex> lock(mutex);
        while (true) {
            room.wait(lock, [this] { return mayGoOn(); });
            if (next >= tasks.size()) {
                return;
            }
            Task& task = tasks[next++];
            task.state = State::AtIt;
            ahead += task.entry.size;
            lock.unlock();
            std::shared_ptr<void> result;
            try {
                std::string text;
                if (unpack(file, task.entry, text)) {
                    Memory memory(text);
                    std::istream stream(&memory);
                    stream.imbue(std::locale::classic());  // (as XMLReader does)
                    result = task.function(stream);
                }
            }
            catch (...) {
                // (whoever takes it reads the file again, and says what is wrong with it)
                result.reset();
            }
            lock.lock();
            task.state = State::Done;
            if (task.left) {
                ahead -= task.entry.size;
                room.notify_all();
            }
            else {
                task.result = std::move(result);
            }
            done.notify_all();
        }
    }

    /// Of what stands before this one, nothing will be taken any more
    void leaveUntil(std::size_t index)
    {
        for (; open < index; ++open) {
            Task& task = tasks[open];
            if (task.state == State::Done && task.result) {
                task.result.reset();
            }
            leave(task);
        }
    }

    void leave(Task& task)
    {
        if (task.left) {
            return;
        }
        task.left = true;
        if (task.state == State::Waiting) {
            task.state = State::Done;  // (it was never counted)
        }
        else if (task.state == State::Done) {
            ahead -= task.entry.size;
        }
    }

    void stop()
    {
        {
            const std::lock_guard<std::mutex> lock(mutex);
            next = tasks.size();
        }
        room.notify_all();
        for (std::thread& thread : threads) {
            thread.join();
        }
        threads.clear();
    }
};

void ReadAhead::setFunction(const std::string& extension, Function function)
{
    functions()[extension] = function;
}

ReadAhead::ReadAhead(
    const std::string& path,
    std::istream& archive,
    const std::istream& stream,
    const std::vector<std::string>& files
)
    : d(std::make_unique<Private>())
    , before(current)
{
    current = this;
    d->stream = &stream;
    const unsigned cores = std::thread::hardware_concurrency();  // (one is for the main thread)
    if (cores < 2 || functions().empty()) {
        return;
    }
    try {
        d->path = path;
        std::unordered_map<std::string, Entry> entries;
        for (Entry& entry : contents(archive)) {
            const std::string name = entry.name;
            const auto [it, isNew] = entries.emplace(name, std::move(entry));
            if (!isNew) {
                it->second.size = 0;  // (twice the same name: not to be told which one is meant)
            }
        }
        for (const std::string& name : files) {
            const auto function = functions().find(name.substr(name.rfind('.') + 1));
            const auto entry = entries.find(name);
            if (function != functions().end() && entry != entries.end() && entry->second.size > 0
                && entry->second.size <= MostAhead) {
                d->tasks.push_back(
                    {std::move(entry->second), function->second, Private::State::Waiting, false, {}}
                );
                entries.erase(entry);
            }
        }
        for (std::size_t i = 0; i < d->tasks.size(); ++i) {
            d->byName.emplace(d->tasks[i].entry.name, i);
        }
        if (d->tasks.size() < 2) {
            return;
        }
        const std::size_t count
            = std::min<std::size_t>(std::min(cores - 1, MostThreads), d->tasks.size());
        while (d->threads.size() < count) {
            d->threads.emplace_back([this] { d->work(); });
        }
    }
    catch (const std::exception&) {
        // (no thread to be had, no memory: what is not read ahead is read as ever)
    }
}

ReadAhead::~ReadAhead()
{
    d->stop();
    current = before;
}

std::shared_ptr<void> ReadAhead::take(Reader& file)
{
    if (!current || current->d->stream != &file.getStream()) {
        return {};
    }
    Private& d = *current->d;
    const auto it = d.byName.find(file.getFileName());
    if (it == d.byName.end()) {
        return {};
    }
    Private::Task& task = d.tasks[it->second];
    std::unique_lock<std::mutex> lock(d.mutex);
    if (task.left) {
        return {};
    }
    d.leaveUntil(it->second);
    if (task.state != Private::State::Waiting) {
        d.done.wait(lock, [&task] { return task.state == Private::State::Done; });
    }
    std::shared_ptr<void> result = std::move(task.result);
    d.leave(task);  // (null, and one that waited: the main thread reads it)
    lock.unlock();
    d.room.notify_all();
    return result;
}
