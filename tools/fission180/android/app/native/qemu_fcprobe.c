/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Fission 180 on the Quest (app shell): runs the Fission APK's own FreeCAD on Android's C library and
 * linker (qemu_check.sh, under qemu-aarch64 with an Android system image), loaded the way the app
 * loads it:
 *
 *   qemu_fcprobe group FIRST APP_LIB ARGV0 SCRIPT BINDINGS
 *                        first every library listed in the file FIRST, each dlopen()ed on its own, in
 *                        order (what Qt's loader does on the headset before main(): libc++_shared,
 *                        the Qt libraries of the APK's qt_libs, the platform plugin, then
 *                        libFission180_arm64-v8a.so), then dlopen(APP_LIB) = libfission180_app.so
 *                        from the APK (load group 1, as main() does), then FreeCAD without a window
 *                        (fission180_app_console = FreeCAD's MainCmd.cpp main) running SCRIPT,
 *                        argv[0] = ARGV0 (<F180_HOME>/bin/Fission180); Python's sitecustomize loads
 *                        group 2 (libfission180_mods.so) at FreeCAD's first module import. After
 *                        FreeCAD has returned (the libraries stay loaded): the binding probe
 *   qemu_fcprobe control BINDINGS LIB...                   the negative control: each LIB dlopen()ed on
 *                        its own (as Python imports extension modules: one group each), then the
 *                        binding probe
 *
 * The binding probe: BINDINGS lists "LIBRARY OFFSET ADDEND SYMBOL" (relocations of LIBRARY that refer
 * to SYMBOL, computed on the build machine from the same files). The Android linker binds every
 * relocation when it loads a library (no lazy binding), so the value at OFFSET minus ADDEND is the
 * address SYMBOL was bound to; dladdr() names the library that defines it. Printed as
 *   BIND LIBRARY SYMBOL DEFINER 0xADDRESS
 * qemu_check.sh then checks: FreeCAD's readlink and setDefaultFormat bind to libfission180_app.so,
 * FT_* to libfreetype.so (not Qt's copy), and each type_info used by several libraries to one address.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <link.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct Base {
    const char* want;
    uintptr_t base;
};

static int find_base(struct dl_phdr_info* info, size_t size, void* data)
{
    (void)size;
    struct Base* b = (struct Base*)data;
    const char* name = info->dlpi_name ? info->dlpi_name : "";
    const char* slash = strrchr(name, '/');
    if (strcmp(slash ? slash + 1 : name, b->want) == 0) {
        b->base = (uintptr_t)info->dlpi_addr;
        return 1;
    }
    return 0;
}

static int probe(const char* path)
{
    FILE* f = fopen(path, "r");
    if (!f) {
        printf("[Fission 180] fcprobe: cannot open %s\n", path);
        return 1;
    }
    char lib[512], sym[1024];
    unsigned long long off, addend;
    int n = 0, unloaded = 0;
    while (fscanf(f, "%511s %llx %llx %1023s", lib, &off, &addend, sym) == 4) {
        struct Base b = {lib, 0};
        dl_iterate_phdr(find_base, &b);
        if (!b.base) {
            ++unloaded;
            printf("BIND %s %s NOT-LOADED 0x0\n", lib, sym);
            continue;
        }
        uintptr_t value = *(uintptr_t*)(b.base + (uintptr_t)off) - (uintptr_t)addend;
        Dl_info di;
        const char* definer = "?";
        if (value && dladdr((void*)value, &di) && di.dli_fname) {
            const char* slash = strrchr(di.dli_fname, '/');
            definer = slash ? slash + 1 : di.dli_fname;
        }
        printf("BIND %s %s %s 0x%llx\n", lib, sym, definer, (unsigned long long)value);
        ++n;
    }
    fclose(f);
    printf("[Fission 180] fcprobe: %d bindings read, %d in libraries not loaded\n", n, unloaded);
    fflush(stdout);
    return 0;
}

int main(int argc, char** argv)
{
    if (argc >= 7 && strcmp(argv[1], "group") == 0) {
        FILE* first = fopen(argv[2], "r");
        char lib[512];
        while (first && fscanf(first, "%511s", lib) == 1) {
            void* h = dlopen(lib, RTLD_NOW);   /* each its own group, as Qt's Java loader */
            printf("[Fission 180] fcprobe: before main(): dlopen %s: %s\n", lib, h ? "ok" : dlerror());
            fflush(stdout);
            if (!h) {
                return 9;
            }
        }
        if (first) {
            fclose(first);
        }
        void* app = dlopen(argv[3], RTLD_NOW);
        if (!app) {
            printf("[Fission 180] fcprobe: dlopen %s failed: %s\n", argv[3], dlerror());
            return 10;
        }
        printf("[Fission 180] fcprobe: %s loaded (load group 1)\n", argv[3]);
        fflush(stdout);
        int (*console)(int, char**) = (int (*)(int, char**))dlsym(app, "fission180_app_console");
        if (!console) {
            printf("[Fission 180] fcprobe: no fission180_app_console: %s\n", dlerror());
            return 11;
        }
        char* fcArgv[] = {argv[4], argv[5], NULL};
        int rc = console(2, fcArgv);
        fflush(NULL);
        printf("[Fission 180] fcprobe: FreeCAD returned %d\n", rc);
        fflush(stdout);
        probe(argv[6]);
        return rc;
    }
    if (argc >= 4 && strcmp(argv[1], "control") == 0) {
        int failed = 0;
        for (int i = 3; i < argc; ++i) {
            void* h = dlopen(argv[i], RTLD_NOW);   /* each its own group, as Python's imports */
            printf("[Fission 180] fcprobe: control: dlopen %s: %s\n", argv[i], h ? "ok" : dlerror());
            if (!h) {
                ++failed;
            }
        }
        fflush(stdout);
        probe(argv[2]);
        return failed ? 12 : 0;
    }
    fprintf(stderr, "usage: %s group FIRST APP_LIB ARGV0 SCRIPT BINDINGS | control BINDINGS LIB...\n", argv[0]);
    return 64;
}
