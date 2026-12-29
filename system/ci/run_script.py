"""Run a trusted script so that cancelling the CI job also reaches its children."""
import os
import signal
import subprocess

SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)


def run_script(script, *args):
    child = None

    def forward(signum, _frame):
        if child is not None:
            try:
                os.killpg(child.pid, signum)
            except ProcessLookupError:
                pass

    previous = {signum: signal.signal(signum, forward) for signum in SIGNALS}
    try:
        # Signalling only the script's shell would be deferred until its
        # foreground command ends, so give it a process group to signal.
        child = subprocess.Popen(["bash", str(script), *args], start_new_session=True)
        status = child.wait()
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
    if status:
        raise subprocess.CalledProcessError(status, str(script))
