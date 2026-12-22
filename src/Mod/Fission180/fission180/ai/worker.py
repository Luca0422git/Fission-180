# SPDX-License-Identifier: LGPL-2.1-or-later
"""The program that does the work for the headless MCP server (keeper.py): a command-line
FreeCAD that runs one tool call after the other and may be ended at any moment.

One JSON object per line. In: {"op": "call", "n", "tool", "args", "id"}, {"op": "stop", "id",
"reason"}. Out: {"ready": what was brought back}, {"answer", "n"}, {"doing": status} every
TELL seconds while Python runs. The end of the input ends the program at once."""

import json
import os
import queue
import sys
import threading

TELL = 0.5


class Worker:
    def __init__(self, stdin, stdout, host, folder, front):
        self.stdin, self.stdout = stdin, stdout
        self.host, self.folder, self.front = host, folder, front
        self.jobs = queue.Queue()
        self.lock = threading.Lock()

    def send(self, message):
        data = json.dumps(message, ensure_ascii=False, default=str) + "\n"
        with self.lock:
            self.stdout.write(data.encode("utf-8"))
            self.stdout.flush()

    def _read(self):
        """The input's own thread: a stop is heard while Python works."""
        from . import progress

        for line in iter(self.stdin.readline, b""):
            try:
                message = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            if message.get("op") == "stop":
                progress.request_stop(message.get("reason"), message.get("id"))
            else:
                self.jobs.put(message)
        os._exit(0)  # (the server is gone: nobody waits for anything here)

    def _tell(self):
        from . import bridge_core, progress

        wait = threading.Event()
        while not wait.wait(TELL):
            now = progress.current()
            if now is not None:
                self.send({"doing": bridge_core.status_answer(now)})

    def run(self):
        import FreeCAD as App

        from . import bridge_core, journal, recorder

        threading.Thread(target=self._read, daemon=True).start()
        back = {}
        if journal.rows(self.folder):
            back = recorder.restore(
                self.folder,
                self.host,
                lambda done, total: self.send({"restoring": [done, total]}),
            )
        recorder.begin(self.folder, self.front)
        self.send({"ready": back})
        if recorder.copy_wanted():
            recorder.save_copies()
        threading.Thread(target=self._tell, daemon=True).start()
        while True:
            job = self.jobs.get()
            try:
                answer = recorder.run(job["tool"], job.get("args"), self.host, job.get("id"))
            except BaseException as exc:
                answer = bridge_core.error_result(
                    "Fission 180 could not run %s: %s" % (job.get("tool"), exc)
                )
            doc = App.ActiveDocument
            design = doc.Label if doc is not None else ""
            self.send({"answer": answer, "n": job.get("n"), "design": design})
            if recorder.copy_wanted():
                recorder.save_copies()


def main():
    folder = os.environ.get("FISSION180_AI_WORKER", "")
    if not folder:
        return
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if here not in sys.path:
        sys.path.insert(0, here)
    from fission180.ai import headless, leash, worker

    leash.take()
    stdin = sys.stdin.buffer
    stdout = headless.take_stdout()
    if os.environ.get("FISSION180_TEST_TOOLS"):
        from Fission180Tests.headless import pretend_tools

        pretend_tools.install()
    host = headless.HeadlessHost(os.environ.get("FISSION180_AI_OVERWRITE") == "1")
    worker.Worker(
        stdin, stdout, host, folder, int(os.environ.get("FISSION180_AI_FRONT") or 0)
    ).run()


if os.environ.get("FISSION180_AI_WORKER") and __name__ != "fission180.ai.worker":
    main()
