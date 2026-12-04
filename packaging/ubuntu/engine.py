"""The parent owns the input pipe. EOF also closes the session after a GUI crash."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
from threading import Thread

from officecli_html_to_pptx.workbench import WorkbenchError, WorkbenchSession


def main():
    source = Path(sys.argv[1]).resolve()
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "officecli-slides"
    key = hashlib.sha256(os.fsencode(source)).hexdigest()
    try:
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = (state / (key + ".lock")).open("a+b")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"code": "already_open", "error": "这份稿件已在另一个窗口打开。"}), flush=True)
            return 1
        session = WorkbenchSession.open(source, recovery_root=state / "recovery")
        startup = session.start()
    except (OSError, WorkbenchError) as exc:
        code = exc.code if isinstance(exc, WorkbenchError) else "startup_failed"
        print(json.dumps({"code": code, "error": str(exc)}), flush=True)
        return 1
    server = Thread(target=session.serve_forever)
    server.start()
    try:
        print(json.dumps({"url": startup.url}), flush=True)
        sys.stdin.buffer.read()
    finally:
        session.finish_desktop_session()
        server.join()
        lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
