// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name: assets from a folder
// (the Gradle project's assets/). GATE, when set, holds every zip read until the test opens it:
// slow storage made deterministic (the test proves the UI thread is free while the unpack waits).
package android.content.res;

import java.io.File;
import java.io.FileInputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.CountDownLatch;

public final class AssetManager
{
    public static volatile CountDownLatch GATE;
    private final File root;

    public AssetManager(File root)
    {
        this.root = root;
    }

    public InputStream open(String name) throws IOException
    {
        final InputStream in = new FileInputStream(new File(root, name));
        if (!name.endsWith(".zip") || GATE == null) {
            return in;
        }
        return new FilterInputStream(in) {
            private void gate() throws IOException
            {
                try {
                    GATE.await();
                } catch (InterruptedException e) {
                    throw new IOException(e);
                }
            }

            @Override
            public int read() throws IOException
            {
                gate();
                return super.read();
            }

            @Override
            public int read(byte[] b, int off, int len) throws IOException
            {
                gate();
                return super.read(b, off, len);
            }
        };
    }
}
