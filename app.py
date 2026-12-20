#!/usr/bin/env python3
"""书途同归 Markway 入口：实现拆在 markway/ 包内（config/store/mail/archive/check/tree/private/auth/life/templates/handler）。
仅用 Python 标准库。"""
import threading
from http.server import ThreadingHTTPServer
from markway.config import PORT
from markway.handler import Handler
from markway.migrate import migrate_legacy_trash, migrate_dup_copies
from markway.check import recover_interrupted_check, migrate_retroactive_inference
from markway.archive import archive_backfill
from markway.mail import mail_scheduler
from markway.tree import weekly_check_scheduler

if __name__ == '__main__':
    recover_interrupted_check()
    migrate_legacy_trash()
    migrate_dup_copies()
    migrate_retroactive_inference()
    threading.Thread(target=archive_backfill, daemon=True).start()
    threading.Thread(target=mail_scheduler, daemon=True).start()
    threading.Thread(target=weekly_check_scheduler, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
