// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name. postDelayed only
// queues (PENDING, due at SystemClock.elapsedRealtime() + delay, the clock the test drives); the
// test runs what is due on "main" (runDue), as the main looper would. THREADS: the threads that
// posted or removed.
package android.os;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public class Handler
{
    private static final class Entry
    {
        final Handler handler;
        final Runnable action;
        final long dueMs;

        Entry(Handler handler, Runnable action, long dueMs)
        {
            this.handler = handler;
            this.action = action;
            this.dueMs = dueMs;
        }
    }

    private static final List<Entry> PENDING = new ArrayList<>();
    public static final Set<String> THREADS = ConcurrentHashMap.newKeySet();

    public Handler(Looper looper)
    {
    }

    public final boolean postDelayed(Runnable action, long delayMillis)
    {
        THREADS.add(Thread.currentThread().getName());
        synchronized (PENDING) {
            PENDING.add(new Entry(this, action, SystemClock.elapsedRealtime() + Math.max(0, delayMillis)));
        }
        return true;
    }

    public final void removeCallbacks(Runnable action)
    {
        THREADS.add(Thread.currentThread().getName());
        synchronized (PENDING) {
            PENDING.removeIf(e -> e.handler == this && e.action == action);
        }
    }

    /** The test: how many runnables are queued. */
    public static int pending()
    {
        synchronized (PENDING) {
            return PENDING.size();
        }
    }

    /** The test, on "main": runs what is due now (not what those post); how many ran. */
    public static int runDue()
    {
        final List<Entry> due = new ArrayList<>();
        final long now = SystemClock.elapsedRealtime();
        synchronized (PENDING) {
            for (Entry e : PENDING) {
                if (e.dueMs <= now) {
                    due.add(e);
                }
            }
            PENDING.removeAll(due);
        }
        for (Entry e : due) {
            e.action.run();
        }
        return due.size();
    }
}
