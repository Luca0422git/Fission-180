/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Fission 180 on the Quest: can qemu_check.sh's "Scudo ERROR" check fire on this Android root?
 * Frees one block twice, on purpose. Scudo (the allocator of Android 11 and later, so the Quest's)
 * stops the program with "Scudo ERROR: invalid chunk state" on stderr; Android 10's jemalloc lets it
 * pass, which is how such a bug can hide in a check on Android 10 and crash on the headset.
 *   qemu_heapprobe        (qemu_check.sh runs it under qemu-aarch64 with the Android root)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void)
{
    char* volatile block = malloc(48);
    if (!block)
        return 2;
    memset(block, 1, 48);
    printf("[Fission 180] heapprobe: freeing one block twice\n");
    fflush(stdout);
    free(block);
    free(block);
    printf("[Fission 180] heapprobe: the allocator let the double free pass\n");
    return 0;
}
