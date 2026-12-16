// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name. setenv records the
// variable and the thread that set it (Os.ENV, Os.ENV_THREADS): the test checks that only the
// activity's UI thread sets the environment.
package android.system;

import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public final class Os
{
    public static final Map<String, String> ENV = new ConcurrentHashMap<>();
    public static final Map<String, String> ENV_THREADS = new ConcurrentHashMap<>();

    public static void setenv(String name, String value, boolean overwrite) throws ErrnoException
    {
        if (overwrite || !ENV.containsKey(name)) {
            ENV.put(name, value);
            ENV_THREADS.put(name, Thread.currentThread().getName());
        }
    }

    public static void symlink(String oldPath, String newPath) throws ErrnoException
    {
        try {
            Files.createSymbolicLink(Paths.get(newPath), Paths.get(oldPath));
        } catch (Exception e) {
            throw new ErrnoException("symlink", 17);
        }
    }

    public static StructStat lstat(String path) throws ErrnoException
    {
        try {
            final Path p = Paths.get(path);
            final Object mode = Files.getAttribute(p, "unix:mode", LinkOption.NOFOLLOW_LINKS);
            return new StructStat((Integer) mode);
        } catch (Exception e) {
            throw new ErrnoException("lstat", 2);
        }
    }
}
