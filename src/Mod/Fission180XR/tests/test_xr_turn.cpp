// SPDX-License-Identifier: LGPL-2.1-or-later
// Unit tests of xr_turn.h: who may use the VR session, the GUI thread or the keeper (no headset, no
// OpenGL). Built and run by tools/fission180/xr_check.sh, also under ThreadSanitizer.
// Prints one line per check, exit 1 on any failure.

#include "../xr_turn.h"

#include <atomic>
#include <cstdio>
#include <string>

using namespace Fission180XR;
using Ms = std::chrono::milliseconds;

static int failures = 0;

static void check(bool ok, const std::string& what)
{
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what.c_str());
    if (!ok) {
        ++failures;
    }
}

// What both threads use, with no lock of its own: ThreadSanitizer reports it when the turns are wrong.
struct Shared
{
    int users = 0;      // more than one at once: wrong
    int wrong = 0;
    int frames = 0;     // the keeper's
    int taken = 0, given = 0;
    int calls = 0;      // the GUI thread's
    bool inside = false;
    bool stopAsked = false;

    void use(int us)
    {
        if (++users != 1) {
            ++wrong;
        }
        std::this_thread::sleep_for(std::chrono::microseconds(us));
        --users;
    }
};

// Waits for something the other thread does (looked at in a turn of its own); false after 20 s.
template<typename Fn>
static bool until(Turn& turn, Fn fn)
{
    const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(20);
    while (std::chrono::steady_clock::now() < end) {
        {
            Turn::Hold hold(turn, Turn::Word);
            if (fn()) {
                return true;
            }
        }
        std::this_thread::sleep_for(Ms(1));
    }
    return false;
}

static Turn::Work work(Shared& s, Ms patience, std::atomic<int>* threads = nullptr)
{
    Turn::Work w;
    w.began = [threads] { if (threads) ++*threads; };
    w.ended = [threads] { if (threads) --*threads; };
    w.patience = [patience] { return patience; };
    w.takeOver = [&s] { s.use(100); ++s.taken; s.inside = true; return true; };
    w.frame = [&s] { s.use(300); ++s.frames; return s.stopAsked ? Ms(-1) : Ms(0); };
    w.giveBack = [&s] { s.use(100); ++s.given; s.inside = false; };
    return w;
}

int main()
{
    check(turnPatience(13.9, 5.0) == Ms(41), "three frames of 72 Hz");
    check(turnPatience(8.3, 5.0) == Ms(40), "never under 40 ms");
    check(turnPatience(13.9, 50.0) == Ms(75), "half as long again as Fission usually takes");
    check(turnPatience(13.9, 500.0) == Ms(100), "never over 100 ms");

    {   // taking over and giving back
        Shared s;
        std::atomic<int> threads {0};
        Turn turn;
        check(turn.start(work(s, Ms(5), &threads)), "the keeper starts");
        check(until(turn, [&] { return s.frames >= 5; }), "it shows frames when the GUI thread stays away");
        {
            Turn::Hold hold(turn, Turn::Frame);
            check(!s.inside && s.taken == s.given && s.taken >= 1, "a frame call gets everything given back first");
            const int before = s.frames;
            std::this_thread::sleep_for(Ms(30));
            check(s.frames == before, "and while it has the turn the keeper does nothing");
        }
        check(until(turn, [&] { return s.taken >= 2; }), "it takes over again afterwards");
        int before = 0;
        {
            Turn::Hold hold(turn, Turn::Word);
            before = s.taken;
        }
        for (int i = 0; i < 50; ++i) {
            Turn::Hold hold(turn, Turn::Word);
            ++s.calls;
            s.use(10);
        }
        {
            Turn::Hold hold(turn, Turn::Word);
            check(s.taken == before && s.inside, "words in between its frames do not end its taking over");
        }
        {
            Turn::Hold hold(turn, Turn::Frame);
            Turn::Hold inside(turn, Turn::Word);
            Turn::Hold again(turn, Turn::Frame);
            check(true, "a turn inside a turn is the same one");
            turn.stop();
            check(threads == 0, "stop() inside a turn ends the thread");
        }
        check(s.wrong == 0, "never two at once");
        check(s.taken == s.given, "everything taken was given back");
    }
    {   // stop() while it shows frames; and start again
        Shared s;
        Turn turn;
        for (int i = 0; i < 20; ++i) {
            const int before = s.frames;
            turn.start(work(s, Ms(1)));
            const bool shown = until(turn, [&] { return s.frames > before; });
            turn.stop();
            if (!shown || s.inside || s.taken != s.given) {
                ++s.wrong;
            }
        }
        check(s.wrong == 0, "stopped while it showed frames and started again, 20 times");
    }
    {   // not wanted, blocked, unable
        Shared s;
        Turn turn;
        turn.start(work(s, Ms(0)));
        std::this_thread::sleep_for(Ms(30));
        turn.stop();
        check(s.taken == 0, "patience 0: it never takes over");
        turn.block(true);
        turn.start(work(s, Ms(1)));
        std::this_thread::sleep_for(Ms(30));
        turn.stop();
        check(s.taken == 0, "blocked: it never takes over");
        turn.block(false);
        Turn::Work w = work(s, Ms(1));
        std::atomic<int> tries {0};
        w.takeOver = [&] { ++tries; return false; };
        turn.start(w);
        const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(20);
        while (tries < 2 && std::chrono::steady_clock::now() < end) {
            std::this_thread::sleep_for(Ms(1));
        }
        { Turn::Hold hold(turn, Turn::Frame); }
        turn.stop();
        check(tries >= 2 && s.given == 0 && s.frames == 0, "unable to take over: nothing shown, nothing to give back");
    }
    {   // it has enough by itself
        Shared s;
        s.stopAsked = true;
        Turn turn;
        turn.start(work(s, Ms(1)));
        check(until(turn, [&] { return s.given >= 3; }), "a frame that says enough ends the taking over");
        turn.stop();
        check(s.frames == s.given, "after that one frame");
    }
    {   // pauses between frames (the headset is not worn): a call never waits for the pause's end
        Shared s;
        Turn turn;
        Turn::Work w = work(s, Ms(1));
        w.frame = [&] { ++s.frames; return Ms(5000); };
        turn.start(w);
        until(turn, [&] { return s.frames >= 1; });
        const auto t0 = std::chrono::steady_clock::now();
        { Turn::Hold hold(turn, Turn::Frame); }
        turn.stop();
        check(std::chrono::steady_clock::now() - t0 < std::chrono::seconds(3), "a call ends a pause");
    }
    {   // many of everything at once
        Shared s;
        Turn turn;
        turn.start(work(s, Ms(1)));
        std::thread other([&] {
            for (int i = 0; i < 300; ++i) {
                Turn::Hold hold(turn, Turn::Word);
                s.use(20);
                ++s.calls;
            }
        });
        for (int i = 0; i < 300; ++i) {
            {
                Turn::Hold hold(turn, i % 3 == 0 ? Turn::Word : Turn::Frame);
                s.use(20);
                ++s.calls;
            }
            std::this_thread::sleep_for(std::chrono::microseconds(i % 7 * 500));
        }
        other.join();
        turn.stop();
        check(s.wrong == 0 && s.calls == 600 && s.taken == s.given,
              "600 calls of two threads and " + std::to_string(s.taken) + " takings over: never two at once");
        check(s.taken > 0, "(it did take over)");
    }
    std::printf(failures == 0 ? "ALL OK\n" : "%d FAILED\n", failures);
    return failures == 0 ? 0 : 1;
}
