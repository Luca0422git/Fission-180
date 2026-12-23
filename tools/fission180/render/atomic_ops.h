// SPDX-License-Identifier: Apache-2.0
// Fission 180's own stand-in for Cycles' third_party/atomic: numbers that several threads count on at
// once. Cycles is Apache-2.0, but the files it brings for this put the part that was added to them
// under the GPL, and Fission 180 ships no GPL code in the renderer (docs/fission180/third-party.md).
// build_renderer.py puts this file in their place. Written anew for what Cycles' own code calls (the
// names and what they do), on the compilers' built-in functions; the old files were read to learn
// which functions there are, nothing of them is copied.
//
//   ..._add_and_fetch_...   adds, answers the new value
//   ..._fetch_and_add_...   adds, answers the value before
//   ..._cas_...             writes `wanted` if `expected` is there; answers what was there
#pragma once

#include <cassert>
#include <climits>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>

#ifdef _MSC_VER
#  include <intrin.h>
#endif

namespace fission180_atomic {

#ifdef _MSC_VER

inline uint32_t add(uint32_t *place, uint32_t more)
{
  return uint32_t(_InterlockedExchangeAdd(reinterpret_cast<volatile long *>(place), long(more)));
}

inline uint64_t add(uint64_t *place, uint64_t more)
{
  return uint64_t(
      _InterlockedExchangeAdd64(reinterpret_cast<volatile __int64 *>(place), __int64(more)));
}

inline uint32_t swap(uint32_t *place, uint32_t expected, uint32_t wanted)
{
  return uint32_t(_InterlockedCompareExchange(
      reinterpret_cast<volatile long *>(place), long(wanted), long(expected)));
}

inline uint64_t swap(uint64_t *place, uint64_t expected, uint64_t wanted)
{
  return uint64_t(_InterlockedCompareExchange64(
      reinterpret_cast<volatile __int64 *>(place), __int64(wanted), __int64(expected)));
}

inline uint32_t load(const uint32_t *place)
{
  const uint32_t value = *static_cast<const volatile uint32_t *>(place);
  _ReadWriteBarrier();
  return value;
}

inline void store(uint32_t *place, uint32_t value)
{
  _InterlockedExchange(reinterpret_cast<volatile long *>(place), long(value));
}

#else

template<typename T> inline T add(T *place, T more)
{
  return __atomic_fetch_add(place, more, __ATOMIC_SEQ_CST);
}

template<typename T> inline T swap(T *place, T expected, T wanted)
{
  __atomic_compare_exchange_n(
      place, &expected, wanted, false, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
  return expected;  // (what was there: the compiler's function puts it here when it differs)
}

inline uint32_t load(const uint32_t *place)
{
  return __atomic_load_n(place, __ATOMIC_SEQ_CST);
}

inline void store(uint32_t *place, uint32_t value)
{
  __atomic_store_n(place, value, __ATOMIC_SEQ_CST);
}

#endif

static_assert(sizeof(float) == sizeof(uint32_t), "a float has 32 bits");
static_assert(sizeof(size_t) == sizeof(uint64_t), "64 bit computers only");

inline uint32_t bits(float value)
{
  uint32_t out;
  std::memcpy(&out, &value, sizeof(out));
  return out;
}

inline float number(uint32_t value)
{
  float out;
  std::memcpy(&out, &value, sizeof(out));
  return out;
}

}  // namespace fission180_atomic

inline uint32_t atomic_fetch_and_add_uint32(uint32_t *place, uint32_t more)
{
  return fission180_atomic::add(place, more);
}

inline uint32_t atomic_cas_uint32(uint32_t *place, uint32_t expected, uint32_t wanted)
{
  return fission180_atomic::swap(place, expected, wanted);
}

inline uint32_t atomic_load_uint32(const uint32_t *place)
{
  return fission180_atomic::load(place);
}

inline void atomic_store_uint32(uint32_t *place, uint32_t value)
{
  fission180_atomic::store(place, value);
}

inline unsigned int atomic_add_and_fetch_u(unsigned int *place, unsigned int more)
{
  return fission180_atomic::add(place, more) + more;
}

inline size_t atomic_add_and_fetch_z(size_t *place, size_t more)
{
  return fission180_atomic::add(place, more) + more;
}

inline size_t atomic_sub_and_fetch_z(size_t *place, size_t less)
{
  return fission180_atomic::add(place, size_t(0) - less) - less;
}

// The larger of the two stays; answers the value before.
inline size_t atomic_fetch_and_update_max_z(size_t *place, size_t value)
{
  size_t there = fission180_atomic::add(place, size_t(0));
  while (there < value) {
    const size_t found = fission180_atomic::swap(place, there, value);
    if (found == there) {
      break;
    }
    there = found;
  }
  return there;
}

inline float atomic_cas_float(float *place, float expected, float wanted)
{
  using namespace fission180_atomic;
  return number(swap(reinterpret_cast<uint32_t *>(place), bits(expected), bits(wanted)));
}

inline float atomic_add_and_fetch_fl(float *place, float more)
{
  using namespace fission180_atomic;
  uint32_t *where = reinterpret_cast<uint32_t *>(place);
  uint32_t there = load(where);
  for (;;) {
    const float sum = number(there) + more;
    const uint32_t found = swap(where, there, bits(sum));
    if (found == there) {
      return sum;
    }
    there = found;
  }
}
