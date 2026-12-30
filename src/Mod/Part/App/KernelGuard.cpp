// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

/* FISSION180: a crash inside OpenCASCADE is a failed step, not the end of the program
 * (docs/fission180/core-patches.md #61).
 *
 * OpenCASCADE has its own way for that on Linux: OCC_CATCH_SIGNALS notes a place (setjmp), and its
 * signal handler jumps back to the nearest one, from where a C++ exception is thrown. Its own
 * algorithms have such places inside. Its handler (OSD::SetSignal) is for the whole program though,
 * and ends the program with exit(1) when there is no place to go to: the crash log would see nothing.
 *
 * This handler is there only while a kernelCall() runs, and it jumps only when it is sure that
 * nothing but the kernel is left out by it. The stack is walked at the crash: from there to the
 * kernelCall() of that thread every function has to belong to OpenCASCADE or to the caller's own
 * library. Never over Python, Qt or malloc (which may hold a lock, or have a broken heap). The
 * threads OpenCASCADE computes in have such places of their own; there it has to be the kernel down
 * to the start of the thread. Whatever is not so, or not sure, goes to the handler that was there
 * before, as if this one did not exist.
 */

// Before any header of OpenCASCADE, and only here: without it OCC_CATCH_SIGNALS is nothing
#ifndef OCC_CONVERT_SIGNALS
# define OCC_CONVERT_SIGNALS
#endif

#include <FCConfig.h>

#if defined(FC_OS_LINUX)

# include <array>
# include <atomic>
# include <csetjmp>
# include <csignal>
# include <cstdint>
# include <cstring>
# include <iterator>
# include <mutex>

# include <link.h>
# include <pthread.h>
# include <sched.h>
# include <ucontext.h>
# include <unwind.h>

# include <OSD_SIGBUS.hxx>
# include <OSD_SIGSEGV.hxx>
# include <Standard_ErrorHandler.hxx>
# include <Standard_NumericError.hxx>

# include <Base/Console.h>

# include "KernelGuard.h"

namespace
{

constexpr const char* message = "The geometry kernel crashed while it computed this";

uintptr_t thisThread()
{
    return (uintptr_t)pthread_self();  // NOLINT (a number on Linux, a pointer elsewhere)
}

// -- where the kernel's code lies ----------------------------------------------------------------------

enum class Code
{
    Other,
    Kernel,  // OpenCASCADE
    Caller,  // a library that has kernelCall()s
    System,  // the C library: a thread starts there
};

struct Library
{
    uintptr_t begin, end;
    Code code;
};

// Only ever added to: the handler reads it without a lock. (Neither FreeCAD nor OpenCASCADE unloads.)
std::array<Library, 512> libraries;
std::atomic<int> libraryCount {0};

Code codeAt(uintptr_t address)
{
    const int count = libraryCount.load(std::memory_order_acquire);
    for (int i = 0; i < count; ++i) {
        if (address >= libraries[i].begin && address < libraries[i].end) {
            return libraries[i].code;
        }
    }
    return Code::Other;
}

struct Search
{
    std::array<uintptr_t, 2> callers;  // an address in each
    unsigned long long loaded {0};
};

int addLibrary(dl_phdr_info* info, size_t size, void* data)
{
    auto* search = static_cast<Search*>(data);
    if (size >= offsetof(dl_phdr_info, dlpi_adds) + sizeof(info->dlpi_adds)) {
        search->loaded = info->dlpi_adds;
    }
    const char* path = info->dlpi_name ? info->dlpi_name : "";
    const char* slash = std::strrchr(path, '/');
    const char* name = slash ? slash + 1 : path;

    auto starts = [name](const char* with) { return std::strncmp(name, with, std::strlen(with)) == 0; };
    Code code = starts("libTK")                                                 ? Code::Kernel
        : starts("libc.so") || starts("libpthread.so") || starts("libpthread-") ? Code::System
                                                                                : Code::Other;
    for (int i = 0; i < info->dlpi_phnum; ++i) {
        const auto& part = info->dlpi_phdr[i];
        if (part.p_type != PT_LOAD || (part.p_flags & PF_X) == 0) {
            continue;
        }
        const uintptr_t begin = info->dlpi_addr + part.p_vaddr;
        const uintptr_t end = begin + part.p_memsz;
        Code what = code;
        for (const uintptr_t caller : search->callers) {
            if (caller >= begin && caller < end) {
                what = Code::Caller;
            }
        }
        const int count = libraryCount.load(std::memory_order_relaxed);
        if (what != Code::Other && codeAt(begin) == Code::Other && count < (int)libraries.size()) {
            libraries[count] = {begin, end, what};
            libraryCount.store(count + 1, std::memory_order_release);
        }
    }
    return 0;
}

int askLoaded(dl_phdr_info* info, size_t size, void* data)
{
    if (size >= offsetof(dl_phdr_info, dlpi_adds) + sizeof(info->dlpi_adds)) {
        *static_cast<unsigned long long*>(data) = info->dlpi_adds;
    }
    return 1;  // (the first one tells it)
}

// -- the threads that are in a kernelCall() ------------------------------------------------------------

struct Guarded
{
    std::atomic<uintptr_t> thread {0};
    // the stack grows down: what the call has on it lies below this. 0: not now
    std::atomic<uintptr_t> stack {0};
};
std::array<Guarded, 64> guarded;

Guarded* ofThisThread()
{
    const uintptr_t self = thisThread();
    for (auto& one : guarded) {
        if (one.thread.load(std::memory_order_acquire) == self) {
            return &one;
        }
    }
    return nullptr;
}

std::atomic<unsigned> crashes {0}, told {0};

// -- the handler ---------------------------------------------------------------------------------------

constexpr std::array<int, 3> signals {SIGSEGV, SIGBUS, SIGFPE};  // (SIGFPE: a whole number by zero)
std::array<struct sigaction, 3> before;                         // what was there

/// What lies between the crash and the kernelCall(), one function after the other.
struct Walk
{
    uintptr_t crash;  // the instruction
    uintptr_t stack;  // where the kernelCall() is; 0: a thread of OpenCASCADE's own
    Code last {Code::Kernel};
    bool wrong {false};

    void at(uintptr_t address)
    {
        const Code code = codeAt(address);
        if (stack != 0) {
            wrong = wrong || (code != Code::Kernel && code != Code::Caller);
        }
        else {  // the kernel, and then only what starts a thread
            wrong = wrong || (code != Code::Kernel && code != Code::System)
                || (last == Code::System && code != Code::System);
        }
        last = code;
    }

    // (the last one before the function that made the kernelCall() is guardedKernelCall())
    bool arrived() const
    {
        return !wrong && last == (stack != 0 ? Code::Caller : Code::System);
    }
};

# if defined(__aarch64__)

/* On Android each function that calls another one keeps a frame record: where the record before it is,
 * and where it goes on. (The unwinder of Android's tools has no sure way over the signal's own frame.)
 */
struct Record
{
    const Record* before;
    uintptr_t next;  // the instruction
};

uintptr_t bare(uintptr_t address)
{
    // Android's own libraries sign their return addresses; this takes the signature off
    register uintptr_t x30 __asm__("x30") = address;
    __asm__("hint #7" : "+r"(x30));  // xpaclri
    return x30;
}

bool walkBack(Walk& walk, const mcontext_t& machine)
{
    constexpr uintptr_t farthest = 1U << 20U;
    walk.at(walk.crash);
    walk.at(bare(machine.regs[30]) - 1);  // (the last call: the caller, or this function itself)
    uintptr_t end = machine.sp;
    auto* record = reinterpret_cast<const Record*>(machine.regs[29]);  // NOLINT
    while (!walk.wrong) {
        const auto place = reinterpret_cast<uintptr_t>(record);  // NOLINT
        if (place == 0 || (walk.stack != 0 && place > walk.stack)) {
            return walk.arrived() && (place == 0) == (walk.stack == 0);
        }
        if (place < end || place - end > farthest || place % alignof(Record) != 0) {
            return false;
        }
        if (record->next != 0) {
            walk.at(bare(record->next) - 1);
        }
        end = place + sizeof(Record);
        record = record->before;
    }
    return false;
}

uintptr_t instruction(const mcontext_t& machine)
{
    return machine.pc;
}

# elif defined(__x86_64__)

struct Steps
{
    Walk& walk;
    bool started {false}, stopped {false};
};

_Unwind_Reason_Code step(_Unwind_Context* context, void* data)
{
    auto* steps = static_cast<Steps*>(data);
    Walk& walk = steps->walk;
    int beforeInstruction = 0;
    uintptr_t address = _Unwind_GetIPInfo(context, &beforeInstruction);
    if (!steps->started) {
        if (address != walk.crash) {
            return _URC_NO_REASON;  // (this handler's own functions come first)
        }
        steps->started = true;
    }
    else if (address == 0) {
        return _URC_NO_REASON;  // (the end of a thread)
    }
    else if (walk.stack != 0 && _Unwind_GetCFA(context) > walk.stack) {
        steps->stopped = true;
        return _URC_NORMAL_STOP;
    }
    else if (beforeInstruction == 0) {
        --address;  // (where it goes on after the call: that may be the next function already)
    }
    walk.at(address);
    return walk.wrong ? _URC_NORMAL_STOP : _URC_NO_REASON;
}

bool walkBack(Walk& walk, const mcontext_t& /*machine*/)
{
    Steps steps {walk};
    const auto end = _Unwind_Backtrace(step, &steps);
    return steps.started && walk.arrived()
        && (walk.stack != 0 ? steps.stopped : end == _URC_END_OF_STACK);
}

uintptr_t instruction(const mcontext_t& machine)
{
    return static_cast<uintptr_t>(machine.gregs[REG_RIP]);
}

# else  // (no crash is caught, as before)

bool walkBack(Walk& /*walk*/, const mcontext_t& /*machine*/)
{
    return false;
}

uintptr_t instruction(const mcontext_t& /*machine*/)
{
    return 0;
}

# endif

std::atomic<uintptr_t> walking {0};

bool onlyTheKernel(const Guarded* mine, void* context)
{
    const auto& machine = static_cast<const ucontext_t*>(context)->uc_mcontext;
    Walk walk {instruction(machine), mine ? mine->stack.load() : 0};
    if (codeAt(walk.crash) != Code::Kernel || (mine && walk.stack == 0)) {
        return false;
    }
    // One at a time (two threads can crash on the same shape), and not a crash of the walk itself
    const uintptr_t self = thisThread();
    for (uintptr_t free = 0; !walking.compare_exchange_weak(free, self); free = 0) {
        if (free == self) {
            return false;
        }
        sched_yield();
    }
    const bool only = walkBack(walk, machine);
    walking.store(0);
    return only;
}

void onCrash(int signal, siginfo_t* info, void* context)
{
    // (0 and less: a signal that somebody sent, no crash)
    const bool crashed = info && info->si_code > 0;
    if (crashed && onlyTheKernel(ofThisThread(), context) && Standard_ErrorHandler::IsInTryBlock()) {
        ++crashes;
        if (signal == SIGSEGV) {
            OSD_SIGSEGV::NewInstance(message)->Jump();
        }
        else if (signal == SIGBUS) {
            OSD_SIGBUS::NewInstance(message)->Jump();
        }
        else {
            Standard_NumericError::NewInstance(message)->Jump();
        }
    }
    // As if this handler were not there: the one before it, for the same crash once more
    for (size_t i = 0; i < signals.size(); ++i) {
        if (signals[i] == signal) {
            sigaction(signal, &before[i], nullptr);
        }
    }
    if (!crashed) {
        raise(signal);
    }
}

std::mutex installing;
int calls = 0;  // that are running, in all threads

/// Has the handler installed while it exists.
class Handler
{
public:
    explicit Handler(uintptr_t caller)
    {
        std::lock_guard<std::mutex> lock(installing);
        static unsigned long long known = 0;
        unsigned long long loaded = 0;
        dl_iterate_phdr(askLoaded, &loaded);
        if (loaded == 0 || loaded != known || codeAt(caller) == Code::Other) {
            Search search {{caller, (uintptr_t)onCrash}};  // NOLINT (and this library)
            dl_iterate_phdr(addLibrary, &search);
            known = search.loaded;
        }
        if (++calls == 1) {
            struct sigaction ours;
            std::memset(&ours, 0, sizeof(ours));
            ours.sa_sigaction = onCrash;
            sigemptyset(&ours.sa_mask);
            // NODEFER: a jump out of the handler leaves the signal as it was. ONSTACK: too deep a
            // recursion of the kernel has no stack left for the handler either
            ours.sa_flags = SA_SIGINFO | SA_NODEFER | SA_ONSTACK;
            for (size_t i = 0; i < signals.size(); ++i) {
                sigaction(signals[i], nullptr, &before[i]);
                sigaction(signals[i], &ours, nullptr);
            }
        }
    }

    ~Handler()
    {
        std::lock_guard<std::mutex> lock(installing);
        if (--calls == 0) {
            for (size_t i = 0; i < signals.size(); ++i) {
                struct sigaction now;
                // (one that somebody has installed since stays)
                if (sigaction(signals[i], nullptr, &now) == 0 && now.sa_sigaction == onCrash) {
                    sigaction(signals[i], &before[i], nullptr);
                }
            }
        }
    }

    Handler(const Handler&) = delete;
    Handler& operator=(const Handler&) = delete;
};

/// Notes that this thread is in a kernelCall(), and where, while it exists.
class Place
{
public:
    explicit Place(uintptr_t stack)
        : mine(ofThisThread())
    {
        if (mine) {
            outer = mine->stack.exchange(stack);
            return;
        }
        for (auto& one : guarded) {
            uintptr_t nobody = 0;
            if (one.thread.compare_exchange_strong(nobody, thisThread())) {
                mine = &one;
                mine->stack.store(stack);
                return;
            }
        }
        // (none free: a crash in this call is as before)
    }

    ~Place()
    {
        if (mine) {
            mine->stack.store(outer);
            if (outer == 0) {
                mine->thread.store(0, std::memory_order_release);
            }
        }
    }

    Place(const Place&) = delete;
    Place& operator=(const Place&) = delete;

private:
    Guarded* mine;
    uintptr_t outer {0};
};

/// The place to jump back to. A function of its own without anything to destroy: after a jump the
/// exception leaves from here, and the caller's variables are destroyed as with any other one.
__attribute__((noinline)) void callFromHere(void (*call)(void*), void* with)
{
    OCC_CATCH_SIGNALS
    call(with);
}

/// Tells of a crash there was, also of one that OpenCASCADE answered with "not done" itself.
struct Report
{
    Report() = default;
    ~Report()
    {
        const unsigned now = crashes.load();
        if (told.exchange(now) == now) {
            return;
        }
        try {
            Base::Console().log(
                "[Fission 180] the geometry kernel crashed in a step; the step ended, the program "
                "goes on\n"
            );
        }
        catch (...) {  // NOLINT (telling must not be what fails)
        }
    }
    Report(const Report&) = delete;
    Report& operator=(const Report&) = delete;
};

}  // namespace

void Part::guardedKernelCall(void (*call)(void*), void* with)
{
    const Report report;
    const Handler handler((uintptr_t)call);  // NOLINT
    char here {};
    const Place place((uintptr_t)&here);  // NOLINT
    callFromHere(call, with);
}

#endif  // FC_OS_LINUX
