// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#ifndef BASE_READAHEAD_H
#define BASE_READAHEAD_H

#include <iosfwd>
#include <memory>
#include <string>
#include <vector>

#ifndef FC_GLOBAL_H
# include <FCGlobal.h>
#endif

// FISSION180: docs/fission180/core-patches.md #69

namespace Base
{

class Reader;

/** Files of a project archive, read by other threads while the main thread restores the rest.
 *
 * Nothing else changes: the main thread still goes through the files in their order, and gives each to
 * the object it belongs to (XMLReader::readFiles()). That object asks take() whether its file has been
 * read already. If not, it reads the file itself, with whatever it has to say about a broken one.
 */
class BaseExport ReadAhead
{
public:
    /** What is made of a file. Called in another thread: it may use nothing but the stream. It throws, or
     * returns null, when the file is not as it should be.
     */
    using Function = std::shared_ptr<void> (*)(std::istream& file);

    /// Files with this extension may be read ahead, by this function
    static void setFunction(const std::string& extension, Function function);

    /** Starts to read those of the files that may be. `archive` is the open zip file at `path`, and it
     * stands afterwards where it stood: what its table of contents says is asked of it, and a thread that
     * finds anything else at that path (the file was replaced meanwhile) gives nothing. `stream` is what
     * this thread reads the files of the archive from: only a file that comes from there is answered by
     * take(), and not one of the same name in another archive.
     */
    ReadAhead(
        const std::string& path,
        std::istream& archive,
        const std::istream& stream,
        const std::vector<std::string>& files
    );
    /// Stops. (A file that is being read is read to its end.)
    ~ReadAhead();

    ReadAhead(const ReadAhead&) = delete;
    ReadAhead(ReadAhead&&) = delete;
    ReadAhead& operator=(const ReadAhead&) = delete;
    ReadAhead& operator=(ReadAhead&&) = delete;

    /** What was made of the file that this reader stands at, waited for when a thread is at it. Null: read
     * it yourself. To be called by the thread that made this object, once for each file.
     */
    static std::shared_ptr<void> take(Reader& file);

private:
    class Private;
    std::unique_ptr<Private> d;
    ReadAhead* before;
};

}  // namespace Base

#endif  // BASE_READAHEAD_H
