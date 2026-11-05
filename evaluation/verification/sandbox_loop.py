"""
Windows Sandbox Asyncio Compatibility Module.
Solves the WinError 10013 loopback socketpair isolation issue in Windows Process Isolation Sandbox.
Allows standard asyncio.run(), pytest-asyncio, and async streaming to execute awaited I/O operations cleanly.
"""

import sys
import asyncio

if sys.platform == "win32":
    from asyncio.windows_events import ProactorEventLoop, IocpProactor
    from asyncio.proactor_events import BaseProactorEventLoop

    class SandboxProactorEventLoop(ProactorEventLoop):
        """ProactorEventLoop adapted for Windows sandbox without socketpair self-pipe."""
        def __init__(self, proactor=None):
            if proactor is None:
                proactor = IocpProactor()
            super(BaseProactorEventLoop, self).__init__()
            self._proactor = proactor
            self._selector = proactor
            self._self_reading_future = None
            self._accept_futures = {}
            proactor.set_loop(self)
            self._ssock = None
            self._csock = None
            self._internal_fds = 0

        def _loop_self_reading(self, f=None):
            pass

        def _close_self_pipe(self):
            pass

    class SandboxEventLoopPolicy(asyncio.DefaultEventLoopPolicy):
        def new_event_loop(self):
            return SandboxProactorEventLoop()

    def enable_sandbox_async_policy():
        """Enable the sandbox-safe ProactorEventLoop policy."""
        asyncio.set_event_loop_policy(SandboxEventLoopPolicy())
else:
    def enable_sandbox_async_policy():
        pass

