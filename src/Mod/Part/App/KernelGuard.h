// SPDX-License-Identifier: LGPL-2.1-or-later
// SPDX-FileNotice: Part of the Fission 180 project (a fork of FreeCAD).

#ifndef PART_KERNELGUARD_H
#define PART_KERNELGUARD_H

#include <FCConfig.h>

#include <memory>
#include <optional>
#include <type_traits>
#include <utility>

#include <Mod/Part/PartGlobal.h>

// FISSION180: core-patches.md #61

namespace Part
{

#if defined(FC_OS_LINUX)  // (Android too)

/// Runs call(with). See kernelCall().
PartExport void guardedKernelCall(void (*call)(void*), void* with);

/** Runs a call into OpenCASCADE. When the kernel crashes in it, that ends as an exception
 * (OSD_SIGSEGV and its like, each a Standard_Failure) and not with the end of the program.
 *
 * Only for the call itself: what is made inside of it is not destroyed when it crashes, so make the
 * operation outside and let `call` have as good as no variables of its own. Nothing else is caught:
 * a crash with anything but the kernel between it and this call (Python, Qt, malloc) is as before,
 * and so is one in a thread that is not in such a call.
 */
template<class Call>
auto kernelCall(Call&& call) -> decltype(call())
{
    using Result = decltype(call());
    using Function = std::remove_reference_t<Call>;
    if constexpr (std::is_void_v<Result>) {
        guardedKernelCall(
            [](void* with) { (*static_cast<Function*>(with))(); },
            const_cast<void*>(static_cast<const void*>(std::addressof(call)))
        );
    }
    else {
        static_assert(!std::is_reference_v<Result>, "return a copy");
        std::optional<Result> result;
        auto fill = [&call, &result] {
            result.emplace(call());
        };
        guardedKernelCall(
            [](void* with) { (*static_cast<decltype(fill)*>(with))(); },
            static_cast<void*>(std::addressof(fill))
        );
        return std::move(*result);
    }
}

#else  // (Windows: /EHa and OpenCASCADE's translator do it, for the whole program)

template<class Call>
auto kernelCall(Call&& call) -> decltype(call())
{
    return call();
}

#endif

}  // namespace Part

#endif  // PART_KERNELGUARD_H
