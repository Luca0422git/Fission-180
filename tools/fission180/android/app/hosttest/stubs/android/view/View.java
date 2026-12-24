// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 (W4b): host-test stand-in for Android's class of the same name. Every call records
// the thread it ran on (View.THREADS): views may only be touched on Android's UI thread ("main").
package android.view;

import android.content.Context;

import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public class View
{
    public static final int VISIBLE = 0;
    public static final int GONE = 8;
    public static final Set<String> THREADS = ConcurrentHashMap.newKeySet();

    ViewGroup m_parent;
    private int m_visibility = VISIBLE;
    public int background;
    public int[] padding = new int[4];

    public View(Context context)
    {
        touched();
    }

    protected static void touched()
    {
        THREADS.add(Thread.currentThread().getName());
    }

    public void setVisibility(int visibility) { touched(); m_visibility = visibility; }
    public int getVisibility() { touched(); return m_visibility; }
    public ViewParent getParent() { touched(); return m_parent; }
    public void setBackgroundColor(int color) { touched(); background = color; }
    public void setPadding(int left, int top, int right, int bottom)
    {
        touched();
        padding = new int[] {left, top, right, bottom};
    }

    /** Android's long-press callback; the host test may call longClick() to press. */
    public interface OnLongClickListener
    {
        boolean onLongClick(View v);
    }

    public OnLongClickListener longClick;

    public void setOnLongClickListener(OnLongClickListener listener) { touched(); longClick = listener; }

    public boolean longClick()
    {
        touched();
        return longClick != null && longClick.onLongClick(this);
    }

    public void bringToFront()
    {
        touched();
        if (m_parent != null) {
            m_parent.bringChildToFront(this);
        }
    }
}
